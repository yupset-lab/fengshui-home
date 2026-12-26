"""Prompts and workspace instructions for the modelling agent."""
from __future__ import annotations

import os

from config import AREA_TYPES, TOOLS_DIR, VENDOR_DIR, VENV_PYTHON

RESULT_SCHEMA_HINT = """{
  "title": "一楼客厅 3D 重建",
  "summary": "两三句中文：建了什么、看起来怎样、主要不足。",
  "scale_basis": "例如：60cm 地砖网格 + 2.55m 层高",
  "dimensions": [
    {"name": "客厅开间（东西）", "value": "4.8 m ± 0.1"}
  ],
  "evidence_counts": {"measured": 0, "estimated": 0, "guessed": 0},
  "limitations": ["没拍到的区域或只能估算的部分"],
  "not_modeled": ["视频里没拍到、因此没有建的部分"],
  "origin_note": "本地坐标 x/y/z 原点与朝向（例：z=0 为一楼地面，x 向东）",
  "alignment_hint": "给拼装程序的建议：与其它分区如何对齐（例：楼梯井对齐 x=0,y=0；二楼相对一楼抬高 2.55m）",
  "camera_frames": [1, 5, 9],
  "median_reprojection_px": 2.3,
  "solved_frames": "20/24",
  "quality": "good | fair | rough"
}"""


def build_agents_md() -> str:
    """Long-lived workspace notes. OpenCode reads AGENTS.md automatically."""
    skill = ".opencode/skills/blender-anything"
    return f"""# Studio3D 建模工作区

本项目是「陪你看宅」的 3D 家居重建工作室。房主用手机拍一段家中的走拍视频，
你（视觉建模 Agent）用 `blender-anything` 技能把它重建为真实尺度的 Blender 场景，
网页 3D 查看器会直接展示导出的 GLB。

## 环境

- 当前工作目录就是本任务的工作区，输入视频是 `input.mp4`，最终交付放在 `output/`。
- Python：`.venv/bin/python`（已装 numpy / scipy / pillow；不要 pip install，不要用系统 python）。
- Blender：`blender`（5.3，用 `blender -b` 无界面运行；CPU 渲染即可）。
- 技能与脚本：`{skill}/SKILL.md`、`{skill}/references/`、`{skill}/scripts/`。
- 官方示例（可阅读参考）：`{os.path.join(VENDOR_DIR, 'examples', 'rebuild_example.py')}` 和同目录的
  `night-room/scene.json`、`night-room/truth.json`。
- 导出脚本：`{os.path.join(TOOLS_DIR, 'export_glb.py')}`。

## 硬性规则

1. **先读技能**：`{skill}/SKILL.md`、`references/scene-config.md`、`references/light-and-materials.md`；
   建模前再读 `scripts/blender/kit.py` 的开头和 `rebuild_example.py`。
2. **亲眼看图**：你必须用 read 工具直接查看抽出的帧、带网格的标记图和对比图。不要凭文本想象画面，
   不要编造没看到的点或尺寸。
3. **尺度诚实**：用已知尺寸（地砖、层高、门高等）标定；每个对象用 `evidence()` 标注
   measured / estimated / guessed。没拍到的不要假装是实测。
   **挑空 / 复式**：如果区域里有局部挑空（通高），不要用一个 `room` 的单一 `height` 把整个区域封成平顶。
   可以只用地面 + 墙来解算，再在建模脚本里按拍到的边界分别建平顶、挑空和护栏/楼板洞口；没拍到的部分标 estimated/guessed。
4. **隐私**：不要建模视频里的人；可读屏幕、照片、门牌、快递单等用中性物体代替；不要上传/联网。
5. **只在当前工作目录内写文件**（技能脚本可读）。不要改 `input.mp4`。不要 `git`、`pip`、`sudo`。
6. **进度播报**：每完成一个阶段，运行 `echo '[studio] <5-95的整数> <中文状态>'`。
7. **必须交付**：`output/scene.blend`、`output/scene.glb`、`output/compare.jpg`、
   `output/scene-evidence.md`、`output/result.json`。即使视频质量不理想，也要交付一版诚实的模型，
   并在 result.json 里写清限制；不要只写文字说明就结束。
8. **时间预算**：这是单区域第一版模型，目标 45–75 分钟内交付一版结构正确的可看模型，优先做房间
   结构、地面、墙、层高/挑空、门窗、大件家具；不要在一个标记点上死磕。
9. **命令可以组合**：例如 `cd work && ...` 也行，但最终文件路径必须落在 `output/`。
10. **命名约定**：墙体对象名字必须包含 `Wall` 或 `墙`（如 `Wall north`、`Wall_east`、`墙-西`）；地板用 `Floor`，
    天花板用 `Ceiling`。网页查看器靠这个命名识别墙体，做“近侧墙自动隐藏”的娃娃屋剖切视图。

## 标准流程

```bash
# 1. 抽帧（长视频用 --fps 1，短视频用 2；抽完看输出里的分辨率）
.venv/bin/python {skill}/scripts/frames.py extract input.mp4 work/frames --fps 2

# 2. 概览拼图，用 read 查看
.venv/bin/python {skill}/scripts/frames.py sheet work/frames work/sheet.jpg --every 4
#    选定清晰帧后生成带像素坐标的网格图（末尾的数字是帧号，可列任意多个；会并排拼成一张带 100px 网格的大图）：
.venv/bin/python {skill}/scripts/frames.py grid work/frames work/grid_1.jpg 4 13 27
#    （如果想一次看更多帧，也可以分几张 grid_1.jpg、grid_2.jpg… 或用 crop 看局部近景）
#    需要近看某帧局部时（帧号:x0,y0,x1,y1，坐标是原始帧像素）：
.venv/bin/python {skill}/scripts/frames.py crop work/frames work/crop_1.jpg 12:100,680,620,1280 --scale 2

# 3. 写 work/scene.json（格式见 references/scene-config.md），然后求解
.venv/bin/python {skill}/scripts/solve_scene.py work/scene.json work/solution.json

# 4. 写 work/build_scene.py（参考 rebuild_example.py，import kit），生成 output/scene.blend
blender -b -P work/build_scene.py -- work/solution.json output/scene.blend

# 5. 渲染对比（frames 换成你选的帧号；渲染可能 10–60 秒/帧）
blender -b output/scene.blend -P {skill}/scripts/blender/render_views.py -- output/renders --frames 4,13,67 --scale 0.5 --samples 48
.venv/bin/python {skill}/scripts/compare.py sheet output/renders work/frames output/compare.jpg 4 13 67
#    用 read 查看 output/compare.jpg，至少修正一轮最明显的问题。

# 6. 导出 GLB（export_glb.py 不修改 .blend）
blender -b output/scene.blend -P {os.path.join(TOOLS_DIR, 'export_glb.py')} -- output/scene.glb
```

提示：
- `frames.py extract --fps 2` 的视频帧号从 1 开始，`scene.json` 的 `obs` 键就是帧号（字符串）。
- `frames.py grid A B C 12 40` 会把这些帧横向拼成一张带 100px 网格的图；你也可以用 `crop` 一次看多张近景。
- `compare.py sheet` 的帧号必须与渲染输出了的帧号一致，否则会静默跳过。
- Blender 渲染时可以只渲染 2–3 帧；主图能看清结构即可。
- 如果 `export_glb.py` 报错，读报错并修复（常见：场景里没有可见网格、路径写错）。
- 单次 `solve_scene.py` 一般几秒到一分钟；超过 3 分钟还没结束，可以中止并减少帧/点再解，不要无限等待。
- 若两三轮后仍然标准误差巨大（很多点 ±几十厘米以上、出现负高度）或相机位置明显乱跳：停止加更多点，
  改为**降级求解**——只保留 6–12 个最清晰的帧和 6–12 个最可靠的点、主要平面（地面/层高/一两个墙面），
  先把房间大致解出来；其余尺寸用已知层高/地砖推算并标 estimated。降级后仍然必须完成建模、对比和导出。
"""


def _other_parts_text(project: dict, job: dict, siblings: list[dict]) -> str:
    if not project:
        return "（独立任务，不属于任何项目）"
    lines = [f"项目「{project.get('name', '')}」：{project.get('brief', '').strip() or '（无补充说明）'}"]
    fh = project.get("floor_height")
    if fh:
        lines.append(f"项目层高：{fh} m。")
    others = [j for j in siblings if j.get("id") != job.get("id")]
    if others:
        lines.append("同一项目的其它分区（完成后会与你的模型拼装，注意坐标说明）：")
        for j in others[:10]:
            label = j.get("label") or AREA_TYPES.get(j.get("area_type", ""), {}).get("label", "未命名")
            res = j.get("result") or {}
            note = res.get("origin_note") or ""
            status = j.get("status", "")
            extra = f"；原点：{note}" if note else ""
            lines.append(f"- {label}（{status}）{extra}")
    else:
        lines.append("这是本项目的第一个分区。")
    return "\n".join(lines)


def build_agent_prompt(job: dict, project: dict | None, siblings: list[dict]) -> str:
    area = AREA_TYPES.get(job.get("area_type", "other"), AREA_TYPES["other"])
    known = (job.get("known") or "").strip() or "（没有额外给出，请从视频里找地砖/门高等已知尺寸）"
    notes = (job.get("notes") or "").strip() or "（无）"
    duration = job.get("duration")
    dur_text = f"{duration:.1f} 秒" if isinstance(duration, (int, float)) else "未知"
    return f"""请用 blender-anything 技能完成这次 3D 重建任务。工作目录就是当前目录，先读 `AGENTS.md` 和技能文件，再按要求执行。

## 本次任务
- 任务编号：{job['id']}
- 分区标签：{job.get('label') or area['label']}
- 分区类型：{area['label']}。{area['hint']}
- 视频：`input.mp4`（时长 {dur_text}）
- 已知尺寸 / 现场信息：{known}
- 房主补充说明：{notes}
- {_other_parts_text(project, job, siblings)}

## 目标
把视频里这个区域重建成真实尺度的 3D 场景，交付一版**结构正确、能看懂、诚实标注不确定性**的模型。
房主之后可能补拍同一区域，所以 `work/` 里的 scene.json、solution.json、build_scene.py 要保留可复跑。

## 执行要求
1. 进度播报：每个阶段结束运行 `echo '[studio] 数字 中文状态'`（例如 15 抽帧完成、35 求解通过、55 场景已生成、75 渲染对比完成、90 准备交付）。
2. 抽帧后先看概览拼图，选 16–36 个清晰、重叠、覆盖空间的帧；每帧标 8–15 个可复用点，使用 20–36 帧求解。
   如果视频是整屋走拍，只抽取并建模属于本分区的片段（可用 ffmpeg 从 input.mp4 截取子片段到 work/clip.mp4 再抽帧，
   或直接用 `--fps 1` 并只选相关帧）；不相关区域不要硬建。
3. scene.json 的 `image_size` 必须等于抽出的帧尺寸；`focal_guess` 约为长边 × 0.72。
   已知尺寸要写进 `grids` / `relations` / `room.height`，不要只在文字里提。
   若区域里有局部挑空/通高：不要假设整个区域只有一个平顶；优先解地面、墙、可见的平顶/楼板，再在 `build_scene.py` 里按拍到的挑空边界分别建平顶、挑空和护栏/楼板洞口。
4. 求解后必须读误差报告并修正明显的坏点/坏帧，至少迭代一轮；目标中位重投影误差 ≤ 5px、大多数帧 solved。
   若一直不收敛，就降级成更少帧、更可靠的 8–12 个点先解出房间。不要卡住超过 20 分钟。
5. **建模脚本必须由 solution.json 驱动并包含 `evidence(...)` 标注；对象要有清楚的名字（如 `Floor`、`Wall south`、
   `Ceiling`、`Window frame`、`Sofa`、`Shoe cabinet`）。墙/天花板不要挡住查看器里的视线也可以接受，但结构必须真实。
   **墙体对象的名字里必须带 `Wall` 或 `墙`**（如 `Wall south`、`Wall_east`、`墙-北`）：网页查看器会按这个名字把近侧墙做剖切隐藏，
   让房主能像看娃娃屋一样看见室内；地板叫 `Floor`、天花板叫 `Ceiling` 即可。
   时间控制：单次 `solve_scene.py` 超过约 3 分钟就中止并减少帧/点；如果两三轮后标准误差仍极大（±几十厘米、负高度、
   相机乱跳），**果断降级**为 6–12 帧 + 6–12 个可靠点 + 主要平面（地面/层高/一两个墙面）的简化解，
   其余按已知尺寸估算并标 estimated；降级后继续完成建模、渲染对比和导出，不要卡在求解上。
   **即使解算不完美也必须交付**：哪怕只建出地面、按 2.55m 层高的墙、窗、楼梯和几件大件家具，也比没有模型好。
6. 至少渲染 2–3 张与视频帧对比，生成 `output/compare.jpg` 并亲自查看；把发现的主要问题修一轮后再导出。
7. 完成后写 `output/result.json`（UTF-8，不要 Markdown 代码围栏），建议结构：
```json
{RESULT_SCHEMA_HINT}
```
其中 `title` 用「{job.get('label') or area['label']} · 3D 重建」这类短标题；`summary`、`limitations`、`dimensions` 用中文；
`evidence_counts` 与 evidence 表一致；`quality` 只能是 good / fair / rough。

## 提醒
- 你是主力建模师，遇到选择自己决定，不要向房主提问。必须实际运行命令并检查生成的文件存在。
- 交付前自检：`ls -lh output/scene.blend output/scene.glb output/compare.jpg output/scene-evidence.md output/result.json`。
- 最终回复用简短中文总结：尺度依据、主要尺寸（带误差）、哪些是估计/猜测、与其它分区如何对齐、还有什么没建。
"""


def build_retry_prompt(job: dict) -> str:
    """Small follow-up if the agent finished without producing a GLB."""
    return (
        "上一轮没有生成完整的交付物。请检查当前目录 output/ 下缺少什么，"
        "完成剩余步骤（尤其是 output/scene.blend、output/scene.glb、output/compare.jpg、"
        "output/scene-evidence.md、output/result.json），不要重新解释任务，直接动手。"
    )
