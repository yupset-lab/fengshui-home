#!/usr/bin/env python3
"""Stand-in for `opencode run` used by the test suite.

It mimics the contract the real modelling agent follows (progress lines +
files under output/) without calling a model or Blender. The fixtures come
from blender-anything's MIT-licensed night-room example.

Environment:
  FAKE_AGENT_MODE = success (default) | fail | empty | slow
  FAKE_AGENT_DELAY = seconds between progress lines (default 0.35, slow: 30)
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")


def main() -> int:
    mode = os.environ.get("FAKE_AGENT_MODE", "success")
    delay = float(os.environ.get("FAKE_AGENT_DELAY", "30" if mode == "slow" else "0.35"))
    print("fake opencode run", " ".join(sys.argv[1:3]), flush=True)
    if mode == "fail":
        print("fake agent: simulated failure while solving", flush=True)
        return 1
    if mode == "empty":
        print("fake agent: did not produce any files", flush=True)
        return 0
    steps = [(12, "已抽帧，正在看画面…"), (28, "正在标记关键点…"), (46, "相机与房间几何已求解，正在建模…"),
             (64, "场景已生成，正在渲染对比…"), (84, "对比图已生成，正在整理交付…"), (95, "模型已导出，正在校验…")]
    if mode == "slow":
        print("[studio] 10 正在慢慢建模…", flush=True)
        time.sleep(delay)
        print("[studio] 20 还在继续…", flush=True)
        time.sleep(delay)
        return 0
    for prog, msg in steps:
        time.sleep(delay)
        print(f"[studio] {prog} {msg}", flush=True)
    out = os.path.join(os.getcwd(), "output")
    renders = os.path.join(out, "renders")
    os.makedirs(renders, exist_ok=True)
    for name in ("scene.glb", "scene.blend", "compare.jpg"):
        shutil.copyfile(os.path.join(FIXTURES, name), os.path.join(out, name))
    shutil.copyfile(os.path.join(FIXTURES, "compare.jpg"), os.path.join(renders, "r_001.jpg"))
    result = {
        "title": "示范卧室 · 3D 重建",
        "summary": "这是测试替身 agent 生成的示范结果（来自 blender-anything 的 night-room 示例），用来验证网页查看、分区拼装与导出流程。真实建模时这里会是 Agent 对房主视频的中文总结。",
        "scale_basis": "示例地砖网格",
        "dimensions": [{"name": "房间净宽", "value": "3.2 m ± 0.03"}, {"name": "房间进深", "value": "4.0 m ± 0.04"}, {"name": "层高", "value": "2.6 m"}],
        "evidence_counts": {"measured": 6, "estimated": 3, "guessed": 1},
        "limitations": ["这是测试替身结果，不是房主视频的真实重建。", "示例只用来测试界面与拼装，不要据此判断真实建模精度。"],
        "not_modeled": ["测试替身没有建模任何东西"],
        "origin_note": "本地坐标：z=0 为地面，x/y 为求解器平面坐标。",
        "alignment_hint": "测试拼装：可把两个示例分区别到 0 与 3.5 m 处。",
        "camera_frames": [1, 3, 5],
        "median_reprojection_px": 1.2,
        "solved_frames": "24/24",
        "quality": "fair",
    }
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out, "scene-evidence.md"), "w", encoding="utf-8") as f:
        f.write("# Evidence\n\n1 measured, 1 estimated, 0 guessed, 0 UNTAGGED\n\n"
                "| object | status | how we know | error |\n|---|---|---|---|\n"
                "| Floor | measured | 示例地砖网格 | ±2.0 cm |\n"
                "| Bed | estimated | 测试替身 |  |\n")
    print("fake agent: delivered files to output/", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
