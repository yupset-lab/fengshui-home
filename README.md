# 陪你看宅（Pei Ni Kan Zhai）

> 拿着手机在家里走一圈，一边拍一边说；AI 看完画面、听完解说，给出一份带时间戳证据的《看宅报告》。
> 报告风格三选一：**现代派（形势派 + 现代居住常识）／八宅／玄空飞星排盘**。
> Android 原生 App + 自托管 Python 分析服务；视频与语音默认只保存在你自己的机器上。
> 另附 **3D 工作室（`studio3d/`，端口 8791）**：把分区走拍视频用 Blender + 建模 Agent 重建成真实尺度的 3D 模型（GLB / `.blend`），在浏览器里对齐并拼成整套客厅与旋转楼梯。详见 [studio3d/README.md](studio3d/README.md)。

[功能](#功能) · [报告风格](#报告风格) · [架构](#架构) · [快速开始](#快速开始) · [配置](#配置) · [接口](#接口) · [隐私](PRIVACY.md) · [发布流程](RELEASING.md) · [更新记录](CHANGELOG.md)

> 本项目源于“AI 陪你看宅”的体验实验：先做一套能拿着手机真实走拍、能持续迭代的原型。传统风水内容仅作文化与居住环境参考，不构成建筑、结构、消防、医疗或投资建议。

---

## 功能

- **边拍边说**：Android 原生 App（纯 Java，无 AndroidX / Gradle），相机预览 + 麦克风录音，录制 720p MP4（约 3.2 Mbps）。
- **上传到自己的服务**：局域网或自建公网服务（默认端口 `8790`）；首次启动引导填写服务器地址。
- **本机语音转写**：`faster-whisper` + `large-v3-turbo`（CPU / int8），带中文家居领域提示词与时间戳，不需要语音云服务。
- **分段看画面**：按时间把视频切段，每段抽 4–5 帧，连同这一段用户说的话一起交给多模态模型，输出结构化画面观察。
- **三种报告风格**：同一段视频可生成现代派 / 八宅 / 玄空飞星报告；排盘由确定性代码计算，模型只负责结合画面与口述解读。
- **换风格重看**：报告页右上角“换风格”，复用服务端已保存的视频、转写和画面观察缓存，不重拍、不重复转写与抽帧，只重新排盘与综合。
- **图文报告**：亮点、可留意之处、房间笔记、下次补看、今日小事、证据截图（对应视频时间点）、语音转写原文；八宅/飞星报告附带九宫排盘图。
- **看宅记录**：手机本地保存历史报告入口，带风格标签。
- **3D 工作室（`studio3d/`，实验功能 v0.1.0）**：上传分区走拍视频（一楼客厅 / 二楼客厅 / 旋转楼梯…），OpenCode Agent 用 blender-anything 技能在 Blender 5 里按真实尺度建模，导出 `.glb` / `.blend` / 渲染对比 / 证据表；网页 three.js 查看器旋转查看、按 X/Y/Z/朝向对齐分区，一键合并成整体 GLB。详见 [studio3d/README.md](studio3d/README.md)。

已在 **HarmonyOS 4.2（Android 12）真机**上完成：录制 → 上传 → 生成 → 换风格 → 设置服务器地址 的全流程验证；其它 Android 版本尚未系统测试。

---

## 报告风格

| 风格 | 参数 | 说明 |
|---|---|---|
| `modern` 现代派 | 无 | 形势派（峦头）+ 现代居住常识：格局、采光通风、动线、杂物、门床灶厕关系、防滑/消防等安全。默认风格，版式与 v0.1.0 一致。 |
| `bazhai` 八宅 | 房屋坐向（8 选 1） | 以整栋房屋坐山定宅卦（大游年歌），排出四吉方（生气、天医、延年、伏位）与四凶方（绝命、五鬼、六煞、祸害），结合房间功能给建议。**未纳入个人命卦**（出生年/性别）。 |
| `feixing` 玄空飞星 | 24 山坐向 + 建造/大修元运（1–9 运） | 三元九运、**正向下卦**（未计兼向替卦）；程序排出运盘、山星、向星、九宫旺衰与格局（旺山旺向 / 双星到向 / 双星到坐 / 上山下水 / 其他），上下层共用一盘。 |

口径边界：

- **排盘不交给大模型**：`server/fengshui_calc.py` 负责全部计算；提示词要求模型只以盘面为准、不得改盘。
- **方位落宫从严**：只有口述/画面明确说出“某物在某方位/某角落”才落宫；“朝南的落地窗”只作朝向参考，不把整间房强行落宫；不明确就写进 `missing_info`。
- **飞星旺衰为简化口径**：当运星=当旺，下一运=生气，上一运=退气，上二至三运=死气，其余=失运；不做精细生克推断。
- 文风克制、不恐吓；禁用“大凶、血光、破财、灾难、厄运”等词；每条建议要求低成本、可逆、非迷信，不推荐法器/法事/拆改承重结构。
- 算法自检：`cd server && python3 -m unittest discover -s tests -v`；覆盖八运乾山巽向/丑山未向/巽山乾向=旺山旺向、八运子山午向=双星到向、八运坤山艮向=上山下水、九运子山午向=双星到坐等，以及 24 山 × 9 运 216 盘合法性。

---

## 架构

```
Android App（Camera1 + MediaRecorder → 720p MP4，竖屏，后置摄像头）
   │  POST /api/jobs?style=modern|bazhai|feixing[&sitting=..][&period=9]   原始 MP4 字节
   ▼
server/app.py（HTTP + 单 worker 队列）
   ├─ 0. fengshui_calc.py  按风格与参数确定性排盘（八宅 / 飞星下卦）→ chart.json
   ├─ 1. ffmpeg 抽 16k 单声道 wav → faster-whisper 转写（带时间戳）
   ├─ 2. 分段抽帧 → 多模态 LLM 逐段观察（画面 + 当段解说）          [4 并发]
   ├─ 3. 汇总口述 + 画面观察 + 盘面 → LLM 按风格输出 JSON 报告
   └─ 4. 按证据时间点回抽截图 → report.py 渲染移动端 HTML
   ▼
手机轮询 GET /api/jobs/{id} → WebView 打开 /report/{id}

换风格：POST /api/jobs/{id}/reanalyze?style=...&sitting=...&period=...
        复用原任务的 transcript.json + chunks.json（缓存缺失时才重跑转写与画面）
```

---

## 目录结构

```
.
├── android/                     # 原生 Android App（纯 Java，无 AndroidX / Gradle）
│   ├── AndroidManifest.xml
│   ├── build.sh                 # aapt2 + javac + d8 + zipalign + apksigner 一键构建
│   ├── res/                     # 图标（自绘 PNG + 自适应矢量）、主题、颜色
│   ├── tools/make_icon.py       # 生成启动图标 PNG（纯标准库）
│   └── src/com/fengshui/guide/
│       ├── MainActivity.java    # 首页 / 录制 / 回放上传 / 报告 / 记录 / 风格选择 / 服务器设置
│       ├── CameraRecorder.java  # Camera1 + MediaRecorder 预览与录制
│       ├── ApiClient.java       # 上传、轮询、换风格重分析、健康检查、本地记录
│       ├── CompassView.java     # 首页罗盘装饰（静态绘图，非传感器）
│       ├── AspectSurfaceView.java
│       └── Ui.java
├── server/                      # 自托管分析服务（Python 3.12，8790）
│   ├── app.py                   # HTTP 接口 + 上传 + 任务队列 + 状态
│   ├── pipeline.py              # 抽帧/转写/分段观察/综合/证据截图/缓存复用
│   ├── fengshui_calc.py         # 确定性排盘：八宅大游年 + 玄空飞星下卦
│   ├── prompts.py               # 观察员提示词 + 三套顾问提示词
│   ├── report.py                # 报告 HTML 模板（含排盘图）
│   ├── llm.py                   # OpenAI 兼容模型客户端
│   ├── asr.py                   # faster-whisper（本地模型）
│   ├── config.py                # 读取仓库根目录 .env
│   ├── requirements.txt
│   ├── start.sh
│   └── tests/test_fengshui_calc.py
├── studio3d/                    # 3D 工作室：视频 → Blender 建模 → three.js 查看/拼装（8791）
│   ├── app.py · pipeline.py · prompts.py · store.py · config.py · start.sh
│   ├── tools/export_glb.py · tools/assemble_glb.py
│   ├── static/                  # 原生 JS 工作室页面 + 本地 three.js r180
│   ├── vendor/blender-anything/ # blender-anything 技能精简副本（MIT）
│   ├── tests/                   # 替身 Agent + API/拼装端到端测试
│   ├── studio3d.service.example
│   └── README.md                # 3D 工作室架构、接口与使用说明
├── .github/workflows/           # CI（测试 + 构建 APK）与 tag 自动发布 Release
├── .env.example                 # 配置模板（不要提交真实 .env）
├── PRIVACY.md · SECURITY.md · RELEASING.md · CHANGELOG.md
├── LICENSE（MIT）
└── README.md
```

运行时会生成（均在 `.gitignore` 中）：`data/jobs/<job-id>/`（视频、转写、观察、盘面、报告、证据图）、`logs/`、`.venv/`、`models/`、`android/build/`、`android/keystore/`、`.env`。

---

## 快速开始

### 1. 分析服务（电脑 / 服务器）

环境要求：Python 3.12+、`ffmpeg` / `ffprobe`、约 4 GB 空闲磁盘（Whisper 模型约 1.6 GB）、4 GB 以上内存（CPU 即可，多核更快），以及一个支持图文输入（vision）的 OpenAI 兼容模型 API。

```bash
git clone https://github.com/<your-name>/<repo>.git
cd <repo>

python3.12 -m venv .venv
source .venv/bin/activate
pip install -r server/requirements.txt

cp .env.example .env
# 编辑 .env：至少填写 FENGSHUI_LLM_BASE_URL / FENGSHUI_LLM_API_KEY / FENGSHUI_MODEL
./server/start.sh
curl http://127.0.0.1:8790/api/health
```

- 首次转写时会从 Hugging Face 下载 `large-v3-turbo` 模型到仓库根目录 `models/`（约 1.6 GB）；中国大陆网络可在 `.env` 设置 `HF_ENDPOINT=https://hf-mirror.com`；内存或磁盘紧张可改 `ASR_MODEL=small` 或 `medium`。
- 模型必须支持图片输入（`image_url`），否则无法完成“看画面”这一步；推理强度参数因服务商而异，不支持请在 `.env` 留空。
- 需要让手机访问时：确保手机与电脑在同一 Wi-Fi、电脑防火墙放行 TCP `8790`，App 里填写 `http://<电脑局域网IP>:8790`。也可 USB 调试：`adb reverse tcp:8790 tcp:8790`，App 填 `http://127.0.0.1:8790`。
- 本项目没有鉴权：请只在可信局域网使用，或放在带 HTTPS 与访问控制的反向代理后面，不要把 `8790` 直接暴露公网（见 [SECURITY.md](SECURITY.md)）。

### 2. Android App

**方式 A：下载 Release 里的 APK**

- 从仓库 Releases 下载 `paikan-v0.2.0.apk` 安装；首次启动会弹出服务器地址设置，填好后点“测试连接”确认，再保存。
- 支持 Android 8.0+（minSdk 26，targetSdk 31）；已在 Android 12（HarmonyOS 4.2）验证。
- 安装时系统可能提示“风险提示 / 纯净模式 / 未知来源”，需要手动选择“继续安装”。
- 纯血鸿蒙 HarmonyOS NEXT（5.0+）不再支持 APK，本项目暂未提供 HAP 原生版本。

**方式 B：自己构建**

需要 JDK 17（**不要用 JDK 21**，build-tools 34 的 d8 在 JDK 21 下会内部报错）、Android SDK `platforms;android-34` 与 `build-tools;34.0.0`：

```bash
export JAVA_HOME=/path/to/jdk17
export ANDROID_HOME=/path/to/android-sdk
./android/build.sh            # → android/build/paikan-v0.2.0.apk
adb install -r -g android/build/paikan-v0.2.0.apk
```

- 构建脚本也支持 `FENGSHUI_TC` 目录（约定包含 `jdk17/` 与 `android-sdk/`），不设置时默认 `$HOME/.local/share/fengshui-toolchain`。
- 仓库自带一个**公开的开发签名** `android/keystore/debug.jks`（密码 `android`，别名 `fengshui`）：本地构建与 GitHub Actions 发布的 APK 都用它签名，这样新版本可以直接覆盖安装升级。它不用于应用商店正式发布；如需正式分发请换成你自己的私密正式密钥（不要入库，可通过 CI Secrets 注入）。

### 3. 怎么用

1. 打开 App → 首页点“开始看宅” → 允许相机与麦克风。
2. 点圆形录制按钮开始，拿着手机慢慢走，镜头朝前；每到一处说清“这是哪里、朝哪个方向、看到什么”（窗、床、灶、镜、横梁、杂物、楼梯等）。
3. 再点一下停止 → 回放页可回放/重拍，在“报告风格”里选现代派 / 八宅 / 玄空飞星（八宅选房屋坐向；玄空选 24 山坐向与建造/大修元运）。
4. 点“生成看宅报告”，等待数十秒到数分钟，报告自动打开；右上角“换风格”可用同一段视频生成另一种风格的报告。

### 4. 3D 工作室（可选，`studio3d/`，端口 8791）

在 y-omar 上另起一个服务，把各分区走拍视频重建为真实尺度的 3D 模型并在浏览器里拼装：

```bash
cd studio3d
uv venv .venv --python 3.12
uv pip install --python .venv "numpy>=1.24" "scipy>=1.10" "pillow>=10"
# 另需：Blender 5（blender 在 PATH）、OpenCode CLI（已登录，默认 opencode-go/deepseek-v4.1-flash）
./start.sh                      # http://<y-omar>:8791/
# 或安装用户服务：cp studio3d/studio3d.service.example ~/.config/systemd/user/studio3d.service
```

使用流程：新建项目（默认层高 2.55 m）→ 添加分区视频（一楼客厅 / 二楼客厅 / 旋转楼梯）→ 等 Agent 建模 → 在项目里调 X/Y/Z/朝向 → 生成并下载合并 GLB。完整说明、接口、已知限制见 [studio3d/README.md](studio3d/README.md)。目前手机端仍用浏览器访问；Android App 的 3D 入口是后续工作。

---

## 配置（`.env` 或环境变量）

| 变量 | 默认值 | 说明 |
|---|---|---|
| `FENGSHUI_LLM_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI 兼容接口地址（不带 `/chat/completions`） |
| `FENGSHUI_LLM_API_KEY` | 无（必填） | 模型 API Key；也兼容 `OPENAI_API_KEY` |
| `FENGSHUI_MODEL` | `deepseek-chat` | 模型名，必须是支持图片输入的多模态模型（示例占位，以服务商文档为准） |
| `FENGSHUI_LLM_HEADERS` | 空 | 可选，附加请求头 JSON（如 `{"User-Agent":"my-app/1.0"}`） |
| `FENGSHUI_CHUNK_EFFORT` | 空（不发送） | 逐段看画面时的 `reasoning_effort`（low/medium/high，取决于服务商） |
| `FENGSHUI_FINAL_EFFORT` | 空（不发送） | 最终综合时的 `reasoning_effort` |
| `FENGSHUI_HOST` / `FENGSHUI_PORT` | `0.0.0.0` / `8790` | 服务监听地址与端口 |
| `FENGSHUI_DATA` | `<repo>/data` | 任务数据目录 |
| `FENGSHUI_MAX_UPLOAD_MB` | `600` | 单次上传大小上限 |
| `ASR_MODEL` | `large-v3-turbo` | faster-whisper 模型（也可用 `small`/`medium`/`large-v3` 等） |
| `ASR_MODEL_DIR` | `<repo>/models` | 本地模型目录（`large-v3-turbo/model.bin` 存在则离线加载，否则联网下载） |
| `HF_ENDPOINT` | 空 | Hugging Face 镜像（如 `https://hf-mirror.com`） |

> 推理强度因服务商而异：不支持 `reasoning_effort` 的接口请留空，否则可能返回 400。部分模型默认会输出较长的思考过程，可通过 `FENGSHUI_FINAL_EFFORT` 调低以缩短等待时间。

---

## 接口

| 方法与路径 | 说明 |
|---|---|
| `GET /api/health` | 健康检查：版本、模型名、语音模型名、活动任务数 |
| `POST /api/jobs?style=...[&sitting=..][&period=..]` | 请求体为原始 MP4 字节（需 `Content-Length`），创建任务并排队；返回任务 JSON |
| `GET /api/jobs` | 最近任务列表（含 style / style_label / chart_summary / params / title 等） |
| `GET /api/jobs/{id}` | 任务状态（status / progress / message / error / title / report_url） |
| `POST /api/jobs/{id}/reanalyze?style=...` | 复用已有任务的视频与缓存，按新风格生成一份新任务（返回新任务 JSON） |
| `GET /report/{id}` | 移动端 HTML 报告 |
| `GET /api/jobs/{id}/evidence/{file}` | 报告证据截图（JPEG） |
| `GET /` | 本机调试首页（列出最近报告） |

风格参数（ASCII / 拼音，便于 URL 传递）：

- `style=modern`（默认）：无额外参数。
- `style=bazhai`：`sitting` ∈ `N, NE, E, SE, S, SW, W, NW`（坐山；`N` = 坐北朝南 = 坎宅，`NW` = 坐西北朝东南 = 乾宅，`NE` = 艮宅，`E` = 震宅，`SE` = 巽宅，`S` = 离宅，`SW` = 坤宅，`W` = 兑宅）。
- `style=feixing`：`sitting` ∈ `ren, zi, gui, chou, gen, yin, jia, mao, yi, chen, xun, si, bing, wu, ding, wei, kun, shen, geng, you, xin, xu, qian, hai`（24 山，`zi` = 子山午向）；`period` ∈ `1..9`（`9`=九运 2024–2043，`8`=八运 2004–2023，`7`=七运 1984–2003，…，`1`=一运 1864–1883）。
- 参数非法返回 `400 {"error": "中文原因"}`。

任务状态：`queued → transcribing → watching → thinking → rendering → done`（或 `error`）。换风格任务若命中缓存可直接进入 `thinking`。

---

## 隐私与数据

- 详细说明见 [PRIVACY.md](PRIVACY.md)。要点：视频与语音默认只保存在你机器的 `data/jobs/`；转写在本机完成；只有关键帧图片、转写文本与盘面参数会发送给你在 `.env` 中配置的模型服务。
- 请不要把 `data/`、`logs/`、`.env`、`android/keystore/` 或包含个人信息的截图提交/上传到公开仓库。`.gitignore` 已默认忽略它们，但提交前请再 `git status` 检查一次。
- 报告页底部自带免责声明；面向公众使用时，请保留“传统文化与居住环境参考，不构成专业建议”的表述，避免“算命/改运/售卖法器”等宣传。

---

## 已知限制与后续方向

- 方位与坐向依赖你口述或手动选择；**没有**传感器罗盘定向、AR 户型重建、九宫自动落位。坐向、元运请用罗盘或户型图核对后再选。
- 八宅未纳入个人命卦；玄空飞星只做正向下卦，未计兼向替卦与择日；旺衰为简化口径。
- 画面观察依赖多模态模型，长视频按段抽样，细节可能遗漏；证据时间点来自抽帧时间与转写时间，多条结论可能复用同一张截图。
- 耗时：1 分 40 秒视频的现代派报告约 100 秒完成；八宅/飞星从零生成约 3–4 分钟（最终综合占大头），换风格复用缓存后约 2 分钟；等待时间随模型与视频长度变化。
- 视频上限 600 MB（可调），超过 5 分钟的长视频、弱网重传、来电打断、发热尚未充分压测；上传接口不支持断点续传。
- App 固定竖屏、后置摄像头；历史记录只保存在手机本地且暂无删除/导出功能（旧记录若服务端任务被清理会无法打开）。
- JSON 输出做了字段归一化，但无法保证模型对每条证据时间与画面完全对应；需要真实样本持续调提示词。
- HarmonyOS NEXT 需另做 HAP 原生版本；iOS / Web 端未实现。

---

## 参与贡献

- 欢迎提 Issue / PR：新的报告风格或规则、提示词改进、户型/方位辅助、更多语言的 README、Docker 部署脚本、UI 优化等。
- 提交前请确保不包含真实家庭素材、凭证与个人网络信息；算法改动请同时在 `server/tests/` 补测试，并至少本地 `./android/build.sh` 通过编译。

## 致谢

- 排盘口径参考传统典籍（《八宅明镜》《沈氏玄空学》等）与开源社区对 `voidforall/fengshui.skill` 等项目的讨论；本项目代码为独立实现，未复制其代码。
- 使用的主要开源组件：[faster-whisper](https://github.com/SYSTRAN/faster-whisper)（MIT）、FFmpeg（LGPL/GPL，按发行版为准）、Android SDK 构建工具。
- 感谢所有在真机上试拍、吐槽并帮忙校对房间细节的朋友。

## License

[MIT](LICENSE) © 2026 陪你看宅 contributors

> 免责声明：本项目提供的传统风水/堪舆内容仅作文化研究与居住环境参考，不构成建筑、结构、消防、医疗、法律或投资建议；AI 生成内容可能出错，请结合实际情况判断。
