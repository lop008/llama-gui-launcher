[![LLama 万能启动器 v0.6.7](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.6.7.png)](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.6.7.png)

## LLama 万能启动器 v0.6.7

基于 llama.cpp 的本地大模型图形化启动器。自动扫描模型、可视化调参、隐藏窗口后台运行、实时监控、一键连接 Agent 工具。

A GUI launcher for llama.cpp local LLMs. Auto-scan models, visual parameter tuning, hidden-window background startup, real-time monitoring, one-click Agent tool connection.

> 本版两件大事：**接住 llama.cpp v1.1.1（Qwen4 那一次）**，以及**修掉界面反复被拉伸/缩小**。
> Two things this release: catching **llama.cpp v1.1.1 (the Qwen4 one)**, and **stopping the window from stretching and shrinking itself**.

### 🆕 llama.cpp v1.1.1 与 Qwen4 / llama.cpp v1.1.1 and Qwen4

llama.cpp 在 12-04 发布了 **v1.1.1**，这一版最核心的内容就是 **Qwen4（`qwen4exp`）系列的支持**。但官方这个 tag 有个坑：

> **`v1.1.1` 这个 tag 里没有预编译的 Windows 二进制**，只放了一个 `nightly-tag.txt`，里面写着真正带构建包的那次 nightly —— **`b12977`**。

所以「更新 llama.cpp」页里你会看到 **`v1.1.1` 那一行是「无预编译包」**，而**能装的、内容完全相同的是 `b12977`**：

| 版本 | 页面显示 | 实际能不能装 |
|---|---|---|
| `v1.1.1` | 最新发布版本，无 llama-server 资产 | ❌ 官方没出 Windows 包 |
| `b12977` | 当前 llama.cpp `1.1.1-dev (b12977)` | ✅ 就是这个，含 CUDA / Vulkan / ROCm / CPU 全套 |

- ✅ 本版**已用启动器自带的更新页实测跑通**从 `b12810` 升级到 `b12977`：下载、解压、`llama-server.exe` / `llama-ggml.dll` 落地、`--version` 校验，一步到位，中途不弹控制台。
- ✅ **Qwen4 的外挂草稿模型能被认出来了**：`qwen4exp-mtp` 这类 `*-mtp` 架构现在会被正确判定为 MTP 草稿头，配合 `--draft-mtp` 直接吃满 MTP 加速；识别只看文件本身，不靠版本号猜。
- ✅ `b12977` 提供 **CUDA 12.4 / CUDA 13.5 / Vulkan / ROCm / CPU / arm64** 全套 Windows 包，页面上按后端筛就行，不用去 GitHub 翻。

> 如果你手上是 Qwen4 的 GGUF，装完 `b12977` 再启动；`v1.1.0` 及更早的二进制认不了这个架构。

### 🪟 界面不再自己拉伸 / The window stops resizing itself

之前的版本有一个很烦人的现象：**展开/折叠参数面板时，整个窗口会先被撑大、再缩回去**，折叠时还会把已经拉长的窗口留在原地，来回点几下窗口就变得又高又怪。

- ✅ **只补差、不缩水**：重排逻辑改成「内容装不下才长高，装得下绝不主动改小」，折叠面板不再回收那几十像素。
- ✅ **两条硬底线**：整窗最低 `660`、功能区最低 `300`，而且**跟着界面字号一起缩放**——字号调到最大时底线也跟着抬高，不会出现「窗口够高但内容被切」。
- ✅ **有天花板**：长高的上限是**屏幕可用高度 − 40**，永远不会把窗口顶到任务栏外面、也不会高到看不见标题栏。
- ✅ **参数面板不再绑架窗口高度**：根因是面板把自己的完整 `sizeHint` 当成最小高度钉在窗口上，展开多少就要求窗口多高；现在按「面板需要的高度」与「当前可用空间」取较小值，超出部分交给面板内部滚动。
- 🧪 **18 条重排断言全过**：连续两轮展开/折叠窗口高度**一格没缩**；强制内容超高时增长路径正常触发（`660 → 697`）；整套回归 **20/20**，含 `layout` 与 `gui` 两个套件。

### 下载 / Downloads

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.6.7-win-x64.exe` | 单文件版（x64），无需安装 Python，双击即用 |
| `LLama-Launcher-v0.6.7-win-x64-portable.zip` | 便携版（x64），解压即用 |
| `LLama-Launcher-v0.6.7-win-arm64.exe` | 单文件版（ARM64，骁龙本 / Windows on ARM） |
| `LLama-Launcher-v0.6.7-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（优先 arm64） |

> **怎么升**：v0.6.6 及以后的用户直接用「关于 → 检查启动器更新…」；更早版本手动下载覆盖（单文件版换 exe，便携版整目录替换，`config.json`、`logs/`、`stats.json` 都不用管）。
> 从 **v0.6.5 起单文件版与便携版走各自独立的更新包**，在哪个形态就用哪个包升级。

### 截图 / Screenshots

| 主界面 Main window | 本版主打页：更新 llama.cpp（v1.1.1 无包 / b12977 可装） |
|---|---|
| ![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png) | ![更新 llama.cpp](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/updater.png) |

### 主要功能 / Features

- 自动扫描模型 + 视觉投影按目录配对 + 维度一致性校验；模型信息页直出 MoE / 思考能力 / 投机解码支持
- 可视化调参（上下文与显存档位联动、采样预设、KV 量化、多显卡、Flash Attention、MoE 专家卸载、投机解码 / MTP 草稿头）
- 隐藏命令行窗口后台启动，`/health` 就绪自动打开浏览器；崩溃防残留（Windows 作业对象，显存自动释放）
- 实时状态栏监控（CPU / 内存 / 显存 / 各显卡 / API 活动 / 生成速度）+ 托盘悬浮小窗 + 使用统计
- 模型下载（HuggingFace，可按目录整组勾选，断点续传）与 llama.cpp 在线更新（平台 / 后端筛选）
- Agent 工具一键连接（opencode / 自定义工具，增删改 + 自动生成配置）
- 六套主题、界面字号缩放、导出导入配置、启动文件导出 / 导入 / 校验 / 合理性体检、启动器自升级
- 多语言界面：简体中文 / 繁中 / English / 日本語 / 한국어 / Русский / Español / Français（可跟随系统语言，7 张语言表各 **1201 条、缺失 0、多余 0**）

### 关于 / About

- 开发者 / Developer：**AI创客师** · AIMakerLab
- License: MIT
