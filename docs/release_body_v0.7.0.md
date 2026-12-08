[![LLama 万能启动器 v0.7.0](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.7.0.png)](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.7.0.png)

## LLama 万能启动器 v0.7.0

基于 llama.cpp 的本地大模型图形化启动器。自动扫描模型、可视化调参、隐藏窗口后台运行、实时监控、一键连接 Agent 工具。

A GUI launcher for llama.cpp local LLMs. Auto-scan models, visual parameter tuning, hidden-window background startup, real-time monitoring, one-click Agent tool connection.

> 本版合并了两个未单独发布的内部迭代批次（对话模板/附加参数批 + 状态统计面板批），核心是一句话：**广告位变成实时状态统计面板，模板与兜底参数有了救急通道，生成参数组可折叠。**
> This release folds two unpublished internal iteration batches into one. The theme: **the ad slot becomes a live status-stats panel; templates and fallback arguments get an emergency channel; the generation-parameters group folds.**

### 本次更新 / What's New in v0.7.0

- 📊 **状态统计面板（广告位改造）/ Status stats panel** — 横排豆腐块（速度 / GPU / 内存 / 温度）+ 迷你曲线 + 五色状态点（绿=有效 蓝=运行 橙=紧张 红=危机 紫=报错）；速度块四行表（当前输出 / 本次输出总量 / 当前输入 / 本次输入总量，总量模型打开起算、停止清零）；温度块双曲线绿=CPU 蓝=GPU、第二行一行写「GPU: x°, CPU: y°」。*Horizontal tiles with sparklines and a five-colour status dot; speed tile is a four-row table with session totals; temperature draws two curves on a shared scale.*
- 🔁 **广告 ⇄ 统计自动轮换 / Ad ⇄ stats auto-rotate** — 左缘小图标按钮手动切换；30 秒自动轮换；广告期间采样永不停止。*Left-edge icon button; auto-rotate every 30 s; sampling never pauses while the ad shows.*
- 🧩 **自定义对话模板 + 附加参数兜底框 / Custom chat template + extra-args fallback** — 模型没带模板或模板坏了时整段覆盖（`--chat-template`）；一个框覆盖界面未收录的全部 llama.cpp 参数，引号不配对整段忽略。*Override a missing/broken Jinja template; one box for every flag the UI does not cover yet.*
- 📦 **.bat 导出随附模板文件 / Sidecar template on bat export** — 导出 `.bat` 时模板写成 bat 同目录的 `<别名>_chat_template.jinja` 并以 `--chat-template-file` 引用（cmd.exe 承载不了内联多行模板）；取消保存不留孤儿文件。*The template is written next to the batch and referenced by path; cancelling the save leaves no orphan file.*
- 🚚 **MoE 卸载移入生成参数 + 生成参数组可折叠 / MoE offload moved; generation group folds** — MoE 四控件与显存预算同区；微批（-ub）下移一行；生成参数组改为可折叠盒，默认展开。*MoE controls sit beside the VRAM budget; micro-batch moved down; the group now folds like the others.*
- ✅ **Qwen4 全链实测 / Qwen4 verified end to end** — Qwen4-35B-A3B：架构 `qwen4exp`、内嵌 MTP（1 层 nextn）、外部 mtp 头配套、引擎认 `draft-mtp`、思考控件开放；全部下发参数与 llama.cpp build 12977 比对零冲突。*Arch, embedded MTP, draft pairing, engine support and thinking controls all light up; 39 emitted flags cross-checked with zero conflicts.*
- 🐛 **修复 / Fixes** — 状态统计面板冻结（采样线程漏存引用）；导出 bat 取消留孤儿模板文件；七张语言表两处文案漂移（发版校验器抓出）。*Panel freeze on a missing reference; orphan template file on cancelled export; two locale drifts caught by the release validator.*

### 主要功能 / Features

- 自动扫描模型 + 视觉投影按目录配对 + 维度一致性校验；模型信息页直出 MoE / 思考能力 / 投机解码支持
- 可视化调参（上下文与显存档位联动、采样预设、KV 量化、多显卡、Flash Attention、MoE 专家卸载、投机解码）
- 隐藏命令行窗口后台启动，`/health` 就绪自动打开浏览器；崩溃防残留（Windows 作业对象，显存自动释放）
- 实时状态栏监控（CPU / 内存 / 显存 / 各显卡 / API 活动 / 生成速度）+ 状态统计面板 + 托盘悬浮小窗 + 使用统计
- 模型下载（HuggingFace，可按目录整组勾选，断点续传）与 llama.cpp 在线更新（平台 / 后端筛选）
- Agent 工具一键连接（opencode / 自定义工具，增删改 + 自动生成配置）
- 六套主题、界面字号缩放、导出导入配置、启动文件导出 / 导入 / 校验 / 合理性体检、启动器自升级
- 多语言界面：简体中文 / 繁中 / English / 日本語 / 한국어 / Русский / Español / Français（可跟随系统语言）

### 截图 / Screenshots

| 主界面 Main window | 状态统计面板 Status stats panel |
|---|---|
| ![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png) | ![状态统计面板](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/stats.png) |

| 生成参数（MoE + 微批） Generation params | 高级参数（模板 / 兜底框） Advanced params |
|---|---|
| ![生成参数](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/gen.png) | ![高级参数](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/advanced.png) |

### 下载 / Downloads

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.7.0-win-x64.zip` | 单文件版（x64），解压后双击 LLama-Launcher.exe |
| `LLama-Launcher-v0.7.0-win-x64-portable.zip` | 便携版（x64），解压即用 |
| `LLama-Launcher-v0.7.0-win-arm64.zip` | 单文件版（ARM64，骁龙本 / Windows on ARM），解压后双击 |
| `LLama-Launcher-v0.7.0-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（优先 arm64） |

> 已装上一版的用户可直接用「关于 → 检查启动器更新…」自升级，单文件版与便携版各走各的包。

### 关于 / About

- 开发者 / Developer：**AI创客师** · AIMakerLab
- License: MIT