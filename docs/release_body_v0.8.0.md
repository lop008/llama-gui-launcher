[![LLama 万能启动器 v0.8.0](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.8.0.png)](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.8.0.png)

> 发布状态：Windows x64 已打包发布——单文件版与便携版两个 zip 均在下方下载表；ARM64 包与 `Arm64.bat` 按需另发。v0.8.0 专项测试 148/148 通过。

## LLama 万能启动器 v0.8.0

基于 llama.cpp 的本地大模型图形化启动器。自动扫描模型、可视化调参、隐藏窗口后台运行、实时监控、一键连接 Agent 工具。

A GUI launcher for llama.cpp local LLMs. Auto-scan models, visual parameter tuning, hidden-window background startup, real-time monitoring, one-click Agent tool connection.

> 本版核心是一句话：**把「内置小 Agent」装进启动器——对话小窗随问随答，启动文件只给修改建议不写盘，系统升级按本机硬件智能调参，AI 分析报告与合理性体检合并到一个窗口。**
> This release adds a **built-in mini Agent**: a top-right AI Chat window, read-only startup-file suggestions, hardware-aware system tuning, and a merged AI analysis report with sanity checks.

### 本次更新 / What's New in v0.8.0

- 🤖 **右上角 AI 对话小窗 / Top-right AI Chat window** — 标题卡版本号右侧新增 `AI 对话` 按键，点击打开 / 再点隐藏；多轮对话按角色分段换行、显示“正在思考…”，自动附带当前模型 / 上下文 / GPU 层数 / KV 缓存 / 槽位 / 微批；仅与本机 `llama-server` 通信，只给建议不直接改文件。*Toggle from the top-right button; role-separated paragraphs, "Thinking…" feedback, local-only context-aware chat that advises without editing files.*
- 📝 **启动文件修改建议（只读）/ Read-only startup file suggestions** — 选择 `.bat/.cmd/.ps1/.sh` 启动脚本，本机模型输出 `【总体判断】/【修改建议】/【可选优化】/【注意事项】`，只读展示并可复制；**不写盘、不改文件、不生成备份**。打开 OpenCode 继续用内存 `OPENCODE_CONFIG_CONTENT`，不改本地配置。*Pick a startup script and get structured advice read-only with copy; no file writes, edits, or backups.*
- ✅ **工具检测、高亮与默认工具 / Tool readiness & default tool** — 检测文件存在、非空、扩展名合法；通过项绿色高亮并启用「立即打开」；默认 Agent 工具写入 `config.json`，底部「打开 Agent 工具」优先按默认值启动。*Validated tools are highlighted green with Open now enabled; the default tool is persisted.*
- ⚙️ **系统自定义升级 / System custom upgrade** — 隐藏主窗体 + 置顶进度小窗；本机模型按本机硬件 / 模型给出参数补丁，经白名单、范围、`ctx ≤ ctx_train`、`ubatch ≤ batch`、显存预算校验后应用；`host/port/api_key/extra_args/chat_template` 等冻结项永不接受模型修改；模型失败时用本地安全规则兜底。*Hardware-aware tuning patch validated against whitelist, ranges and VRAM budget, with deterministic fallback.*
- 🩺 **AI 分析启动文件 / AI launch-file analysis** — 隐藏主窗体 + 进度小窗，先等 `/health == 200` 再请求本机模型；固化五段输出 `【结论】/【参数详解】/【发现的问题】/【修改建议】/【不确定项】`；单窗口 `AIAnalysisDialog` 展示结论徽标与分段报告，**合理性体检合并在同一窗口底部**，移除逐行解析页；输出上限 4096 token；模型失败仍展示自主分析报告。*Waits for model readiness, then shows a single merged report window with the sanity-check table at the bottom; 4096-token output limit and graceful fallback.*
- 🛠️ **推理模型空回复修复 + 服务门控 / Reasoning-model fix & service gating** — 请求级关闭深度思考（`reasoning_effort=none` + `enable_thinking=false`），`content` 为空时回退 `reasoning_content`；以上能力在服务未运行时全部禁用，服务停止时小窗自动隐藏并复位。*Per-request thinking disabled with `reasoning_content` fallback; all new actions are gated on the running local service.*
- 📊 **速度块紧凑布局 / Compact speed tile** — 输出 / 输入各一行、11px 紧凑字体，迷你曲线高度恢复，8 国语言与 1.2 倍字号缩放均无裁切。*Two-line speed readout restores the mini curve without clipping.*

### 主要功能 / Features

- 自动扫描模型 + 视觉投影按目录配对 + 维度一致性校验；模型信息页直出 MoE / 思考能力 / 投机解码支持
- 可视化调参（上下文与显存档位联动、采样预设、KV 量化、多显卡、Flash Attention、MoE 专家卸载、加载模式、投机解码）
- 隐藏命令行窗口后台启动，`/health` 就绪自动打开浏览器；崩溃防残留（Windows 作业对象，显存自动释放）
- 实时状态栏监控（CPU / 内存 / 显存 / 各显卡 / API 活动 / 生成速度）+ 托盘悬浮小窗 + 使用统计
- 模型下载（HuggingFace，可按目录整组勾选，断点续传）与 llama.cpp 在线更新（平台 / 后端筛选、nightly 指针、cudart 运行库）
- Agent 工具一键连接（opencode / 自定义工具，增删改 + 自动生成配置）+ v0.8.0 内置小 Agent 工具集
- 六套主题、界面字号缩放、导出导入配置、启动文件导出 / 导入 / 校验 / AI 分析、启动器自升级
- 多语言界面：简体中文 / 繁中 / English / 日本語 / 한국어 / Русский / Español / Français（可跟随系统语言）

### 截图 / Screenshots

| 主界面 Main window | 高级参数 Advanced parameters |
|---|---|
| ![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png) | ![高级参数](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/advanced.png) |

### 下载 / Downloads

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.8.0-win-x64.zip` | 单文件版（x64），解压后双击 `LLama-Launcher.exe` |
| `LLama-Launcher-v0.8.0-win-x64-portable.zip` | 便携版（x64），解压即用 |

> 自 v0.7.0 起默认只发 x64 两个包；ARM64 包与 `Arm64.bat` 按需另发。
>
> 详细说明见仓库文档：`docs/new_features_v0.8.0.md`（新功能详解）、`docs/fix_report_v0.8.0.md`（修复与测试报告）、`CHANGELOG.md`、`RELEASE_NOTES.md`。

### 关于 / About

- 开发者 / Developer：**AI创客师** · AIMakerLab
- License: MIT