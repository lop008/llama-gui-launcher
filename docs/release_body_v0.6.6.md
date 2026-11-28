[![LLama 万能启动器 v0.6.6](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.6.6.png)](https://raw.githubusercontent.com/lop008/llama-gui-launcher/main/docs/cover-v0.6.6.png)

## LLama 万能启动器 v0.6.6

基于 llama.cpp 的本地大模型图形化启动器。自动扫描模型、可视化调参、隐藏窗口后台运行、实时监控、一键连接 Agent 工具。

A GUI launcher for llama.cpp local LLMs. Auto-scan models, visual parameter tuning, hidden-window background startup, real-time monitoring, one-click Agent tool connection.

> 本版是**自升级热修**，只动这一条链路：点「关于 → 检查启动器更新… → 下载并安装」以后，程序只是收进右下角托盘，然后什么都没有发生。
> This is a self-update hotfix, and it touches nothing else: pressing "install" used to slide the app into the system tray and stop there.

> ⚠️ **正在用 v0.6.5 的，请务必手动下载覆盖** —— 坏掉的正是自带的升级功能，它没法自己升级自己。
> ⚠️ **On v0.6.5? Download and replace by hand** — the broken component *is* the built-in updater.

> 🔁 **本包的资产在 11-29 当天重新出过一次**：早些时候下载的 v0.6.6 里，自升级脚本仍会在第一步永久卡住
> （原因见下面第 2 条），而版本号没变，「检查更新」会告诉你「已是最新」。**当天装过的请重新下载覆盖一次。**
> 重出的这一版还顺手加固了替换脚本的收尾顺序：**换完文件先写结论、先把新版拉起来，最后才删旧文件**，
> 所以万一打扫那一步被打断，也不会出现「其实已经升级好了，界面却说还在升级」。
> 🔁 **These assets were re-cut on 29 Nov.** An earlier v0.6.6 download still contains the blocking script,
> and since the version number is unchanged "Check for updates" will say you are up to date — **please
> download once more and replace the files.**
> The re-cut build also hardens the cleanup order: **the result is recorded and the new build is launched
> before any old file is deleted**, so an interrupted sweep can never make a finished upgrade look pending.

### 本次更新 / What's New in v0.6.6

- 🐛 **自升级真的能用了 / Self-update actually works** — 升级对话框收尾只调了 `QApplication.quit()`，而它只退**最内层**那一圈事件循环（对话框自己的模态循环）：主窗口还活着，关窗口又正好落进「最小化到托盘」分支，于是进程不散、exe 一直被占用、替换脚本没法开工。现在走和托盘/菜单「退出」**完全同一条** `quit_app()`（置退出标记、绕开托盘分支）。
  *The dialog ended with `QApplication.quit()`, which only exits its own modal loop; the main window lived on and got hidden to the tray, so the process never ended and the exe stayed locked. It now exits through the same `quit_app()` as the tray / menu "Exit".*
- 🐛 **真正的元凶：脚本第一步就永久卡住 / The real culprit: the script blocked forever on its first step** — 脚本是用 `DETACHED_PROCESS`（没有控制台）启动的，而 **`find.exe` / `findstr.exe` 在这种 cmd 里会永久阻塞**（管道和 `< 文件` 两种喂法实测都卡）。所以 `tasklist … | find …` 这行**永远没有返回**：不写结果、不回滚、不自删，只留一个看不见的 `cmd.exe` 挂在那儿——这就是「终端开在那里什么都没做」。现在脚本里**一个管道、一个 find、一个 tasklist 都没有**：旧进程退出时在 `main.py` 里留下记号，脚本只用 cmd 内置命令看这个记号，等不到就 `taskkill` 救援一次。
  *The script runs without a console, and `find.exe`/`findstr.exe` block **forever** in a console-less `cmd` (both piped and `< file`) — so `tasklist … | find …` never returned: no marker, no rollback, no self-delete, just an invisible `cmd.exe`. The script now uses **no pipes, no `find`, no `tasklist`**: the app leaves an exit marker and the script waits on it with cmd built-ins only, escalating once to `taskkill`.*
- 🐛 **装在中文目录里的人根本换不了（便携版更是人人中招）/ Install paths with Chinese characters never worked** — 脚本按 UTF-8 存盘，但 `cmd` 是按**系统 OEM 代码页**解析 `.bat` 的：路径里有中文时脚本拿到的是一串乱码，实测 `xcopy` 返回 4、`robocopy` 返回 16、`move` 直接卡死。注意便携版的可执行文件本身就叫 `LLama启动器-win-x64-portable.exe`，而数据卷默认没有 8.3 短名——所以只要不是装在系统盘，**每个便携版用户都走这条路**。现在脚本尽量写成**纯 ASCII**（有 8.3 短名就用），否则**按系统 OEM 代码页存**（实测中文目录 214/214 个文件正常搬运）；连 OEM 都表示不了的字符会明确报错让你换纯英文路径，而不是跑到一半静默失败。
  *The script was saved as UTF-8 while `cmd` parses `.bat` in the system OEM codepage, so any non-ASCII path became mojibake (measured: `xcopy` rc=4, `robocopy` rc=16, `move` hanging). And this is not an edge case: the portable executable is itself named `LLama启动器-win-x64-portable.exe`, and data volumes have 8.3 short names disabled by default — so every portable install off the system drive takes this path. Scripts are now pure ASCII where possible (8.3 short names) and otherwise encoded in the real OEM codepage (verified: 214/214 files through a Chinese path); unrepresentable paths fail loudly instead of half-running.*
- 🐛 **所有替换脚本以前共用同一个文件名 / Every script used to share one filename** — 万一上一次那个卡住的脚本还在跑，再点一次升级就会把**正在被执行到一半**的那份覆盖掉，`cmd` 读着读着文件变了就直接退出——如果它刚把 `exe` 改成 `.bak`，你的程序就等于没了。现在脚本按进程号命名，互不覆盖。
  *A retry used to overwrite the script a previous run was still executing; `cmd` then abandoned it mid-flight — possibly right after renaming `exe → .bak`. Scripts are now per-process.*
- ⚡ **便携版不再复制 47 MB / The portable swap no longer copies 47 MB** — 新文件改在程序旁边暂存，`_internal` 换成**同一卷上的两次目录改名**：瞬间完成、少一个出错环节，而且「目录改不动」本身就是最可靠的活体探针（目录里还有文件被占用时改名必定失败，实测），换不动就重试到有次数上限并完整回滚。
  *Staging moved next to the program, so `_internal` is swapped by two same-volume directory renames — instant, and "the rename fails" doubles as the liveness probe (verified: an open handle inside blocks it), with bounded retries and a full rollback.*
- 🐛 **llama.cpp 更新也有同一处卡死（顺手一起修） / Same hang in the llama.cpp updater** — 延迟替换用的脚本是同一行 `tasklist | find`，于是被占用而写成 `.new` 的文件**永远落不了地**，还留一个隐形进程。改成同样的无外部命令写法，等不到也一定有明确结果，且绝不留下半成品。
  *The delayed-replacement script used the very same blocking line, so files staged as `.new` were never applied. Rewritten the same way: bounded, self-deleting, never half-applied.*
- 🛡️ **缺料不再产生坏安装 / Missing staged content can no longer break an install** — 暂存的 `_internal` 或新 exe 不见了时，旧行为是跳过继续（此时旧文件已经被挪走！），现在一律回滚并报 `fail_copy_internal` / `fail_move_exe`。
  *When staged content is missing the old code skipped ahead **after** moving the old files out; now it always rolls back.*
- 🛡️ **升级前先静默停掉 llama-server / The service is stopped quietly first** — 腾显存、解锁 `llama-server.exe`，同时避开「退出时是否停止服务？」这个模态提问（升级时没人在屏幕前点它，一卡就是几十秒）。
  *Frees VRAM, unlocks `llama-server.exe`, and dodges the modal "stop the service too?" question nobody answers mid-update.*
- 🗣️ **每种结果都用人话说明 / Every outcome explains itself** — 等待中 / 没能正常退出 / 文件被占用 / 复制失败 / 已自动回滚 / 路径含系统读不懂的字符，全部写进标记文件，下次启动按界面语言提示一次；7 张语言表各 **1201 条、缺失 0、多余 0**。
  *Marker-based reporting, translated into all 8 UI languages, shown once on the next launch.*
- 🧹 **资源与细节 / Leaner and quieter** — 升级全程没有任何黑色控制台窗口；等待阶段**不派生任何进程**（只用 `if exist` 这类 cmd 内置命令，顺利时连 `ping` 都用不到），老版一次升级要点 80 次 `tasklist`+`find`；`pending` 提前到等待之前、`ok` 提前到拉起新版之前；脚本自己删自己。
  *No console window at any point, and the wait phase spawns **zero** processes (cmd built-ins only) instead of ~80 `tasklist`+`find` calls per upgrade.*
- 🧪 **自升级套件 124 条回归检查全过（本轮新增 44 条）/ 124 self-update regression checks, all passing (44 added)** — 最关键的一条是**按生产方式（无控制台）真的把脚本跑一遍**：老版在这里第一步就永久卡死，而带控制台的跑法永远测不出来。另外还验了：缺料必须回滚不留半成品、目录被真句柄占住时程序原样完好、装在中文目录里整包替换成功、脚本名带进程号不互相覆盖、以及「`launch=False` 只生成 / 退出那一刻才点火」的节奏。另有一次**拿真正发布出去的便携包做的真实演练**：让旧进程就是不肯退，脚本自己救援 → `exe` 与 `_internal` 整包换掉 → 自动重启 → 写 `ok`，用户 `config.json` 逐字节没变。
  *The decisive one runs the script the way production does — without a console — which is exactly where the old script hung; a console-attached test could never have caught it. There is also a rehearsal against the actual released portable package: the old process never exits, the script rescues it, swaps `exe` + `_internal`, relaunches, writes `ok` — and the user's `config.json` is byte-for-byte unchanged.*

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
