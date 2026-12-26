#!/usr/bin/env python3
"""Studio3D — 陪你看宅 3D 建模工作室后端.

Run:  studio3d/.venv/bin/python studio3d/app.py   (binds 0.0.0.0:8791 by default)

Endpoints (JSON unless noted):
  GET  /api/health
  GET  /api/meta
  GET  /api/jobs
  POST /api/jobs?label=&area_type=&known=&notes=&project_id=   body = raw video bytes
  GET  /api/jobs/{id}
  GET  /api/jobs/{id}/log
  POST /api/jobs/{id}/cancel
  POST /api/jobs/{id}/retry
  GET  /api/projects
  POST /api/projects                       {"name","brief","floor_height"}
  GET  /api/projects/{id}
  PATCH /api/projects/{id}                 {"name","brief","floor_height","transforms"}
  POST /api/projects/{id}/assemble
  GET  /api/projects/{id}/model.glb
  GET  /media/{job_id}/{output|work}/...
  GET  /static/...
"""
from __future__ import annotations

import json
import math
import os
import queue
import shutil
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import config  # noqa: E402
import pipeline  # noqa: E402
import store  # noqa: E402

VERSION = config.VERSION
MAX_UPLOAD = config.MAX_UPLOAD_MB * 1024 * 1024
MAX_JSON = 2 * 1024 * 1024

_job_queue: "queue.Queue[str]" = queue.Queue()

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8",
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
    ".blend": "application/octet-stream",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".mp4": "video/mp4",
    ".npy": "application/octet-stream",
    ".exr": "application/octet-stream",
}


# ------------------------------------------------------------------ workers
def worker_loop(index: int) -> None:
    while True:
        job_id = _job_queue.get()
        try:
            job = store.get_job(job_id)
            if not job:
                continue
            if job.get("status") == "cancelled":
                continue
            pipeline.execute_job(job_id)
        except Exception:
            traceback.print_exc()
        finally:
            _job_queue.task_done()


def _enqueue(job_id: str) -> None:
    _job_queue.put(job_id)


def _mark_project_stale(project_id: str | None, reason: str = "") -> None:
    if not project_id:
        return
    project = store.get_project(project_id)
    if not project:
        return
    asm = project.get("assembly") or {}
    if asm.get("status") in ("done", "running"):
        store.update_project(project_id, assembly={
            "status": "stale", "previous_built_at": asm.get("built_at"),
            "message": "分区或位置有变化，请重新点击「生成整体 GLB」。" + ((" " + reason) if reason else ""),
        })


# ------------------------------------------------------------------ validation helpers
def _finite_number(v, name: str, lo: float = -1e5, hi: float = 1e5) -> float:
    if isinstance(v, bool) or v is None:
        raise ValueError(f"{name} 必须是数字")
    try:
        x = float(v)
    except Exception as exc:
        raise ValueError(f"{name} 必须是数字") from exc
    if not math.isfinite(x) or x < lo or x > hi:
        raise ValueError(f"{name} 超出范围")
    return x


def _clean_text(v, limit: int) -> str:
    if v is None:
        return ""
    return str(v).strip()[:limit]


def _parse_transform(raw: dict, base: dict | None = None) -> dict:
    base = base or {"x": 0.0, "y": 0.0, "z": 0.0, "yaw": 0.0, "visible": True}
    out = {
        "x": _finite_number(raw.get("x", base.get("x", 0.0)), "x"),
        "y": _finite_number(raw.get("y", base.get("y", 0.0)), "y"),
        "z": _finite_number(raw.get("z", base.get("z", 0.0)), "z"),
        "yaw": _finite_number(raw.get("yaw", base.get("yaw", 0.0)), "yaw", -3600, 3600),
        "visible": bool(raw.get("visible", base.get("visible", True))),
    }
    return out


def _sanitize_transforms(project: dict, raw: object) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("transforms 必须是对象")
    current = project.get("transforms") or {}
    out = {k: dict(v) for k, v in current.items() if isinstance(v, dict)}
    for jid, upd in raw.items():
        if not isinstance(jid, str) or not isinstance(upd, dict):
            raise ValueError("transforms 的每一项必须是 {job_id: {x,y,z,yaw,visible}}")
        base = out.get(jid) or store.default_transform(project, "other")
        out[jid] = _parse_transform(upd, base)
    return out


# ------------------------------------------------------------------ HTTP handler
class Handler(BaseHTTPRequestHandler):
    server_version = "Studio3DBackend/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if self.command in ("GET", "HEAD") and (self.path.startswith("/api/jobs/") or self.path.startswith("/api/projects/")):
            return
        sys.stderr.write("%s - %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    # ---- response helpers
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
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, code: int, obj, close: bool = False):
        if close:
            self.close_connection = True
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
                   {"Connection": "close"} if close else None)

    def _text(self, code: int, text: str, content_type: str = "text/plain; charset=utf-8"):
        self._send(code, text.encode("utf-8"), content_type)

    def _file(self, path: str, download: bool = False, cache: str = "no-store"):
        if not os.path.isfile(path):
            self._json(404, {"error": "file not found"})
            return
        size = os.path.getsize(path)
        ext = os.path.splitext(path)[1].lower()
        ctype = MIME.get(ext, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", cache)
        self.send_header("Access-Control-Allow-Origin", "*")
        if download:
            fn = os.path.basename(path).replace('"', "")
            self.send_header("Content-Disposition", f'attachment; filename="{fn}"')
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(128 * 1024)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _read_json_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > MAX_JSON:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"JSON 格式错误：{exc}") from exc
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    # ---- routing
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,PATCH,OPTIONS,HEAD")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        qs = parse_qs(u.query)
        try:
            if path == "/api/health":
                jobs = store.all_jobs()
                self._json(200, {
                    "ok": True, "version": VERSION, "model": config.MODEL,
                    "active_jobs": sum(1 for j in jobs if j.get("status") in config.JOB_ACTIVE),
                    "queued": _job_queue.qsize(),
                    "blender": shutil.which(config.BLENDER) or config.BLENDER,
                    "agent": shutil.which(config.AGENT_CMD) or config.AGENT_CMD,
                    "workers": config.WORKERS, "time": time.time(),
                })
                return
            if path == "/api/meta":
                self._json(200, self._meta())
                return
            if path == "/api/jobs":
                jobs = [store.public_job(j) for j in sorted(store.all_jobs(), key=lambda x: x.get("created_at", 0), reverse=True)]
                self._json(200, {"jobs": jobs[:100]})
                return
            if path.startswith("/api/jobs/"):
                parts = [p for p in path.split("/") if p]
                if len(parts) == 3:
                    job = store.get_job(parts[2])
                    if not job:
                        self._json(404, {"error": "job not found"})
                    else:
                        self._json(200, store.public_job(job))
                    return
                if len(parts) == 4 and parts[3] == "log":
                    if not store.get_job(parts[2]):
                        self._json(404, {"error": "job not found"})
                        return
                    tail = int((qs.get("tail") or ["20000"])[0] or "20000")
                    tail = max(1000, min(200000, tail))
                    self._text(200, store.read_job_log(parts[2], tail))
                    return
                self._json(404, {"error": "not found"})
                return
            if path == "/api/projects":
                projects = [store.public_project_brief(p) for p in sorted(store.all_projects(), key=lambda x: x.get("created_at", 0), reverse=True)]
                self._json(200, {"projects": projects})
                return
            if path.startswith("/api/projects/"):
                parts = [p for p in path.split("/") if p]
                pid = parts[2] if len(parts) >= 3 else ""
                project = store.get_project(pid) if pid else None
                if not project:
                    self._json(404, {"error": "project not found"})
                    return
                if len(parts) == 3:
                    self._json(200, store.public_project(project))
                    return
                if len(parts) == 4 and parts[3] == "model.glb":
                    self._file(os.path.join(store.project_dir(pid), "model.glb"), download=True)
                    return
                self._json(404, {"error": "not found"})
                return
            if path.startswith("/media/"):
                self._serve_media(path)
                return
            if path.startswith("/static/"):
                self._serve_static(path[len("/static/"):])
                return
            if path in ("/", "/index.html", "/favicon.ico"):
                if path == "/favicon.ico":
                    self._send(204, b"", "image/x-icon")
                else:
                    self._file(os.path.join(config.STATIC_DIR, "index.html"))
                return
            if path.startswith("/report/"):
                # Small convenience: /report/{job} -> SPA hash route is handled client-side; redirect for old links.
                self._send(302, b"", "text/plain", {"Location": "/#/job/" + path.split("/", 2)[2]})
                return
            self._json(404, {"error": "not found"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            traceback.print_exc()
            try:
                self._json(500, {"error": f"server error: {exc}"})
            except Exception:
                pass

    def _meta(self) -> dict:
        return {
            "version": VERSION,
            "model": config.MODEL,
            "areas": [{"id": k, "label": v["label"], "hint": v["hint"]} for k, v in config.AREA_TYPES.items()],
            "default_floor_height": config.DEFAULT_FLOOR_HEIGHT,
            "max_upload_mb": config.MAX_UPLOAD_MB,
            "timeout_min": config.TIMEOUT_SEC // 60,
        }

    def _serve_media(self, path: str):
        parts = [p for p in path.split("/") if p]
        if len(parts) < 3:
            self._json(404, {"error": "not found"})
            return
        job_id = parts[1]
        rel = "/".join(parts[2:])
        if not store.get_job(job_id):
            self._json(404, {"error": "job not found"})
            return
        root = os.path.realpath(store.job_dir(job_id))
        target = os.path.realpath(os.path.join(root, rel))
        first = rel.split("/", 1)[0]
        if not (target == root or target.startswith(root + os.sep)) or first not in ("output", "work"):
            self._json(403, {"error": "forbidden"})
            return
        if any(part.startswith(".") for part in rel.split("/")):
            self._json(403, {"error": "forbidden"})
            return
        cache = "public, max-age=60" if first == "work" else "no-store"
        self._file(target, download=parse_qs(urlparse(self.path).query).get("download", ["0"])[0] == "1", cache=cache)

    def _serve_static(self, rel: str):
        root = os.path.realpath(config.STATIC_DIR)
        target = os.path.realpath(os.path.join(root, rel))
        if not target.startswith(root + os.sep) or any(p.startswith(".") for p in rel.split("/")):
            self._json(403, {"error": "forbidden"})
            return
        if os.path.isdir(target):
            self._json(404, {"error": "not found"})
            return
        cache = "public, max-age=3600" if "/vendor/" in target else "no-store"
        self._file(target, cache=cache)

    # ---- POST / PATCH
    def do_POST(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        qs = parse_qs(u.query)
        try:
            if path == "/api/jobs":
                self._handle_create_job(qs)
                return
            if path.startswith("/api/jobs/"):
                parts = [p for p in path.split("/") if p]
                if len(parts) == 4 and parts[3] == "cancel":
                    self._handle_cancel(parts[2])
                    return
                if len(parts) == 4 and parts[3] == "retry":
                    self._handle_retry(parts[2])
                    return
                self._json(404, {"error": "not found"}, close=True)
                return
            if path == "/api/projects":
                self._handle_create_project()
                return
            if path.startswith("/api/projects/"):
                parts = [p for p in path.split("/") if p]
                if len(parts) == 4 and parts[3] == "assemble":
                    self._handle_assemble(parts[2])
                    return
                self._json(404, {"error": "not found"}, close=True)
                return
            self._json(404, {"error": "not found"}, close=True)
        except ValueError as exc:
            self._json(400, {"error": str(exc)}, close=True)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            traceback.print_exc()
            try:
                self._json(500, {"error": f"server error: {exc}"}, close=True)
            except Exception:
                pass

    def do_PATCH(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        try:
            if path.startswith("/api/projects/"):
                parts = [p for p in path.split("/") if p]
                if len(parts) == 3:
                    self._handle_patch_project(parts[2])
                    return
            self._json(404, {"error": "not found"}, close=True)
        except ValueError as exc:
            self._json(400, {"error": str(exc)}, close=True)
        except Exception as exc:
            traceback.print_exc()
            try:
                self._json(500, {"error": f"server error: {exc}"}, close=True)
            except Exception:
                pass

    # ---- handlers
    def _handle_create_job(self, qs: dict):
        def q(name: str, limit: int = 1000, default: str = "") -> str:
            return _clean_text((qs.get(name) or [default])[0], limit)

        label = q("label", 80)
        area_type = q("area_type", 20, "other") or "other"
        known = q("known", 600)
        notes = q("notes", 1500)
        video_name = q("video_name", 200)
        project_id = q("project_id", 80) or None
        if area_type not in config.AREA_TYPES:
            self._json(400, {"error": "未知的分区类型"}, close=True)
            return
        project = None
        if project_id:
            project = store.get_project(project_id)
            if not project:
                self._json(404, {"error": "项目不存在"}, close=True)
                return
        if not label:
            label = config.AREA_TYPES[area_type]["label"]
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            self._json(400, {"error": "缺少视频内容（Content-Length 为 0）"}, close=True)
            return
        if length > MAX_UPLOAD:
            self._json(413, {"error": f"视频太大（上限 {config.MAX_UPLOAD_MB} MB）"}, close=True)
            return

        job_id = store.new_job_id()
        d = store.job_dir(job_id)
        os.makedirs(d, exist_ok=True)
        video = os.path.join(d, "input.mp4")
        remaining = length
        try:
            with open(video + ".part", "wb") as f:
                while remaining > 0:
                    chunk = self.rfile.read(min(512 * 1024, remaining))
                    if not chunk:
                        raise IOError("上传中断")
                    f.write(chunk)
                    remaining -= len(chunk)
            os.replace(video + ".part", video)
        except Exception as exc:
            shutil.rmtree(d, ignore_errors=True)
            self._json(400, {"error": f"视频上传失败：{exc}"}, close=True)
            return
        try:
            info = pipeline.probe_video(video)
        except ValueError as exc:
            shutil.rmtree(d, ignore_errors=True)
            self._json(400, {"error": str(exc)}, close=True)
            return
        job = {
            "id": job_id, "created_at": time.time(), "updated_at": time.time(),
            "status": "queued", "progress": 0, "message": "已收到视频，排队等待建模…",
            "error": None, "label": label, "area_type": area_type, "known": known, "notes": notes,
            "project_id": project_id, "video_name": video_name, "size": length,
            "duration": info["duration"], "width": info["width"], "height": info["height"],
            "fps": info["fps"], "has_audio": info["has_audio"],
            "started_at": None, "finished_at": None, "result": None, "deliverables": None,
            "warnings": [],
        }
        store.add_job(job)
        if project:
            p = store.get_project(project_id)
            if p is not None:
                parts = list(p.get("parts") or [])
                if job_id not in parts:
                    parts.append(job_id)
                tr = dict(p.get("transforms") or {})
                tr[job_id] = store.default_transform(p, area_type)
                store.update_project(project_id, parts=parts, transforms=tr)
                _mark_project_stale(project_id, "（新增了分区）")
        _enqueue(job_id)
        self._json(201, store.public_job(job))

    def _handle_cancel(self, job_id: str):
        job = store.get_job(job_id)
        if not job:
            self._json(404, {"error": "job not found"})
            return
        if job.get("status") not in config.JOB_ACTIVE:
            self._json(409, {"error": "任务已经不在运行中"})
            return
        pipeline.request_cancel(job_id)
        if job.get("status") == "queued":
            store.update_job(job_id, status="cancelled", message="已取消", finished_at=time.time())
            pipeline.forget_cancel(job_id)
        else:
            store.update_job(job_id, message="正在取消…")
        self._json(200, store.public_job(store.get_job(job_id)))

    def _handle_retry(self, job_id: str):
        old = store.get_job(job_id)
        if not old:
            self._json(404, {"error": "job not found"})
            return
        if old.get("status") in config.JOB_ACTIVE:
            self._json(409, {"error": "任务仍在运行，请先取消"})
            return
        if old.get("superseded_by"):
            self._json(409, {"error": "这个任务已经被新的建模任务替代，请到新任务或项目里查看"})
            return
        src = os.path.join(store.job_dir(job_id), "input.mp4")
        if not os.path.isfile(src):
            self._json(400, {"error": "原视频已不存在，无法重试"})
            return
        new_id = store.new_job_id()
        d = store.job_dir(new_id)
        os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, "input.mp4")
        try:
            try:
                os.link(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
        except Exception as exc:
            shutil.rmtree(d, ignore_errors=True)
            self._json(500, {"error": f"复制视频失败：{exc}"})
            return
        job = {
            "id": new_id, "created_at": time.time(), "updated_at": time.time(),
            "status": "queued", "progress": 0, "message": "已重新排队，等待建模…",
            "error": None, "label": old.get("label"), "area_type": old.get("area_type", "other"),
            "known": old.get("known", ""), "notes": old.get("notes", ""),
            "project_id": old.get("project_id"), "video_name": old.get("video_name", ""),
            "size": os.path.getsize(dst), "duration": old.get("duration"),
            "width": old.get("width"), "height": old.get("height"),
            "retry_of": job_id, "result": None, "deliverables": None, "warnings": [],
        }
        store.add_job(job)
        old2 = store.get_job(job_id)
        if old2:
            old2["superseded_by"] = new_id
            store.update_job(job_id, superseded_by=new_id)
        pid = old.get("project_id")
        if pid and store.get_project(pid):
            p = store.get_project(pid)
            parts = list(p.get("parts") or [])
            if job_id in parts:
                # A retried part keeps its place in the project's part list.
                parts = [new_id if x == job_id else x for x in parts]
            elif new_id not in parts:
                parts.append(new_id)
            tr = dict(p.get("transforms") or {})
            old_tr = tr.get(job_id) or store.default_transform(p, old.get("area_type", "other"))
            tr[new_id] = old_tr
            store.update_project(pid, parts=parts, transforms=tr)
            _mark_project_stale(pid, "（重新建模）")
        _enqueue(new_id)
        self._json(201, store.public_job(job))

    def _handle_create_project(self):
        data = self._read_json_body()
        name = _clean_text(data.get("name"), 100)
        if not name:
            raise ValueError("项目名称不能为空")
        brief = _clean_text(data.get("brief"), 5000)
        fh = data.get("floor_height", config.DEFAULT_FLOOR_HEIGHT)
        fh = _finite_number(fh if fh not in (None, "") else config.DEFAULT_FLOOR_HEIGHT, "floor_height", 0.5, 20.0)
        pid = store.new_project_id()
        project = {
            "id": pid, "name": name, "brief": brief, "floor_height": round(fh, 3),
            "created_at": time.time(), "updated_at": time.time(),
            "parts": [], "transforms": {}, "assembly": {"status": "idle"},
        }
        store.add_project(project)
        self._json(201, store.public_project(project))

    def _handle_patch_project(self, project_id: str):
        project = store.get_project(project_id)
        if not project:
            self._json(404, {"error": "project not found"}, close=True)
            return
        data = self._read_json_body()
        fields: dict = {}
        if "name" in data:
            name = _clean_text(data.get("name"), 100)
            if not name:
                raise ValueError("项目名称不能为空")
            fields["name"] = name
        if "brief" in data:
            fields["brief"] = _clean_text(data.get("brief"), 5000)
        if "floor_height" in data:
            fields["floor_height"] = round(_finite_number(data.get("floor_height"), "floor_height", 0.5, 20.0), 3)
        transforms_changed = False
        if "transforms" in data:
            new_tr = _sanitize_transforms(project, data.get("transforms"))
            if new_tr != (project.get("transforms") or {}):
                transforms_changed = True
            fields["transforms"] = new_tr
        updated = store.update_project(project_id, **fields)
        if transforms_changed:
            _mark_project_stale(project_id, "（分区位置已调整）")
            updated = store.get_project(project_id)
        self._json(200, store.public_project(updated))

    def _handle_assemble(self, project_id: str):
        project = store.get_project(project_id)
        if not project:
            self._json(404, {"error": "project not found"}, close=True)
            return
        # Consume any tiny request body so keep-alive stays clean.
        try:
            n = int(self.headers.get("Content-Length", "0") or "0")
            if n > 0:
                self.rfile.read(n)
        except Exception:
            pass
        asm = project.get("assembly") or {}
        if asm.get("status") == "running":
            self._json(409, {"error": "正在拼装中，请稍候"}, close=True)
            return
        parts = store.project_parts(project)
        if not any(p.get("status") == "done" and (p.get("deliverables") or {}).get("glb") for p in parts):
            self._json(400, {"error": "还没有已完成的分区模型可以拼装"}, close=True)
            return
        # Mark running before returning so clients that immediately re-fetch the
        # project see "running" (and start polling) rather than racing the worker.
        store.update_project(project_id, assembly={
            "status": "running", "started_at": time.time(), "error": None,
            "message": "正在把各分区拼成一个 GLB…", "parts": [],
        })
        pipeline.assemble_project_async(project_id)
        fresh = store.get_project(project_id)
        self._json(202, store.public_project(fresh))


class QuietHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, TimeoutError, ConnectionError)):
            return
        super().handle_error(request, client_address)


def main():
    config.ensure_dirs()
    store.load_all()
    for i in range(config.WORKERS):
        threading.Thread(target=worker_loop, args=(i,), name=f"studio3d-worker-{i}", daemon=True).start()
    httpd = QuietHTTPServer((config.HOST, config.PORT), Handler)
    print(
        f"Studio3D backend v{VERSION} listening on http://{config.HOST}:{config.PORT}  "
        f"(model={config.MODEL}, blender={shutil.which(config.BLENDER) or 'MISSING'}, "
        f"workers={config.WORKERS}, data={config.DATA_DIR})",
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
