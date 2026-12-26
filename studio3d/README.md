# 陪你看宅 · 3D 工作室（Studio3D）

把手机拍的家居走拍视频，用 [blender-anything](https://github.com/TiElixir/blender-anything) 的方法重建成**真实尺度**的 3D 场景；在浏览器里旋转查看、按分区对齐，最后拼成一个整体模型，导出 GLB / Blender `.blend`。

> 定位：v0.1.0 初版，先跑通「上传视频 → 建模 Agent 看帧、解算相机、建 Blender 场景 → 网页 3D 查看 → 多分区拼装」。
> 它**不是**一键扫描：建模由 OpenCode Agent（默认 `opencode-go/deepseek-v4.1-flash`）驱动 Blender 5 后台完成，单个分区通常要 20–70 分钟。

| 项目拼装视图（右侧可继续添加分区） | 任务详情页 |
|---|---|
| ![项目页](docs/preview-project.jpg) | ![任务页](docs/preview-job.jpg) |

<sub>截图使用 blender-anything 自带的 MIT 示例 `night-room` 经真实 Agent 重建的结果（不是真实住家）；查看器自动隐藏近侧墙，形成娃娃屋剖切效果。</sub>

---

## 它解决什么

「陪你看宅」App（`server/`，端口 8790）负责录视频 + 生成风水/居住报告。3D 工作室是并行的第二块能力：

- 你家的目标：**一楼客厅 + 二楼客厅 + 旋转楼梯**，其中一楼和二楼客厅有一部分**挑空**，最后拼成一个整体。
- 每个分区拍一段视频，单独建模，各自是完整真实尺度（米）。
- 拼装时给每个分区设置 `X / Y / Z（米）` 和 `朝向（度）`：
  - 一楼客厅：本地 `z=0`，挑空处不封顶；
  - 二楼客厅：本地 `z=0` 为二楼地面，拼装默认自动抬高一个层高（项目默认 2.55 m），挑空处楼板留洞 + 护栏；
  - 旋转楼梯：本地 `z=0` 为一楼起步地面，向上建到二楼地面。
- 网页查看器同时加载各分区的 GLB，按变换实时摆放；满意后一键用 Blender 合并导出单个 `model.glb`。
- 二楼的层高、地砖尺寸、整体说明会随每个建模任务一起交给 Agent。

---

## 快速开始

### 1. 依赖

- Python 3.12（服务端只用标准库；建模脚本需要 numpy / scipy / pillow）
- [Blender 5](https://www.blender.org/download/)（在 y-omar 上实测 Blender 5.3.0；`blender` 在 `PATH` 中）
- `ffmpeg` / `ffprobe`（抽帧、读取视频信息）
- [OpenCode CLI](https://opencode.ai/)（`opencode` 在 `PATH` 中，已登录、可用 `opencode-go/deepseek-v4.1-flash`）
- Node 不是必需的：three.js 已随项目放在 `static/vendor/three/`（r180，MIT）

### 2. 安装（y-omar 上已装好）

```bash
cd studio3d
uv venv .venv --python 3.12
uv pip install --python .venv "numpy>=1.24" "scipy>=1.10" "pillow>=10"
# Blender（Arch / Omarchy）：
# sudo pacman -S blender        # 实测 5.3.0
# 或从 https://download.blender.org/release/ 下载 5.3.x linux-x64 解压到 PATH
```

`vendor/blender-anything/` 是 `TiElixir/blender-anything`（MIT）的精简副本：保留技能文档、脚本、示例脚本与示例 scene.json；每个任务会把 `skills/blender-anything/` 复制到工作区 `.opencode/skills/` 供 OpenCode 自动加载。完整仓库见上游。

### 3. 启动

```bash
cd studio3d
./start.sh
# 监听 0.0.0.0:8791
# 浏览器打开 http://127.0.0.1:8791/ 或 http://<y-omar局域网IP>:8791/
```

环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `STUDIO3D_HOST` | `0.0.0.0` | 监听地址 |
| `STUDIO3D_PORT` | `8791` | 端口 |
| `STUDIO3D_MODEL` | `opencode-go/deepseek-v4.1-flash` | 传给 `opencode run -m` 的模型 |
| `STUDIO3D_OPENCODE` | `opencode` | OpenCode 可执行文件 |
| `STUDIO3D_BLENDER` | `blender` | Blender 可执行文件 |
| `STUDIO3D_DATA` | `studio3d/data` | 任务/项目/上传视频存储目录（**不要提交到 git**） |
| `STUDIO3D_WORKERS` | `1` | 同时建模的任务数；Agent + Blender 很吃资源，建议保持 1 |
| `STUDIO3D_TIMEOUT_SEC` | `7200` | 单任务超时，默认 2 小时 |
| `STUDIO3D_MAX_UPLOAD_MB` | `2048` | 单个视频上限 |

### 4. 系统服务（y-omar）

仓库自带 `studio3d.service.example`（把 `/path/to/fengshui` 换成你的仓库绝对路径），安装到用户 systemd：

```bash
mkdir -p studio3d/logs
cp studio3d/studio3d.service.example ~/.config/systemd/user/studio3d.service
# 编辑 ~/.config/systemd/user/studio3d.service 替换 /path/to/fengshui
systemctl --user daemon-reload
systemctl --user enable --now studio3d
systemctl --user status studio3d
# 日志：studio3d/logs/studio3d.log
# 需要 sudo 放行局域网 / Tailscale（换成你的网段）：
# sudo ufw allow from <你的局域网网段> to any port 8791 proto tcp
# sudo ufw allow from 100.64.0.0/10 to any port 8791 proto tcp   # Tailscale CGNAT 段
```

当前测试机的入口是 `http://<y-omar 局域网 IP>:8791/`（本机记录见私有运维文档，IP 由 DHCP 分配会变，以 `ip -4 addr` 为准）。

---

## 使用流程

1. **新建项目**：项目列表页点「＋ 新建项目」。默认名称「客厅与旋转楼梯 3D」、层高 `2.55 m` 和一段挑空说明可直接用或修改。
2. **添加分区视频**：在项目页点「＋ 添加分区视频」，选视频、分区类型、分区名称。「已知尺寸 / 现场信息」默认填「层高 2.55 m；地砖 60×60 cm」；补充说明写这个分区的挑空/护栏/不建的部分。
   - `一楼客厅` → `z=0`，挑空处不要封顶
   - `二楼客厅` → `z=0` 是二楼地面，拼装默认自动 +2.55 m，挑空楼板留洞 + 护栏
   - `旋转楼梯` → `z=0` 是一楼起步地面，建到二楼
   - `其他区域` → 自定义
3. **等待建模**：任务队列串行执行。项目页和任务页都会自动刷新进度与日志；关掉页面不影响后台运行。失败/取消后可以「重新建模」（新任务替换项目里的旧分区）。
4. **查看与对齐**：建模完成后 GLB 自动出现在项目 3D 视图。右侧每个分区卡片里改 `X / Y / Z / 朝向`，自动保存并刷新视图：
   - 二楼客厅先确认 Z = 2.55；
   - 用挑空洞口、楼梯出口、墙角做参照，微调 X/Y 与朝向；
   - 取消勾选「显示」可临时隐藏分区。
5. **导出合并模型**：点「生成整体 GLB」，Blender 后台按当前变换合并 → 下载 `model.glb`。也可在单任务页下载该分区的 `.glb`、`.blend`、对比图、证据表和 `result.json`。
6. 需要继续精修时，用桌面 Blender 打开对应的 `.blend`；工作区 `work/` 里保留了 `scene.json`、`solution.json`、`build_scene.py`，可复跑。

也可以在「建模任务」页上传**独立任务**（不属于任何项目，只验证单段视频）。

### 拍摄建议（页面里也有「拍摄指南」）

- 每个分区单独一条，30–90 秒；慢走、慢转、转一圈回起点，每个角落停 2–3 秒。
- 画面里要一直能看到地面，特别是 60×60 cm 地砖缝；保持光线充足、镜头干净。
- 一楼客厅：从中间先拍地面，再绕一圈拍窗、电视墙/柜、沙发、楼梯口和挑空上方。
- 二楼客厅：先拍二楼地面，再拍书桌/储物柜、护栏、往下看的挑空洞口与楼梯出口。
- 旋转楼梯：从起步处向上拍台阶、中心柱、扶手，直到二楼出口；玻璃栏板可简化。
- 人物不入镜；可读屏幕/照片/快递单不要拍特写。不需要为了建模刻意收拾。
- 详见 `/#/guide`。

---

## 架构

```
浏览器（studio3d/static：原生 JS + three.js r180）
   │  POST /api/jobs?label=&area_type=&known=&notes=&project_id=   请求体=原始 MP4 字节
   ▼
studio3d/app.py（ThreadingHTTPServer，8791，单 worker 队列，JSON 文件存储）
   ├─ pipeline.execute_job()
   │    1. 准备工作区 data/jobs/<id>/
   │       ├─ input.mp4
   │       ├─ .opencode/skills/blender-anything/   （技能 + 脚本 + references）
   │       ├─ .venv -> studio3d/.venv
   │       ├─ AGENTS.md                            （约束 + 命令速查）
   │       ├─ agent-prompt.txt                     （本次任务 + 项目背景）
   │       └─ output/ work/
   │    2. 启动：opencode run --auto --archived -m <model> "<prompt>"
   │       Agent（deepseek-v4.1-flash，带视觉）：
   │         frames.py extract / sheet / grid / crop → 用 read 亲眼看图
   │         → 写 work/scene.json → solve_scene.py（相机/平面/点/地砖网格/层高）
   │         → 写 work/build_scene.py（kit.py）→ blender -b → output/scene.blend
   │         → render_views.py / compare.py → output/compare.jpg → 至少修一轮
   │         → tools/export_glb.py → output/scene.glb
   │         → 写 output/scene-evidence.md 与 output/result.json
   │    3. 后台校验交付物；缺 GLB 时自动从 scene.blend 导出；缺字段补默认值并告警
   │    4. 任务完成，写回 job.json
   ├─ /api/projects/<id>/assemble → tools/assemble_glb.py（Blender 后台）
   │     按 transforms 导入各分区 GLB 并合并 → data/projects/<id>/model.glb
   └─ 静态网页 + three.js 查看器：
         单分区：本地坐标；项目：多个 GLB 按 transform 实时摆放
```

### 关键文件

```
studio3d/
├── app.py                    HTTP API + 静态服务 + worker 队列
├── pipeline.py               工作区准备、运行 OpenCode Agent、进度推断、交付校验、拼装
├── prompts.py                AGENTS.md 与任务提示词（含 3D 结果 JSON 结构）
├── store.py                  jobs/projects JSON 存储与公开视图
├── config.py                 环境变量、分区类型与默认层高
├── start.sh
├── tools/
│   ├── export_glb.py         Blender 内导出可见网格为 GLB（不改 .blend）
│   └── assemble_glb.py       按 transforms 合并多个 GLB
├── static/
│   ├── index.html · app.js · styles.css · viewer.js
│   └── vendor/three/         three.js r180 + OrbitControls + GLTFLoader + BufferGeometryUtils（MIT）
├── vendor/blender-anything/  blender-anything 技能精简副本（MIT）
├── tests/
│   ├── fake_opencode.py      测试替身 Agent（不调模型）
│   ├── fixtures/             示例 GLB/.blend/对比图（来自 night-room 示例，MIT）
│   └── test_studio3d.py      API / 队列 / 取消 / 重试 / 拼装 端到端测试
├── data/                     运行数据（.gitignore）：jobs/<id>/、projects/<id>/
├── logs/                     studio3d.log、旧式 nohup 日志
└── studio3d.service.example
```

### 数据目录

```
data/jobs/<job_id>/
  job.json                   任务元数据、状态、结果、告警
  input.mp4                  上传的原始视频（私有，不要提交）
  agent.log                  实时日志（页面可看）
  agent-prompt.txt           本次提示词
  AGENTS.md
  .opencode/skills/...       技能副本
  work/                      Agent 工作区：frames、sheet、grid、scene.json、solution.json、build_scene.py、renders…
  output/
    scene.blend · scene.glb
    compare.jpg              视频帧 vs 渲染对比
    scene-evidence.md        measured / estimated / guessed 证据表
    result.json              Agent 的中文总结、尺寸、局限、原点与拼装建议
    renders/                 更多渲染
data/projects/<project_id>/
  project.json               name、brief、floor_height、parts、transforms、assembly
  assembly-spec.json · assembly.log
  model.glb                  合并后的整体模型
```

### 查看器（剖切 / 娃娃屋）

- `kit.shell` 生成的墙体是朝外的单面 quad；Blender 导出默认双面，外部看就是一整只盒子。查看器加载时：
  - 名字里含 `Wall` 或 `墙` 且尺寸大于 1 m 的网格 → 克隆材质并用 `BackSide`；同时每帧按“这块墙是否在相机这一侧”动态隐藏**近侧墙**（对带厚度的 solidify 墙也有效，近墙不会挡住室内）；
  - 天花板（名字含 `Ceiling` / `天花`）在剖切模式下隐藏，形成开顶娃娃屋；
  - 其它网格 → `FrontSide`（地板从上方可见，家具正常）。
- 因此请保持墙体命名包含 `Wall` / `墙`（提示词与 AGENTS.md 已要求）。从斜上方看进去，就能直接看到地板、家具和远侧墙。旋转视角时近侧墙会随相机自动隐藏/恢复。
- 若 Agent 没按约定命名，或墙体带厚度（solidify 后内外两面都存在），最坏情况只是又看到完整外盒，不影响模型本身数据。
- 窗外配景（名字以 `Sky` / `Sky backdrop` / `Outside` / `Backdrop` / `Distant building` / `Skyline` / `Cityscape` / `City backdrop` / `天空` / `远景` / `楼群` / `窗外` 开头，GLTFLoader 会把空格转成下划线）在剖切模式下会被隐藏，避免大天空板和城市方块挡住室内；自动取景也只按真正可见的网格计算包围盒，不会因为被隐藏的配景把镜头拉远。GLB 文件本身仍包含这些配景，用 Blender 或其他查看器打开时可见。
- 变换映射：Blender `(x, y, z, yaw)` → three.js 位置 `(x, z, -y)`、绕 Y 轴旋转 `yaw` 度。拼装脚本在 Blender 内用同一组变换。

---

## HTTP API

所有 JSON 都是 UTF-8；上传视频用原始字节请求体（沿用主后端风格）。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | `ok`、版本、模型、Blender/Agent 路径、活跃/排队任务数 |
| GET | `/api/meta` | 分区类型、默认层高、上传上限、超时 |
| GET | `/api/jobs` | 最近 100 个任务（不含完整日志） |
| POST | `/api/jobs?label=&area_type=&known=&notes=&project_id=&video_name=` | 请求体=视频字节；201 返回任务；`area_type` ∈ `living_1f/living_2f/stair/other` |
| GET | `/api/jobs/{id}` | 任务状态、进度、消息、result、files |
| GET | `/api/jobs/{id}/log?tail=20000` | 纯文本日志尾部 |
| POST | `/api/jobs/{id}/cancel` | 取消排队/运行中的任务（杀掉 Agent 进程组） |
| POST | `/api/jobs/{id}/retry` | 用同一视频创建新任务；若属于项目则原位替换旧分区，旧任务标记 `superseded_by` |
| GET | `/api/projects` | 项目列表摘要（含分区完成数、缩略图） |
| POST | `/api/projects` | `{name, brief?, floor_height?}` → 201 |
| GET | `/api/projects/{id}` | 项目详情（parts 带 `transform`、`files`、`result`、进度） |
| PATCH | `/api/projects/{id}` | `{name?, brief?, floor_height?, transforms?: {job_id: {x,y,z,yaw,visible}}}`；改 transforms 会把已生成的合并模型标为 `stale` |
| POST | `/api/projects/{id}/assemble` | 后台用当前 transforms 合并已完成分区 → 202；轮询项目 `assembly.status`：`running/done/stale/error` |
| GET | `/api/projects/{id}/model.glb` | 下载合并 GLB（`Content-Disposition: attachment`） |
| GET | `/media/{job_id}/{output|work}/...` | 下载/预览任务产物（禁止目录穿越；`?download=1` 触发下载） |
| GET | `/static/...` | 网页静态资源 |

`files` 字段示例：`glb`、`blend`、`compare`、`evidence`、`result` 均为相对 URL；`renders` 为渲染图 URL 列表。`result` 结构见 `prompts.py` 的 `RESULT_SCHEMA_HINT`（title / summary / scale_basis / dimensions / evidence_counts / limitations / not_modeled / origin_note / alignment_hint / quality 等）。

---

## 建模 Agent 的约束与兜底

- 必须亲眼看抽出的帧、带像素网格的标注图与对比图；只建视频里看得到的东西；人物不入镜。
- 尺度来自已知尺寸（地砖网格 `0.6 m`、层高 `2.55 m`、门高等），写入 `scene.json` 的 `grids` / `relations` / `room.height`。
- 求解后读误差、修坏点；目标中位重投影误差 ≤ 5 px、多数帧 solved；不收敛则降级到更少帧/点先解出房间。
- 每个分区目标 45–75 分钟交付一版结构正确的模型；墙/地/顶/门窗/挑空/大件家具优先，细节按时间取舍。
- 每个对象用 `evidence()` 标 `measured / estimated / guessed`；`result.json` 要写清真实比例依据、主要尺寸（带误差）、局限与没建的部分、原点说明和拼装建议。
- 进度：Agent 用 `echo '[studio] 30 中文状态'` 播报；后台也会按工作区文件（frames / scene.json / solution.json / blend / compare / glb）推断进度。
- 后台校验：必须有合法 `output/scene.glb`（`glTF` 头、>512B）；若只有 `scene.blend` 会自动导出；`compare.jpg` / `scene-evidence.md` / `result.json` 缺失时补占位并写入 `warnings`（页面会显示黄色提示）；GLB 缺失则任务失败并保留完整日志。
- 超时（默认 2 小时）或取消：杀 Agent 整个进程组；中途产物保留供排查。
- 服务重启：运行中的任务标为 error（「服务重启中断了这次建模，请点重新建模」），不会自动续跑。

### 已知限制（v0.1.0）

- **第一版不追求全屋一次成型**：一个分区一段视频；把 1:40 旧视频切成区段分别建模更稳。真正全屋精度取决于每段视频质量（慢走重叠、地砖/角落清晰）。
- **开放式楼梯/两层通高空间**比单间难：可能出现楼板/墙面简化或偏差；结果里的 limitations / evidence 会明确标注，拼装时需要人工微调。
- **玻璃、镜面、窗外、杂物、衣物褶皱**只能简化或估计；人物不建模。
- 模型是「真实尺度 + 相机匹配」的近似重建，不是测绘级精度；绝对误差通常几厘米到十几厘米，视频差时更大。
- 视觉 Agent 首次跑一个分区 20–70 分钟不等，取决于视频长度与模型速度；OpenCode Go 额度消耗会明显高于文字任务。
- 拼装是「按 transforms 并排/叠放」，不会自动识别挑空洞口；需要人工用 X/Y/Z/朝向对齐（默认二楼 + 层高）。
- 3D 模式会把原视频、关键帧交给 y-omar 本机的 OpenCode Agent（进而发给所选模型）；视频和产物只存本机 `studio3d/data/`，**不要提交真实家庭视频**。
- 手机 App 里还没有「3D 建模」入口：当前用手机浏览器打开 `http://<y-omar>:8791/` 上传；后续再在 Android App 加入口。

---

## 测试

```bash
cd studio3d
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
```

测试启动独立临时数据目录 + 测试端口，用 `tests/fake_opencode.py` 替身 Agent（不调模型、不耗时）覆盖：健康检查/元数据/静态页、参数校验、完整项目流程（上传→完成→GLB/证据下载→目录穿越拦截→PATCH 变换→合并导出→stale 标记→重试替换）、取消运行中任务、Agent 无产出的失败上报。合并导出需要 `blender`，没有则跳过该段。

已另外用真实 OpenCode Agent（`opencode-go/deepseek-v4.1-flash`）跑通三轮端到端测试（均无 warnings）：

1. **blender-anything 自带 night-room 示例**（6 秒、540×960、24 帧）：Agent 用示例标定做了一轮坏观测剔除与重解，24/24 帧、160 个点，中位重投影误差 1.1 px，焦距 636 px，解出层高 2.760 m ± 0.023 m、家具/墙体/地面/天花板 10 项 measured + 1 项 estimated；生成 450 KB GLB、`.blend`、对比图、证据表和 `result.json`（quality=good），全程 **15 分 06 秒**。结果在网页查看器与拼装导出中均正常（截图见上）。
2. **一段真实住家的旧视频前 29 秒（720×1280）**：快速扫拍只覆盖了客厅的一部分，素材先天不完整。Agent 先用标准 `solve_scene.py` 两轮失败（会漂移到 f≈3700 px、相机跑到房间外、点标准误差 ±几十厘米），随后自己写了 `work/solve_driver.py`（固定焦距 922 px + 高度/地砖先验 + 稳健最小二乘）把相机解出来，最终 **20/20 帧、31 点、中位误差 1.92 px**，32 项 measured、307 项 estimated、31 项 guessed，主空间解出约 5.09 × 5.70 m、平顶 2.55 m，`quality=fair` 并逐条写明估计与未拍到的部分；导出 8.3 MB GLB、1.4 MB `.blend`、对比图与证据表。全程 **63 分 03 秒**；测试产物只保存在本机私有 `studio3d/data/`（不提交，也不含在开源仓库）。

3. **一段真实住家的重拍完整走拍（67.8 秒、720×1280、带解说）**：2026-12-26 通过 systemd 生产服务上传（任务 `20261226-165023-16e6`）。已知硬约束：东西净宽 4.24 m（60 cm 地砖 7 块 + 约 4 cm）、南北净长 16.5 块砖 = 9.90 m、层高 2.55 m。Agent 先尝试多轮真实点自标定但未收敛，按提示词降级为「锁定房间盒 + 0.6 m 地砖网格 + 9 个关键帧相机由导览画面估计」的求解，最终 **38 分 48 秒**完成：605 个对象（586 个网格、129k 面）、6.3 MB GLB、3.2 MB `.blend`、6 组对比图、证据表、`result.json`，`quality=fair`，2 measured / 545 estimated / 48 guessed。模型覆盖了长条形客厅的主体、南端窗、主要家具、北端旋转楼梯/玻璃推拉门和东侧玄关台阶区；主厅未封顶、南端按通高约 5.10 m 估算。合并导出 `model.glb` 6.65 MB 也通过。说明：求解器的 0 px 中位误差只是降级解与所给地标自洽，**不代表真实摄影测量精度**；家具位置和超出 4.24 m 的东侧附属区为估算或猜测，`result.json` 已逐条列出（真实模型与测试数据不进入开源仓库）。

> 教训：快速扫拍、未完整覆盖房间，或超长房间（4.24×9.9 m）里的单手持走拍，都可能让真实手标自标定不收敛；这时“锁定已知主尺寸 + 地砖网格 + 降级/估计”比硬解更实际，但必须在 `result.json`/`evidence` 里说清哪些是实测硬约束、哪些是估计。补拍请按页面里的拍摄指南来（慢走、转一圈、拍到地面与四角、分段拍）。

---

## 隐私与开源

- 代码 MIT；`vendor/blender-anything`（MIT，见其 `LICENSE`）与 `static/vendor/three`（MIT）保留各自许可。
- 真实家庭视频、抽帧、模型与报告都在 `studio3d/data/`（`.gitignore`）；不要提交或公开。
- 上传给模型的只有抽帧图片与文字指令；OpenCode 会话用 `--archived` 创建，尽量不出现在会话列表。

## 第三方

- [TiElixir/blender-anything](https://github.com/TiElixir/blender-anything) — 工作流、脚本、`kit.py`、技能文档（MIT）
- [Blender](https://www.blender.org/) 5.3 — GPL（作为独立程序调用）
- [three.js](https://threejs.org/) r180 — MIT（本仓库随附 `static/vendor/three/`）
- [OpenCode](https://opencode.ai/) + OpenCode Go `deepseek-v4.1-flash` — Agent 运行时与模型
