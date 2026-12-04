[![LLama 万能启动器 v0.6.8](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.6.8.png)](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.6.8.png)

## LLama 万能启动器 v0.6.8

基于 llama.cpp 的本地大模型图形化启动器。自动扫描模型、可视化调参、隐藏窗口后台运行、实时监控、一键连接 Agent 工具。

A GUI launcher for llama.cpp local LLMs. Auto-scan models, visual parameter tuning, hidden-window background startup, real-time monitoring, one-click Agent tool connection.

> 本版只做一件事：**把升级链路和文件名彻底理顺**——程序永远叫 `LLama-Launcher.exe`，旧版本进 `backup\`，升级完不再自动重启（那个 PyInstaller 弹窗随之消失）。
> One job this release: **make the update path and the executable name predictable** — always `LLama-Launcher.exe`, old builds in `backup\`, and no auto-restart (which removes the PyInstaller dialog).

### 🏷️ 程序名固定 / One fixed executable name

- ✅ **永远叫 `LLama-Launcher.exe`**：单文件 / 便携、x64 / arm64 全部统一。发布资产的下载名仍带版本和架构，但四个包都改为 `.zip`，解压后文件名固定，**桌面快捷方式不再随版本失效**。
- ✅ **旧名字只迁移一次**：从 `LLama启动器-win-x64.exe` 或更早的名字升级时，旧文件（连同 `_internal`）移进 `backup\<日期>-v<旧版本>\`，新文件落到固定名。
- ✅ **界面明确交代换名**：只有这一次会显示「重建桌面快捷方式」按钮，普通升级不打扰你。
- ✅ **备份只留最近 2 份**：清理放在下次启动时由 Python 做，删不掉也不会把一次成功的安装误报成失败。

### 🔁 升级完不再自动重启 / No auto-restart after updating

- ✅ 替换脚本换完文件、写好结果标记（`ok` / `ok_renamed`）就退出，界面提示你手动打开新版。
- ✅ 自动重启正是单文件版触发 PyInstaller 父进程可执行文件校验的原因；去掉它，`Security validation failure: failed to obtain executable path for parent proces!` 从结构上不再出现。（`proces` 少一个 s 是 PyInstaller 上游的拼写，不是本项目文案。）
- ✅ 下载与暂存优先放在程序旁边（写不进去才退回 `%TEMP%`），便携版替换仍是同卷两次目录改名，不再跨卷复制 47 MB。

### 🧩 挑包看名字 / Package form follows the name

- ✅ 两类包现在都是 `.zip`，旧的扩展名判断可能把单文件包塞给便携版用户；现在由名字里的 `portable` 分流。
- ✅ v0.6.7 及更早的裸 `.exe` 资产仍然识别，老版本用户不会因为换了命名而升不了级。
- ✅ 新文件一到位就先写结果标记，删暂存目录排在后面——收尾失败再也不会掩盖成功。

### 下载 / Downloads

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.6.8-win-x64.zip` | 单文件版（x64），解压后双击 `LLama-Launcher.exe`，无需安装 Python |
| `LLama-Launcher-v0.6.8-win-x64-portable.zip` | 便携版（x64），解压即用 |
| `LLama-Launcher-v0.6.8-win-arm64.zip` | 单文件版（ARM64，骁龙本 / Windows on ARM），解压后双击 |
| `LLama-Launcher-v0.6.8-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（优先 arm64，兼容新旧文件名） |

> **怎么升**：v0.6.6 及以后的用户直接用「关于 → 检查启动器更新…」。升级完成后**请手动打开**新版；原来的 `LLama启动器-…` 名字会消失，旧文件在 `backup\` 里。桌面快捷方式若指向旧名字会随换名失效——这是唯一一次需要重建，界面会直接给你按钮。
> 单文件版从这一版起改为 `.zip` 下发（为了让落地文件名固定），下载后需要解压一次再双击。
>
> ⚠️ **从 v0.6.7 及更早版本走应用内更新**，第一次会先得到「便携目录 + 旧文件名」：旧版更新器只按扩展名挑包，而本版四个包都是 `.zip`，它会拿便携包并沿用你原来的文件名。功能已经是 v0.6.8，**下一次更新**才会自动改名。想立刻用固定名，就手动下载上面的 zip、解压替换。

### 截图 / Screenshots

| 主界面 Main window | 升级完成：手动打开新版 + 换名说明 |
|---|---|
| ![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png) | ![升级完成](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/update-done.png) |

### 主要功能 / Features

- 自动扫描模型 + 视觉投影按目录配对 + 维度一致性校验；模型信息页直出 MoE / 思考能力 / 投机解码支持
- 可视化调参（上下文与显存档位联动、采样预设、KV 量化、多显卡、Flash Attention、MoE 专家卸载、投机解码 / MTP 草稿头）
- 隐藏命令行窗口后台启动，`/health` 就绪自动打开浏览器；崩溃防残留（Windows 作业对象，显存自动释放）
- 实时状态栏监控（CPU / 内存 / 显存 / 各显卡 / API 活动 / 生成速度）+ 托盘悬浮小窗 + 使用统计
- 模型下载（HuggingFace，可按目录整组勾选，断点续传）与 llama.cpp 在线更新（平台 / 后端筛选）
- Agent 工具一键连接（opencode / 自定义工具，增删改 + 自动生成配置）
- 六套主题、界面字号缩放、导出导入配置、启动文件导出 / 导入 / 校验 / 合理性体检、启动器自升级
- 多语言界面：简体中文 / 繁中 / English / 日本語 / 한국어 / Русский / Español / Français（7 张语言表各 **1212 条、缺失 0、多余 0**）

### 关于 / About

- 开发者 / Developer：**AI创客师** · AIMakerLab
- License: MIT
