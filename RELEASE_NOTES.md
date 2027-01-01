# LLama 启动器 发布说明 / Release Notes

> 最新版本 / Latest release: **v0.8.2** · 发布日期 / Released: 2027-01-01

---

# LLama 启动器 v0.8.2 发布说明 / Release Notes

> 本版对齐 **llama.cpp v1.3.0**，把新增服务端参数接入界面、配置、命令拼装、BAT 校验与导入、命令解释、Agent 调参白名单和 7 张语言表。默认全部不传新参数，旧版 `llama-server` 会自动跳过不认识的新参数；另外高级参数区改为纵向滚动，避免新增行在窗口高度受限时与下方标签区重叠。

## English (v0.8.2)

- **BF16 activations** — `--act-type f32|bf16` selector; default not sent (f32), older engines skip it safely.
- **Persistent disk prompt cache** — `--cache-disk DIR` (`-cdisk`), `--cache-disk-max-size N`, `--cache-disk-min-tokens N`, plus prerequisite `--cache-ram N` (`-cram`).
- **Unified-KV preemption** — `--kv-unified-preempt` / `--no-kv-unified-preempt` selector.
- **Tool-choice prompt hints** — `--prompt-hints on|off` selector.
- **MoE cache CPU share** — `--moe-cache-cpu-share 0~1` in the MoE generation row.
- **Alias support** — `-ctxcp` and `--swa-checkpoints` recognized as aliases of `--ctx-checkpoints` in BAT import and command explanation.
- **UI** — advanced parameters are scrollable when the window is height-constrained; no existing controls or options were removed.
- **Verification** — `tests/test_v080_agent.py`: 148/148 passed; `tests/test_v082_params.py`: 63/63 passed.

## 中文

- **BF16 激活**：新增 `--act-type f32|bf16` 下拉；默认不传（f32），旧引擎自动跳过。
- **持久化磁盘提示词缓存**：新增 `--cache-disk DIR`（`-cdisk`）、`--cache-disk-max-size N`、`--cache-disk-min-tokens N`，以及前置项 `--cache-ram N`（`-cram`）。
- **统一 KV 满时抢占**：新增 `--kv-unified-preempt` / `--no-kv-unified-preempt` 选择。
- **工具选择提示**：新增 `--prompt-hints on|off` 选择。
- **MoE 缓存 CPU 计算占比**：生成参数区 MoE 行新增 `--moe-cache-cpu-share 0~1`。
- **别名支持**：`-ctxcp`、`--swa-checkpoints` 识别为 `--ctx-checkpoints` 的别名，用于 BAT 导入和命令解释。
- **界面**：高级参数区改为纵向滚动，窗口高度受限时不再与下方标签区重叠；未删除任何已有控件或选项。
- **验证**：`tests/test_v080_agent.py` 148/148 通过；`tests/test_v082_params.py` 63/63 通过。

---

# LLama 启动器 v0.8.0 发布说明 / Release Notes

> 本版已打包发布 Windows x64 两个 zip（单文件版 + 便携版）。核心是**内置小 Agent 能力**：右上角 **AI 对话**小窗（点击打开 / 再点隐藏）、Agent 工具页左侧面板、**启动文件修改建议（只读）**、工具检测高亮 / 立即打开、默认 Agent 工具、系统自定义升级（隐藏主窗体 + 进度小窗）、启动文件 **AI 分析**（自主分析 + 本机模型分析，单窗口报告 + 底部合理性体检合并）。以上能力均需服务运行后可用。详见 `docs/new_features_v0.8.0.md` 与 `docs/fix_report_v0.8.0.md`。

## English (v0.8.0)

- **AI Chat** at the top-right `AI Chat` button (click to open / click again to hide): role-separated paragraphs, "Thinking…" feedback, local-only multi-turn chat with current model context. It only advises; "Hand to Agent…" jumps to the read-only startup suggestions dialog.
- **Agent Tools left panel**: Startup file suggestions, System custom upgrade, AI analyze launch file, readiness label, Open now, and default Agent tool selector.
- **Startup file suggestions (read-only)**: `AgentFileSuggestDialog` picks a `.bat/.cmd/.ps1/.sh` startup script, asks the local model for structured advice (`【总体判断】/【修改建议】/【可选优化】/【注意事项】`), and shows it read-only with copy. It never writes, edits, or backs up files; OpenCode launch uses `OPENCODE_CONFIG_CONTENT` in memory. Sample config still shipped as `agent_config.example.json`.
- **Tool readiness & default tool**: checks file exists, non-empty, executable extension; highlights passed rows in green; persists the default tool in `config.json` as `agent_default_tool`; the bottom Open Agent Tool button prefers it.
- **System custom upgrade**: hides the main window behind a top-most progress mini window; asks the local model for a settings patch, validates whitelist / ranges / `ctx ≤ ctx_train` / `ubatch ≤ batch` / VRAM budget before applying; frozen keys such as `host/port/api_key/extra_args/chat_template` are never accepted from the model; falls back to safe local rules if the model fails; takes effect after restarting the service.
- **AI analyze launch file**: hidden main window + progress mini window; waits for `/health == 200` before asking the local model; fixed prompt returns verdict, parameter details, problems, suggestions, uncertainties; results open in a single `AIAnalysisDialog` with verdict badge and the sanity-check table merged at the bottom (no line-by-line parser tab); output limit 4096 tokens; falls back to the self-analysis report if the model fails.
- **Reasoning-model empty-reply fix**: per-request thinking disabled and `reasoning_content` fallback.
- **Service gating**: all new actions are disabled while the service is not running; stopping the service hides the mini window and resets the toggle.
- **Verification**: 148/148 dedicated tests passed (`tests/test_v080_agent.py`).

## 中文

- **AI 对话**：右上角 `AI 对话` 按键点击打开 / 再点隐藏；多轮对话按角色分段换行、显示“正在思考…”，自动附带当前模型 / 上下文 / GPU 层数 / KV 缓存 / 槽位 / 微批；只与本机 `llama-server` 通信，只给建议不直接改文件；可一键转到「启动文件修改建议」。
- **Agent 工具页左侧面板**：启动文件修改建议、系统自定义升级、AI 分析启动文件、工具可启动性检测标签、立即打开、底部默认 Agent 工具。
- **启动文件修改建议（只读）**：`AgentFileSuggestDialog` 选择 `.bat/.cmd/.ps1/.sh` 启动脚本，本机模型输出 `【总体判断】/【修改建议】/【可选优化】/【注意事项】`，只读展示并可复制；**不写盘、不改文件、不生成备份**；打开 OpenCode 继续用内存 `OPENCODE_CONFIG_CONTENT`，不改本地配置；仍附带 `agent_config.example.json` 样例。
- **工具检测与默认工具**：检测文件存在、非空、扩展名合法；通过项绿色高亮并启用「立即打开」；默认工具写入 `config.json` 的 `agent_default_tool`，底部按钮优先按默认值打开。
- **系统自定义升级**：隐藏主窗体 + 置顶进度小窗；本机模型给出参数补丁，经白名单、范围、`ctx ≤ ctx_train`、`ubatch ≤ batch`、显存预算校验后应用；`host/port/api_key/extra_args/chat_template` 等冻结项永不接受模型修改；模型失败用本地安全规则兜底；重启服务后生效。
- **AI 分析启动文件**：隐藏主窗体 + 进度小窗，先等 `/health == 200` 再请求本机模型；固化五段输出 `【结论】/【参数详解】/【发现的问题】/【修改建议】/【不确定项】`；单窗口 `AIAnalysisDialog` 展示结论徽标与分段报告，**合理性体检合并在同一窗口底部**，移除逐行解析页；输出上限 4096 token；模型失败仍展示自主分析报告。
- **推理模型空回复修复**：请求级关闭深度思考（`reasoning_effort=none` + `enable_thinking=false`），`content` 为空时回退 `reasoning_content`。
- **服务门控**：服务未运行时相关按钮与菜单动作全部禁用，服务停止时小窗自动隐藏并复位。
- **验证**：专项测试 `tests/test_v080_agent.py` **148/148 通过**。

---

# LLama 启动器 v0.7.5 发布说明 / Release Notes

> 🧩 **全面对齐 llama.cpp v1.2.0 / 最新 nightly**：取消勾选 Jinja 与连续批处理现在真正生效；
> 🗂️ **加载模式六档下拉**（含 `dio`）、思考强度原生化、MoE 缓存自动适配 / host 缓存层、上下文检查点等新参数全部进界面 / 配置 / bat 导入 / 八国语言。
> 🚚 **更新器**解析 `nightly-tag.txt` 指针并列出 `cudart-*.zip` 运行库；**监控**修复 `/slots` 嵌套 `n_decoded`；**BAT 校验**修正 `-rea` 并补全白名单。
> 合并未单独发布的 v0.7.1（下载页 / 更新页偏好落盘）。本版已打包发布 Windows x64 两个 zip（单文件版 + 便携版）。

## English

### Highlights

- **Jinja & continuous-batching opt-out now work** — both are on by default in llama.cpp;
  unchecking now emits `--no-jinja` / `--no-cont-batching`, and Jinja defaults to on.
- **Load-mode dropdown (`-lm` / `--load-mode`)** — replaces the old mlock / disable-mmap
  checkboxes with default / auto / none / mmap / mlock / mmap+mlock / dio. Old engines get
  the legacy flag translation; old configs migrate automatically.
- **New llama.cpp flags** — native `--reasoning-effort` (old engines fall back to
  `--chat-template-kwargs`), `--no-chat-input-special`, `--no-webui`, `--tools all` (with a
  safety warning), `--ctx-checkpoints`, `--cache-reuse`, `--kv-unified` / `--no-kv-unified`,
  `--slot-prompt-similarity`, `--no-mmproj-offload`, `--n-cpu-ffn`, `--override-tensor`,
  `--moe-cache-fit`, `--moe-cache-host-mib`.
- **KV `f8_e4m3`** — added to KV type choices and the VRAM estimator (also fills in
  `q5_0` / `q5_1` and corrects `q4_1`).
- **Updater** — parses the `nightly-tag.txt` pointer of binary-less stable releases and
  links to the matching nightly build; lists `cudart-*.zip` as an optional installable runtime.
- **Fixes** — `/slots` real-time speed reads nested `next_token[].n_decoded`; BAT import and
  validator are aligned (including the `-rea` → reasoning-mode fix); 106 keys added per
  locale table with zero missing keys. v0.7.1 preference persistence is folded in.

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.7.5-win-x64.zip` | Single-file build (x64) — extract and run `LLama-Launcher.exe` |
| `LLama-Launcher-v0.7.5-win-x64-portable.zip` | Portable build (x64) — extract and run |

> Since v0.7.0, releases ship x64 only by default; ARM64 packages / `Arm64.bat` are separate.

## 中文

### 更新要点

- **Jinja / 连续批处理取消勾选真正生效**：llama.cpp 两者默认开启；取消勾选会下发
  `--no-jinja` / `--no-cont-batching`；Jinja 默认值改为开启。
- **加载模式下拉（`-lm` / `--load-mode`）**：旧 mlock / 禁用 mmap 两复选框合并为默认 /
  auto / none / mmap / mlock / mmap+mlock / dio 六档；旧引擎自动翻译旧写法，旧配置自动迁移。
- **对齐新参数**：`--reasoning-effort`（新引擎原生化，旧引擎回退 `--chat-template-kwargs`）、
  `--no-chat-input-special`、`--no-webui`、`--tools all`（带安全提示）、`--ctx-checkpoints`、
  `--cache-reuse`、`--kv-unified/--no-kv-unified`、`--slot-prompt-similarity`、
  `--no-mmproj-offload`、`--n-cpu-ffn`、`--override-tensor`、`--moe-cache-fit`、`--moe-cache-host-mib`。
- **KV 新增 `f8_e4m3`**：进入 KV 类型下拉与显存估算；估算表补齐 `q5_0/q5_1` 并修正 `q4_1`。
- **更新器**：稳定版 Release 解析 `nightly-tag.txt` 指针并引导前往对应 nightly 构建；
  `cudart-*.zip` 列为「运行库（可选）」可下载可安装。
- **修复**：`/slots` 实时速度读取 `next_token` 内嵌 `n_decoded`；BAT 导入 / 校验对齐新参数
  （修正 `-rea` 映射并补全白名单）；七张语言表各补齐 106 条 key，缺失 0。并入 v0.7.1 偏好落盘。

### 下载

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.7.5-win-x64.zip` | 单文件版（x64），解压后双击 `LLama-Launcher.exe` |
| `LLama-Launcher-v0.7.5-win-x64-portable.zip` | 便携版（x64），解压即用 |

> 自 v0.7.0 起默认只发 x64 两个包；ARM64 包与 `Arm64.bat` 按需另发。

---

# LLama 启动器 v0.7.0 发布说明 / Release Notes

> 📊 **状态统计面板**：广告位变成实时监控面板——横排豆腐块 + 迷你曲线 + 五色状态点，
> 30 秒与广告自动轮换，采样永不停止。
> 🧩 **自定义对话模板 + 附加参数兜底框**：模板缺失/损坏救急；一个框覆盖界面未收录的全部参数。
> 🚚 **MoE 专家卸载移入生成参数**、微批下移一行；Qwen4-35B-A3B 全链实测、39 个参数零冲突。

## English

### Highlights

- **Custom chat template (`--chat-template`)** — a multi-line box in the advanced parameters that
  overrides the model's built-in Jinja template when the model ships without one or its template is
  broken. On `.bat` export the template is written next to the batch as
  `<alias>_chat_template.jinja` and referenced with `--chat-template-file`; importing such a `.bat`
  restores it into the box.
- **Custom extra-arguments fallback box** — one box for every llama.cpp flag the interface does not
  cover yet, appended verbatim to the launch command and included in preview / bat export / bat
  import. Unbalanced quotes make the whole box be ignored rather than sending half a token.
- **Status stats panel (ad-slot rework)** — horizontal tiles (speed / GPU / memory / temperature)
  with mini sparklines and a five-colour status dot (green = OK, blue = running, orange = strained,
  red = critical, purple = error). Speed tile: current output, session output total, current input,
  session input total (totals start at server start, clear at stop). Temperature tile: two curves
  (green = CPU, blue = GPU) on a shared scale, both readings on one line (`GPU: 42°, CPU: 38°`).
  Left-edge icon button toggles ad ⇄ stats; auto-rotate every 30 s; sampling never pauses while
  the ad shows.
- **MoE expert offload moved into the generation-parameters group**, beside the VRAM budget it
  depends on; micro-batch (`-ub`) moved down one row. The generation-parameters group is now a
  collapsible box (same toggle as the other groups), expanded by default.

### Improvements

- **Qwen4 verified end to end on a real Qwen4-35B-A3B** — `qwen4exp` arch, embedded MTP (one nextn
  layer), external MTP-head pairing, engine `draft-mtp` and thinking controls all light up.
- **Every emitted flag cross-checked against llama.cpp build 12977** — 39 flags, zero conflicts.
- **Locale tables synced to 1237 keys** in all seven languages (two drift fixes caught by the
  release validator).

### Fixes

- **Status panel freeze** — a missing reference killed the sampling thread and froze the panel on
  "—"; the reference is stored and the thread is exception-proof now.
- **No orphan template files** when a bat export is cancelled: the save path is asked before the
  sidecar template is generated.

## 中文

### 重点

- **自定义对话模板（`--chat-template`）**：高级参数多行文本框，模型没带模板或模板坏了时整段覆盖；
  导出 `.bat` 时模板写成 bat 同目录的随附 `<别名>_chat_template.jinja` 并以 `--chat-template-file`
  引用（cmd.exe 承载不了内联多行模板）；导入这种 `.bat` 能还原回文本框。
- **自定义附加参数兜底框**：界面还没收录的 llama.cpp 参数都写这里，按 shell 规则拆分后原样追加到
  启动命令末尾，纳入命令预览 / 导出 bat / 导入回显；引号不配对整段忽略，不传半截参数。
- **状态统计面板（广告位改造）**：横排豆腐块（速度 / GPU / 内存 / 温度）+ 迷你曲线 + 五色状态点
  （绿=有效 蓝=运行 橙=紧张 红=危机 紫=报错）。速度块四行表：当前输出 / 本次输出总量 / 当前输入 /
  本次输入总量——总量模型打开起算、停止清零；温度块双曲线（绿=CPU 蓝=GPU）共用刻度、第二行一行写
  「GPU: x°, CPU: y°」。左缘小图标按钮切换广告 ⇄ 统计，30 秒自动轮换，广告期间采样不停。
- **MoE 专家卸载移入「生成参数」**，与它依赖的显存预算同区；微批（-ub）下移一行让位；生成参数组
  改为可折叠盒（与其它分组同款折叠交互），默认展开。

### 改进

- **Qwen4-35B-A3B 全链实测**：架构 `qwen4exp`、内嵌 MTP（1 层 nextn）、外部 mtp 头配套、引擎认
  `draft-mtp`、思考控件开放，全绿；MoE 专家数供卸载 advisor 使用。
- **全部下发参数与 llama.cpp build 12977 比对**：39 个 flag 零冲突。
- **七张语言表同步到 1237 键**（发版校验器抓出并修掉两处漂移）。

### 修复

- **状态统计面板冻结**：采样线程因漏存引用死掉、面板永远停「—」；引用已补存、线程加保险。
- **导出 bat 取消不再留孤儿模板文件**：先问保存路径，再生成内容与随附模板。

## 下载 / Downloads

| 资产 | 说明 |
|------|------|
| `LLama-Launcher-v0.7.0-win-x64.zip` | 单文件版（x64），解压后双击 LLama-Launcher.exe |
| `LLama-Launcher-v0.7.0-win-x64-portable.zip` | 便携版（x64），解压即用 |

> 自 v0.7.0 起默认只发 x64 两个包；ARM64 包与 `Arm64.bat` 按需另发（本版未发）。

---

# LLama 启动器 v0.6.8 发布说明 / Release Notes

> 🏷️ **程序名固定成 `LLama-Launcher.exe`**：以后不管哪个版本、哪种架构，落地文件名都不再变，桌面快捷方式不会失效。
> 🔁 **升级完不再自动重启**：脚本换完文件就退出，由你手动打开新版——那个时灵时不灵的
> `Security validation failure … parent proces!` 弹窗从结构上被移除。
> 📦 **旧版本自动收进 `backup\`**：带时间戳，只留最近两份，想回滚看得懂也找得到。

## English

### Highlights

- **One fixed executable name: `LLama-Launcher.exe`.** Single-file and portable, x64 and arm64 all
  land under the same name. Release assets still carry the version and architecture in their
  **download** names, but every package is now a `.zip`, so the file on disk is stable and desktop
  shortcuts survive upgrades.
- **The old name is migrated once, visibly.** If you update from `LLama启动器-win-x64.exe` or any
  older build, the previous files move to `backup\<date>-v<old version>\` and the new build takes the
  fixed name. The app tells you a rename happened and offers a one-click "recreate desktop shortcut"
  button; ordinary updates do not show it.
- **No automatic restart after updating.** The replacement script swaps files, writes `ok` /
  `ok_renamed`, and exits. The UI then asks you to open the new build yourself. Auto-restarting was
  what tripped PyInstaller's parent-process validation in one-file builds; removing it removes the
  dialog for good. The misspelt `proces` in that message is PyInstaller's own string, not ours.
- **Downloads and staging stay beside the program.** The package is fetched into the program's
  folder (falling back to `%TEMP%` only if that folder is not writable). Portable updates remain two
  same-volume directory renames — no 47 MB cross-volume copy.

### Fixes

- **Package form is chosen by name, not extension.** Both package types are `.zip` now; the old
  extension check could give a portable install the single-file package. The `portable` substring
  decides, and bare `.exe` assets from v0.6.7 and older are still recognised.
- **Backup pruning happens on the next launch.** Keeping the newest two `backup\` entries is done in
  Python after startup, so a locked backup can never make a successful update look failed. The batch
  script only creates the folder and moves files into it.
- **Cleanup can no longer mask success.** The result marker is written as soon as the new executable
  and `_internal` are in place; removing the staging directory happens afterwards.

## 中文

### 重点

- **程序名永久固定为 `LLama-Launcher.exe`。** 单文件 / 便携、x64 / arm64 全都落到同一个名字。
  发布资产的**下载名**仍然带版本和架构，但四个包现在都是 `.zip`，解压后文件名固定，桌面快捷方式
  不会因为换版本而失效。
- **旧名字只迁移一次，并且明确告诉你。** 从 `LLama启动器-win-x64.exe` 或更早的名字升级时，旧文件
  会被收进 `backup\<日期>-v<旧版本>\`，新版改用固定名。界面会说明「这次是换名」，并给一个「重建桌面
  快捷方式」按钮；普通升级不显示这个按钮。
- **升级完不再自动重启。** 替换脚本换完文件、写好 `ok` / `ok_renamed` 就退出，界面提示你手动打开新版。
  自动重启正是单文件版触发 PyInstaller 父进程校验的原因，去掉它就从结构上消灭了那个弹窗。弹窗里的
  `proces` 少一个 s 是 PyInstaller 自己的拼写，不是本项目的文案。
- **下载与暂存都留在程序旁边。** 安装包下到程序所在目录（写不进去才退回 `%TEMP%`）；便携版替换仍然是
  同卷两次目录改名，不再跨卷复制 47 MB。

### 修复

- **按名字判断包形态，不再看扩展名。** 两类包现在都是 `.zip`，旧的扩展名判断可能把单文件包塞给便携版
  用户。现在由名字里的 `portable` 分流，v0.6.7 及更早的裸 `.exe` 资产也仍然识别。
- **备份清理放到下次启动。** 「只留最近两份」由 Python 在启动后做，备份被占用也绝不会把一次成功的安装
  误报成失败；脚本只负责建目录、把旧文件挪进去。
- **收尾失败不再掩盖成功。** 新 exe 与 `_internal` 一到位就先写结果标记，删暂存目录排在后面。

### 升级说明 / Upgrading

- 从 v0.6.7 及更早版本：正常点「检查更新」即可。升级完成后**请手动打开** `LLama-Launcher.exe`；
  原来的 `LLama启动器-…` 名字会消失，旧文件在 `backup\` 里。
- **从 ≤v0.6.7 的应用内更新会先得到「便携目录 + 旧文件名」**：旧版更新器只会按扩展名挑包，而本版
  四个包都是 `.zip`，它会拿便携包并沿用你原来的文件名。功能已经是 v0.6.8，**下一次更新**才会自动
  完成改名迁移。想立刻用上固定名，就手动下载本页的 zip、解压替换。
- 桌面快捷方式如果指向旧名字，会随换名失效——这是**唯一一次**需要重建，界面会直接给你按钮。
- `config.json` / `logs\` / `stats.json` 位置与格式不变。

### 下载 / Downloads

| 资产 | 说明 |
|------|------|
| `LLama-Launcher-v0.6.8-win-x64.zip` | 单文件版（x64），解压得到 `LLama-Launcher.exe`，双击即用 |
| `LLama-Launcher-v0.6.8-win-x64-portable.zip` | 便携版（x64），解压即用（`LLama-Launcher.exe` + `_internal\`） |
| `LLama-Launcher-v0.6.8-win-arm64.zip` | 单文件版（ARM64，骁龙本 / Windows on ARM），解压后双击 |
| `LLama-Launcher-v0.6.8-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（优先 arm64，兼容新旧文件名） |

> 单文件版从这一版起改为 `.zip` 下发（为了让落地文件名固定），下载后需要解压一次再双击。

---

# LLama 启动器 v0.6.7 发布说明 / Release Notes

> 🖼️ **界面不再来回拉伸**：点「高级参数 / 多显卡」时窗口只在该不够时补差，永不因折叠而缩小。
> 🦙 **llama.cpp 已到 v1.1.1，Qwen4 支持在这个版本里**——但它的二进制不在 `v1.1.1` 标签下，见下文。

## English

### Highlights

- **llama.cpp v1.1.1 ships its binaries somewhere else now.** Since 4 Dec the stable tag contains
  exactly one asset — a 7-byte `nightly-tag.txt` whose whole content is `b12977`, the nightly that holds
  all 38 packages. **Qwen4-35B-A3B support arrives in that build.** In the launcher's "Update llama.cpp"
  tab, the `v1.1.1` row correctly reports *no prebuilt packages*; pick the **`b12977`** row instead.
  Upgrading through the built-in updater was verified end to end: `b12810 → b12977`
  (`1.1.1-dev`, commit `1579b0254`), with `bak\b12810.zip` written first and models/config untouched.
- **Qwen4 speculative decoding.** External MTP heads for the Qwen4 graph (`qwen4exp-mtp`) are detected as
  draft heads, so they never appear in the main-model list and pair with `--spec-type draft-mtp`.

### Fixes

- **Collapsible sections no longer stretch and shrink the window.** Expanding 基本参数 / 高级参数 /
  多显卡 pinned the panel's minimum height to the whole content `sizeHint`; that raised the window's own
  minimum, so Qt was forced to grow it, and collapsing resized it straight back down. The window now
  grows only by the actual deficit and never shrinks on collapse. Two floors apply — 660 px for the
  window, 300 px for the bottom tab area (日志 / 命令预览 / 模型下载…) so it can't be squeezed out —
  both following the UI font scale, with growth capped by the screen's available height.

## 中文

### 重点

- **llama.cpp v1.1.1 的二进制不在这个标签下。** 12 月 4 日起官方改了发版方式：稳定标签里只有
  一个 7 字节的 `nightly-tag.txt`，内容就是 `b12977`，真正的 38 个包全在那个 nightly 上。
  **Qwen4-35B-A3B 的支持就在这个构建里。** 所以在「更新 llama.cpp」页里，`v1.1.1` 那一行显示
  「无预编译包」是正确的，要装的是 **`b12977`** 那一行。已用**自带更新器**完整跑通一次：
  `b12810 → b12977`（`1.1.1-dev`，commit `1579b0254`），安装前自动生成备份 `bak\b12810.zip`，
  模型与配置不动。
- **Qwen4 投机解码。** Qwen4 图的外挂 MTP 头（`qwen4exp-mtp`）会被识别成草稿头，因此不会混进主模型
  列表，配合 `--spec-type draft-mtp` 正常使用。

### 修复

- **三个弹性区不再把窗口来回拉伸。** 展开「基本参数 / 高级参数 / 多显卡」时，参数区的最小高度被钉成
  整块内容的 `sizeHint`，等于把窗口自身的最小尺寸顶上去，Qt 只好把窗口拉长；折叠时又直接缩回刚好包住
  内容的高度。现在改成：**只在真装不下时补差、折叠永不缩小**。同时设两条底线——整窗 660 px、底部功能区
  （运行日志 / 命令预览 / 模型下载…）300 px，功能区不会再被挤没；两条线都跟界面字号缩放，长高时以屏幕
  可用高度封顶，不会长到标题栏跑出屏幕。

### 下载 / Downloads

| 资产 | 说明 |
|------|------|
| `LLama-Launcher-v0.6.7-win-x64.exe` | 单文件版（x64），无需安装 Python，双击即用 |
| `LLama-Launcher-v0.6.7-win-x64-portable.zip` | 便携版（x64），解压即用 |
| `LLama-Launcher-v0.6.7-win-arm64.exe` | 单文件版（ARM64，骁龙本 / Windows on ARM） |
| `LLama-Launcher-v0.6.7-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（优先 arm64） |

---

# LLama 启动器 v0.6.6 发布说明 / Release Notes

> 🔁 **Assets re-cut on 29 Nov.** An earlier v0.6.6 download still contains the blocking replacement
> script (cause 2 below), and the version number did not change — so "Check for updates" will tell you
> you are up to date. **Download once more and replace the files.**
> 🔁 **本包资产在 11-29 重新出过一次**：当天早些时候下载的 v0.6.6 仍带着会卡死的替换脚本（下面第 2 条），
> 而版本号没变，「检查更新」会告诉你已是最新——**请重新下载覆盖一次**。

> ⚠️ **v0.6.5 的用户请手动下载覆盖 / On v0.6.5? Download and replace the file by hand** —
> 坏掉的正是「启动器自带的升级」，它没法把自己修好 / the broken thing is the built-in updater itself.

## English

What looks like one symptom — "I pressed upgrade, the app slid into the tray, and a terminal window just
sat there doing nothing" — turned out to be **four independent bugs**, found by running the real shipped
package through three instrumented rehearsals of the update path.

### Fixes

- **The process never exited** — the update dialog ended with `QApplication.quit()`, which exits only the
  innermost event loop, i.e. the dialog's own modal loop. The main window stayed alive and its close
  handler then hid it to the tray, so the process never ended, the exe stayed locked, and the swap script
  could not begin. The dialog now exits through the same `quit_app()` as the tray / menu "Exit" (it sets
  the quitting flag, which skips the tray branch), and it stops `llama-server` quietly on the way out:
  VRAM is freed, `llama-server.exe` is unlocked, and the modal "stop the service too?" question — which
  nobody is there to answer during an update — can no longer stall the exit.
- **The script blocked forever on its very first line** — `find.exe` and `findstr.exe` block *permanently*
  in a `cmd` started without a console (both piped input and `< file` were measured), and the script is
  launched with `DETACHED_PROCESS`. The old `tasklist … | find …` therefore never returned: no marker, no
  rollback, no self-delete — just an invisible `cmd.exe`. The script now contains **no pipes, no `find`,
  no `tasklist` at all**: the app writes an exit marker when `app.exec()` returns, the script waits for
  that file using cmd built-ins only (**zero spawned processes** in the happy path, against roughly 80
  before), and escalates once to `taskkill` if the marker never appears.
- **Any install path containing non-ASCII characters could not be updated** — the script was saved as
  UTF-8 while `cmd` parses `.bat` files in the system **OEM codepage**, so a path like `D:\新建文件夹\`
  arrived as mojibake: measured `xcopy` rc=4, `robocopy` rc=16, `move` hanging outright. Nor is this an
  edge case: the portable executable is itself named `LLama启动器-win-x64-portable.exe`, and data volumes
  have 8.3 short names disabled by default. Scripts are now
  emitted as pure ASCII where possible (8.3 short names) and otherwise encoded in the real OEM codepage,
  verified to round-trip (214/214 files moved
  through a Chinese path). A path that even the OEM codepage cannot represent is refused with a clear
  message instead of failing silently half-way through.
- **Every update script shared a single filename** — retrying an update overwrote the script a previous run
  was still executing, and `cmd` abandons a batch file whose contents change under it; that could happen
  right after it renamed `exe → .bak`, leaving the user with no program. Scripts are now named per process
  id.
- **Missing staged content can no longer produce a broken install** — if the staged `_internal` or the new
  exe disappeared between preparation and execution (realistically: antivirus quarantining the new file),
  the old script skipped ahead *after* the old files had already been moved away. It now always rolls back
  and reports `fail_copy_internal` / `fail_move_exe`.
- **The portable swap no longer copies 47 MB** — new files are staged next to the program, so `_internal`
  is exchanged by two same-volume directory renames: instant, one fewer moving part, and "the rename
  fails" doubles as the liveness probe (verified: an open handle inside the directory blocks the rename,
  while a loaded DLL does not). Retries are bounded and followed by a full rollback.
- **The llama.cpp updater had the same blocking line** — its delayed-replacement script used the very same
  `tasklist … | find …`, so files staged as `.new` were never applied and another invisible process was
  left behind. Rewritten the same way: built-ins only, bounded wait, self-deleting, never half-applied.
- **Every outcome explains itself** — waiting / no clean exit / file in use / copy failed / rolled back /
  unreadable path are written to a marker file and reported once, in your UI language, on the next launch.
- Waiting budget now starts when the app is genuinely leaving: the script is generated with `launch=False`
  and only started from `_quit_for_update()`, so sitting on the confirmation dialog can no longer get your
  app force-killed. The `pending` / `ok` markers are ordered so a second instance says "an update is in
  progress" and the freshly launched build never claims it is "still waiting to exit". A misnamed
  process-creation flag was corrected to `CREATE_NEW_PROCESS_GROUP`.

### Tests

`_test_selfupdate.py` now runs **124 checks** (44 added in this round), plus the full suite matrix and a
rehearsal against the actual released portable package. The decisive check runs the generated script the
way production does — **with no console attached** — which is precisely where the old script hung and what
a console-attached test could never have caught. Other new checks cover: missing staged content must roll
back with no leftovers, a real handle holding `_internal` must fail cleanly with the install untouched, a
Chinese install path must swap the whole folder, script filenames must not collide, and the
generate-then-launch rhythm.

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.6.7-win-x64.exe` | Single-file build (x64) — no Python required |
| `LLama-Launcher-v0.6.7-win-x64-portable.zip` | Portable build (x64) — extract and run |
| `LLama-Launcher-v0.6.7-win-arm64.exe` | Single-file build (ARM64, Snapdragon / Windows on ARM) |
| `LLama-Launcher-v0.6.7-win-arm64-portable.zip` | Portable build (ARM64) — extract and run |
| `Arm64.bat` | One-click launcher for ARM64 — put it next to the exe, it always starts the arm64 build |

## 中文

表面症状只有一个：「点了升级，程序缩进右下角托盘，然后开着一个终端窗口什么也没做」。真正的原因有
**4 个，互相独立**——是把**已经发布出去的那个包**拿来、给升级链路做了三轮带记录的真实演练才挖出来的。

### 🐛 修复

- **进程根本没退出**：升级对话框最后只调了 `QApplication.quit()`，而它只退**最内层**那一圈事件循环
  （也就是对话框自己的模态循环）。主窗口还活着，关窗口又正好落进「最小化到托盘」分支，于是进程根本没收尾、
  exe 一直被占用、替换脚本没法开工。现在走和托盘/菜单「退出」完全同一条 `quit_app()`（置退出标记、绕开托盘
  分支），并在离开前**静默停掉 llama-server**：腾显存、解锁 `llama-server.exe`，也不会卡在「退出时是否停止
  服务？」这个升级时没人在场的模态提问上。
- **脚本第一步就永久卡住**：脚本是用 `DETACHED_PROCESS`（没有控制台）启动的，而 **`find.exe` / `findstr.exe`
  在这种 cmd 里会永久阻塞**（管道喂和 `< 文件` 喂两种写法都实测过）。所以老脚本那行 `tasklist … | find …`
  **永远没有返回**：不写结果、不回滚、不自删，只留一个看不见的 `cmd.exe` 挂在那里。现在脚本里**一个管道、
  一个 `find`、一个 `tasklist` 都没有**：主程序在 `app.exec()` 返回时留下退出记号，脚本只用 cmd 内置命令等这个
  文件（顺利时**一个进程都不派生**，原来一次升级要点约 80 次 `tasklist`+`find`），等不到才 `taskkill` 救援一次。
- **装在带中文的目录里根本换不了**：脚本按 UTF-8 存盘，但 `cmd` 是按**系统 OEM 代码页**解析 `.bat` 的，
  `D:\新建文件夹\` 这类路径进到脚本里就是一串乱码——实测 `xcopy` 返回 4、`robocopy` 返回 16、`move` 直接卡死。
  现在脚本尽量写成**纯 ASCII**（有 8.3 短名就用；注意数据卷默认关掉短名），否则**按系统 OEM 代码页存**
  （实测中文目录 214/214 个文件正常搬运）；连 OEM 代码页都表示不了的字符会明确报错让你换纯英文路径，
  而不是跑到一半静默失败。
- **所有替换脚本以前共用同一个文件名**：万一重试时上一份还在跑，就会把**正在被执行到一半**的那份覆盖掉，
  `cmd` 读着读着文件变了就直接退出——要是它刚把 `exe` 改名成 `.bak`，用户等于没有程序可用。现在脚本按进程号命名。
- **缺料不再产生坏安装**：暂存的 `_internal` 或新 exe 在「准备好」与「真正执行」之间不见了（真实场景是杀毒把
  新文件隔离了），老行为是**在旧文件已经被挪走之后**跳过继续；现在一律回滚，并给出 `fail_copy_internal` /
  `fail_move_exe`。
- **便携版不再复制 47 MB**：新文件改在程序旁边暂存，`_internal` 换成**同一卷上的两次目录改名**——瞬间完成、
  少一个出错环节，而且「目录改不动」本身就是最可靠的活体探针（实测：目录里有文件被占用时改名必定失败，
  加载中的 DLL 却挡不住），改不动就重试到有上限并完整回滚。
- **llama.cpp 更新也有同一处卡死（顺手一起修）**：延迟替换用的脚本正是同一行 `tasklist … | find …`，结果被占用
  而写成 `.new` 的文件**永远落不了地**，还留一个隐形进程。改成同样的无外部命令写法：等不到也一定有明确结果、
  脚本自删、绝不留下半成品。
- **每种结果都会说清楚**：等待中 / 没能正常退出 / 文件被占用 / 复制失败 / 已自动回滚 / 路径含系统读不懂的字符，
  都写进标记文件，下次启动按你的界面语言提示一次。
- 节奏调整：脚本先以 `launch=False` 生成，**只有真要退出时才点火**，等待预算从那一刻起算——你在确认框上多坐
  一会儿也不会被强杀。`pending` / `ok` 落盘顺序调整——等待期间再开一个实例会提示「正在升级」，新版起来后也不会
  误报「还在等退出」；顺手修正一个写错的进程创建标志名（`CREATE_NEW_PROCESS_GROUP`）。

### 🧪 测试

自升级套件现在共 **124 条检查**（本轮新增 44 条），另有全量测试矩阵与一次针对**真实发布包**的演练。最关键的一条
是**按生产方式（不带控制台）真的把生成的脚本跑一遍**——老脚本正是卡在这里，而带控制台的跑法永远测不出来。
新增检查还覆盖：缺料必须回滚且不留残余、目录被真句柄占住时干净失败且安装原样完好、中文目录整包替换成功、
脚本文件名不得互相覆盖、以及「先后生成 / 退出时才点火」的节奏。

### 下载

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.6.7-win-x64.exe` | 单文件版（x64），无需 Python，双击即用 |
| `LLama-Launcher-v0.6.7-win-x64-portable.zip` | 便携版（x64），解压即用 |
| `LLama-Launcher-v0.6.7-win-arm64.exe` | 单文件版（ARM64，骁龙本 / Windows on ARM） |
| `LLama-Launcher-v0.6.7-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（永远优先 arm64） |

---

# LLama 启动器 v0.6.5 发布说明 / Release Notes

## English

Four rounds of user feedback folded into one release (v0.6.1 - v0.6.4 were never published individually). The headline is a
launch-breaking upstream change handled transparently: llama.cpp 0.4.1 removed `--mlock`, so the
launcher now writes the load-mode flag your build actually understands. Alongside it: an offline
sanity check for your launch scripts with an **opt-in** local-model report, whole-UI font scaling,
real platform/backend filters on the llama.cpp updater page, and **MoE offload presets** that size
`--n-cpu-moe` from your machine *and* the model you actually selected — with dense models no longer
receiving expert flags at all.

### Fixes

- **`--mlock` no longer breaks launches on new llama.cpp** — 0.4.1 replaced `--mlock` / `--mmap` /
  `--no-mmap` / `--direct-io` with `-lm/--load-mode`, so the old spelling returned
  `error: invalid argument` and the server never came up. The launcher reads `llama-server --help`
  (cached per executable, pre-warmed in the background) and emits `-lm mmap+mlock` / `-lm none` /
  `-lm mlock` on new builds, keeping the legacy flags on old ones. `.bat` import understands `-lm`
  too, and the sanity check names the exact replacement — while staying silent on old builds.
- **Two native crashes fixed** — `QComboBox.setItemText()` faulted when the window was rebuilt
  repeatedly; background callbacks could reach a window that was already being destroyed (now a
  window-parented timer, `_closing`-guarded named slots, and monitors stopped only on the real
  exit path, after the "stop the service too?" dialog).
- **"Downloaded only" told the truth again** — the "current version" status used to count as
  downloaded even when no zip was on disk.
- **Non-Windows packages are reachable again** — the updater used to filter assets before the UI
  ever saw them.
- **CPU packages are matched by the CPU filter** — version segments and variant suffixes in names
  like `bin-ubuntu-26.04-s390x` or `bin-android-arm64-snapdragon` were mistaken for backends.
- **Dense models no longer receive MoE expert flags** — configuration survives a model switch, so
  after running a MoE model with "first N layers on CPU", launching the dense Qwen3.8-27B still
  carried `--n-cpu-moe`. The three expert flags are now emitted only when the model really has
  expert weights, measured layer by layer from the GGUF tensor table (multi-shard models summed
  shard by shard); the matching UI controls are greyed out with the reason. If the layout can't be
  read, the explicit user settings are kept rather than dropped.
- **The sanity check crashed on models that store per-layer arrays** — Inkling 2 writes
  `attention.head_count` as a 24-element array; it went straight into arithmetic and raised
  `TypeError`. Array metadata now collapses to the common value, or to the largest entry, so VRAM
  is over-estimated rather than the check falling over.
- **A failed self-update could leave the launcher unopenable** — the swap script was three `move`
  commands with no error checking, so an antivirus quietly eating the freshly downloaded exe meant:
  working exe renamed to `.bak`, second move fails, script still launches a file that isn't there.
  Reproduced with the real script over dummy files. Every step now checks for failure, restores the
  `.bak`, never starts something that may not exist, and explains itself in the status bar on the
  next launch (once only).
- **Self-update downloads were unverified, and portable installs got the wrong package** — the
  download now has to match the size GitHub reports and pass a file-header check, `.part` resumes
  refuse to splice two different releases together, and free disk space is checked first. The
  launcher also detects whether it is a single-file or a folder (`_internal`) install: portable
  upgrades now swap the exe **and** `_internal` from `-portable.zip` while leaving `config.json`,
  logs and stats untouched, instead of dropping the 47 MB single-file build on top.

### New Features

- **Launch-script sanity check** — "Tools → Launch file → Validate launch script" now has a
  **Sanity check** tab next to the line-by-line parse. Fully offline, evaluated against *this*
  machine: removed or unknown flags, duplicates, out-of-range values (threads vs logical cores,
  `-ub` vs `-b`, port), context length vs the model's trained limit, plus VRAM (weights + KV cache
  + compute cache), RAM and disk estimates. If metadata is missing it says so instead of guessing.
- **"Ask the model" — only when you press it** — the health data (machine profile + model
  metadata + parameters, with **API keys stripped**) is sent to the llama-server *already running
  on your machine*; nothing is sent to any external service, the button is disabled while the
  service is stopped, and no model runs unless you click. If it fails, the built-in conclusions
  above remain valid.
- **UI font scaling** — Ctrl + mouse wheel, or Ctrl `+` / `-` / `0`, zooms the whole interface
  from 80% to 180%, fixed pixel metrics included, so scaled-up text still fits. Persisted as
  `ui_scale` in `config.json`; the theme's factory sizes are never overwritten, so a theme switch
  keeps your zoom and Ctrl+0 returns to 100%.
- **Platform and backend filters (updater page)** — "Windows packages only" plus a multi-select
  backend list (CPU / CUDA / Vulkan / ROCm / SYCL / OpenVINO / OpenCL / zDNN), built only from
  backends that actually appear in the loaded list. Within one dimension selections are OR-ed;
  across dimensions they are AND-ed; nothing selected means no limit. Packages for other
  platforms can be downloaded for a second machine, with install disabled and the reason on hover.
- **MoE offload presets** — pick a goal (Auto / All in VRAM / Balanced / Save VRAM / Extreme /
  Long context) and the launcher works out `--n-cpu-moe N` and `--moe-cache-mib` from your actual
  VRAM and RAM **plus the real per-layer expert size of the model you selected**, then prints the
  arithmetic underneath so you can check it. Hardware tiers are inputs to that calculation rather
  than a static option table: the same 24 GiB card wants N=0 for Inkling 2 (14.7 GiB of experts)
  and `--cpu-moe` for Flash-Next (71.7 GiB). Since `--n-cpu-moe` offloads the *first* N layers
  while dynamic quantisation makes upper layers up to twice as heavy per layer, the fit is
  searched from the top down instead of dividing the total by a layer count. Editing mode, N or
  cache by hand returns the chooser to "manual"; changing model or context length recomputes.
  Missing information is reported as missing — never an invented N.
- **Preset dropdowns you can also type into** for predict tokens (`-n`) and batch size (`-b`):
  common steps listed, any number accepted, clamped to the legal range.
- **Clear screen on the run-log tab** — "Clear" and "Open log folder" at the top of the tab.
  Clearing only empties what is displayed; the per-day log files on disk are untouched. The view
  now also holds at most 5000 lines so a long-running service stops eating memory.
- **Micro-batch (`-ub`) + a pre-launch VRAM budget** — `-ub` was never sent by the launcher, yet
  it decides how many tokens actually enter the GPU at once. It has its own field now. *Start* first
  estimates `weights + KV + batch activation buffer` against the VRAM that is really free; when it
  does not fit you get the three numbers plus "apply suggested micro-batch and start" / "start
  anyway" / "cancel" — never a silent rewrite of your settings, and no dialog at all when the VRAM
  size can't be read. The batch term is a measured model (15 points from llama-server's own
  `CUDA0 compute buffer size`, max deviation 3.7%, biased to over-estimate): the same 0.6 GiB
  model needs 58 MiB at `-c 32768 -ub 512 -fa on` and 4.4 GiB at `-c 32768 -ub 2048 -fa off`.

### Improvements

- **Speculative decoding greys out what your model cannot use**, with the reason on hover;
  "needs a draft" stays selectable and is marked `⚠`. A saved mode that does not apply to the
  current model falls back to Auto and explains itself once in the status bar.
- **mmproj auto-pairing prefers F16 > BF16 > F32 > quantised**, and hints when a vision model's
  projector file is present but the field is empty. Inkling 2 is confirmed a vision model — the
  vision tower lives in the projector (`projection_dim=2304` matching the main model's
  `embedding_length`), so `has_clip=False` on the main weights is normal.
- **The command preview became two draggable panes** — a per-flag "flag / what it means" table
  above the raw command line, parsed from the final command text so the explanation always
  matches what runs; unknown flags are labelled unknown rather than invented.
- **All table columns draggable** — auto-filling of leftover width now stops only when you resize
  the fill column itself, not after dragging any column. The fill also happens one event after the
  resize instead of inside the event filter (which ran before `resizeEvent` and measured the
  previous viewport), so a maximized window no longer keeps a blank strip on the right.
- **Updater page** — version table / details / log in one vertical splitter; the action column is
  measured from the buttons so nothing is clipped in any language or zoom level.
- **Tool menu grouped** (model / service & web / launch file / config / logs & stats / font size /
  language); path columns elide in the middle so file names survive; tabs have visible borders
  again (the v0.6.0 theme had removed them).
- 259 interface strings from the four batches translated into all 7 languages; 19 obsolete ones
  removed — every table holds 1199 entries, 0 missing, 0 unused.

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.6.5-win-x64.exe` | Single-file build (x64) — no Python required |
| `LLama-Launcher-v0.6.5-win-x64-portable.zip` | Portable build (x64) — extract and run |
| `LLama-Launcher-v0.6.5-win-arm64.exe` | Single-file build (ARM64, Snapdragon / Windows on ARM) |
| `LLama-Launcher-v0.6.5-win-arm64-portable.zip` | Portable build (ARM64) — extract and run |
| `Arm64.bat` | One-click launcher for ARM64 — put it next to the exe, it always starts the arm64 build |

## 中文

四批用户反馈合并成一个版本发布（v0.6.1–v0.6.4 均未单独发布）。重点是**上游一处会让服务起不来的改动被自动兼容**：
llama.cpp 0.4.1 删掉了 `--mlock`，启动器现在按本机版本写出你这份 llama.cpp 真正认识的加载模式参数。
另外新增：启动文件「合理性体检」（AI 分析必须手点）、界面整体字号缩放、更新页平台与后端筛选、
**MoE「卸载预设」**（按本机显存 + 这个模型每层专家的实际大小算该卸几层，稠密模型不再误收专家参数）。

### 🐛 修复

- **新版 llama.cpp 上 `--mlock` 不再把服务搞崩**：0.4.1 把 `--mlock` / `--mmap` / `--no-mmap` /
  `--direct-io` 合并成 `-lm/--load-mode`，旧写法直接 `error: invalid argument`、服务根本起不来。
  启动器改为读本机 `llama-server --help`（按 exe 缓存、启动后后台预热）决定写法：新版给
  `-lm mmap+mlock` / `-lm none` / `-lm mlock`，旧版仍用 `--mlock` / `--no-mmap`；导入 `.bat`
  时也认识 `-lm`；体检会直接给出替代写法，而本机是旧版时保持沉默，不会推荐一个同样会失败的参数。
- **两处概率性闪退**：`QComboBox.setItemText()` 在反复重建窗口时崩溃（改走 model item 设置文本）；
  后台回调打进正在销毁的界面（残留检测改成挂窗口的定时器、状态栏监控改带 `_closing` 闸门的具名槽、
  关窗只在**真正退出**时停监控且排在「是否同时停止服务」对话框之后，点取消不会把监控停掉）。
- **「仅显示已下载」不再谎报**：以前把「当前版本」也算已下载，但那只代表本机装的正好是这个版本，
  zip 可能早已清理或从别处装的。现在只认硬盘上真实存在的文件。
- **非 Windows 包重新可见**：更新页过去在**取数据阶段**就把非 Windows 包过滤掉了，界面再怎么筛也没用。
- **纯 CPU 包能被「CPU」筛到了**：`bin-ubuntu-26.04-s390x`、`bin-android-arm64-snapdragon`
  这类包名里的版本号段与变体后缀不再被误认成后端名。
- **稠密模型不再收到 MoE 专家参数**：配置是跨模型留存的，跑完 Inkling 2 选了「前 N 层放 CPU」，
  切到稠密的 Qwen3.8-27B 命令行还带着 `--n-cpu-moe`。现在 `--cpu-moe` / `--n-cpu-moe` /
  `--moe-cache-mib` 只在**实测到专家权重**时下发（按 GGUF 张量表逐层累加，多分片逐片求和），
  界面上整套设置同步置灰并说明原因；专家分布读不出时**不猜**，保留用户显式设置的值。
- **体检不再被逐层数组元数据打崩**：Inkling 2 把 `attention.head_count` 写成 24 个元素的数组，
  原样取出参与运算直接抛 `TypeError`。现在数组元素全相同取该值、不全相同取最大值（宁可高估显存）。
- **自升级替换失败不再弄丢程序**：原来那步替换脚本是三条 `move`、**一处失败判断都没有**。新版
  exe 被安全软件隔离（未签名新程序被 Defender 吞掉是常事）时：旧 exe 已被改名成 `.bak`、第二条
  搬的是不存在的文件、脚本还照样去启动它——现象就是「点了升级，软件打不开了」。本机拿真脚本对
  假文件复现过。现在每一步都判 `errorlevel`，失败自动把 `.bak` 改回去、绝不启动不存在的文件，
  下次启动在状态栏说明失败原因（只提醒一次，回滚成功时保留的是**失败原因**而不是笼统一句）。
- **自升级先验货，便携版不再被换成单文件包**：下载要通过与 GitHub 报的大小比对 + 文件头检查
  （exe 查 `MZ`、zip 要能解开），不合格直接删掉重来、根本不进替换流程；`.part` 断点续传会记住
  来源 URL，Release 重传同名包时丢弃重下，不会拼出坏文件；升级前先看磁盘余量。另外启动器现在
  认得自己是**单文件版**还是**便携目录版（exe + `_internal`）**：便携版走 `-portable.zip`，连
  `_internal` 一起换，**你自己的 `config.json` / `logs/` / `stats.json` 一个都不动**，也不会再被
  47 MB 的单文件包盖掉（能跑，但留一堆死文件、启动还更慢）。

### 🆕 新增功能

- **启动文件体检**：「工具 → 启动文件 → 校验启动文件」在原有「逐行解析」旁增加**合理性体检**页签，
  完全离线、按**本机实况**评估：被废弃或不认识的参数、重复设置、取值越界（线程数 vs 逻辑核心、
  `-ub` vs `-b`、端口）、上下文长度是否超出模型训练上限，以及显存（权重 + KV 缓存 + 计算缓存）、
  内存、磁盘余量估算。元数据取不到就如实说取不到，不编数字。
- **「让模型分析」——不点就绝不调用模型**：把体检数据（本机配置 + 模型元数据 + 参数，**已剔除 API Key**）
  交给**本机正在运行**的那个 llama-server 生成分析报告；不访问任何外部服务，服务未运行时按钮不可点。
  分析失败时，上面的内置结论明确仍然有效。
- **界面字号缩放**：在界面任意处 `Ctrl + 滚轮`，或用 `Ctrl` + `+` / `-` / `0`，整体缩放 80%～180%，
  行高、图标、边距等固定像素量一起等比缩放（否则字放大了控件装不下）。缩放值存 `config.json`
  的 `ui_scale`，**不覆盖主题的出厂字号**：换主题仍保持你的缩放，`Ctrl+0` 回到 100%。
- **更新页平台 + 后端筛选**：「仅显示有 Windows 包」复选 + 后端多选下拉（CPU / CUDA / Vulkan / ROCm /
  SYCL / OpenVINO / OpenCL / zDNN），选项只从**当前列表里真实出现过的**后端生成。语义：**同一维度内多选是
  「或」，维度之间是「且」**，后端一个都不勾 = 不限后端。其他平台的包可以为第二台机器下载备用，
  但安装按钮禁用并在悬停时说明原因。
- **MoE「卸载预设」**（高级参数 → MoE 专家行）：选一个目标（自动 / 全放显存 / 平衡 / 省显存 / 极限省显存 /
  长上下文优先），启动器按**本机显存内存 + 这个模型每层专家的实际字节数**算出 `--n-cpu-moe N` 与
  `--moe-cache-mib`，并在下一行把计算过程写出来供复核（显存 × 水位、扣掉非专家权重 / KV / 计算缓存、
  模型专家总量、于是留几层卸几层）。**没有做成「显存档位 × 内存档位」的死表**：同样 24 GiB 显存跑
  Inkling 2（专家 14.7 GiB）该 N=0，跑 Flash-Next（专家 71.7 GiB）只能 `--cpu-moe`，硬件是算法输入。
  又因为 `--n-cpu-moe` 卸的是**前 N 层**而动态量化上层更重（Inkling 2 前 21 层 547 MiB、后 3 层 1033 MiB），
  装载顺序必须从最上层往下连续算，不能拿总量除层数。手动改任一项退回「不套用」，换模型或改上下文后
  同一档自动重算；显存或模型信息取不到就直说取不到，绝不编一个 N。
- **预测 Token / 批大小改成「预设 + 可自定义」下拉**：常用档位（`-1 = 无限输出`、1024～65536 /
  256～8192）一点就填，也能直接敲任意数字，超范围自动钳到边界。
- **运行日志页顶部「清屏 / 打开日志目录」**：清屏**只清界面显示**，磁盘上按天存放的日志文件不动，
  状态栏也会说明；界面另外只保留最近 5000 行，长时间跑服务不再把几十万行日志全吃进内存。
- **微批 `-ub` 进界面 + 启动前显存预算**：启动器以前**根本不下发** `-ub`（只有导入的 bat 才带得上），
  而它才是「一次真正进 GPU 算多少 token」的旋钮。现在它有独立一档；点启动时先按
  `权重 + KV + 批处理激活缓冲` 与**当前可用显存**核算，超了就把三项数字摆出来，并给
  「按建议改微批并启动 / 仍然启动 / 取消」——**绝不静默改你的设置**，取不到显存时不弹窗。
  批处理那项是按本机 15 个实测点建的模式（llama-server 自报的 `CUDA0 compute buffer size`，最大偏差 3.7%，偏保守）：
  同一个 0.6 GiB 模型，`-c 32768 -ub 512 -fa on` 只要 58 MiB，`-c 32768 -ub 2048 -fa off` 要 **4.4 GiB**。

### 🔧 改进

- **投机解码把当前模型用不了的方式置灰**，悬停说明原因（本机不认该取值 / 模型既无对应结构也找不到可用草稿）；
  「缺草稿」保持可选并标 `⚠`（下一个草稿就能用，堵死不划算）。配置里存的方式对当前模型失效时自动回退「自动」，
  并在状态栏一次性说明。界面与命令行共用同一份判定函数，两边不会说法不一。
- **视觉投影自动配对按精度择优**：F16 > BF16 > F32 > 量化（撞上 F32 那份要多占约一倍显存/内存）；
  模型带投影文件却留空时给出提示。实测确认 **Inkling 2 是视觉模型**：视觉塔在外挂 mmproj 里
  （`projection_dim=2304` 与主模型 `embedding_length=2304` 对应），主权重 `has_clip=False` 属正常现象。
- **命令预览改成可拖两栏**：上半「参数拆解 / 目的与意义」逐条解释，下半完整命令行；拆解只解析**最终命令行文本**，
  解释与实际下发永远同源；未收录的参数如实标注而不编造。
- **所有表格列都能拖**：剩余宽度补给「主列」的逻辑改成**只有拖过主列本身才停止补宽**（以前拖任意一列就永久不再铺满）。
  补宽时机也挪到 resize **之后延一帧**：事件过滤器比 `QAbstractScrollArea` 自己的 `resizeEvent` 先跑，
  量到的是上一次的视口宽度，导致窗口最大化后右侧总留一条空白（还多减了一次边框）。
- **更新页布局**：版本表 / 版本信息 / 操作日志放进一个竖向分栏；操作列宽度按按钮实测尺寸计算，任何语言、任何字号都不裁字。
- **工具菜单收进二级**（模型 / 服务与网页 / 启动文件 / 配置 / 日志与统计 / 字号 / 语言）；路径列改中间省略，
  窗口变窄也看得见文件名；页签恢复可见描边（v0.6.0 主题误写 `border: none`）。
- 四批共 259 条新增界面文案全部译入 7 张语言表，并清掉改版失效的 19 条：各表 1199 条，缺失 0、多余 0、占位符一致。

---

# LLama 启动器 v0.6.0 发布说明 / Release Notes

## English

A release about llama.cpp's newest switches: speculative decoding can no longer break a launch, MoE expert offloading is finally exposed, thinking on/off and reasoning effort are separated, Inkling 2 (MoE) is supported end to end, the llama.cpp updater and the HuggingFace download page were rebuilt, and the launcher can update itself.

### New Features

- **Speculative decoding can no longer fail a launch** — a method you explicitly pick is passed to `llama-server` only when it is both supported by your build (`--spec-type` appears in its `--help`) **and** paired with a draft that actually matches the model. Otherwise the launcher emits **no `--spec-type` at all**, the server starts un-accelerated, and the status bar tells you why. All 13 values of a current build are handled (`none`, `draft-mtp`, `draft-dflash`, `draft-dflash2`, `draft-dspark`, `draft-lilicorr`, `draft-eagle3`, `draft-simple`, `ngram-mod`, `ngram-cache`, `ngram-simple`, `ngram-map-k`, `ngram-map-k4v`).
- **Draft matching is now real matching** — vocabulary size, `embedding_length` and the *architecture family* are compared, so DSpark / DFlash / LiliCorr drafts (family `dflash`) and external `<arch>-mtp` heads are no longer rejected as "architecture mismatch"; multi-shard main models are scanned across all shards, so an MTP head in part 3 of 4 is found. `ngram-simple` / `ngram-map-k4v` are correctly reported as needing no draft file.
- **New llama.cpp parameters you can now set from the UI**
  - `--cpu-moe` — keep **all** MoE expert weights on the CPU (biggest VRAM saving, slowest);
  - `--n-cpu-moe N` — keep the experts of the **first N** layers on the CPU, the rest stay on the GPU (the usual MoE fix; raise N until VRAM fits);
  - `--moe-cache-mib N` — GPU cache for CPU-resident expert weights (256–2048 when VRAM has room to spare);
  - `--reasoning on|off|auto` — force / disable / defer thinking, distinct from the effort level;
  - `--chat-template-kwargs {"reasoning_effort":"…"}` — the effort level, only for templates that declare the variable;
  - `--jinja` with a per-model capability probe, and `--spec-type` / `--spec-draft-model` / `--spec-draft-n-max` for speculative decoding.
- **Inkling 2 supported (and configurable on a full GPU)** — `inkling2_loop` is recognised as MoE (128 experts, 8 active per token, 1 048 576-token context), DSpark drafts sitting next to the model are paired automatically with `Q8_0` preferred over `BF16` and legacy `*_Old` files last. Set the expert offloading above and a ~11 GB Inkling runs on a GPU that is already busy. See the Chinese section for a step-by-step recipe.
- **Thinking switch vs. reasoning effort** — "Thinking mode" (`--reasoning`) and "Reasoning effort" (`reasoning_effort`) are two controls now. The effort dropdown is only enabled when the selected model's Jinja template really declares `reasoning_effort`, and its entries are rebuilt from that template (Inkling: `minimal / low / medium / high / xhigh / max`; Qwen3-0.6B and Gemma 4 expose only the on/off switch). A stale `medium` left in `config.json` is cleared rather than sent to a model that cannot use it.
- **llama.cpp updater page rebuilt** — stat cards (current version shown as `1.1.0-dev (b12780)`, latest stable, packages found on disk), a visible segmented filter (All / Stable only / Pre-release only), row checkboxes + select-all + Download selected, and a status column: current / downloaded / available / **no Windows package**. Releases that ship no Windows binaries — llama.cpp `v1.1.0` publishes only `nightly-tag.txt` — stay visible as a labelled row with a link, instead of disappearing from the list.
- **Model download page rebuilt** — organisation/author is an editable combo pre-filled with common publishers (`unsloth` default, plus `ggml-org`, `bartowski`, `Qwen`, …) but free-typed for anything else; the file list is a **folder tree** where checking a folder downloads the whole group, so a 4-shard GGUF is one click; repository info shows the folder layout and a clickable `huggingface.co/<repo>` link.
- **Richer model info** — MoE facts (expert count, experts per token, dense vs MoE), detected thinking capability, a speculative-decoding support table (state / reason / draft path per method) and clickable homepage / HuggingFace-search links.
- **Agent tools are manageable** — Tool / Type / **Path** / Description / Open (path now left of the description, action column narrowed), plus add / edit / delete and "read description from the exe" (`FileDescription` / `ProductName`).
- **The launcher updates itself** — "About → Check for launcher update…" fetches the latest GitHub release, compares versions, downloads the exe for your architecture and swaps it in after exit, then relaunches. Running from source just opens the release page. A silent start-up check only flags a new version in the header.
- **Modern UI** — a new widget kit (cards, segmented controls, badges, stat blocks, empty states) and reworked styles: radio buttons finally have a visible checked state, buttons gained primary / danger / ghost / segment variants, tables, tabs, progress bars, combos, splitters and menus were restyled, and the header card shows version, service state and the detected llama.cpp version.

### Improvements

- 165 new interface strings translated into all 7 languages, and 26 strings orphaned by the rewritten pages removed — the tables match the source exactly (959 keys, 0 missing, 0 unused).
- Updater page size 100 → 30 with tag de-duplication, so paged results can never list a release twice.
- `draft-dflash` also accepts `dflash2` / `dspark` / `lilicorr` drafts, matching upstream's auto-detection note.
- The draft-download dialog is strictly modal and its download buttons no longer react to Enter, so clicks cannot leak through to the page underneath.

### Fixes

- An unusable speculative mode can no longer reach the command line (`--spec-type` omitted → server starts).
- The updater showed a bare `b12780`; it now shows `1.1.0-dev (b12780)`.
- `list_releases(include_prerelease=False)` no longer misuses the asset filter; `tag` / `tag_name` both accepted.
- Model / repository links are clickable (`QTextBrowser`).
- A start-up update check no longer raises if its window closed while the request was in flight.
- **The packaged build ignored your language choice**: `main.py` looked for `config.json` next to `__file__`, which in PyInstaller 6 is the read-only `_internal\` folder, while the real configuration lives next to the exe — so packaged users always got the system language. The frozen build now uses `sys.executable`, the same rule as the main window.

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.6.0-win-x64.exe` | Single-file build (x64) — no Python required |
| `LLama-Launcher-v0.6.0-win-x64-portable.zip` | Portable build (x64) — extract and run |
| `LLama-Launcher-v0.6.0-win-arm64.exe` | Single-file build (ARM64, Snapdragon / Windows on ARM) |
| `LLama-Launcher-v0.6.0-win-arm64-portable.zip` | Portable build (ARM64) — extract and run |
| `Arm64.bat` | One-click launcher for ARM64 — put it next to the exe, it always starts the arm64 build |

## 中文

本次围绕 llama.cpp 的新参数：投机解码不再可能把服务启动搞崩、MoE 专家卸载参数终于进了界面、思考开关与思考强度分开、Inkling 2（MoE）全链路支持、llama.cpp 更新页与模型下载页重做、启动器支持自升级。

### 🆕 新增功能

- **投机解码绝不再拖垮启动** — 明确选中的方式必须「本机 `llama-server` 认识这个 `--spec-type`」且「草稿与主模型真配套」才下发；否则**完全不带 `--spec-type`**，服务照常启动，状态栏说明原因。当前构建的 13 个取值全部覆盖：`none`、`draft-mtp`、`draft-dflash`、`draft-dflash2`、`draft-dspark`、`draft-lilicorr`、`draft-eagle3`、`draft-simple`、`ngram-mod`、`ngram-cache`、`ngram-simple`、`ngram-map-k`、`ngram-map-k4v`。
- **草稿配对改成真配对** — 比较词表大小、`embedding_length` 与**架构族**：DSpark / DFlash / LiliCorr（架构族 `dflash`）与外挂 `<arch>-mtp` 头不再被误判「架构不一致」；多分片主模型跨全部分片扫描，MTP 头在第 3/4 片也能识别；`ngram-simple` / `ngram-map-k4v` 不再误报缺草稿。
- **新增可直接设置的 llama.cpp 参数**
  - `--cpu-moe`：全部 MoE 专家权重放 CPU（最省显存、最慢）；
  - `--n-cpu-moe N`：**前 N 层**的专家放 CPU，其余仍在 GPU（MoE 最常用，N 越大越省显存）；
  - `--moe-cache-mib N`：给驻留在内存里的专家留 N MiB 的 GPU 缓存（显存有富余时 256~2048）；
  - `--reasoning on|off|auto`：强制思考 / 关闭思考 / 交给模板与请求，与「强度」是两件事；
  - `--chat-template-kwargs {"reasoning_effort":"…"}`：思考强度档位，仅对声明了该变量的模板开放；
  - `--jinja`（配合逐模型能力探测）以及投机解码的 `--spec-type` / `--spec-draft-model` / `--spec-draft-n-max`。
- **Inkling 2 支持** — `inkling2_loop` 被识别为 MoE（**128 个专家、每 token 激活 8 个**、上下文 1 048 576），同目录的 `dspark-*` 草稿自动配对，草稿排序优先 `Q8_0`、其次 `BF16`、`*_Old` 旧转换件排最后。配合下面的专家卸载，显存已被占满的卡也能跑起约 11 GB 的 Inkling。详细步骤见本节末尾「Inkling 2 配置指引」。
- **思考开关 ≠ 思考强度** — 「思考模式」对应 `--reasoning`，「思考强度」对应 `reasoning_effort`。只有模型的 Jinja 模板真的声明了 `reasoning_effort` 才启用强度下拉，并按该模板实际支持的取值重建（Inkling：`minimal / low / medium / high / xhigh / max`；Qwen3-0.6B、Gemma 4 只有开关）。旧配置里残留的 `medium` 会被清掉，不会下发给不支持的模型。
- **llama.cpp 更新页重做** — 顶部统计卡（当前版本按 `1.1.0-dev (b12780)` 显示、最新稳定版、磁盘上已下载的包）、**可见的分段筛选**（全部 / 仅稳定 / 仅预发布）、行复选框 + 全选 + 下载选中、递归扫描下载目录，状态列直接写「当前版本 / 已下载 / 可下载 / 无 Windows 包」。没发 Windows 二进制包的 Release（llama.cpp `v1.1.0` 只有 `nightly-tag.txt`）不再整条消失，而是保留一行标注并给出 Release 链接。
- **模型下载页重做** — 组织/作者改成**可输入 + 常用作者下拉**（默认 `unsloth`，预置 `ggml-org`、`bartowski`、`Qwen` 等，其他作者直接输入）；右侧文件列表改成**目录树**，勾选文件夹即整组下载，4 分片模型不用一片片点；仓库信息追加目录清单与可点击的 `huggingface.co/<仓库>` 链接。
- **模型信息更丰富** — 除基础 GGUF 信息外，显示 MoE 事实（专家数 / 每 token 激活数 / 稠密还是 MoE）、思考能力、投机解码支持表（每种方式的状态、原因、草稿路径），以及可点击的模型主页 / HuggingFace 搜索链接。
- **Agent 工具可管理** — 列顺序改成 工具 / 类型 / **路径** / 描述 / 打开（路径移到描述左侧、「打开」列收窄），并支持添加、编辑、删除，以及「从 exe 版本信息自动读取描述」（`FileDescription` / `ProductName`）。
- **启动器自升级** — 菜单「关于 → 检查启动器更新…」读取 GitHub 最新 Release、比较版本、按本机架构下载 exe，退出后由独立脚本替换并自动重启；源码运行模式只打开 Release 页面。启动时的静默检查只在标题栏/状态栏提示，不会自动下载。
- **界面整体升级** — 新增组件库（卡片、分段控件、状态徽章、统计块、空状态），QSS 重做：单选按钮终于有可见选中态，按钮新增 primary / danger / ghost / segment 变体，表格、页签、进度条、下拉框、分栏、菜单统一风格；顶部标题卡显示版本、服务状态与检测到的 llama.cpp 版本。

### 🔧 改进

- 165 条新增界面字符串全部译入 7 张语言表，并清掉改版后失效的 26 条：与源码严格对齐（959 个 key，缺失 0、多余 0）。
- 更新页每页 100 → 30 并按 tag 去重，翻页不会重复列出同一个版本。
- `draft-dflash` 同时接受 `dflash2` / `dspark` / `lilicorr` 草稿，与上游「draft-dflash 自动识别变体」的说明一致。
- 「下载草稿」对话框改成严格模态（打开期间禁用主窗口），下载按钮不再响应回车，鼠标点击不会穿透到下方下载页。

### 🐛 修复

- 不可用的投机解码方式不再进入命令行（改为省略 `--spec-type`，服务正常启动）。
- 更新页只显示 `b12780` 的问题：现在显示 `1.1.0-dev (b12780)`。
- `list_releases(include_prerelease=False)` 误用资产过滤参数；`tag` / `tag_name` 两种字段都兼容。
- 模型 / 仓库里的链接可以点了（改用 `QTextBrowser`）。
- 启动时的静默更新检查，窗口已关闭时不再因信号投递报错。
- **打包版不再忽略语言设置**：`main.py` 原先按 `__file__` 找 `config.json`，而 PyInstaller 6 的入口脚本在只读的 `_internal\` 里、用户配置在 exe 同级目录，导致打包版永远读不到 `language`、固定跟随系统语言。现在冻结态按 `sys.executable` 定位（便携版实测：`language=en` 生效，标题显示 `LLama Launcher v0.6.0`）。

### Inkling 2 配置指引

**1. 先更新 llama.cpp**：Inkling 2 需要 **b12780 及以后** 的构建。打开「更新 llama.cpp」页，选 `b12780`（或更高的 nightly）安装。注意 `v1.1.0` 那个 tag 只发布了 `nightly-tag.txt`，没有 Windows 包，页面会标成「无 Windows 包」，不要选它。

**2. 放文件**：主模型与草稿放**同一个目录**（草稿只有和主模型同目录才会被配对），例如：

```
D:\models\Inkling-2\
├─ Inkling-2-Mini-UD-IQ3_XXS.gguf          ← 主模型
└─ dspark-Inkling-2-Mini-Q8_0.gguf         ← DSpark 草稿（优先 Q8_0）
```

**3. 基本页**：选中主模型 → 投机解码选 `DSpark`，草稿下拉会自动选中 `dspark-*-Q8_0.gguf`；「草稿长度」保持 0 用引擎默认即可。模型状态那行应显示 `✔ DSpark：已找到配套草稿`。

**4. 高级参数 → MoE 专家**（关键，决定显存够不够）：

| 显存情况 | 设置 |
|---|---|
| 显存充裕（≥20 GB 空闲） | 「不额外处理」，`-ngl all` |
| 已被其他模型占掉一半 | 「前 N 层放 CPU」，N 从 **8** 起，不够就 12 / 16 / 24 |
| 几乎没显存了 | 「全部放 CPU（`--cpu-moe`）」，再配合把上下文调小 |
| 用 `--n-cpu-moe` 后速度明显掉 | 「专家缓存(MiB)」设 **512~2048** |

MoE 的专家权重默认跟着 `-ngl all` 一起进显存，这就是「怎么全进显存了」的原因；`--n-cpu-moe` 是唯一能按层把专家挪出显存的开关。

**5. 上下文与思考**：Inkling 元数据上下文是 1 048 576，但按显存设更实际（32K/64K 起步）。勾上 Jinja 模板 → 思考模式选 `auto` 或 `on` → 思考强度可选 `minimal / low / medium / high / xhigh / max`。

**6. 最终命令大致长这样**（「命令预览」里可以看到实际下发的）：

```bat
llama-server.exe -m Inkling-2-Mini-UD-IQ3_XXS.gguf ^
  --spec-type draft-dspark --spec-draft-model dspark-Inkling-2-Mini-Q8_0.gguf ^
  -ngl all --n-cpu-moe 12 --moe-cache-mib 1024 ^
  -c 32768 --jinja --reasoning auto ^
  --chat-template-kwargs "{\"reasoning_effort\":\"medium\"}" ^
  --port 8080 --metrics
```

**7. 还是起不来？** 依次试：把上下文减半 → `-ngl` 从 `all` 降到 20 → `--n-cpu-moe` 加大 → 换更小量化（IQ3_XXS 已经很小）。启动失败时状态栏与日志会给出最后 20 行原始输出。

### 下载

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.6.0-win-x64.exe` | 单文件版（x64），无需安装 Python，双击即用 |
| `LLama-Launcher-v0.6.0-win-x64-portable.zip` | 便携版（x64），解压即用 |
| `LLama-Launcher-v0.6.0-win-arm64.exe` | 单文件版（ARM64，骁龙本 / Windows on ARM） |
| `LLama-Launcher-v0.6.0-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（优先 arm64） |

---

# LLama 启动器 v0.5.15 发布说明 / Release Notes

## English

A feature release: speculative decoding becomes a first-class part of the interface, the model folder is finally sorted by what the files actually are, and every version now ships both x64 and ARM64 builds.

### New Features

- **Speculative decoding** — the "Enable MTP" checkbox on the Advanced page grew into a **Speculative decoding** row right under the model selector: a method dropdown with **Off / Auto** plus 12 methods (MTP, DFlash 2, DFlash, DSpark, LiliCorr, EAGLE-3, small-model draft, and the four n-gram variants), a colour-coded status label, a **Draft model** picker and a **Draft length** spinner. Support is detected, never guessed: which `--spec-type` values your local `llama-server` really accepts (read from its own `--help`), whether the selected model has a built-in MTP head, and whether a draft file actually matches the model. Methods your engine does not know are greyed out with the reason ("update llama.cpp"); methods missing their draft tell you what to download; and **Auto passes no `--spec-type` at all when nothing is usable**, so speculative decoding can never be the reason the server fails to start.
- **Auto priority editor** — **Sort** opens a dialog where you set which method `Auto` tries first: drag items with the mouse, or use ▲ / ▼ and Alt+↑ / Alt+↓. The order is saved; methods introduced later are appended automatically.
- **Download draft** — finds draft models on HuggingFace that pair with the model you selected (official GGUF publishers first), shows method / file / repository / size / notes, downloads into the main model's own folder — which is where drafts must live to be recognised — and selects the result for you. Authors' repos that publish safetensors only are not offered as one-click downloads; you get the exact `convert_hf_to_gguf.py … --target-model-dir …` command instead.
- **Auxiliary files inspector** — a summary line (`vision projection 8 · draft head 4 · calibration file 1 (view)`) opens a table of every non-model GGUF with its role, size, folder and which main model it serves, plus a button to open the folder.
- **Model list role screening** — vision projections, draft heads and quantization calibration files are no longer offered as "models". Roles are read from GGUF contents (tensor names, `general.type`, architecture) with the filename only as a fallback, and unreadable files are treated as models — a helper may be listed once in a while, but a real model is never silently hidden.
- **ARM64 support in the updater** — the "Update llama.cpp" page filtered out every asset with `arm` in its name, so Windows-on-ARM users saw an empty list. Both architectures are listed now, your own first.

### Improvements

- The main window was split from 3338 lines into ten focused modules under `src/ui/` with no behaviour change, so future features no longer pile into one file.
- 93 new interface strings translated into all 7 languages and 7 dead ones removed — the translation tables now match the source exactly (820 keys, 0 missing, 0 unused).

### Fixes

- **Queued downloads were silently dropped**: selecting a second download while one was running did nothing at all, with no message.
- A method that needs a draft file no longer emits `--spec-type` when the file is missing.
- The Russian translation table failed to parse (a missing trailing comma), so Russian users were served Chinese without any indication.
- **Residual-process detection never fired on Chinese Windows** — when no `llama-server` is running, `tasklist` writes a localised (GBK) "no tasks" message, which raised inside Python's reader thread and made the probe always return an empty list. Every text-decoded subprocess call now states its encoding, with a static check that fails the suite if a new call forgets it.

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.5.15-win-x64.exe` | Single-file build (x64) — no Python required |
| `LLama-Launcher-v0.5.15-win-x64-portable.zip` | Portable build (x64) — extract and run |
| `LLama-Launcher-v0.5.15-win-arm64.exe` | Single-file build (ARM64, Snapdragon / Windows on ARM) |
| `LLama-Launcher-v0.5.15-win-arm64-portable.zip` | Portable build (ARM64) — extract and run |
| `Arm64.bat` | One-click launcher for ARM64 — put it next to the exe, it always starts the arm64 build |

## 中文

功能版本：投机解码正式做进界面，模型目录按文件真实身份筛查，并且从本版起每个版本同时发布 x64 与 ARM64 两套产物。

### 🆕 新增功能

- **投机解码**：高级页那个「启用 MTP」勾选框升级成基础页模型选择下方的**投机解码**行——**不启用 / 自动** 加 12 种方式（MTP、DFlash 2、DFlash、DSpark、LiliCorr、EAGLE-3、小模型草稿、4 种 n-gram），配状态标签、草稿模型选择、草稿长度。支持与否全部实测：读本机 `llama-server --help` 看引擎认哪些取值、读模型 GGUF 看有没有内嵌 MTP 头、看草稿与主模型配不配对。本机不认的方式置灰并在悬停里写原因（提示更新 llama.cpp），缺草稿的方式告诉你该下什么；**自动在一种可用方式都没有时完全不下发 `--spec-type`**，投机解码绝不会变成服务起不来的原因。
- **「自动」优先级排序**：下拉旁的「排序」按钮打开对话框，按住条目上下拖动，或用 ▲▼ 与 Alt+↑ / Alt+↓ 调整；顺序会保存，以后新版本新增的方式自动补在后面。
- **下载草稿**：按当前选中的模型在 HuggingFace 上找配套草稿（官方 GGUF 发布方优先），列表给出方式 / 文件 / 仓库 / 大小 / 说明，下载直接落到**主模型所在目录**（草稿必须同目录才会被配对），完成后自动选中。只放 safetensors 的原作者仓库不提供假下载，改为给出完整的 `convert_hf_to_gguf.py … --target-model-dir …` 转换命令与放回位置。
- **辅助文件清单**：模型行下方一行摘要（`视觉投影 8 · 投机草稿头 4 · 量化标定文件 1（查看）`），点开是全部非模型 GGUF 的表格：类型、文件名、大小、所在目录以及它服务于哪个主模型，并可一键打开目录。
- **模型目录角色筛查**：视觉投影（mmproj）、投机草稿头、量化标定文件（imatrix）不再出现在主模型下拉里。角色以 GGUF **内容**为准（张量名、`general.type`、架构），文件名只作兜底；读不出来的文件一律当主模型——宁可偶尔多显示一个辅助文件，也绝不静默藏掉真模型。
- **ARM64 支持回归**：「更新 llama.cpp」页以前把所有名字里带 `arm` 的资产都过滤掉了，导致 ARM 设备面对空列表（官方每个版本其实都发 4 个 arm64 包）。现在两种架构都列出，本机架构排最前。

### 🔧 改进

- 主窗口从 3338 行拆成 `src/ui/` 下十个职责单一的模块，行为逐字不变，新功能不必再往一个巨型文件里堆。
- 93 条新界面文案翻译进全部 7 张语言表，并清掉旧 MTP 勾选框遗留的 7 条死文案：语言表与源码严格一一对应（820 个 key，缺失 0、多余 0）。

### 🐛 修复

- **排队中的下载不再被静默丢弃**：正在下载时再点第二个文件，以前什么都不发生也没有提示。
- 需要草稿文件的投机方式，在草稿缺失时不再下发 `--spec-type`。
- 俄语语言表因缺少一个尾逗号而无法解析，导致俄语用户被无声地显示成简体中文。
- **中文系统上「启动时检测残留进程」一直静默失效**：没有 llama-server 在跑时 `tasklist` 会输出 GBK 的「信息: 没有运行的任务…」，Python 内部读线程解码失败，探测结果永远是空表。现在所有按文本读取的子进程都显式指定编码，并加了静态门禁防止新代码再漏。

### 下载

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.5.15-win-x64.exe` | 单文件版（x64），无需安装 Python，双击即用 |
| `LLama-Launcher-v0.5.15-win-x64-portable.zip` | 便携版（x64），解压即用 |
| `LLama-Launcher-v0.5.15-win-arm64.exe` | 单文件版（ARM64，骁龙本 / Windows on ARM） |
| `LLama-Launcher-v0.5.15-win-arm64-portable.zip` | 便携版（ARM64），解压即用 |
| `Arm64.bat` | ARM64 一键启动脚本，与 exe 同目录双击即可（永远优先挑 arm64 包） |

---

# LLama 启动器 v0.5.14 发布说明 / Release Notes

## English

A stability release: two crash bugs found by a new end-to-end test suite are fixed, and silent failures now leave a trace.

### Fixes

- **"Validate launch file" no longer dies on an illegal port** — a `.bat` / `.sh` containing `--port 99999` or `--port 0` reached a raw `socket.bind()`, which raises `OverflowError` rather than `OSError`, so the whole check aborted with an unhandled exception instead of telling you what was wrong. The port is now range-checked first and reported as `✘ --port out of the valid range (1-65535)`. The message was translated into all 8 languages.
- **Data Statistics no longer breaks on a damaged `stats.json`** — a single malformed record (a model entry that is not an object, or string / `null` / `NaN` numbers) made the Data Statistics window raise an exception on open, and the 5-second usage timer raise again while a server was running. Bad records are now skipped when reading so everything else still shows up, and they are repaired automatically on the next write.

### Improvements

- **Silent translation failures are now visible** — when a language table failed to load in a packaged build (missing file, syntax error, empty or non-dict table), the interface quietly fell back to Simplified Chinese with no clue anywhere. The reason is now written to stderr and can be queried programmatically via `i18n.failed_languages()`, which returns `{language-code: reason}`.

### Testing

- New end-to-end suites that **really start `llama-server`** and drive the launcher through the whole OpenAI surface (`/health`, `/props`, `/slots`, `/tokenize`, `/metrics`, `/v1/models`, non-streaming and streaming `/v1/chat/completions`, legacy `/completion`, 4xx on a malformed request body), API-key auth (401 without a token, 200 with), Job Object protection plus watchdog cleanup after an external kill, exported `.bat` files executed for real, HTTPS with a generated self-signed certificate, LAN sharing on `0.0.0.0`, pill tok/s / VRAM / busy-slot readings during live generation, and interface rebuild in all 8 languages.
- Robustness coverage for broken config / model / statistics data, invalid arguments, port conflicts and residual `llama-server` processes.
- Ten suites now run serially from one command and print a pass matrix; 3 stale test scripts that asserted hardcoded model paths and shard counts no longer report false failures.

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.5.14-win-x64.exe` | Single-file build — no Python required |
| `LLama-Launcher-v0.5.14-win-x64-portable.zip` | Portable build — extract and run |
| Source code (zip / tar.gz) | Full source |

---

## 中文

稳定性版本：新增的端到端测试套件找出并修复了两个闪退问题，静默失败现在也会留下线索。

### 🐛 修复

- **修复「校验启动文件」遇到非法端口直接闪退**：脚本里写 `--port 99999` 或 `--port 0` 时会走到裸的 `socket.bind()`，抛出的是 `OverflowError`（不是 `OSError`），整个校验流程被异常打断，你看到的是程序出错而不是问题提示。现在先做 1–65535 范围校验并给出 `✘ --port 超出合法范围（1-65535）`，探测用 socket 也做了保护。新增文案已翻译进全部 8 种语言。
- **修复 `stats.json` 损坏时「数据统计」打不开**：只要有一条记录结构异常（模型条目不是对象，或数值字段是字符串 / `null` / `NaN`），打开数据统计窗口就会抛异常，服务运行期间的 5 秒统计定时器同样会反复报错。现在读取时跳过损坏条目（其余统计照常显示），并在下次写入时自动修复成正常记录。

### ⚡ 改进

- **语言包加载失败不再是静默回退**：打包后的 exe 里某张语言表加载失败（文件缺失、语法错误、表为空或类型不对）时，界面以前只是悄悄回退简体中文，任何地方都查不到原因。现在失败原因会写入 stderr，并可由 `i18n.failed_languages()` 查询到 `{语言代码: 原因}`。

### 🧪 测试

- 新增**真实启动 llama-server** 的端到端套件，覆盖完整 OpenAI 接口（`/health`、`/props`、`/slots`、`/tokenize`、`/metrics`、`/v1/models`、流式与非流式 `/v1/chat/completions`、旧版 `/completion`、异常请求体返回 4xx）、API Key 鉴权（无 token 401、带 token 200）、Job Object 进程保护与外部强杀后的看门狗清理、导出的 `.bat` 真实执行、HTTPS 自签证书、局域网 `0.0.0.0` 共享、悬浮窗生成期间的 tok/s / 显存 / 繁忙槽位读数，以及 8 种语言下的界面重建。
- 补齐坏配置 / 坏模型 / 坏统计数据、非法参数、端口冲突、残留 llama-server 进程等健壮性用例。
- 10 个套件可用一条命令串行跑完并输出通过矩阵；3 个写死模型路径与分片数的过期脚本不再误报失败。

### 下载

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.5.14-win-x64.exe` | 单文件版，无需安装 Python，双击即用 |
| `LLama-Launcher-v0.5.14-win-x64-portable.zip` | 便携版，解压即用 |
| Source code (zip / tar.gz) | 源码 |

---

# LLama 启动器 v0.5.13 发布说明 / Release Notes

## English

### New Features

- **Full multilingual interface** — a new "Language" menu offers 8 UI languages: 简体中文 / 繁體中文 / English / 日本語 / 한국어 / Русский / Español / Français, plus "Follow system language" which auto-matches the OS language on first launch. Switching applies after a confirmed restart and is remembered in `config.json` (`language`). Around 730 UI strings are translated through a lightweight built-in engine (`src/i18n.py` + `src/locales/`, the Chinese source text doubles as the lookup key); all languages ship inside the exe.

### Improvements

- Bottom action buttons and the theme button use minimum widths instead of fixed widths, so long Russian / French labels are no longer clipped and windows auto-size.
- Version number centralized: `__version__` in `src/__init__.py` is now the single source; the Windows version resource is generated at build time (hand-maintained `version_info*.txt` files removed).

### Fixes

- Fixed a startup crash caused by a loop variable shadowing the translation function in the tool-scan callback.
- Fixed swapped Korean translations for the "Browse…" and "Dark" entries.

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.5.13-win-x64.exe` | Single-file build — no Python required |
| `LLama-Launcher-v0.5.13-win-x64-portable.zip` | Portable build — extract and run |
| Source code (zip / tar.gz) | Full source |

---

## 中文

### 🆕 新增功能

- **多语言界面**：新增「语言」菜单，支持 8 种界面语言（简体中文 / 繁體中文 / English / 日本語 / 한국어 / Русский / Español / Français），并提供「跟随系统语言」首次启动自动匹配系统语言；切换后确认重启即时生效，选择记入 `config.json` 的 `language`。约 730 条界面文案全量翻译（`src/i18n.py` + `src/locales/`，中文原文即索引键，缺失译文自动回退中文），所有语言随 exe 分发。

### 🔧 改进

- 底部按钮与主题按钮改用最小宽度替代固定宽度，俄/法等长文案不再裁字，窗口自适应加宽。
- 版本号集中化：`src/__init__.py` 的 `__version__` 为唯一来源，打包时自动生成 exe 版本资源，不再手工维护 `version_info*.txt`。

### 🐛 修复

- 修复工具扫描回调中循环变量遮蔽翻译函数导致的闪退。
- 修复韩语「浏览… / 深色」两条译文错位。

### 下载

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.5.13-win-x64.exe` | 单文件版，无需安装 Python，双击即用 |
| `LLama-Launcher-v0.5.13-win-x64-portable.zip` | 便携版，解压即用 |
| Source code (zip / tar.gz) | 源码 |

---

# LLama 启动器 v0.5.01 发布说明 / Release Notes

## English

### New Features

- **Tray hover pill** — after minimizing to the tray, a 30 px always-on-top capsule stays above the taskbar showing the app icon, **LLama.cpp**, live output speed in tok/s and a status dot. Hover or click to expand a data card (speed, CPU %, memory, GPU load %, VRAM, API busy slots, model name); system stats (CPU / memory / VRAM / GPU) are shown even while the server is idle. Drag to move (position remembered), double-click to restore the main window, right-click for a menu (open / start / stop / hide / quit, start·stop auto-disabled by service state). Theme-aware and can be turned off from Advanced parameters.
- **Live output speed** — a real-time tok/s readout derived by diffing the llama-server `/metrics` generated/predicted counters, with an automatic fallback that parses the latest `eval time` log line when `/metrics` is unavailable (drops to 0 about 8 s after generation ends). Adds GPU core utilization and API busy-slot count.
- **HTTPS + LAN sharing** — an "Enable HTTPS" toggle generates a self-signed key/cert into `certs/` (via `cryptography`, lazy-loaded) and wires `--ssl-key-file` / `--ssl-cert-file` through the command builder, health checks, browser URLs and opencode config. A "LAN sharing" toggle sets the host to `0.0.0.0` and shows the reachable `http(s)://<local-ip>:<port>` address.
- **Richer GGUF info** — supports Unsloth dynamic quantization (`UD-*`, `Q4_K_XL`, …) and skips the huge vocab/merge arrays for much faster parsing (recording the vocab size instead). Displays parameter count, license, quantizer, base model, block count, embedding / feed-forward size, attention heads + GQA, head dims, RoPE base, MTP/NextN layers, SSM state, tensor count, GGUF version, description and model URL.
- **Reorderable bottom tabs** — drag tabs to reorder; the order is persisted to `config.json` (`tab_order`) and restored next launch.
- **Online model query toggle** — the model-info pane gains a "query online" checkbox that auto-fetches HuggingFace details when a model is selected.
- **Updater target directory** — the llama.cpp updater honors a custom `updater_target` directory when set and valid.
- **More robust one-click launch** — `一键启动.bat` now locates the standalone exe via wildcards, falls back to `.venv` / portable / PATH Python, and self-heals missing PyQt6 dependencies.

### Improvements

- Launch-file validator recognizes `--ssl-key-file` and `--ssl-cert-file`; opencode config and Web UI/API links switch to `https` when HTTPS is enabled.
- Main-page 9th button now opens the Data Statistics window; "Model Stats" was renamed to "Data Statistics".
- Added `src/net_utils.py` (local IP discovery + self-signed certificate generation) and `src/pill.py` (tray hover pill).
- New dependency: `cryptography>=41` (also added to PyInstaller `hiddenimports`).

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.5.01-win-x64.exe` | Single-file build — no Python required |
| `LLama-Launcher-v0.5.01-win-x64-portable.zip` | Portable build — extract and run |
| Source code (zip / tar.gz) | Full source |

---

## 中文

### 🆕 新增功能

- **托盘悬浮小窗**：点「×」收进托盘后，屏幕右下角常驻一个 30 像素高的置顶胶囊，最左为程序图标、随后显示「LLama.cpp」与实时输出速度 tok/s，并有状态圆点。鼠标悬停或单击展开数据卡片（速度、CPU%、内存、GPU 负载%、显存、API 接入数、模型名）；CPU / 内存 / 显存 / GPU 为实时系统数据，服务未运行时也照常显示。可拖动记忆位置、双击返回主界面、右键菜单（打开/启动/停止/隐藏/退出，启动·停止按服务状态自动置灰）。配色跟随主题，可在高级参数中关闭或重新开启。
- **实时输出速度**：对 llama-server 的 `/metrics` 生成计数器做差分得到 tok/s；旧版无 `/metrics` 时自动回退解析最新 `eval time` 日志行（生成结束约 8 秒后归零）。同时新增 GPU 核心利用率与 API 并发占用数。
- **HTTPS + 局域网共享**：勾选「启用 HTTPS」时用 `cryptography`（惰性加载）在 `certs/` 生成自签名证书，并把 `--ssl-key-file` / `--ssl-cert-file` 贯通到命令生成、健康检查、浏览器地址与 opencode 配置；勾选「局域网共享」时 host 自动切为 `0.0.0.0`，并显示可访问的 `http(s)://<本机IP>:<端口>` 地址。
- **更完整的 GGUF 信息**：支持 Unsloth 动态量化（`UD-*`、`Q4_K_XL` 等），跳过超大词表/merges 数组以显著提速（同时记录词表大小）。展示参数量、许可证、量化者、基础模型、层数、嵌入/前馈维度、注意力头与 GQA、头维度、RoPE 基数、MTP/NextN 层、SSM state、张量数、GGUF 版本、简介与模型主页。
- **底部标签可拖动排序**：拖动调整标签顺序，持久化到 `config.json` 的 `tab_order`，下次启动自动恢复。
- **联网查询开关**：模型信息区新增「联网查询」勾选框，选择模型后自动向 HuggingFace 拉取补充信息。
- **更新器自定义目标目录**：llama.cpp 更新器在配置 `updater_target` 非空且有效时优先安装到该目录。
- **一键启动更健壮**：`一键启动.bat` 用通配符定位单文件 exe，依次回退 `.venv` / 便携 / PATH 中的 Python，并在缺少 PyQt6 时自动补装依赖。

### 🔧 改进

- 启动文件校验器识别 `--ssl-key-file`、`--ssl-cert-file`；启用 HTTPS 时 opencode 配置与 Web/API 链接同步改用 `https`。
- 首页第 9 个按钮改为打开「数据统计」窗口；原「模型统计」统一更名为「数据统计」。
- 新增 `src/net_utils.py`（本机 IP 探测 + 自签名证书生成）与 `src/pill.py`（托盘悬浮小窗）。
- 新增依赖 `cryptography>=41`（同时加入 PyInstaller `hiddenimports`）。

### 下载

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.5.01-win-x64.exe` | 单文件版，无需安装 Python，双击即用 |
| `LLama-Launcher-v0.5.01-win-x64-portable.zip` | 便携版，解压即用 |
| Source code (zip / tar.gz) | 源码 |

---

# LLama 启动器 v0.4.25 发布说明 / Release Notes

## English

### New Features

- **Chat-template support** — a new Advanced row for `--jinja`, thinking effort (`--chat-template-kwargs {"reasoning_effort":"low|medium|high"}`) and `--reasoning-budget`. The model's `tokenizer.chat_template` is auto-detected from the GGUF: a model without a template disables the Jinja checkbox, and a model without `reasoning_effort`/`enable_thinking` disables the effort/reasoning-budget controls. Thinking effort is hard-bound to Jinja and is never sent without `--jinja`.
- **Import launch file** — new button at position 7 plus `Tools → Import launch file (.bat)…`: parse an existing `.bat/.cmd/.ps1/.sh/text` file and apply its `llama-server` parameters (model, mmproj, context, sampling, KV cache, chat template, …) back into the UI. UTF-8/GBK aware; the API key is intentionally not imported.
- **Friendlier residual-process prompt** — the dialog now offers a "don't ask again" checkbox persisted to `config.json`, and Advanced parameters has a new "check residual processes on startup" toggle to re-enable it.
- **Port-in-use suggestion** — when the configured port is occupied, a free port is suggested and, on confirmation, the main-window port is updated automatically (new Advanced toggle).
- **Aspect-ratio ad image** — the right-side image now stretches horizontally only and keeps its original proportions.
- **Launch-file validator** recognizes `--jinja`, `--chat-template-kwargs` and `--reasoning-budget`.

### Improvements

- Advanced parameters gained two rows: chat template (Jinja / thinking effort / reasoning budget) and startup behavior (residual check / port suggestion).

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.4.25-win-x64.exe` | Single-file build — no Python required |
| `LLama-Launcher-v0.4.25-win-x64-portable.zip` | Portable build — extract and run |
| Source code (zip / tar.gz) | Full source |

---

## 中文

### 🆕 新增功能

- **对话模板支持**：高级参数新增一行，支持 `--jinja`、思考强度（`--chat-template-kwargs {"reasoning_effort":"low|medium|high"}`）与推理预算（`--reasoning-budget`）。选择模型后自动检测 GGUF 的 `tokenizer.chat_template`：无模板则禁用 Jinja 勾选；无 `reasoning_effort`/`enable_thinking` 则禁用思考强度与推理预算。思考强度与 Jinja 强绑定，未开 Jinja 不会发送该参数。
- **导入启动文件**：底部 7 号位 + 菜单「工具 → 导入启动文件 (.bat)…」，解析已有 `.bat/.cmd/.ps1/.sh/文本` 文件并把 `llama-server` 参数（模型、视觉模型、上下文、采样、KV 缓存、对话模板等）回填到界面；自动兼容 UTF-8/GBK，API Key 出于安全不导入。
- **残留进程提示优化**：弹窗新增「不再提示」（写入 `config.json`）；高级参数新增「启动时检测残留进程」开关，可随时重新开启。
- **端口占用建议**：端口被占用时建议一个可用端口，确认后自动更新主界面端口号（高级参数新增开关）。
- **广告位图片按比例缩放**：右侧图片仅横向铺满、保持原始比例，不再纵向拉伸。
- **启动文件校验器** 识别 `--jinja`、`--chat-template-kwargs`、`--reasoning-budget`。

### 🔧 改进

- 高级参数区新增两行：对话模板（Jinja / 思考强度 / 推理预算）与启动时行为（残留检测 / 端口建议）。

### 下载

| 文件 | 说明 |
|------|------|
| `LLama-Launcher-v0.4.25-win-x64.exe` | 单文件版，无需安装 Python，双击即用 |
| `LLama-Launcher-v0.4.25-win-x64-portable.zip` | 便携版，解压即用 |
| Source code (zip / tar.gz) | 源码 |

---

# LLama 启动器 v0.3.85 发布说明 / Release Notes

> 版本 / Version: v0.3.85 · 发布日期 / Released: 2026-09-19

---

## English

### New Features

- **Six color themes** — independent `src/themes.py` with Dark / Light / Orange / Green / Gray / Brown. All palettes share identical metrics, so switching never changes the layout size. The Light theme uses darker borders for clear separators.
- **Redesigned Model Download tab** — two-column layout (left: repositories, right: files inside the selected repo). Three-field search (A organization/author, B model name/version, C auxiliary keyword) with AND/OR matching; per-page count selector; Load more; Open download directory.
- **File table with per-row actions** — file name / size / installed / download / progress columns; header-click sorting; resumable per-file downloads. Clicking an already-downloaded file sets it as the main model and runs the full follow-up logic.
- **Repository info + operation log** below the two columns, with a draggable splitter to adjust the ratio. "Last updated" is now populated (HF `full=true`).
- **Custom download directory** — defaults to the main page's model directory, with a per-repository subfolder.
- **MTP detection broadened** — recognizes `mtp` / `nextn` / `next_n` / `eh_proj` / `shared_head` tensors and `nextn_predict_layers` metadata; MTP-capable models can enable it, and detection misses no longer force-disable the checkbox.
- **Ad slot fills horizontally** next to the launch buttons.

### Improvements

- Window default size set to 1280 × 1280.
- Generation-parameters grid redistributed so labels are never clipped.
- Advanced-parameters area compacted: continuous batching / mlock / mmap / MTP + status on one row; CPU threads and API Key no longer dominate the width (even column distribution).
- Launch buttons compressed (150 → 120 px).
- Spin-box up/down arrows explicitly drawn — both increment and decrement are visible and clickable.
- Model path shown at the left of the status bar.
- Model sorting moved next to the main-model selector.
- Theme switching no longer resizes the window.
- Tab labels enlarged/boldened; group-box titles (Basic / Multi-GPU / Advanced) bold and larger.

### Fixes

- Residual-process dialog no longer appears on every startup: the version/`--list-devices` probe processes are excluded from residual detection.
- Export launch file no longer creates an extra `.ico` next to the `.bat`; the shortcut uses the launcher's embedded icon.
- Config JSON now includes `custom_tools`, `opencode_workdir`, `last_download_dir`.

### Downloads

| File | Description |
|------|-------------|
| `LLama-Launcher-v0.3.85-win-x64.exe` | Single-file build — no Python required |
| `LLama-Launcher-v0.3.85-win-x64-portable.zip` | Portable build — extract and run |
| Source code (zip / tar.gz) | Full source |

---

## 中文

## 🎨 主题配色（新增）
- 独立配色文件 `src/themes.py`，内置 **深色 / 浅色 / 橙色 / 绿色 / 灰色 / 棕色** 六套方案
- 状态栏「🎨 主题」菜单选择，切换**不改变布局尺寸**；浅色边框加深、分割线清晰

## ⬇️ 模型下载页改版
- **左右双列**：左=模型仓库，右=仓库内文件
- **三栏检索**：A 组织/作者、B 模型名称/版本、C 辅助关键词，支持「并 / 或」匹配
- **每页数量**可选，「加载更多」「打开下载目录」
- 文件表：文件名 / 大小 / 已安装 / 下载 / 进度，**表头点击排序**；每行独立下载与进度，支持断点续传
- **点击已安装文件**即切换为主模型，并执行原有后续逻辑
- 下方新增「仓库信息」「操作日志」，并带**可上下拖动的比例条**
- 下载目录默认 = 主页「模型目录」，按仓库名建子文件夹

## 🧩 界面与参数
- 窗口默认尺寸 **1280 × 1280**
- 生成参数区重新排布，标签不再被隐藏；高级参数区压缩，连续批处理/mlock/mmap/MTP 同行
- CPU线程 / API Key 不再过宽，各控件平均分布；底部十个按钮压缩宽度，右侧广告位横向填充
- 模型路径显示在底部状态栏左侧；排序移到主模型右侧
- 六个标签字号加大加粗；分组标题（基本参数/多显卡/高级参数）加粗加大
- 数值框上下箭头显式绘制，加/减都可见可点

## 🛠️ 修复
- 每次启动误报「残留进程」已修复（排除版本/设备探测进程）
- 导出启动文件不再产生多余 `.ico` 图标文件
- 配置文件补齐 `custom_tools` / `opencode_workdir` / `last_download_dir`
- 「最近更新」列现可正确显示

---

# LLama 启动器 v0.2.0 发布说明 / Release Notes

## 🆕 新增功能 New Features

### HuggingFace 模型下载
- 内置 HF 浏览/搜索/下载，支持按下载量、点赞数排序
- 断点续传（HTTP Range + .part），多文件队列
- 默认组织：unsloth，可自定义保存目录

### llama.cpp 在线更新器
- 一键下载任意 GitHub Release 版本或分支源码 zip
- 安全安装模式：仅覆盖同名文件，自动 .bak 备份，不碰模型和配置
- 分支源码模式下载到独立 `llama.cpp-<branch>` 子目录

### 使用统计窗口（工具 → 模型统计）
- 按模型统计打开次数、使用时长、输入/输出 token 数
- 按时段/天/月维度查看，支持 CSV 导出

### KV Cache 量化
- K/V cache 独立类型设置（`-ctk` / `-ctv`），支持 q4_0、q8_0、f16 等量化格式，显著降低显存占用

### MTP 多 Token 预测
- 自动检测 GGUF 中的 MTP tensor（支持分片文件）
- 可用时启用 `--spec-type draft-mtp` 投机解码加速

### 多 GPU 面板
- 通过 `llama-server --list-devices` 检测设备
- 单卡指定、split 模式（`-sm`）、tensor-split 权重分配（`-ts`）、主 GPU 索引（`-mg`）

### 上下文预设 + VRAM 推荐
- 根据可用显存一键选择 16K–512K 上下文长度
- 与上下文输入框双向绑定

### 采样预设
- 精确 / 均衡 / 创意 三档一键切换

### Flash Attention & 连续批处理
- `-fa on/off` 和 `--cont-batching` 高级参数开关

### 系统托盘最小化
- 关闭窗口缩入托盘，托盘菜单支持显示/启动/停止/退出

### 深色 / 浅色主题
- 状态栏灯泡按钮一键切换

### 导出命令为 .bat
- 将生成的完整命令行保存为 .bat 文件到任意路径

### 配置导出 / 导入（.aic）
- 全量备份和恢复所有设置为便携 JSON 文件

### 在线模型查询
- HuggingFace 查询模型简介/下载量/点赞数（7天缓存，离线降级）

### BAT 校验器
- 执行前验证导出的 .bat 文件完整性

## 🔧 改进 Improvements

- 视觉模型配对增加 embedding 维度一致性检查，不匹配时红色警告并拦截启动
- 模型列表默认自然排序（目录+文件名），可选大小降序/仅名称
- Agent 工具选择跨会话记忆
- 日志按天归档：`logs/运行日志-YYYYMMDD.log`
- 自定义应用图标和广告位

## ⚙️ 技术改进 Technical

- Windows Job Object (KILL_ON_JOB_CLOSE) 确保进程树清理，崩溃后立即释放显存
- GGUF header 离线解析架构、上下文长度、量化格式、参数量
- HTTP Range 断点续传下载器

---

# LLama Launcher v0.2.0 Release Notes

## New Features

### HuggingFace Model Download
- Built-in HF browse/search/download with sorting by downloads/likes
- Resumable downloads (HTTP Range + .part), multi-file queue
- Default org: unsloth, customizable save directory

### llama.cpp In-App Updater
- One-click download of any GitHub Release or branch source zip
- Safe install mode: only overwrites same-named files with auto .bak backup; never touches models/configs
- Branch source mode downloads to dedicated `llama.cpp-<branch>` subdirectory

### Usage Statistics Window (Tools → Model Stats)
- Per-model open count, usage time, input/output tokens from llama-server logs
- Hour/day/month breakdown with scope filters; CSV export

### KV Cache Quantization
- Independent K/V cache types (`-ctk` / `-ctv`) supporting q4_0, q8_0, f16 and other quantized formats for reduced VRAM usage

### MTP Multi-Token Prediction
- Auto-detects MTP tensors in GGUF files (shard-aware)
- Enables `--spec-type draft-mtp` speculative decoding when available

### Multi-GPU Panel
- Device detection via `llama-server --list-devices`
- Single-card pinning, split mode (`-sm`), tensor-split weights (`-ts`), main GPU index (`-mg`)

### Context Presets with VRAM Recommendation
- One-click context length presets (16K–512K) based on available VRAM
- Two-way binding with the context length field

### Sampling Presets
- Precise / Balanced / Creative one-click sampling parameter sets

### Flash Attention & Continuous Batching
- `-fa on/off` and `--cont-batching` controls in advanced parameters

### Tray Minimize
- Closing window minimizes to system tray; menu supports show/start/stop/quit

### Dark / Light Theme
- Toggle via light-bulb button in status bar

### Export Command as .bat
- Save the generated command line to a .bat file at any path

### Config Export / Import (.aic)
- Full backup and restore of all settings as portable JSON-based file

### Online Model Lookup
- HuggingFace query for model info/downloads/likes (7-day cache, offline fallback)

### BAT Validator
- Validates exported .bat files before execution

## Improvements

- Vision model pairing: embedding-dimension consistency check with red warning and pre-start interception on mismatch
- Model list natural sorting by default; size-descending and name-only options available
- Agent tool selection remembered across sessions
- Per-day log files: `logs/运行日志-YYYYMMDD.log`
- Customizable app icon and ad slot

## Technical

- Windows Job Object (KILL_ON_JOB_CLOSE) ensures process tree cleanup, immediate VRAM release on crash
- GGUF header parser reads architecture, context length, quantization format, parameter count offline
- Resumable HTTP downloader with .part temp files and Range request support
