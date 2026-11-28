[![LLama 万能启动器 v0.6.6](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.6.6.png)](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.6.6.png)

## LLama 万能启动器 v0.6.6

基于 llama.cpp 的本地大模型图形化启动器。自动扫描模型、可视化调参、隐藏窗口后台运行、实时监控、一键连接 Agent 工具。

A GUI launcher for llama.cpp local LLMs. Auto-scan models, visual parameter tuning, hidden-window background startup, real-time monitoring, one-click Agent tool connection.

> 本版是**自升级热修**，只动这一条链路：点「关于 → 检查启动器更新… → 下载并安装」以后，程序只是收进右下角托盘，然后什么都没有发生。
> This is a self-update hotfix, and it touches nothing else: pressing "install" used to slide the app into the system tray and stop there.

> ⚠️ **正在用 v0.6.5 的，请务必手动下载覆盖** —— 坏掉的正是自带的升级功能，它没法自己升级自己。
> ⚠️ **On v0.6.5? Download and replace by hand** — the broken component *is* the built-in updater.

### 本次更新 / What's New in v0.6.6

- 🐛 **自升级真的能用了 / Self-update actually works** — 升级对话框收尾只调了 `QApplication.quit()`，而它只退**最内层**那一圈事件循环（对话框自己的模态循环）：主窗口还活着，关窗口又正好落进「最小化到托盘」分支，于是进程不散、exe 一直被占用、替换脚本没法开工。现在走和托盘/菜单「退出」**完全同一条** `quit_app()`（置退出标记、绕开托盘分支）。
  *The dialog ended with `QApplication.quit()`, which only exits its own modal loop; the main window lived on and got hidden to the tray, so the process never ended and the exe stayed locked. It now exits through the same `quit_app()` as the tray / menu "Exit".*
- 🐛 **替换脚本不再干等、也不再硬冲 / No more 40-second spin, no more forcing past a locked file** — 原来每秒 `tasklist` 查一次、连查 40 次（一次升级派生约 80 个进程），预算耗尽后还照样去 `move` 正被占用的 exe，只会拿到含糊的「文件被占用」。现在：**8 次 × 2 秒低频轮询 → 救援 `taskkill` 一次 → 还不退就记新原因 `fail_alive` 并在碰任何文件之前结束**，绝不留下半替换的目录。
  *Low-frequency polling (8 × 2 s), one rescue `taskkill`, and if the process still lives a new `fail_alive` reason — and it stops **before touching a single file**: never a half-replaced install.*
- 🛡️ **升级前先静默停掉 llama-server / The service is stopped quietly first** — 腾显存、解锁 `llama-server.exe`，同时避开「退出时是否停止服务？」这个模态提问（升级时没人在屏幕前点它，一卡就是几十秒）。
  *Frees VRAM, unlocks `llama-server.exe`, and dodges the modal "stop the service too?" question nobody answers mid-update.*
- 🗣️ **每种结果都用人话说明 / Every outcome explains itself** — 等待中 / 没能正常退出 / 文件被占用 / 复制失败 / 已自动回滚都写进标记文件，下次启动按界面语言提示一次；新增的 `fail_alive` 已补齐 7 张语言表（各 **1200 条、缺失 0、多余 0**）。
  *Marker-based reporting, translated into all 8 UI languages, shown once on the next launch.*
- 🧹 **资源与细节 / Leaner and quieter** — 升级全程没有任何黑色控制台窗口；等待阶段派生进程数从约 80 降到约 10；`pending` 提前到等待之前、`ok` 提前到拉起新版之前（等待期间再开实例会提示「正在升级」，新版也不会误报「还在等退出」）。
  *No console window at any point, ~10 spawned processes instead of ~80, and the `pending` / `ok` markers reordered.*
- 🧪 **19 条新回归检查 / 19 new regression checks** — 其中几处是**真的把替换脚本对着一个活进程跑一遍**：进程不退 → 救援 → 换成功；便携目录 + 进程不退 → `exe` 与 `_internal` 都换掉且用户 `config.json` 一字不动；进程已退 → 约 1 秒放行。另加一道结构门禁：**确认进程没了之前，脚本里一行 `move` 都不许出现**。
  *Some of them run the swap script against a live process and assert nothing is touched until the exit is confirmed.*

> 其余功能（合理性体检、MoE 卸载预设、字号缩放、更新页筛选等 v0.6.5 的东西）**一律没动**。
> Everything else from v0.6.5 is untouched.

### 主要功能 / Features

- 自动扫描模型 + 视觉投影按目录配对 + 维度一致性校验；模型信息页直出 MoE / 思考能力 / 投机解码支持
- 可视化调参（上下文与显存档位联动、采样预设、KV 量化、多显卡、Flash Attention、MoE 专家卸载、投机解码）
- 隐藏命令行窗口后台启动，`/health` 就绪自动打开浏览器；崩溃防残留（Windows 作业对象，显存自动释放）
- 实时状态栏监控（CPU / 内存 / 显存 / 各显卡 / API 活动 / 生成速度）+ 托盘悬浮小窗 + 使用统计
- 模型下载（HuggingFace，可按目录整组勾选，断点续传）与 llama.cpp 在线更新（平台 / 后端筛选）
- Agent 工具一键连接（opencode / 自定义工具，增删改 + 自动生成配置）
- 六套主题、界面字号缩放、导出导入配置、启动文件导出 / 导入 / 校验 / 合理性体检、启动器自升级
- 多语言界面：简体中文 / 繁中 / English / 日本語 / 한국어 / Русский / Español / Français（可跟随系统语言）

### 截图 / Screenshots

| 主界面 Main window | 本版主打页：启动器自升级 Self-update |
|---|---|
| ![主界面](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/main.png) | ![启动器自升级](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/screenshots/selfupdate.png) |

> 右图是**演示图**：Release 数据与资产名取自真实 GitHub，图中「当前版本」与「安装形态」是模拟值，用来拍出「发现新版本 → 点下载并安装」那一档。

### 下载 / Downloads

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.6.6-win-x64.exe` | 单文件版（x64），无需安装 Python，双击即用 |
| `LLama-Launcher-v0.6.6-win-x64-portable.zip` | 便携版（x64），解压即用 |
| `LLama-Launcher-v0.6.6-win-arm64.exe` | 单文件版（ARM64，骁龙本 / Windows on ARM） |
| `LLama-Launcher-v0.6.6-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（优先 arm64） |

> **怎么升**：v0.6.5 用户请手动下载覆盖（单文件版换 exe；便携版整目录替换，你的 `config.json`、`logs/`、`stats.json` 都不用管）。
> 从本版起自升级恢复正常：**v0.6.6 及以后**的用户可以直接用「关于 → 检查启动器更新…」，单文件版与便携版各走各的包。

### 关于 / About

- 开发者 / Developer：**AI创客师** · AIMakerLab
- License: MIT
