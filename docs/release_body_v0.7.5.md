[![LLama 万能启动器 v0.7.5](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.7.5.png)](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.7.5.png)

> 发布状态：Windows x64 已打包发布——单文件版与便携版两个 zip 均在下方下载表；ARM64 包与 `Arm64.bat` 按需另发。全功能自测 488 项断言全部通过。

## LLama 万能启动器 v0.7.5

基于 llama.cpp 的本地大模型图形化启动器。自动扫描模型、可视化调参、隐藏窗口后台运行、实时监控、一键连接 Agent 工具。

A GUI launcher for llama.cpp local LLMs. Auto-scan models, visual parameter tuning, hidden-window background startup, real-time monitoring, one-click Agent tool connection.

> 本版把未单独发布的内部迭代 **v0.7.1** 合并进正式版本，核心是一句话：**全面对齐 llama.cpp v1.2.0 / 最新 nightly 的参数与语义，修掉「取消勾选不生效」的 P0 问题，并把更新器、监控与 BAT 校验的遗留缺口一次补齐。**
> This release folds the unpublished iteration v0.7.1 in. The theme: **full alignment with llama.cpp v1.2.0 / latest nightly parameters and semantics, fixing unchecked-checkbox bugs and closing updater, monitor and BAT-validator gaps.**

### 本次更新 / What's New in v0.7.5

- 🧩 **Jinja / 连续批处理反向开关 / Jinja & continuous-batching opt-out** — llama.cpp 两者默认开启，取消勾选现在会真正下发 `--no-jinja` / `--no-cont-batching`；Jinja 默认值改为开启。*Unchecking now actually emits `--no-jinja` / `--no-cont-batching`; Jinja defaults to on.*
- 🗂️ **加载模式六档下拉 / Load-mode dropdown** — 旧 mlock / 禁用 mmap 两复选框合并为 `-lm/--load-mode` 下拉：默认 / auto / none / mmap / mlock / mmap+mlock / dio；旧引擎自动翻译为旧写法，旧配置自动迁移。*The old two checkboxes become a six-mode `-lm` dropdown with legacy-engine translation and config migration.*
- 🧠 **思考强度原生化 + 新参数接入 / Native reasoning effort & new flags** — `--reasoning-effort` 新引擎用原生参数、旧引擎回退 `--chat-template-kwargs`；新增 `--no-chat-input-special`、`--no-webui`、`--tools all`（附安全提示）、`--ctx-checkpoints`、`--cache-reuse`、`--kv-unified/--no-kv-unified`、`--slot-prompt-similarity`、`--no-mmproj-offload`、`--n-cpu-ffn`、`--override-tensor`、`--moe-cache-fit`、`--moe-cache-host-mib`。*Reasoning effort uses the native flag on newer engines; adds a batch of newly exposed llama.cpp options.*
- 🧮 **KV 类型与估算补全 / KV types & estimator** — KV 缓存新增 `f8_e4m3`；显存估算补上 f8_e4m3 / q5_0 / q5_1 并修正 q4_1。*Adds `f8_e4m3` KV type and correct per-element byte estimates.*
- 🚚 **更新器 / Updater** — 稳定版 Release 解析 `nightly-tag.txt` 指针并引导前往对应 nightly 构建；`cudart-*.zip` 列为「运行库（可选）」可下载可安装；搜索/安装范围偏好落盘（并入 v0.7.1）。*Parses `nightly-tag.txt` pointers, lists/installs cudart runtime packages, and persists search/install-scope preferences.*
- 🩺 **监控与校验修复 / Monitor & validator fixes** — `/slots` 读取 `next_token` 内嵌的 `n_decoded` 修复实时速度；`bat_validator` 修正 `-rea` 映射并补全全部新参数识别。*Fixes nested `/slots` speed reading and completes BAT parameter whitelist.*
- 🌐 **八国语言** — 7 张语言表各新增 / 补齐 106 条 key，扫描 1336 个 `t()` key 缺失 0。*All seven locale tables updated (106 keys each); zero missing keys.*

### 主要功能 / Features

- 自动扫描模型 + 视觉投影按目录配对 + 维度一致性校验；模型信息页直出 MoE / 思考能力 / 投机解码支持
- 可视化调参（上下文与显存档位联动、采样预设、KV 量化、多显卡、Flash Attention、MoE 专家卸载、加载模式、投机解码）
- 隐藏命令行窗口后台启动，`/health` 就绪自动打开浏览器；崩溃防残留（Windows 作业对象，显存自动释放）
- 实时状态栏监控（CPU / 内存 / 显存 / 各显卡 / API 活动 / 生成速度）+ 托盘悬浮小窗 + 使用统计
- 模型下载（HuggingFace，可按目录整组勾选，断点续传）与 llama.cpp 在线更新（平台 / 后端筛选、nightly 指针、cudart 运行库）
- Agent 工具一键连接（opencode / 自定义工具，增删改 + 自动生成配置）
- 六套主题、界面字号缩放、导出导入配置、启动文件导出 / 导入 / 校验 / 合理性体检、启动器自升级
- 多语言界面：简体中文 / 繁中 / English / 日本語 / 한국어 / Русский / Español / Français（可跟随系统语言）

### 截图 / Screenshots

| 主界面 Main window | 高级参数 Advanced parameters |
|---|---|
| ![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png) | ![高级参数](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/advanced.png) |

### 下载 / Downloads

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.7.5-win-x64.zip` | 单文件版（x64），解压后双击 `LLama-Launcher.exe` |
| `LLama-Launcher-v0.7.5-win-x64-portable.zip` | 便携版（x64），解压即用 |

> 自 v0.7.0 起默认只发 x64 两个包；ARM64 包与 `Arm64.bat` 按需另发。

### 关于 / About

- 开发者 / Developer：**AI创客师** · AIMakerLab
- License: MIT