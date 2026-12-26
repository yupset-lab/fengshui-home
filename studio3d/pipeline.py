"""Job execution: prepare a workspace, run the OpenCode modelling agent, validate deliverables."""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import signal
import subprocess
import threading
import time
import traceback

import config
import prompts
import store

_ansi_re = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)")
_studio_re = re.compile(r"^\[studio\]\s*(\d{1,3})\s+(.+)$")
_cancel_flags: dict[str, threading.Event] = {}
_cancel_lock = threading.Lock()
_assembly_lock = threading.Lock()
_active_assemblies: set[str] = set()

PROGRESS_MILESTONES = [
    ("work/frames", 12, "已抽帧，正在看画面…"),
    ("work/scene.json", 22, "正在标记关键点…"),
    ("work/solution.json", 40, "相机与房间几何已求解，正在建模…"),
    ("output/scene.blend", 60, "场景已生成，正在渲染对比…"),
    ("output/compare.jpg", 80, "对比图已生成，正在整理交付…"),
    ("output/scene.glb", 92, "模型已导出，正在校验…"),
]


class JobCancelled(Exception):
    pass


# ------------------------------------------------------------------ helpers
def probe_video(path: str) -> dict:
    """Return duration/size/fps of the uploaded clip; raises ValueError if unreadable."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout
        data = json.loads(out)
    except Exception as exc:
        raise ValueError(f"无法读取视频文件：{exc}") from exc
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v:
        raise ValueError("上传的文件里没有视频画面")
    dur = data.get("format", {}).get("duration") or v.get("duration") or 0
    try:
        dur = float(dur)
    except Exception:
        dur = 0.0
    w, h = int(v.get("width") or 0), int(v.get("height") or 0)
    try:
        rot = int(float((v.get("tags") or {}).get("rotate") or 0))
    except Exception:
        rot = 0
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                rot = int(float(sd["rotation"]))
            except Exception:
                pass
    if abs(rot) % 180 == 90:
        w, h = h, w
    return {
        "duration": round(dur, 2), "width": w, "height": h,
        "fps": v.get("avg_frame_rate") or v.get("r_frame_rate") or "",
        "video_codec": v.get("codec_name") or "",
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
    }


def _strip_ansi(text: str) -> str:
    return _ansi_re.sub("", text).rstrip("\r\n")


def _append_log(path: str, line: str) -> None:
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
    except Exception:
        pass


def setup_workspace(job: dict) -> str:
    """Create hidden skill files, .venv symlink, output/work dirs, and AGENTS.md."""
    d = store.job_dir(job["id"])
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(d, "output"), exist_ok=True)
    os.makedirs(os.path.join(d, "work"), exist_ok=True)

    skill_dst = os.path.join(d, ".opencode", "skills", "blender-anything")
    if os.path.isdir(skill_dst):
        shutil.rmtree(skill_dst, ignore_errors=True)
    os.makedirs(os.path.dirname(skill_dst), exist_ok=True)
    shutil.copytree(config.SKILL_SRC, skill_dst)

    venv_link = os.path.join(d, ".venv")
    if os.path.islink(venv_link) or os.path.isfile(venv_link):
        os.unlink(venv_link)
    elif os.path.isdir(venv_link):
        shutil.rmtree(venv_link, ignore_errors=True)
    try:
        os.symlink(os.path.dirname(os.path.dirname(config.VENV_PYTHON)), venv_link)
    except OSError:
        pass
    with open(os.path.join(d, "AGENTS.md"), "w", encoding="utf-8") as f:
        f.write(prompts.build_agents_md())
    return d


def _related_project(job: dict) -> tuple[dict | None, list[dict]]:
    pid = job.get("project_id")
    if not pid:
        return None, []
    project = store.get_project(pid)
    if not project:
        return None, []
    siblings = []
    for s in store.project_parts(project):
        siblings.append({
            "id": s["id"], "label": s.get("label"), "area_type": s.get("area_type"),
            "status": s.get("status"), "result": s.get("result") or {},
        })
    return project, siblings


# ------------------------------------------------------------------ agent run
def request_cancel(job_id: str) -> None:
    with _cancel_lock:
        ev = _cancel_flags.get(job_id)
        if ev:
            ev.set()
        else:
            # queued job: mark the flag anyway so worker_loop skips it
            ev = threading.Event()
            ev.set()
            _cancel_flags[job_id] = ev


def forget_cancel(job_id: str) -> None:
    with _cancel_lock:
        _cancel_flags.pop(job_id, None)


def _kill_process_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    try:
        proc.wait(timeout=6)
    except Exception:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def _run_agent(job: dict, prompt: str, cancel: threading.Event) -> tuple[int, str]:
    """Run `opencode run`; stream output into agent.log and update progress. Returns (rc, reason)."""
    d = store.job_dir(job["id"])
    log_path = store.job_log_path(job["id"])
    with open(os.path.join(d, "agent-prompt.txt"), "w", encoding="utf-8") as f:
        f.write(prompt)
    _append_log(log_path, f"===== Studio3D agent start {time.strftime('%Y-%m-%d %H:%M:%S')} =====")
    _append_log(log_path, f"model={config.MODEL}")

    env = os.environ.copy()
    env.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    env["NO_COLOR"] = "1"
    env["TERM"] = "dumb"
    env["OPENCODE_DISABLE_AUTOUPDATE"] = "1"

    cmd = [
        config.AGENT_CMD, "run", "--auto", "--archived",
        "--title", f"Studio3D {job['id']} {job.get('label', '')}".strip(),
        "-m", config.MODEL, prompt,
    ]
    started = time.time()
    try:
        proc = subprocess.Popen(
            cmd, cwd=d, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, errors="replace", bufsize=1, start_new_session=True,
        )
    except Exception as exc:
        _append_log(log_path, f"failed to start agent: {exc}")
        return 127, "start_failed"

    q: "queue.Queue[str | None]" = queue.Queue()

    def _pump() -> None:
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                q.put(line)
        except Exception:
            pass
        finally:
            q.put(None)

    threading.Thread(target=_pump, name=f"agent-log-{job['id']}", daemon=True).start()

    reason = "exited"
    last_progress = int(job.get("progress") or 5)
    eof = False
    deadline = started + config.TIMEOUT_SEC
    last_milestone_check = 0.0

    try:
        while not eof:
            if cancel.is_set():
                reason = "cancelled"
                _kill_process_group(proc)
                break
            if time.time() > deadline:
                reason = "timeout"
                _kill_process_group(proc)
                break
            try:
                item = q.get(timeout=0.5)
            except queue.Empty:
                item = ""
            if item is None:
                eof = True
                break
            if item:
                line = _strip_ansi(item)
                if line:
                    _append_log(log_path, line)
                    m = _studio_re.match(line.strip())
                    if m:
                        try:
                            prog = max(0, min(99, int(m.group(1))))
                            msg = m.group(2).strip()[:120]
                        except Exception:
                            prog, msg = last_progress, ""
                        if prog >= last_progress:
                            last_progress = prog
                            store.update_job(job["id"], progress=prog, message=msg or job.get("message", ""))
            # Cheap file-based stage inference, at most every 3 seconds.
            now = time.time()
            if now - last_milestone_check > 3.0:
                last_milestone_check = now
                progressed = False
                for rel, prog, msg in PROGRESS_MILESTONES:
                    if prog > last_progress and os.path.exists(os.path.join(d, rel)):
                        last_progress = prog
                        progressed = True
                        store.update_job(job["id"], progress=prog, message=msg)
                if progressed:
                    continue

        try:
            rc = proc.wait(timeout=10)
        except Exception:
            _kill_process_group(proc)
            rc = proc.poll() if proc.poll() is not None else -9
    finally:
        # Drain the queue quickly so we do not lose tail output.
        try:
            while True:
                item = q.get_nowait()
                if item is None:
                    break
                line = _strip_ansi(item)
                if line:
                    _append_log(log_path, line)
        except queue.Empty:
            pass
        if proc.poll() is None:
            _kill_process_group(proc)

    elapsed = time.time() - started
    if reason == "exited" and cancel.is_set():
        reason = "cancelled"
    _append_log(log_path, f"===== Studio3D agent end rc={rc} reason={reason} elapsed={elapsed:.1f}s =====")
    return rc, reason


# ------------------------------------------------------------------ deliverables
def _tail_file(path: str, max_chars: int = 600) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()[-max_chars:].strip()
    except Exception:
        return ""


def export_blend_to_glb(d: str, blend_rel: str, glb_rel: str, log_name: str = "export.log") -> tuple[bool, str]:
    blend = os.path.join(d, blend_rel)
    glb = os.path.join(d, glb_rel)
    os.makedirs(os.path.dirname(glb), exist_ok=True)
    log_path = os.path.join(d, log_name)
    cmd = [config.BLENDER, "-b", blend, "-P", os.path.join(config.TOOLS_DIR, "export_glb.py"), "--", glb]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=d)
    except Exception as exc:
        return False, f"export failed to start: {exc}"
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("$ " + " ".join(cmd) + "\n" + (proc.stdout or "") + "\n" + (proc.stderr or ""))
    ok = proc.returncode == 0 and os.path.isfile(glb) and os.path.getsize(glb) > 512
    return ok, (proc.stdout or "")[-800:] + "\n" + (proc.stderr or "")[-800:]


def _valid_glb(path: str) -> bool:
    try:
        if not os.path.isfile(path) or os.path.getsize(path) < 512:
            return False
        with open(path, "rb") as f:
            return f.read(4) == b"glTF"
    except Exception:
        return False


def _first_existing(d: str, candidates: list[str]) -> str | None:
    for rel in candidates:
        if os.path.isfile(os.path.join(d, rel)) and os.path.getsize(os.path.join(d, rel)) > 0:
            return rel
    return None


def _normalize_result(job: dict, raw: object, warnings: list[str]) -> dict:
    area = config.AREA_TYPES.get(job.get("area_type", "other"), config.AREA_TYPES["other"])
    default_title = f"{job.get('label') or area['label']} · 3D 重建"
    res = dict(raw) if isinstance(raw, dict) else {}
    if not isinstance(raw, dict):
        warnings.append("Agent 没有写出合法的 result.json，已自动补全基础信息。")
    res["title"] = str(res.get("title") or default_title)[:120]
    res["summary"] = str(res.get("summary") or "").strip()[:2000] or "模型已生成，但 Agent 没有提供摘要，请查看对比图与证据表。"
    res["scale_basis"] = str(res.get("scale_basis") or "").strip()[:500]
    dims = res.get("dimensions")
    if not isinstance(dims, list):
        dims = []
    clean_dims = []
    for item in dims[:24]:
        if isinstance(item, dict) and item.get("name"):
            clean_dims.append({"name": str(item.get("name"))[:120], "value": str(item.get("value", ""))[:120]})
        elif isinstance(item, str) and item.strip():
            clean_dims.append({"name": "尺寸", "value": item.strip()[:200]})
    res["dimensions"] = clean_dims

    def _string_list(value, limit: int = 20) -> list[str]:
        if isinstance(value, str):
            value = [value] if value.strip() else []
        if not isinstance(value, list):
            return []
        return [str(v).strip()[:400] for v in value if str(v).strip()][:limit]

    res["limitations"] = _string_list(res.get("limitations"))
    res["not_modeled"] = _string_list(res.get("not_modeled"))
    counts = res.get("evidence_counts")
    res["evidence_counts"] = {
        k: int(counts.get(k, 0)) if isinstance(counts, dict) and str(counts.get(k, 0)).isdigit() else 0
        for k in ("measured", "estimated", "guessed")
    }
    res["origin_note"] = str(res.get("origin_note") or "").strip()[:1000]
    res["alignment_hint"] = str(res.get("alignment_hint") or "").strip()[:1000]
    frames = res.get("camera_frames")
    res["camera_frames"] = [f for f in frames[:80] if isinstance(f, (int, float))] if isinstance(frames, list) else []
    res["median_reprojection_px"] = res.get("median_reprojection_px") if isinstance(res.get("median_reprojection_px"), (int, float)) else None
    res["solved_frames"] = str(res.get("solved_frames") or "")[:200]
    q = str(res.get("quality") or "fair").lower()
    res["quality"] = q if q in ("good", "fair", "rough") else "fair"
    return res


def finalize_job(job: dict, rc: int, reason: str, elapsed: float) -> dict:
    """Validate/normalize deliverables, export GLB from .blend if needed, mark job done."""
    job_id = job["id"]
    d = store.job_dir(job_id)
    warnings: list[str] = []
    if reason == "exited" and rc != 0:
        warnings.append(f"建模 Agent 退出码为 {rc}，但已找到模型文件，仍按可用结果处理。")

    blend_rel = _first_existing(d, ["output/scene.blend", "work/scene.blend"])
    glb_rel = _first_existing(d, ["output/scene.glb"])
    if glb_rel and not _valid_glb(os.path.join(d, glb_rel)):
        glb_rel = None
    if not glb_rel and blend_rel:
        # Agent may have finished the .blend but skipped/aborted the export step.
        store.update_job(job_id, progress=max(int(job.get("progress") or 0), 93), message="正在从 Blender 场景导出 GLB…")
        target_rel = "output/scene.glb" if blend_rel == "output/scene.blend" else "output/scene.glb"
        ok, details = export_blend_to_glb(d, blend_rel, target_rel)
        if ok and _valid_glb(os.path.join(d, target_rel)):
            glb_rel = target_rel
            warnings.append("GLB 由后台从 scene.blend 自动导出。")
        else:
            _append_log(store.job_log_path(job_id), "auto export failed: " + details[-400:])

    if not glb_rel or not _valid_glb(os.path.join(d, glb_rel)):
        raise RuntimeError("建模 Agent 没有产出可用的 output/scene.glb。请查看 Agent 日志了解停在哪一步，然后点「重新建模」。")
    if not blend_rel:
        warnings.append("没有找到 output/scene.blend，仅保留 GLB 与结果文件。")
    blend_rel = os.path.relpath(os.path.join(d, blend_rel), d) if blend_rel else None

    # Compare image: prefer output/, otherwise copy from work/.
    compare_rel = _first_existing(d, ["output/compare.jpg", "output/compare.jpeg", "output/compare.png"])
    if not compare_rel:
        for cand in ("work/compare.jpg", "work/compare.jpeg", "work/compare.png"):
            if os.path.isfile(os.path.join(d, cand)):
                os.makedirs(os.path.join(d, "output"), exist_ok=True)
                ext = os.path.splitext(cand)[1]
                shutil.copyfile(os.path.join(d, cand), os.path.join(d, "output", "compare" + ext))
                compare_rel = "output/compare" + ext
                break
    if not compare_rel:
        warnings.append("没有找到 output/compare.jpg（视频帧与渲染的对比图）。")

    # Evidence table.
    evidence_rel = _first_existing(d, [
        "output/scene-evidence.md", "output/evidence.md", "output/evidence/scene-evidence.md",
        "work/scene-evidence.md", "scene-evidence.md",
    ])
    if not evidence_rel:
        evidence_rel = "output/scene-evidence.md"
        with open(os.path.join(d, evidence_rel), "w", encoding="utf-8") as f:
            f.write("# Evidence\n\n> Agent 没有生成证据表；以下为后台补写的占位说明。\n\n"
                    "请以 `output/result.json` 和 `output/compare.jpg` 判断模型可信度。\n")
        warnings.append("Agent 没有生成证据表，已写入占位文件。")

    # result.json.
    result_rel = "output/result.json"
    raw_result: object = None
    if os.path.isfile(os.path.join(d, result_rel)):
        try:
            with open(os.path.join(d, result_rel), encoding="utf-8") as f:
                raw_text = f.read()
            try:
                raw_result = json.loads(raw_text)
            except Exception:
                # Agents sometimes wrap JSON in ```json fences or add a short preamble.
                m = re.search(r"\{.*\}", raw_text, re.S)
                if not m:
                    raise
                raw_result = json.loads(m.group(0))
        except Exception as exc:
            warnings.append(f"result.json 解析失败（{exc}），已用默认值补全。")
    else:
        warnings.append("Agent 没有写出 output/result.json，已自动补全基础信息。")
    result = _normalize_result(job, raw_result, warnings)
    with open(os.path.join(d, result_rel), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # Extra renders.
    renders: list[str] = []
    rdir = os.path.join(d, "output", "renders")
    if os.path.isdir(rdir):
        for fn in sorted(os.listdir(rdir)):
            if fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and not fn.startswith("."):
                renders.append(f"output/renders/{fn}")
                if len(renders) >= 8:
                    break

    deliverables: dict = {
        "glb": glb_rel,
        "blend": blend_rel,
        "compare": compare_rel,
        "evidence": evidence_rel,
        "result": result_rel,
        "renders": renders,
    }
    store.update_job(
        job_id,
        status="done",
        progress=100,
        message="3D 模型已生成",
        error=None,
        result=result,
        deliverables=deliverables,
        warnings=warnings,
        agent_exit_code=rc,
        agent_duration_sec=round(elapsed, 1),
        finished_at=time.time(),
    )
    return deliverables


def execute_job(job_id: str) -> None:
    """Full worker body for one job. Never raises (records job error instead)."""
    job = store.get_job(job_id)
    if not job:
        return
    cancel = threading.Event()
    with _cancel_lock:
        old = _cancel_flags.get(job_id)
        if old is not None and old.is_set():
            cancel.set()
        _cancel_flags[job_id] = cancel

    started = time.time()
    try:
        if cancel.is_set() or job.get("status") == "cancelled":
            store.update_job(job_id, status="cancelled", message="已取消", finished_at=time.time())
            return
        store.update_job(job_id, status="preparing", progress=2, message="正在准备建模工作区…", error=None, started_at=started)
        d = setup_workspace(job)
        project, siblings = _related_project(job)
        prompt = prompts.build_agent_prompt(job, project, siblings)
        store.update_job(job_id, status="running", progress=5, message="建模 Agent 已启动，正在看视频…")
        rc, reason = _run_agent(job, prompt, cancel)

        if reason == "cancelled":
            store.update_job(job_id, status="cancelled", message="已取消", error=None, finished_at=time.time(),
                             agent_duration_sec=round(time.time() - started, 1))
            return
        if reason == "timeout":
            store.update_job(
                job_id, status="error", message="建模超时", finished_at=time.time(),
                error=f"建模超过 {config.TIMEOUT_SEC // 60} 分钟仍未完成，已终止。可以点「重新建模」再试，或换更短、更稳的走拍视频。",
                agent_duration_sec=round(time.time() - started, 1),
            )
            return

        elapsed = time.time() - started
        store.update_job(job_id, progress=max(int(store.get_job(job_id).get("progress") or 0), 94), message="正在整理并校验交付文件…")
        finalize_job(job, rc, reason, elapsed)
        print(f"[{time.strftime('%H:%M:%S')}] job {job_id} done in {elapsed:.0f}s", flush=True)
    except JobCancelled:
        store.update_job(job_id, status="cancelled", message="已取消", finished_at=time.time())
    except Exception as exc:
        traceback.print_exc()
        tail = _tail_file(store.job_log_path(job_id), 700)
        msg = f"{type(exc).__name__}: {exc}"
        if tail:
            msg += "\n\n最近日志：\n" + tail[-500:]
        store.update_job(job_id, status="error", message="建模失败", error=msg, finished_at=time.time(),
                         agent_duration_sec=round(time.time() - started, 1))
        print(f"[{time.strftime('%H:%M:%S')}] job {job_id} failed: {exc}", flush=True)
    finally:
        with _cancel_lock:
            _cancel_flags.pop(job_id, None)


# ------------------------------------------------------------------ project assembly
def assemble_project_async(project_id: str) -> bool:
    with _assembly_lock:
        if project_id in _active_assemblies:
            return False
        _active_assemblies.add(project_id)
    threading.Thread(target=_run_assembly, args=(project_id,), name=f"assemble-{project_id}", daemon=True).start()
    return True


def _run_assembly(project_id: str) -> None:
    pdir = store.project_dir(project_id)
    os.makedirs(pdir, exist_ok=True)
    log_path = os.path.join(pdir, "assembly.log")
    started = time.time()
    try:
        project = store.get_project(project_id)
        if not project:
            return
        store.update_project(project_id, assembly={
            "status": "running", "started_at": started, "error": None,
            "message": "正在把各分区拼成一个 GLB…", "parts": [],
        })
        parts = []
        for job in store.project_parts(project):
            if job.get("status") != "done":
                continue
            glb = (job.get("deliverables") or {}).get("glb")
            if not glb:
                continue
            glb_abs = os.path.join(store.job_dir(job["id"]), glb)
            if not os.path.isfile(glb_abs):
                continue
            tr = (project.get("transforms") or {}).get(job["id"]) or store.default_transform(project, job.get("area_type", "other"))
            parts.append({
                "job_id": job["id"], "label": job.get("label") or job["id"], "glb": glb_abs,
                "x": float(tr.get("x", 0)), "y": float(tr.get("y", 0)), "z": float(tr.get("z", 0)),
                "yaw": float(tr.get("yaw", 0)),
            })
        if not parts:
            store.update_project(project_id, assembly={
                "status": "error", "error": "还没有已完成的分区模型可以拼装。", "finished_at": time.time(),
            })
            return
        spec = {"out": os.path.join(pdir, "model.glb"), "parts": parts}
        spec_path = os.path.join(pdir, "assembly-spec.json")
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
        cmd = [config.BLENDER, "-b", "-P", os.path.join(config.TOOLS_DIR, "assemble_glb.py"), "--", spec_path]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600, cwd=config.ROOT)
        with open(log_path, "w", encoding="utf-8") as f:
            f.write("$ " + " ".join(cmd) + "\n" + (proc.stdout or "") + "\n" + (proc.stderr or ""))
        out = spec["out"]
        if proc.returncode != 0 or not _valid_glb(out):
            tail = ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-600:]
            store.update_project(project_id, assembly={
                "status": "error", "error": "拼装失败：" + tail, "finished_at": time.time(),
            })
            return
        store.update_project(project_id, assembly={
            "status": "done", "built_at": time.time(), "finished_at": time.time(),
            "size": os.path.getsize(out), "parts": [{"job_id": p["job_id"], "label": p["label"]} for p in parts],
            "error": None, "message": f"已合并 {len(parts)} 个分区",
        })
        print(f"[{time.strftime('%H:%M:%S')}] project {project_id} assembled {len(parts)} parts", flush=True)
    except Exception as exc:
        traceback.print_exc()
        try:
            store.update_project(project_id, assembly={
                "status": "error", "error": f"{type(exc).__name__}: {exc}", "finished_at": time.time(),
            })
        except Exception:
            pass
    finally:
        with _assembly_lock:
            _active_assemblies.discard(project_id)
