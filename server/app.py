#!/usr/bin/env python3
"""AI 陪你看宅 — local analysis backend.

HTTP API (raw video upload, JSON status, HTML report) + a single analysis worker.
Run:  server/.venv/bin/python server/app.py   (binds 0.0.0.0:8765 by default)
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import shutil
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import config  # noqa: E402,F401  (loads optional .env from repo root)
import asr  # noqa: E402
import fengshui_calc  # noqa: E402
import llm  # noqa: E402
import pipeline  # noqa: E402
from report import _e  # noqa: E402 (small helper, safe)

ROOT = os.path.dirname(HERE)
DATA_DIR = os.environ.get("FENGSHUI_DATA", os.path.join(ROOT, "data"))
JOBS_DIR = os.path.join(DATA_DIR, "jobs")
HOST = os.environ.get("FENGSHUI_HOST", "0.0.0.0")
PORT = int(os.environ.get("FENGSHUI_PORT", "8790"))
MAX_UPLOAD = int(os.environ.get("FENGSHUI_MAX_UPLOAD_MB", "600")) * 1024 * 1024
VERSION = "0.2.0"

os.makedirs(JOBS_DIR, exist_ok=True)

_jobs: dict[str, dict] = {}
_lock = threading.RLock()
_queue: "queue.Queue[str]" = queue.Queue()
ACTIVE = ("queued", "transcribing", "watching", "thinking", "rendering")


# ------------------------------------------------------------------ job store
def job_dir(job_id: str) -> str:
    return os.path.join(JOBS_DIR, job_id)


def save_job(job: dict) -> None:
    job["updated_at"] = time.time()
    d = job_dir(job["id"])
    tmp = os.path.join(d, "job.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)
    os.replace(tmp, os.path.join(d, "job.json"))


def update_job(job_id: str, **fields) -> dict:
    with _lock:
        job = _jobs[job_id]
        job.update(fields)
        save_job(job)
        return dict(job)


def get_job(job_id: str) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        return dict(job) if job else None


def public_job(job: dict) -> dict:
    keys = ("id", "created_at", "updated_at", "status", "progress", "message", "error",
            "duration", "size", "transcript_chars", "title", "report_url", "note", "finished_at",
            "style", "style_label", "style_long", "chart_summary", "params", "source_job")
    out = {k: job.get(k) for k in keys if k in job}
    out["is_active"] = job.get("status") in ACTIVE
    return out


def _style_from_query(qs: dict) -> tuple[str, dict, dict | None]:
    """Parse & validate style params from a query dict; returns (style, params, chart)."""
    style = (qs.get("style") or ["modern"])[0].strip() or "modern"
    raw_params = {"sitting": (qs.get("sitting") or [""])[0], "period": (qs.get("period") or [""])[0]}
    params = fengshui_calc.validate_params(style, raw_params)
    chart = fengshui_calc.build_chart(style, params)
    return style, params, chart


def load_jobs() -> None:
    for jid in sorted(os.listdir(JOBS_DIR), reverse=True):
        p = os.path.join(JOBS_DIR, jid, "job.json")
        if not os.path.exists(p):
            continue
        try:
            with open(p, encoding="utf-8") as f:
                job = json.load(f)
        except Exception:
            continue
        if job.get("status") in ACTIVE:
            job["status"] = "error"
            job["error"] = "服务重启中断了这次分析，请重新拍一次或重新上传。"
            job["message"] = "分析被中断"
        _jobs[job["id"]] = job


# ------------------------------------------------------------------ worker
def worker_loop() -> None:
    while True:
        job_id = _queue.get()
        job = get_job(job_id)
        if not job:
            continue
        d = job_dir(job_id)
        video = os.path.join(d, "input.mp4")
        try:
            update_job(job_id, status="transcribing", progress=5, message="正在准备分析…", error=None, started_at=time.time())

            def update(**fields):
                update_job(job_id, **fields)

            report = pipeline.analyze_job(
                d, job_id, video, update, extra_note=job.get("note") or "",
                style=job.get("style") or "modern", params=job.get("params") or {},
            )
            job2 = get_job(job_id) or job
            update_job(job_id, status="rendering", progress=94, message="正在整理报告…")
            # Render HTML using the job metadata (duration etc.).
            job_for_html = get_job(job_id) or job2
            job_for_html["title"] = report.get("title") or "陪你看宅报告"
            pipeline.render_job_report(d, job_for_html)
            update_job(
                job_id, status="done", progress=100, message="报告已生成", title=report.get("title") or "陪你看宅报告",
                report_url=f"/report/{job_id}", finished_at=time.time(),
            )
            print(f"[{time.strftime('%H:%M:%S')}] job {job_id} done", flush=True)
        except Exception as e:
            traceback.print_exc()
            update_job(job_id, status="error", message="分析失败", error=f"{type(e).__name__}: {e}", finished_at=time.time())
        finally:
            _queue.task_done()
            # Free disk: keep the video (so user can re-analyze) but remove temp audio/frames.
            for sub in ("audio.wav", "frames"):
                p = os.path.join(d, sub)
                try:
                    if os.path.isdir(p):
                        shutil.rmtree(p, ignore_errors=True)
                    elif os.path.exists(p):
                        os.remove(p)
                except Exception:
                    pass


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "FengshuiBackend/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # concise logs
        if self.path.startswith("/api/jobs/") and self.command == "GET":
            return
        sys.stderr.write("%s - %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    # ---- helpers
    def _send(self, code: int, body: bytes, content_type: str, extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _file(self, path: str, content_type: str, cache: str = "no-store"):
        if not os.path.isfile(path):
            self._json(404, {"error": "not found"})
            return
        size = os.path.getsize(path)
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", cache)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            while True:
                chunk = f.read(64 * 1024)
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    break

    # ---- GET
    def do_GET(self):
        u = urlparse(self.path)
        path = u.path
        if path == "/api/health":
            self._json(200, {
                "ok": True, "version": VERSION, "model": llm.MODEL, "asr_model": asr.MODEL_NAME,
                "active_jobs": sum(1 for j in _jobs.values() if j.get("status") in ACTIVE),
                "queued": _queue.qsize(), "time": time.time(),
            })
            return
        if path == "/api/jobs":
            with _lock:
                jobs = [public_job(j) for j in sorted(_jobs.values(), key=lambda x: x.get("created_at", 0), reverse=True)]
            self._json(200, {"jobs": jobs[:50]})
            return
        if path.startswith("/api/jobs/"):
            parts = [p for p in path.split("/") if p]
            # api/jobs/{id} | api/jobs/{id}/evidence/{fn} | api/jobs/{id}/video
            if len(parts) == 3:
                job = get_job(parts[2])
                if not job:
                    self._json(404, {"error": "job not found"})
                else:
                    self._json(200, public_job(job))
                return
            if len(parts) == 5 and parts[3] == "evidence":
                fn = os.path.basename(parts[4])
                self._file(os.path.join(job_dir(parts[2]), "evidence", fn), "image/jpeg", cache="public, max-age=3600")
                return
            if len(parts) == 4 and parts[3] == "video":
                self._file(os.path.join(job_dir(parts[2]), "input.mp4"), "video/mp4")
                return
            self._json(404, {"error": "not found"})
            return
        if path.startswith("/report/"):
            job_id = path.split("/", 2)[2].strip("/")
            job = get_job(job_id)
            if not job:
                self._json(404, {"error": "report not found"})
                return
            html_path = os.path.join(job_dir(job_id), "report.html")
            if not os.path.exists(html_path) and os.path.exists(os.path.join(job_dir(job_id), "report.json")):
                try:
                    pipeline.render_job_report(job_dir(job_id), job)
                except Exception:
                    traceback.print_exc()
            self._file(html_path, "text/html; charset=utf-8")
            return
        if path == "/" or path == "/index.html":
            with _lock:
                jobs = sorted(_jobs.values(), key=lambda x: x.get("created_at", 0), reverse=True)[:30]
            rows = "".join(
                f'<li><a href="/report/{_e(j["id"])}">{_e(j.get("title") or j["id"])}</a> '
                f'<small>{_e(j.get("status"))} · {int((j.get("duration") or 0))}s</small></li>'
                for j in jobs
            ) or "<li>还没有看宅记录</li>"
            body = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AI 陪你看宅 · 本机服务</title>
<style>body{{font-family:sans-serif;background:#f6efe2;color:#2a241d;max-width:640px;margin:24px auto;padding:0 16px;line-height:1.7}}a{{color:#b8432a}}small{{color:#7a6f61}}li{{margin:6px 0}}</style></head>
<body><h1>AI 陪你看宅 · 本机服务</h1>
<p>运行中。模型：{_e(llm.MODEL)} · 语音识别：{_e(asr.MODEL_NAME)}</p>
<p>接口：<code>GET /api/health</code> · <code>POST /api/jobs</code>（原始视频流）· <code>GET /api/jobs/{{id}}</code></p>
<h2>最近的看宅</h2><ul>{rows}</ul></body></html>"""
            self._send(200, body.encode("utf-8"), "text/html; charset=utf-8")
            return
        self._json(404, {"error": "not found"})

    def do_HEAD(self):
        self.do_GET()

    # ---- POST /api/jobs  (raw video bytes as body)
    def do_POST(self):
        u = urlparse(self.path)
        qs = parse_qs(u.query)
        parts = [p for p in u.path.split("/") if p]
        # ---- re-analyze an existing job with a different report style ----
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "jobs" and parts[3] == "reanalyze":
            self._handle_reanalyze(parts[2], qs)
            return
        if u.path != "/api/jobs":
            self._json(404, {"error": "not found"})
            return
        try:
            style, params, chart = _style_from_query(qs)
        except ValueError as e:
            self._json(400, {"error": str(e)})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            self._json(400, {"error": "missing Content-Length"})
            return
        if length > MAX_UPLOAD:
            self._json(413, {"error": f"video too large (>{MAX_UPLOAD // (1024*1024)}MB)"})
            return
        note = (qs.get("note") or [""])[0][:500]
        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        d = job_dir(job_id)
        os.makedirs(d, exist_ok=True)
        video = os.path.join(d, "input.mp4")
        remaining = length
        try:
            with open(video + ".part", "wb") as f:
                while remaining > 0:
                    chunk = self.rfile.read(min(256 * 1024, remaining))
                    if not chunk:
                        raise IOError("upload interrupted")
                    f.write(chunk)
                    remaining -= len(chunk)
            os.replace(video + ".part", video)
        except Exception as e:
            try:
                os.remove(video + ".part")
            except Exception:
                pass
            self._json(400, {"error": f"upload failed: {e}"})
            return
        info = fengshui_calc.style_info(style)
        job = {
            "id": job_id, "created_at": time.time(), "updated_at": time.time(),
            "status": "queued", "progress": 0, "message": "已收到视频，排队准备中…",
            "duration": None, "size": length, "note": note, "error": None,
            "title": None, "report_url": None,
            "style": style, "style_label": info["label"], "style_long": info["long"],
            "chart_summary": (chart or {}).get("chart_summary", ""), "params": params,
        }
        with _lock:
            _jobs[job_id] = job
            save_job(job)
        _queue.put(job_id)
        self._json(201, public_job(job))

    def _handle_reanalyze(self, source_id: str, qs: dict):
        source = get_job(source_id)
        if not source:
            self._json(404, {"error": "job not found"})
            return
        src_video = os.path.join(job_dir(source_id), "input.mp4")
        if not os.path.isfile(src_video):
            self._json(404, {"error": "原视频已不存在，请重新拍一次"})
            return
        try:
            style, params, chart = _style_from_query(qs)
        except ValueError as e:
            self._json(400, {"error": str(e)})
            return
        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        d = job_dir(job_id)
        os.makedirs(d, exist_ok=True)
        video = os.path.join(d, "input.mp4")
        try:
            try:
                os.link(src_video, video)  # same inode on the same filesystem; input.mp4 is never modified
            except OSError:
                shutil.copyfile(src_video, video)
        except Exception as e:
            self._json(500, {"error": f"读取原视频失败：{e}"})
            return
        # Reuse the source job's transcript and visual observations (same video; saves time & tokens).
        for fn in ("transcript.json", "chunks.json"):
            sp = os.path.join(job_dir(source_id), fn)
            if os.path.isfile(sp):
                try:
                    shutil.copyfile(sp, os.path.join(d, fn))
                except Exception:
                    pass
        info = fengshui_calc.style_info(style)
        job = {
            "id": job_id, "created_at": time.time(), "updated_at": time.time(),
            "status": "queued", "progress": 0, "message": "已收到，排队用新风格重看…",
            "duration": source.get("duration"), "size": os.path.getsize(video),
            "note": source.get("note") or "", "error": None, "title": None, "report_url": None,
            "style": style, "style_label": info["label"], "style_long": info["long"],
            "chart_summary": (chart or {}).get("chart_summary", ""), "params": params,
            "source_job": source_id,
        }
        with _lock:
            _jobs[job_id] = job
            save_job(job)
        _queue.put(job_id)
        self._json(201, public_job(job))


class QuietHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def main():
    load_jobs()
    t = threading.Thread(target=worker_loop, name="analysis-worker", daemon=True)
    t.start()
    httpd = QuietHTTPServer((HOST, PORT), Handler)
    print(f"AI 陪你看宅 backend v{VERSION} listening on http://{HOST}:{PORT}  (model={llm.MODEL}, asr={asr.MODEL_NAME}, data={DATA_DIR})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
