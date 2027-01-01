[![LLama 万能启动器 v0.8.2](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.8.2.png)](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.8.2.png)

> 发布状态：Windows x64 已打包发布——单文件版与便携版两个 zip 均在下方下载表；ARM64 包与 `Arm64.bat` 按需另发。v0.8.0 专项测试 148/148、v0.8.2 参数适配专项测试 63/63 通过。

## LLama 万能启动器 v0.8.2

基于 llama.cpp 的本地大模型图形化启动器。自动扫描模型、可视化调参、隐藏窗口后台运行、实时监控、一键连接 Agent 工具。

A GUI launcher for llama.cpp local LLMs. Auto-scan models, visual parameter tuning, hidden-window background startup, real-time monitoring, one-click Agent tool connection.

> 本版核心是一句话：**对齐 llama.cpp v1.3.0 新参数，把新能力做成界面里的可选项，同时保证旧引擎安全兼容。**
> This release aligns with **llama.cpp v1.3.0** server parameters and exposes them as optional UI controls while keeping older engines safe.

### 本次更新 / What's New in v0.8.2

- ⚡ **BF16 激活 / BF16 activations** — 高级参数区新增 `--act-type f32|bf16` 下拉；默认不传（f32），模型与设备支持时可选 bf16 以减少激活显存占用，不支持自动回退。*Optional `--act-type f32|bf16` selector; default not sent.*
- 💾 **持久化磁盘提示词缓存 / Persistent disk prompt cache** — 新增 `--cache-disk`（`-cdisk`）、`--cache-disk-max-size`、`--cache-disk-min-tokens`，以及前置项 `--cache-ram`（`-cram`）；默认均不传，磁盘缓存仅在填写目录且提示词缓存未显式关闭时下发。*New disk prompt-cache options plus `--cache-ram`, all optional and guarded.*
- 🧠 **统一 KV 抢占 / Unified-KV preemption** — 新增 `--kv-unified-preempt` / `--no-kv-unified-preempt` 选择，默认跟随引擎设置。*Selector for unified-KV preemption on/off.*
- 🛠️ **工具选择提示 / Tool-choice prompt hints** — 新增 `--prompt-hints on|off` 选择，默认跟随引擎设置。*Selector for tool-choice prompt hints.*
- 🎛️ **MoE 缓存 CPU 计算占比 / MoE cache CPU share** — 生成参数区 MoE 行新增 `--moe-cache-cpu-share 0~1`，仅 MoE 模型且启用专家缓存时有意义。*Optional 0~1 CPU share for MoE expert cache hits.*
- 🧩 **别名与兼容 / Aliases & compatibility** — `-ctxcp`、`--swa-checkpoints` 识别为 `--ctx-checkpoints` 别名；所有新参数都做旧引擎保护，不认识时自动跳过。*Alias recognition and old-engine guards for every new flag.*
- 📐 **界面修正 / UI fix** — 高级参数区改为纵向滚动，并修正展开时的高度分配，窗口高度受限时不会与下方标签区重叠。*Advanced parameters scroll cleanly when the window is height-constrained.*
- ✅ **验证 / Verification** — `tests/test_v080_agent.py` 148/148 通过；`tests/test_v082_params.py` 63/63 通过。*148/148 regression tests and 63/63 parameter tests passed.*

### 主要功能 / Features

- 自动扫描模型 + 视觉投影按目录配对 + 维度一致性校验；模型信息页直出 MoE / 思考能力 / 投机解码支持
- 可视化调参（上下文与显存档位联动、采样预设、KV 量化、多显卡、Flash Attention、MoE 专家卸载、加载模式、投机解码、v1.3.0 新参数）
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
| `LLama-Launcher-v0.8.2-win-x64.zip` | 单文件版（x64），解压后双击 `LLama-Launcher.exe` |
| `LLama-Launcher-v0.8.2-win-x64-portable.zip` | 便携版（x64），解压即用 |

> 自 v0.7.0 起默认只发 x64 两个包；ARM64 包与 `Arm64.bat` 按需另发。
>
> 详细说明见仓库文档：`参数说明.md`、`CHANGELOG.md`、`RELEASE_NOTES.md`。

### 关于 / About

- 开发者 / Developer：**AI创客师** · AIMakerLab
- License: MIT
