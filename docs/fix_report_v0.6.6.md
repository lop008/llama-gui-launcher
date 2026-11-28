# LLama 万能启动器 v0.6.6 修复报告

本轮处理用户提的 **1 条**（自升级不可用），拆成两个根因 + 一处资源问题；没有夹带任何其他功能改动。
当前状态：**已定版为 `0.6.6`（`src/__init__.py`）并发布 Release**（5 个资产：x64 / arm64 各单文件+便携 + `Arm64.bat`）。

验证口径：`_test_all.py` 全 20 套件通过 + `_test_selfupdate.py` **80/80**（本轮新增 19 条断言）+ 七张语言表「缺失 0 · 多余 0 · 校验 PASS」+ 四个安装包逐一开箱验包。

---

## ① 点了「立即升级」程序没退出，只是缩进右下角托盘

- **诉求**：「目前测试自更新升级不能正确操作。自我不能退出，反而进了右下角的系统托盘。」
- **根因**：`src/ui/launcher_update_dialog.py` 收尾只调了 `QApplication.instance().quit()`。这个对话框是
  `src/ui/menu_about.py` 用 `.exec()` 打开的**模态**对话框，`quit()` 只退**最内层**那一圈事件循环（对话框自己的），
  主窗口与进程都还在；而它的 `closeEvent`（`src/main_window.py:651`）在 `minimize_to_tray`（默认开）下是
  「隐藏到托盘 + `event.ignore()`」——**全项目只有这一处升级出口绕过了 `quit_app()`**，
  菜单退出、托盘右键退出、悬浮小窗退出走的都是 `quit_app()`（它会先置 `_quitting` 标记再退）。
  进程不散 → `Launcher.exe` 一直被自己占用 → 替换脚本没法开工。
- **改法**：新增 `_quit_for_update()`：① 先 `mw.server.stop()` 静默停 llama-server；② 再 `mw.quit_app()`。
  - 为什么要先停服务：除了腾显存、解锁 `llama-server.exe`，更关键的是主窗口 `closeEvent` 在服务运行中会弹
    「退出时是否停止服务？」的**模态提问**（还有 Cancel 分支）。升级场景下没人在屏幕前点它，一卡就是几十秒，
    等于把一个已经修好的退出重新变回「等不到退出」。
  - 为什么不改 `closeEvent`：托盘最小化是有意的产品行为（用户按 X 就是想要它继续跑服务），
    为了升级去改它会伤到正常用法；正确做法是让升级走既有的正式退出口。
  - 兜底：找不到主窗口时退回 `quit()` + `reject()`，由脚本侧的救援逻辑接住。
- **验证**：`_test_selfupdate.py` 第 12 节真跑界面（offscreen 起 MainWindow + 对话框）——
  调 `_quit_for_update()` 后断言 `win._quitting is True`、`not win.isVisible()`、悬浮小窗一并收掉；
  老写法在这里必定 FAIL（`_quitting` 仍是 False、窗口只是 hide）。

## ② 「出现的终端没有执行任何操作」

- **诉求**：「出现的终端管理没有执行任何操作。」
- **根因**：`src/launcher_updater.py::_wait_for_exit()` 生成的 bat 等待段是
  `tasklist` 每秒轮询一次、连轮 40 次；**预算耗尽后照样 `goto go` 往下走**，去 `move` 正被占用的 exe，
  只会拿到一个含糊的 `fail_locked`。叠加上①（进程永远不退），现象就是脚本开在那儿 40 秒什么也不做。
- **改法**：改成 **8 次 × 2 秒低频轮询 → 救援 `taskkill /pid <pid> /t /f` 一次 → 还活着就写新标记
  `fail_alive` 并 `goto end`**。
  - 关键取舍：**等不到退出时绝不去动文件**。半替换（旧 exe 已成 `.bak`、新文件没搬进来）比不替换危险得多，
    这也是 v0.6.5 那一轮「杀毒隔离新 exe 导致软件打不开」教训的同一类边界。
  - 为什么敢 `taskkill`：走到这一步时配置已存盘、服务已停、下载已验货，强杀只剩「没走完 Qt 析构」，
    可接受；而且它是**唯一能让升级在这种死局里仍然成功**的动作。
  - `pending` 提到等待**之前**写（等待期间再开实例会看到「正在升级」提示），`ok` 提到 `start` **之前**写
    （否则新版启动瞬间读到 `pending`，会白报一句「还在等程序退出」）。
  - `tasklist` 匹配串改成 `" <pid> "`（`/nh` 各列之间都是空格），比裸 PID 更不容易误命中别的进程。
- **验证**：`_test_selfupdate.py` 第 8b 节（新增 13 条，**真的把替换脚本对着活进程跑**）：
  结构门禁「`:go` 之前不允许出现 `move /y`」「不再有 `GEQ 40`」「`pending` 在 `:wait` 之前」；
  真跑 A：起一个真活着的子进程当「没退干净的启动器」→ 救援后结果标记 `ok`、文件确实换掉、无僵尸、耗时 <20s；
  真跑 B：便携目录（`exe` + `_internal`）+ 进程不退 → 救援后 exe 与 `_internal` **都**换掉、用户 `config.json` 一字不动；
  真跑 C：pid 已退出 → 约 1 秒放行（不等满）。

## ③ 减少系统资源占用

- **诉求**：「减少系统资源的占用。」
- **根因/改法**：① 的等待段原来一次升级派生约 **80** 个进程（`tasklist` + `find` 各 40 次），
  现在最多约 **10** 个且顺利时只 2 个；② 全部子调用重定向（`>nul 2>nul`）+ 脚本以 `DETACHED_PROCESS` 启动，
  升级全程**不会出现任何控制台窗口**；③ `closeEvent` 在真正退出时停掉监控 1 秒节拍与用量统计定时器
  （既有行为，本轮确认在升级路径上也生效）；④ 升级前停服务顺带把 llama-server 的显存/CPU 一并释放。
- **验证**：8b 节断言「轮询低频」「耗时 <20s」；「顺利时不浪费时间」；`_test_all.py` 的 `residual` 套件
  （残留进程 / 显存释放）照常通过。

## 顺手发现但本轮**没**改的（按用户要求只盯自升级）

- `src/llama_updater.py:574-576`（更新 llama.cpp 的那个脚本）有**同类且更糟**的等待写法：
  `tasklist | find` → 还活着就睡 2 秒继续等，**没有次数上限、没有失败标记**。实际被「先停服务」兜住所以
  很少暴露，但真卡住时会永久空转。已在待办里，下一轮和「Agent 自动连接」那批一起收。
- 没有做「升级进行中禁止再开一个实例」的硬拦截：现在只在下次启动时按标记提示一句。原因是 `read_last_result()`
  读一次即清，硬拦会和新实例启动时序打架，风险大于收益。

## 发版物料与验包记录

- 版本号：`src/__init__.py` → `0.6.6`（唯一版本源）。
- 语言表：新增 1 条 `fail_alive` 说明，7 张表各 **1200 条 · 缺失 0 · 多余 0 · errors 0**。
- 测试：`_test_selfupdate.py` 80/80；`_test_all.py` 20 套件全通过；`_test_arm_bat.py` / `_test_bat_eol.py` OK。
- 四个安装包验包（每个都过）：PE 头（x64 `0x8664` / arm64 `0xAA64`）→ Windows 版本资源 `0.6.6` →
  PYZ 内嵌 7 张语言表 → **包内代码就是修好的那份**（`fail_alive` / `:rescue` / `taskkill /pid` 命中，
  旧写法 `GEQ 40` 与错误标志名已消失；对话框含 `_quit_for_update` / `_main_window`）→
  便携 zip 解压顶层无多余目录、**无 `logs` / `config.json` / `stats.json` 残留**（x64 215 文件 / arm64 210 文件）。
- 冒烟：便携版 x64 以 `language=en` 起 16 秒，窗口标题 `LLama 启动器 v0.6.6`；结束后临时 config 与日志已删。
- 截图 2 张（棕色主题）：`main.png` 本机绝对路径已全部换成示例值（`D:\llama.cpp\...`），局域网地址为示例
  `192.168.1.100`；`selfupdate.png` 为自升级对话框，图中「当前版本 / 安装形态」是演示值、Release 数据取自真实 GitHub，
  已在 `docs/screenshots/README.txt` 与正文注明。
- 发布：Release 标题逐字 `LLama 万能启动器 v0.6.6`，`draft=false` / `prerelease=false`，5 个资产全部 HTTP 201，
  `releases/latest` 指向 `v0.6.6`；正文无本机路径、无旧版本号残留。

## 给用户的话

**正在用 v0.6.5 的必须手动下载覆盖**——坏的正是自带升级，它没法自己升级自己。
从 v0.6.6 起自升级恢复正常：单文件版只换 exe，便携版连 `_internal` 一起换，`config.json` / `logs/` / `stats.json` 不动。
