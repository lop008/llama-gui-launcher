# LLama 万能启动器 v0.6.8 修复报告

本轮处理用户反馈 **3 条**，全部集中在「升级」这一条链路上：

1. 「升级完有时候会弹 `Security validation failure: failed to obtain executable path for parent proces!`，
   有时候又正常，到底怎么回事？」
2. 「每发一版程序名都变，桌面快捷方式过几天就打不开了。」
3. 「升级包为什么要下到 `%TEMP%`？C 盘紧张的时候还会失败。」

本版**不含功能新增**，全部是升级链路与命名的一致性改造。

当前状态：**已定版为 `0.6.8`（`src/__init__.py`）**。

验证口径：`_test_selfupdate.py` **147 条断言**通过 + `_test_all.py` 全 **20 套件**通过 +
`_i18n_validate.py` 校验 PASS（**1212** 条、缺失 0、多余 0）。

---

## ① `Security validation failure … parent proces!` 弹窗

- **症状**：单文件版升级完成后，新进程启动时偶尔弹出这个对话框；同一版本、同一台机器，有时又正常。
- **排查结论**：这句话**不是本项目的文案**。源码、7 张语言表、三个已发布 exe 全量搜索都没有它；
  反而在 exe 的字符串表里能定位到 `_PYI_PARENT_PROCESS_LEVEL`、`_MEI%08x`、
  `PYINSTALLER_STRICT_UNPACK_MODE` 就在旁边，且 `proces` 少一个 s 是 PyInstaller 上游的拼写错误。
  也就是说，弹窗来自 **PyInstaller bootloader 自己的父进程可执行文件校验**。
- **触发条件**：单文件版是**双进程**（bootloader 解压 → spawn 子进程），子进程启动时校验父进程的
  可执行文件路径。我们的升级脚本是 `DETACHED_PROCESS` 的 `cmd /c xxx.bat`，脚本里的
  `start "" "<新 exe>"` 正好踩在这条校验上；「有时行有时不行」就是校验竞态。
- **改法**（`src/launcher_updater.py`）：**升级脚本永不自动拉起新进程**。脚本只做三件事：
  等旧进程让位 → 换文件 → 写结果标记（`ok` / `ok_renamed`）。界面收到结果后提示
  「升级完成，请手动打开新版」。`restart` 参数保留但被忽略，避免旧调用方以为还能自动重启。
- **为什么不是去改 PyInstaller**：onefile 的双进程是它保证「单文件分发」的机制，改它等于换打包方式；
  而自动重启本来就不是升级的必要条件，去掉它成本最低、也最稳。

## ② 可执行文件名随版本变，快捷方式反复失效

- **症状**：`LLama启动器-win-x64.exe`、`LLama启动器-win-x64-portable.exe` 这类名字每次发版都可能变，
  用户桌面/开始菜单里的快捷方式过一阵就指向不存在的文件。
- **改法**：
  - 四个构建的落地名统一为 **`LLama-Launcher.exe`**（`name=` / `COLLECT(name=...)` 全部改掉），
    `OriginalFilename` / `InternalName` 同步。
  - 发布资产名保留版本与架构，方便追溯；但**四个包全部改为 `.zip`**，因为单文件版如果直接下发
    `.exe`，下载下来的文件名就是资产名，落地名又变了。解压后固定是 `LLama-Launcher.exe`。
  - 旧名字迁移：`schedule_replace(..., target_exe=...)` 在目标名与当前名不同时走「换名迁移」，
    旧文件（连同旧 `_internal`）移进 `backup\<YYYYMMDD-HHMMSS>-v<旧版本>\`，结果标记写 `ok_renamed`。
    原文件名是中文时，bat 里只能写成 8.3 短名（`LLAMA~1.EXE`），用户打开 `backup\` 会看不懂，
    所以非 ASCII 名字统一存成 `LLama-Launcher-old.exe`；版本信息由目录名交代。
  - 界面（`src/ui/menu_about.py`）对 `ok_renamed` 额外提示「这次是换名」，并提供**一次性**的
    「重建桌面快捷方式」按钮；普通升级不显示。
- **兼容窗口**：`Arm64.bat` 的查找顺序改为「固定名 → 固定便携目录 → 老 `LLama*arm64*.exe` →
  老 `*arm64-portable*` 目录 → 兜底」，旧名字至少保留一个主版本。

## ③ 下载落在 `%TEMP%`，跨卷复制 47 MB

- **症状**：安装包下到系统临时目录，与程序不在同一卷；替换时要跨卷复制整个包，C 盘紧张时直接失败，
  还额外暴露给「清理软件删临时文件 / 杀软扫 temp」。
- **改法**：
  - 下载目录改为**程序同级目录**（`launcher_update_dialog.py` 用 `stage_dir_for()`），旁边写不进去
    才退回 `%TEMP%`（保留原有兜底）。
  - 便携版解压到 `<stage>\new`，替换时仍是**同卷两次目录改名**，不复制 47 MB。
  - 暂存目录只在写结论**之后**才删；即使删不掉，最坏也只是留一个待清目录，不会把成功的安装报成失败。

## ④ 顺带修掉的三个隐患

- **`pick_asset` 按扩展名判形态已经失效**。两类包现在都是 `.zip`，旧逻辑会把单文件包塞给便携版用户
  （`_internal` 旁边多出一个 47 MB 的 exe，启动还慢）。改为按名字里的 `portable` 分流；
  v0.6.7 及更早的裸 `.exe` 仍识别。`_test_selfupdate.py` 第 2 节专门钉死这条。
- **备份清理不能由 bat 做**。按时间排序要解析 `dir` 输出，正是这次改造要避开的东西；改到
  Python 侧下次启动时 `prune_backups()` 做，只留最近 2 份，删不掉就下次再清。
- **结论先落盘、打扫靠后**。以前实测遇到过「文件全换好了，脚本却在打扫前被打断」，标记停在
  `pending`，用户明明升级成功却被告知「正在升级」。现在新 exe 与 `_internal` 一到位就写结果，
  删暂存目录排在后面，并用结构门禁把顺序钉死。

---

## 版本一致性与发布物料

- `src/__init__.py` → `0.6.8`；打包产物 `VersionInfo` 实测 `FileVersion=0.6.8`、`ProductVersion=0.6.8`。
- 三重校验：`_pyz_check.py` + `_pyz_content_check.py` + 便携包内含 `_internal\参数说明.md`。
- 语言表：7 张各 **1212 条、缺失 0、多余 0**（`_i18n_validate.py` PASS）。
- 文档同步：`CHANGELOG.md` / `RELEASE_NOTES.md` / `README.md` / `README.zh-CN.md` / `参数说明.md`
  新增 0.6.8 条目与下载表；`docs/release_body_v0.6.8.md` 用于 Release 正文。
- 封面 `docs/cover-v0.6.8.png`：品牌打头、要点若干、无下载链接。
- 脱敏：跟踪树扫描不出现本机绝对路径 / 内网地址；示例值除外。
