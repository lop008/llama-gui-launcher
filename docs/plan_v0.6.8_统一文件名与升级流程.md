# v0.6.8 方案：统一可执行文件名 + 升级流程改造

> 状态：**已确认并实施（v0.6.8）**。实现细节以代码为准；本文保留为设计依据。
> 本版**不含**功能新增，全部是升级链路与命名的一致性改造。

---

## 一、要解决的三个问题

1. **升级后弹 `Security validation failure: failed to obtain executable path for parent proces!`**
   实测不是我们的文案（源码、7 张语言表、三个已发布 exe 全量搜索都指向 PyInstaller bootloader 自己的串表：
   `_PYI_PARENT_PROCESS_LEVEL` / `_MEI%08x` / `PYINSTALLER_STRICT_UNPACK_MODE` 就在旁边，
   且 `proces` 少一个 s 是 PyInstaller 上游的拼写错误）。
   触发条件：**单文件版是双进程**（bootloader 解压 → spawn 子进程），子进程启动时校验父进程可执行文件路径；
   我们的升级脚本是 `DETACHED_PROCESS` 的 `cmd /c xxx.bat`，脚本 `start "" "<新 exe>"` 正好踩在这条校验上。
   用户反馈「有时候可以，有时候不行」= 校验竞态，符合该机制。
2. **下载包落在 `%TEMP%`**（`src/ui/launcher_update_dialog.py:211`），与程序不在同一卷，
   替换时要**跨卷复制 47 MB**，还额外暴露给「磁盘满 / 清理软件删包 / 杀软扫 temp」三类故障。
3. **可执行文件名带架构与版本**（`LLama启动器-win-x64.exe`、`LLama启动器-win-x64-portable.exe`），
   每发一版名字都可能变，用户桌面快捷方式反复失效。

---

## 二、目标与非目标

**目标**

- 落地文件名**永久固定**为 `LLama-Launcher.exe`（x64 / arm64、单文件 / 便携都一样）。
- 下载包下到**程序同级目录**，替换过程**一次 copy 都没有**（全程同卷改名）。
- 旧文件收进**带时间戳的 `backup\` 目录**，保留最近 2 份，可回滚、看得懂。
- 升级完**不再自动重启**，改为「已完成，请手动打开」——从结构上消灭上面那个弹窗。
- 换名迁移那一次**明确交代**，并提供一键重建快捷方式。

**非目标**

- 不改 PyInstaller 的 onefile 模式（启动解压 47 MB 的固有代价仍在，已确认不动）。
- 不动 `_internal` 目录名（PyInstaller 6.x 硬编码在 exe 同级找依赖）。
- 不改 `config.json` / `logs/` / `stats.json` 的位置与格式。

---

## 三、四项已确认的决定

| # | 决定 |
|---|---|
| 1 | 备份目录用 `backup\2026-12-05-v0.6.7\` 这种**带时间戳+版本**的形态，只留最近 2 份 |
| 2 | 可执行文件统一命名 `LLama-Launcher.exe`，下发文件各自对应 |
| 3 | 下载包下到程序同级目录；旁边写不了才退回 `%TEMP%`（保留现有兜底） |
| 4 | 升级完**不自动重启**，脚本只换文件 + 写结果，界面提示手动打开 |

---

## 四、新的下发形态（Release 资产）

单文件版**必须进 zip**，否则下载下来的文件名就是资产名，快捷方式照样断。

| 资产（下载文件名） | 解压后内容 |
|---|---|
| `LLama-Launcher-v0.6.8-win-x64.zip` | `LLama-Launcher.exe`（单文件版） |
| `LLama-Launcher-v0.6.8-win-x64-portable.zip` | `LLama-Launcher.exe` + `_internal\` |
| `LLama-Launcher-v0.6.8-win-arm64.zip` | `LLama-Launcher.exe` |
| `LLama-Launcher-v0.6.8-win-arm64-portable.zip` | `LLama-Launcher.exe` + `_internal\` |
| `Arm64.bat` | 不变（但要能认新文件名，见六） |

仍是 5 个资产。资产名保留版本号（可追溯），**落地名固定**（快捷方式永不断）。
代价：单文件版从「下载即双击」变成「解压一次」，文档需如实说明。

---

## 五、代码改动清单（含锚点）

### A. 打包配置

- 4 个 spec：`LLama启动器-win-x64.spec`、`LLama启动器-win-x64-portable.spec`、两个 arm64 spec
  的 `EXE(...)` / `COLLECT(name=...)` 输出名统一为 `LLama-Launcher`（portable 目录名同步）。
- 注意 spec 里现在是**中文 name**（`name='LLama启动器-win-x64-portable'`），改名要连 COLLECT 一起。

### B. CI `.github/workflows/build-arm64.yml`

- 第 94-95 行用通配找产物，**不改必然 CI 红**：
  - `Get-ChildItem -Path dist -Filter '*-win-arm64.exe'`
  - `Get-ChildItem -Path dist -Recurse -Filter '*-win-arm64-portable.exe'`
- 第 167 / 177 行的 `Copy-Item` / `Compress-Archive` 目标名同步（单文件也要压成 zip）。
- 第 91 起的「PE machine / FileVersion」检查按新文件名改写。

### C. `src/launcher_updater.py`

- `_asset_kind`（140-142）与 `pick_asset`（145-173）**必须重写**：现在靠扩展名区分
  `.exe` = 单文件、`.zip` = 便携；两个包都是 zip 后**必然选错**。
  改为按资产名判定：含 `portable` → 便携；不含 → 单文件；再按 `arch` 过滤。
- `extract_package`（297 附近）已「不照搬 zip 顶层目录名」，单文件 zip 复用同一条路径即可。
- `schedule_replace`（539-677）：
  - 新增 `target_exe` 参数（默认 = `LLama-Launcher.exe`），支持**旧名 → 新名**迁移：
    旧 exe `move` 进 `backup\<stamp-version>\`，新 exe `move` 到 `target_exe`（两次同卷改名）。
  - `restart=True` 的 `start "" "<current_exe>"`（634、664）**删除**，改为不启动，
    结果标记区分 `ok` / `ok_renamed`（后者触发换名说明弹窗）。
  - 备份从 `current_exe + ".bak"` / `_internal.old` 改为 `backup\<stamp-version>\`；
    开头清理逻辑保留（残留待清理不影响安装）。
  - 保留 `backup\` 最近 2 份，第 3 次删除最旧一份。

### D. `src/ui/launcher_update_dialog.py`

- 第 211 行下载目标：`tempfile.gettempdir()` → `stage_dir_for(sys.executable)`（同级 `.launcher_update_stage\`），
  失败回退 TEMP；`disk_space_ok`（`launcher_updater.py:176`）的探测盘同步改为**目标卷优先**。
- 完成态文案：`ok` → 「升级完成，请重新打开 LLama-Launcher.exe」；
  `ok_renamed` → 额外说明「程序已改名，旧版本已备份到 `backup\…`，请重新固定桌面快捷方式」+ **一键创建快捷方式**按钮。

### E. `Arm64.bat`

- 查找顺序第 1 条 `LLama*arm64*.exe` **匹配不到 `LLama-Launcher.exe`**，要改成
  先找 `LLama-Launcher.exe`，再兼容旧名 `LLama*arm64*.exe` / `*arm64-portable*` 目录。
- 该文件是发布资产，需重新出一版。

### F. 文档

- `README.md` / `README.zh-CN.md` 下载表 4 行、`参数说明.md`（在 `datas` 里，改文档必须重打包）、
  `CHANGELOG.md`、`RELEASE_NOTES.md`、Release 正文，全部同步新文件名与「解压一次」的说法。
- 新增语言表条目（换名说明、请手动打开、创建快捷方式、备份位置提示等），
  跑 `python _i18n_validate.py src\locales\en.py` 保证 7 张表**条目数一致、缺失 0、多余 0**。

---

## 六、迁移矩阵（谁升上来会看到什么）

| 现有形态 | 升级后 | 影响 |
|---|---|---|
| 旧单文件 `LLama启动器-win-x64.exe` | 新 `LLama-Launcher.exe`，旧的进 `backup\` | **快捷方式断一次**，弹窗交代 + 一键重建 |
| 旧便携目录（exe 名为旧名） | 同上，`_internal` 整包替换 | 快捷方式断一次 |
| 新装（本版起） | 名字固定 | 以后**永不再断** |
| arm64 | 同上，`Arm64.bat` 两条都认 | 无感 |
| 用户自建 `.bat` / 计划任务 / 杀软白名单按旧名 | 会失效 | Release 正文 + 弹窗必须写明 |

---

## 七、替换流程（改造后）

```
下载 → <程序同级>\.launcher_update_stage\LLama-Launcher-<tag>-new.zip
校验 sha256 → 解压到同目录
退出程序（写 exited 标记）
cmd 脚本（纯 ASCII / 无控制台）：
  等退出标记（等不到就 taskkill 救援一次）
  mkdir backup\<日期>-<旧版本>\
  move 旧 exe      → backup\<日期>-<旧版本>\      ← 同卷改名
  move 旧 _internal → backup\<日期>-<旧版本>\     ← 同卷改名（便携版，活体探针）
  move 新 _internal → 程序目录\_internal          ← 同卷改名
  move 新 exe      → 程序目录\LLama-Launcher.exe   ← 同卷改名
  写结果标记 ok / ok_renamed
  打扫：删超额的 backup、删暂存目录（被打断也不影响安装）
  （不再 start 新进程）
下次启动读标记 → 按语言弹「升级完成，请手动打开」/「已改名」说明
任何一步失败 → 反向改名回滚，保留原始失败码
```

全程 **0 次文件复制**，只有目录/文件改名。

---

## 八、验收与测试

`_test_selfupdate.py` 现有 130 条要跟着改，并**新增**这些用例：

1. 旧名 → 新名迁移：旧文件出现在 `backup\<stamp>\`，新文件 `LLama-Launcher.exe` 可执行、版本正确。
2. `backup\` 保留 2 份：第 3 次升级删除最旧一份。
3. 同级目录不可写（模拟 Program Files）→ 回退 TEMP，且跨卷路径仍能完成替换。
4. 脚本里**不再出现 `start`**，结果标记为 `ok` / `ok_renamed` 两种。
5. `pick_asset` 在「5 个资产全是 zip」的场景下，单文件安装选到非 portable、便携安装选到 portable。
6. `Arm64.bat` 在新名与旧名两种目录里都能找到程序。
7. CI 的 arm64 产物通配与检查在新命名下跑通（必须真实触发一次 tag 构建验证）。
8. 全量回归 `_test_all.py` 20 套件 + `_probe_reflow.py` 18 条不退化。

**真实演练**（发布前必做，与 v0.6.6 同规格）：拿真正打好的便携包跑一遍「旧进程不退 → 救援 → 换名 →
备份 → 手动打开」，并确认用户 `config.json` 逐字节不变。

---

## 九、风险

| 风险 | 缓解 |
|---|---|
| CI 通配没跟上导致 arm64 构建失败 | 列入必做验证项 7，先发测试 tag 验证 |
| `pick_asset` 选错包（全 zip 后歧义） | 列入必做验证项 5，按名判定而非扩展名 |
| 老用户找不到程序（以为升级把程序删了） | `backup\` 保留 + 弹窗写明位置 + 一键重建快捷方式 |
| 同名冲突：目录里已有别人放的 `LLama-Launcher.exe` | 迁移前探测，冲突则保留旧名并如实报错，不覆盖 |
| `backup\` 占盘（47 MB / 109 MB 每份） | 只留 2 份；`backup\` 加入清理白名单说明 |

---

## 十、发布影响

- 版本号 → `0.6.8`；资产 5 个，其中 **4 个改为 zip**（用户侧文件名变化需在正文显著说明）。
- `Arm64.bat` 重出。
- 本版是**破坏性命名变更**，Release 正文要点第 1 条就必须写「程序改名为 `LLama-Launcher.exe`」。

---

## 十一、实施顺序

1. 4 个 spec + CI 改名 → 本地出 x64 两包，确认落地名都是 `LLama-Launcher.exe`
2. `pick_asset` / `extract_package` 改造 + 单测
3. `schedule_replace` 改造（同级下载、`backup\`、不自动重启、换名迁移）+ 单测
4. 对话框文案与「一键重建快捷方式」+ 7 张语言表对齐
5. `Arm64.bat` 改造
6. 全量回归 + 真实演练 → 文档 → `preflight` → 提交打 tag → CI 验证 arm64 → 上传 5 资产 → 读回校验

---

## 十二、已定的两件小事

1. **旧名兼容期：一个大版本**（v0.7.x 之前都认）。
   `Arm64.bat` 与迁移逻辑的查找顺序统一为：`LLama-Launcher.exe` → 旧名 `LLama*arm64*.exe` → 旧便携目录
   `*arm64-portable*`；写进代码注释并在 v0.8.0 的清理项里标死「到期删除」。
2. **「一键创建桌面快捷方式」只在迁移那一次出现**（`ok_renamed` 标记触发），不常驻「关于」页，界面不多东西。

> 至此方案定稿，**等确认后按「十一、实施顺序」动工**。
