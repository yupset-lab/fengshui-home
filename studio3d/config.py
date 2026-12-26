"""Configuration for the Studio3D modelling backend."""
from __future__ import annotations

import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE
REPO_ROOT = os.path.dirname(HERE)


def _load_env_file(path: str) -> None:
    """Optional KEY=VALUE loader; never overrides the real environment."""
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[len("export ") :].strip()
                key, value = line.split("=", 1)
                key, value = key.strip(), value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                    value = value[1:-1]
                if key and key not in os.environ:
                    os.environ[key] = value
    except Exception:
        pass


_load_env_file(os.path.join(REPO_ROOT, ".env"))

DATA_DIR = os.path.abspath(os.environ.get("STUDIO3D_DATA", os.path.join(ROOT, "data")))
JOBS_DIR = os.path.join(DATA_DIR, "jobs")
PROJECTS_DIR = os.path.join(DATA_DIR, "projects")
STATIC_DIR = os.path.join(ROOT, "static")
VENDOR_DIR = os.path.join(ROOT, "vendor", "blender-anything")
SKILL_SRC = os.path.join(VENDOR_DIR, "skills", "blender-anything")
TOOLS_DIR = os.path.join(ROOT, "tools")
VENV_PYTHON = os.path.join(ROOT, ".venv", "bin", "python")

HOST = os.environ.get("STUDIO3D_HOST", "0.0.0.0")
PORT = int(os.environ.get("STUDIO3D_PORT", "8791"))
VERSION = "0.1.0"
MODEL = os.environ.get("STUDIO3D_MODEL", "opencode-go/deepseek-v4.1-flash")
AGENT_CMD = os.environ.get("STUDIO3D_OPENCODE", "opencode")
BLENDER = os.environ.get("STUDIO3D_BLENDER", "blender")
WORKERS = max(1, int(os.environ.get("STUDIO3D_WORKERS", "1")))
TIMEOUT_SEC = int(os.environ.get("STUDIO3D_TIMEOUT_SEC", "7200"))
MAX_UPLOAD_MB = int(os.environ.get("STUDIO3D_MAX_UPLOAD_MB", "2048"))
DEFAULT_FLOOR_HEIGHT = 2.55

AREA_TYPES = {
    "living_1f": {
        "label": "一楼客厅",
        "hint": "本地 z=0 取一楼地面。层高按已知尺寸；有挑空的地方不要封天花板，只在确有平顶的区域建顶。",
        "default_z": 0.0,
    },
    "living_2f": {
        "label": "二楼客厅",
        "hint": "本地 z=0 取二楼地面（拼装时默认整体抬高一个层高）。挑空处楼板要留洞，保留护栏/栏杆，不要把挑空封成楼板。",
        "default_z": "floor_height",
    },
    "stair": {
        "label": "旋转楼梯",
        "hint": "本地 z=0 取楼梯起步的一楼地面，向上建到二楼地面高度，包含台阶、中心柱、扶手栏杆；玻璃可简化成透明或细框。",
        "default_z": 0.0,
    },
    "other": {
        "label": "其他区域",
        "hint": "本地 z=0 取主要地面；保持真实尺度并写清楚对齐基准。",
        "default_z": 0.0,
    },
}

JOB_ACTIVE = ("queued", "preparing", "running")


def ensure_dirs() -> None:
    for d in (DATA_DIR, JOBS_DIR, PROJECTS_DIR):
        os.makedirs(d, exist_ok=True)
