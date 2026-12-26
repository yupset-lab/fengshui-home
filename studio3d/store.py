"""Tiny JSON file store for Studio3D jobs and projects."""
from __future__ import annotations

import copy
import json
import os
import secrets
import threading
import time
from typing import Any

import config

JOBS_DIR = config.JOBS_DIR
PROJECTS_DIR = config.PROJECTS_DIR

_jobs: dict[str, dict] = {}
_projects: dict[str, dict] = {}
_lock = threading.RLock()

AREA_TYPES = config.AREA_TYPES
ACTIVE = config.JOB_ACTIVE


def job_dir(job_id: str) -> str:
    return os.path.join(JOBS_DIR, job_id)


def project_dir(project_id: str) -> str:
    return os.path.join(PROJECTS_DIR, project_id)


def _new_id(prefix: str = "") -> str:
    return prefix + time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


new_job_id = lambda: _new_id()  # noqa: E731
new_project_id = lambda: _new_id("p-")  # noqa: E731


def _write_json_atomic(path: str, obj: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _read_json(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


# ------------------------------------------------------------------ load
def load_all() -> None:
    os.makedirs(JOBS_DIR, exist_ok=True)
    os.makedirs(PROJECTS_DIR, exist_ok=True)
    with _lock:
        _jobs.clear()
        _projects.clear()
        for pid in sorted(os.listdir(PROJECTS_DIR)):
            p = _read_json(os.path.join(PROJECTS_DIR, pid, "project.json"))
            if p and p.get("id"):
                p.setdefault("parts", [])
                p.setdefault("transforms", {})
                if p.get("assembly", {}).get("status") == "running":
                    p["assembly"] = {**p.get("assembly", {}), "status": "error", "error": "服务重启中断了拼装"}
                _projects[p["id"]] = p
        for jid in sorted(os.listdir(JOBS_DIR)):
            j = _read_json(os.path.join(JOBS_DIR, jid, "job.json"))
            if not j or not j.get("id"):
                continue
            if j.get("status") in ACTIVE:
                j["status"] = "error"
                j["error"] = "服务重启中断了这次建模，请点「重新建模」。"
                j["message"] = "建模被中断"
                j["finished_at"] = time.time()
                _write_json_atomic(os.path.join(JOBS_DIR, jid, "job.json"), j)
            _jobs[j["id"]] = j


# ------------------------------------------------------------------ jobs
def save_job(job: dict) -> None:
    job["updated_at"] = time.time()
    _write_json_atomic(os.path.join(job_dir(job["id"]), "job.json"), job)


def add_job(job: dict) -> dict:
    with _lock:
        _jobs[job["id"]] = job
        os.makedirs(job_dir(job["id"]), exist_ok=True)
        save_job(job)
        return job


def get_job(job_id: str) -> dict | None:
    with _lock:
        j = _jobs.get(job_id)
        return copy.deepcopy(j) if j else None


def get_job_ref(job_id: str) -> dict | None:
    """Internal reference; callers must not mutate it outside the lock."""
    with _lock:
        return _jobs.get(job_id)


def update_job(job_id: str, **fields) -> dict | None:
    with _lock:
        job = _jobs.get(job_id)
        if not job:
            return None
        job.update(fields)
        save_job(job)
        return copy.deepcopy(job)


def all_jobs() -> list[dict]:
    with _lock:
        return [copy.deepcopy(j) for j in _jobs.values()]


def job_log_path(job_id: str) -> str:
    return os.path.join(job_dir(job_id), "agent.log")


def read_job_log(job_id: str, tail_chars: int = 16000) -> str:
    p = job_log_path(job_id)
    if not os.path.isfile(p):
        return ""
    try:
        with open(p, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - tail_chars * 2))
            data = f.read().decode("utf-8", "replace")
        return data[-tail_chars:]
    except Exception:
        return ""


# ------------------------------------------------------------------ projects
def save_project(project: dict) -> None:
    project["updated_at"] = time.time()
    _write_json_atomic(os.path.join(project_dir(project["id"]), "project.json"), project)


def add_project(project: dict) -> dict:
    with _lock:
        _projects[project["id"]] = project
        os.makedirs(project_dir(project["id"]), exist_ok=True)
        save_project(project)
        return project


def get_project(project_id: str) -> dict | None:
    with _lock:
        p = _projects.get(project_id)
        return copy.deepcopy(p) if p else None


def update_project(project_id: str, **fields) -> dict | None:
    with _lock:
        p = _projects.get(project_id)
        if not p:
            return None
        p.update(fields)
        save_project(p)
        return copy.deepcopy(p)


def all_projects() -> list[dict]:
    with _lock:
        return [copy.deepcopy(p) for p in _projects.values()]


# ------------------------------------------------------------------ public views
def default_transform(project: dict | None, area_type: str) -> dict:
    z = 0.0
    if project and area_type == "living_2f":
        try:
            z = float(project.get("floor_height") or config.DEFAULT_FLOOR_HEIGHT)
        except Exception:
            z = config.DEFAULT_FLOOR_HEIGHT
    return {"x": 0.0, "y": 0.0, "z": z, "yaw": 0.0, "visible": True}


def _media(job_id: str, rel: str | None) -> str | None:
    if not rel:
        return None
    return f"/media/{job_id}/{rel.lstrip('/')}"


def public_job(job: dict) -> dict:
    jid = job["id"]
    area = job.get("area_type") or "other"
    deliverables = job.get("deliverables") or {}
    files: dict[str, Any] = {}
    for key in ("glb", "blend", "compare", "evidence", "result"):
        rel = deliverables.get(key)
        if rel:
            files[key] = _media(jid, rel)
    files["renders"] = [_media(jid, r) for r in (deliverables.get("renders") or [])]
    thumb = deliverables.get("compare") or deliverables.get("thumb")
    out = {
        "id": jid,
        "created_at": job.get("created_at"),
        "updated_at": job.get("updated_at"),
        "status": job.get("status"),
        "progress": job.get("progress", 0),
        "message": job.get("message", ""),
        "error": job.get("error"),
        "label": job.get("label") or AREA_TYPES.get(area, {}).get("label", "未命名"),
        "area_type": area,
        "area_label": AREA_TYPES.get(area, {}).get("label", area),
        "project_id": job.get("project_id"),
        "known": job.get("known", ""),
        "notes": job.get("notes", ""),
        "video_name": job.get("video_name", ""),
        "duration": job.get("duration"),
        "size": job.get("size"),
        "width": job.get("width"),
        "height": job.get("height"),
        "started_at": job.get("started_at"),
        "finished_at": job.get("finished_at"),
        "agent_duration_sec": job.get("agent_duration_sec"),
        "result": job.get("result") or {},
        "deliverables": deliverables,
        "files": files,
        "thumb": _media(jid, thumb) if thumb else None,
        "log_url": f"/api/jobs/{jid}/log",
        "superseded_by": job.get("superseded_by"),
        "warnings": job.get("warnings") or [],
        "is_active": job.get("status") in ACTIVE,
    }
    return out


def project_parts(project: dict) -> list[dict]:
    """Non-superseded jobs belonging to the project, in upload/order sequence."""
    with _lock:
        jobs = [copy.deepcopy(j) for j in _jobs.values() if j.get("project_id") == project["id"] and not j.get("superseded_by")]
    by_id = {j["id"]: j for j in jobs}
    ordered: list[dict] = []
    for jid in project.get("parts", []):
        if jid in by_id:
            ordered.append(by_id.pop(jid))
    ordered.extend(sorted(by_id.values(), key=lambda j: j.get("created_at", 0)))
    return ordered


def public_project(project: dict) -> dict:
    parts = []
    for job in project_parts(project):
        pj = public_job(job)
        tr = (project.get("transforms") or {}).get(job["id"]) or default_transform(project, pj["area_type"])
        pj["transform"] = {
            "x": float(tr.get("x", 0)), "y": float(tr.get("y", 0)), "z": float(tr.get("z", 0)),
            "yaw": float(tr.get("yaw", 0)), "visible": bool(tr.get("visible", True)),
        }
        parts.append(pj)
    assembly = project.get("assembly") or {"status": "idle"}
    if assembly.get("status") == "done":
        assembly = {**assembly, "url": f"/api/projects/{project['id']}/model.glb?v={int(assembly.get('built_at') or 0)}"}
    return {
        "id": project["id"],
        "name": project.get("name", ""),
        "brief": project.get("brief", ""),
        "floor_height": project.get("floor_height"),
        "created_at": project.get("created_at"),
        "updated_at": project.get("updated_at"),
        "parts": parts,
        "assembly": assembly,
        "counts": {
            "parts": len(parts),
            "done": sum(1 for p in parts if p["status"] == "done"),
            "active": sum(1 for p in parts if p["is_active"]),
            "error": sum(1 for p in parts if p["status"] == "error"),
        },
    }


def public_project_brief(project: dict) -> dict:
    """Project summary without full job payloads (for the landing page)."""
    full = public_project(project)
    parts = full.pop("parts")
    full["parts_preview"] = [
        {"id": p["id"], "label": p["label"], "status": p["status"], "thumb": p["thumb"], "progress": p["progress"]}
        for p in parts
    ]
    return full
