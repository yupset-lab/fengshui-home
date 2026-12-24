"""Video walkthrough analysis pipeline: ffmpeg → ASR → per-chunk VLM → synthesis → report."""
from __future__ import annotations

import base64
import concurrent.futures
import json
import math
import os
import subprocess
import traceback
from typing import Any, Callable

import asr
import fengshui_calc
import llm
import prompts
from report import render_report_html

UpdateFn = Callable[..., None]

MAX_EVIDENCE_IMAGES = 14


# ---------------------------------------------------------------- ffmpeg helpers
def _run(cmd: list[str], timeout: int = 300) -> None:
    p = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(cmd[:4])}… {p.stderr.decode('utf-8', 'replace')[-300:]}")


def probe_duration(video: str) -> float:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", video],
        capture_output=True, text=True, timeout=60,
    )
    try:
        return max(0.1, float(p.stdout.strip()))
    except Exception:
        return 0.1


def extract_audio(video: str, wav: str) -> None:
    _run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-vn", "-ac", "1", "-ar", "16000", wav])


def extract_frame(video: str, t: float, out: str, width: int = 768) -> bool:
    try:
        _run([
            "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0.0, t):.2f}", "-i", video,
            "-frames:v", "1", "-vf", f"scale='min({width},iw)':-2", "-q:v", "4", out,
        ], timeout=60)
        return os.path.exists(out) and os.path.getsize(out) > 0
    except Exception:
        return False


# ---------------------------------------------------------------- chunking
def make_chunks(duration: float) -> list[dict[str, Any]]:
    duration = max(1.0, duration)
    if duration <= 24:
        n = 1
    else:
        n = int(min(16, max(2, math.ceil(duration / 22.0))))
    length = duration / n
    chunks = []
    for i in range(n):
        start = i * length
        end = duration if i == n - 1 else (i + 1) * length
        frames_n = 4 if length <= 30 else 5
        ts = [round(start + k * (end - start) / (frames_n + 1), 2) for k in range(1, frames_n + 1)]
        # include a frame near the very start as well for very first chunk
        if i == 0 and ts:
            ts = [round(min(end - 0.05, max(0.05, (end - start) * 0.03)), 2)] + ts
        chunks.append({"index": i, "start": round(start, 2), "end": round(end, 2), "frames": ts})
    return chunks


def segments_to_text(segments: list[dict[str, Any]]) -> str:
    return "\n".join(f"[{s['start']:.1f}s] {s['text']}" for s in segments)


def segments_for_chunk(segments: list[dict[str, Any]], start: float, end: float) -> list[str]:
    lines = []
    for s in segments:
        mid = (s["start"] + s["end"]) / 2
        if start <= mid < end or (abs(mid - end) < 0.01 and end >= start):
            lines.append(f"[{s['start']:.1f}s–{s['end']:.1f}s] {s['text']}")
    return lines


# ---------------------------------------------------------------- VLM chunk
def analyze_chunk(job_dir: str, video: str, chunk: dict[str, Any], total: int, segments: list[dict[str, Any]]) -> dict[str, Any]:
    idx = chunk["index"]
    frames_dir = os.path.join(job_dir, "frames", f"chunk_{idx:02d}")
    os.makedirs(frames_dir, exist_ok=True)

    frame_times: list[float] = []
    frame_paths: list[str] = []
    for k, t in enumerate(chunk["frames"]):
        out = os.path.join(frames_dir, f"f{k}.jpg")
        if extract_frame(video, t, out, width=768):
            frame_times.append(t)
            frame_paths.append(out)

    user_text = prompts.chunk_user_text(
        idx, total, chunk["start"], chunk["end"], frame_times,
        segments_for_chunk(segments, chunk["start"], chunk["end"]),
    )
    content: list[dict[str, Any]] = [{"type": "text", "text": user_text}]
    for t, path in zip(frame_times, frame_paths):
        try:
            b64 = base64.b64encode(open(path, "rb").read()).decode("ascii")
        except Exception:
            continue
        content.append({"type": "text", "text": f"画面 @{t:.1f}s："})
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}})

    messages = [
        {"role": "system", "content": prompts.CHUNK_SYSTEM},
        {"role": "user", "content": content},
    ]
    obs, res = llm.chat_json(messages, max_tokens=2600, temperature=0.2, reasoning_effort=llm.effort("chunk"), timeout=240)
    if not isinstance(obs, dict):
        obs = {"raw": obs}
    obs["_chunk"] = {"start": chunk["start"], "end": chunk["end"], "frame_times": frame_times}
    obs["_usage"] = res.get("usage", {})
    return obs


# ---------------------------------------------------------------- final report
def _as_str(v: Any, default: str = "") -> str:
    if v is None:
        return default
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v).strip()


def _norm_evidence(ev: Any) -> list[dict[str, Any]]:
    out = []
    if isinstance(ev, dict):
        ev = [ev]
    if not isinstance(ev, list):
        return out
    for e in ev[:4]:
        if isinstance(e, dict):
            t = e.get("t", e.get("timestamp", e.get("time")))
            try:
                t = round(float(t), 2) if t is not None else None
            except Exception:
                t = None
            out.append({"t": t, "note": _as_str(e.get("note", ""))})
        elif isinstance(e, (int, float)):
            out.append({"t": round(float(e), 2), "note": ""})
        elif isinstance(e, str):
            out.append({"t": None, "note": e})
    return out


def _norm_items(items: Any, kind: str) -> list[dict[str, Any]]:
    out = []
    if not isinstance(items, list):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        d = {
            "title": _as_str(it.get("title", ""))[:40],
            "room": _as_str(it.get("room", ""))[:20],
            "detail": _as_str(it.get("detail", "")),
            "source": _as_str(it.get("source", "")),
            "confidence": _as_str(it.get("confidence", "")),
            "evidence": _norm_evidence(it.get("evidence")),
        }
        if kind == "issue":
            sev = _as_str(it.get("severity", "可优化"))
            if sev not in ("建议优先", "值得注意", "可优化"):
                sev = "值得注意" if ("优先" in sev or "高" in sev or "严重" in sev) else "可优化"
            d["severity"] = sev
            d["basis"] = _as_str(it.get("basis", ""))
            d["suggestion"] = _as_str(it.get("suggestion", ""))
        if d["title"] or d["detail"]:
            out.append(d)
    return out


def attach_evidence_images(job_dir: str, video: str, report: dict[str, Any], duration: float) -> None:
    """Extract one screenshot per report item (from its first timestamped evidence)."""
    ev_dir = os.path.join(job_dir, "evidence")
    os.makedirs(ev_dir, exist_ok=True)
    counter = 0
    seen: dict[int, str] = {}
    for key in ("positives", "issues"):
        for item in report.get(key, []):
            img = None
            for ev in item.get("evidence", []):
                t = ev.get("t")
                if t is None or counter >= MAX_EVIDENCE_IMAGES:
                    continue
                t = max(0.05, min(duration - 0.05, float(t)))
                bucket = int(round(t * 2))  # dedupe frames within ~0.5s
                if bucket in seen:
                    img = seen[bucket]
                else:
                    counter += 1
                    fn = f"e{counter:02d}.jpg"
                    path = os.path.join(ev_dir, fn)
                    if extract_frame(video, t, path, width=720):
                        seen[bucket] = fn
                        img = fn
                if img:
                    break
            item["img"] = img


def normalize_report(raw: Any, style: str = "modern", chart: dict | None = None) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    style = style if style in fengshui_calc.STYLES else "modern"
    info = fengshui_calc.style_info(style)
    score = raw.get("comfort_score", raw.get("score", 70))
    try:
        score = int(round(float(score)))
    except Exception:
        score = 70
    score = max(0, min(100, score))
    room_notes = []
    for rn in raw.get("room_notes") or []:
        if isinstance(rn, dict):
            room_notes.append({"room": _as_str(rn.get("room", "")), "note": _as_str(rn.get("note", ""))})
        elif isinstance(rn, str) and rn.strip():
            room_notes.append({"room": "", "note": rn.strip()})
    report = {
        "title": _as_str(raw.get("title", "")) or "陪你看宅报告",
        "summary": _as_str(raw.get("summary", "")),
        "comfort_score": score,
        "score_note": _as_str(raw.get("score_note", "")),
        "positives": _norm_items(raw.get("positives"), "positive"),
        "issues": _norm_items(raw.get("issues"), "issue"),
        "room_notes": room_notes,
        "missing_info": [_as_str(x) for x in (raw.get("missing_info") or []) if _as_str(x)][:8],
        "next_steps": [_as_str(x) for x in (raw.get("next_steps") or []) if _as_str(x)][:8],
        "disclaimer": _as_str(raw.get("disclaimer", "")) or prompts.STYLE_DISCLAIMER.get(style, prompts.DISCLAIMER),
        "style": style,
        "style_label": info["label"],
        "style_long": info["long"],
        "score_label": info["score_label"],
        "score_short": info["score_short"],
        "chart": chart,
    }
    sev_order = {"建议优先": 0, "值得注意": 1, "可优化": 2}
    report["issues"].sort(key=lambda i: sev_order.get(i.get("severity", ""), 3))
    return report


# ---------------------------------------------------------------- orchestrator
def analyze_job(
    job_dir: str, job_id: str, video: str, update: UpdateFn, extra_note: str = "",
    style: str = "modern", params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the full pipeline. `update(**fields)` persists job status changes."""
    style = style if style in fengshui_calc.STYLES else "modern"
    params = fengshui_calc.validate_params(style, params)
    chart = fengshui_calc.build_chart(style, params)
    if chart is not None:
        with open(os.path.join(job_dir, "chart.json"), "w", encoding="utf-8") as f:
            json.dump(chart, f, ensure_ascii=False, indent=2)
        update(style=style, style_label=chart["style_label"], chart_summary=chart.get("chart_summary", ""), params=params)
    else:
        update(style=style, style_label=fengshui_calc.style_info("modern")["label"], chart_summary="", params={})

    duration = probe_duration(video)

    # 0. reuse cached transcript + observations when re-analyzing an existing video in another style
    cached_transcript = cached_obs = None
    tp = os.path.join(job_dir, "transcript.json")
    cp = os.path.join(job_dir, "chunks.json")
    if os.path.isfile(tp) and os.path.isfile(cp):
        try:
            with open(tp, encoding="utf-8") as f:
                ct = json.load(f)
            with open(cp, encoding="utf-8") as f:
                co = json.load(f)
            if isinstance(ct, dict) and isinstance(co, list) and co and not all(r.get("error") for r in co if isinstance(r, dict)):
                cached_transcript, cached_obs = ct, co
        except Exception:
            cached_transcript = cached_obs = None

    if cached_transcript is not None:
        transcript, observations = cached_transcript, cached_obs
        segments = transcript.get("segments") or []
        update(duration=round(duration, 2), transcript_chars=len(transcript.get("text") or ""),
               progress=74, message="已复用上次的语音转写与画面观察…")
    else:
        # 1. audio
        update(status="transcribing", progress=8, message="正在听你说…")
        wav = os.path.join(job_dir, "audio.wav")
        segments: list[dict[str, Any]] = []
        asr_error = None
        try:
            extract_audio(video, wav)
            tr = asr.transcribe(wav)
            segments = tr["segments"]
        except Exception as e:  # keep going with visuals only
            asr_error = f"{type(e).__name__}: {e}"
            traceback.print_exc()
        transcript = {"segments": segments, "text": "".join(s["text"] for s in segments), "error": asr_error, "duration": duration}
        with open(os.path.join(job_dir, "transcript.json"), "w", encoding="utf-8") as f:
            json.dump(transcript, f, ensure_ascii=False, indent=2)
        update(duration=round(duration, 2), transcript_chars=len(transcript["text"]))

        # 2. per-chunk multimodal observation
        chunks = make_chunks(duration)
        update(status="watching", progress=30, message=f"正在看画面（共 {len(chunks)} 段）…")
        results: list[dict[str, Any] | None] = [None] * len(chunks)
        done = 0
        errors: list[str] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 4)) as ex:
            futs = {ex.submit(analyze_chunk, job_dir, video, c, len(chunks), segments): c for c in chunks}
            for fut in concurrent.futures.as_completed(futs):
                c = futs[fut]
                try:
                    results[c["index"]] = fut.result()
                except Exception as e:
                    errors.append(str(e))
                    traceback.print_exc()
                    results[c["index"]] = {"room_guess": "不确定", "scene": "", "observations": [], "uncertain": ["本段画面分析失败"], "error": str(e)}
                done += 1
                update(progress=min(72, 30 + int(42 * done / len(chunks))), message=f"正在看画面（{done}/{len(chunks)} 段）…")
        observations = [r for r in results if r]
        with open(os.path.join(job_dir, "chunks.json"), "w", encoding="utf-8") as f:
            json.dump(observations, f, ensure_ascii=False, indent=2)
        if all(r.get("error") for r in observations):
            raise RuntimeError("画面分析全部失败：" + (errors[0] if errors else "未知错误"))

    # 3. holistic synthesis
    update(status="thinking", progress=76, message="正在综合判断…")
    final_messages = [
        {"role": "system", "content": prompts.system_prompt(style)},
        {
            "role": "user",
            "content": prompts.build_final_user_text(duration, segments_to_text(segments), observations, extra_note, style=style, chart=chart),
        },
    ]
    raw_report, res = llm.chat_json(
        final_messages, max_tokens=9000, temperature=0.4,
        reasoning_effort=llm.effort("final"), timeout=360,
    )
    report = normalize_report(raw_report, style=style, chart=chart)

    # 4. evidence screenshots + HTML
    update(status="rendering", progress=90, message="正在整理报告…")
    attach_evidence_images(job_dir, video, report, duration)
    with open(os.path.join(job_dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def render_job_report(job_dir: str, job: dict[str, Any]) -> str:
    report_path = os.path.join(job_dir, "report.json")
    with open(report_path, encoding="utf-8") as f:
        report = json.load(f)
    transcript_path = os.path.join(job_dir, "transcript.json")
    transcript = None
    if os.path.exists(transcript_path):
        with open(transcript_path, encoding="utf-8") as f:
            transcript = json.load(f)
    html = render_report_html(job, report, transcript)
    with open(os.path.join(job_dir, "report.html"), "w", encoding="utf-8") as f:
        f.write(html)
    return html
