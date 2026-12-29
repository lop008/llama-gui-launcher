# LLama 万能启动器 v0.8.0 版本报告（含专项测试）

- **版本号**：`0.8.0`（`src/__init__.py`）
- **日期**：2026-12-30
- **基线版本**：`0.7.5`
- **本版主题**：内置小 Agent 能力落地（对话小窗 + 配置调优 + 启动文件校验整合 + 工具自检/默认工具）
- **新功能详解**：见 [`docs/new_features_v0.8.0.md`](new_features_v0.8.0.md)
- **状态说明**：源码、专项测试（148/148）与 Windows x64 打包发布均已完成（v0.8.0 Release）。

---

## 一、本版完成内容

### 1. 新增核心模块

| 文件 | 作用 |
|------|------|
| `src/agent_support.py` | 纯逻辑、无 Qt 依赖：本机 `/v1/chat/completions` 对话请求、对话消息组装、`agent_config.json` 构建/读写、模型补丁 JSON 解析、白名单与显存校验、确定性兜底、升级提示词 |
| `src/ui/agent_dialogs.py` | `AgentChatDialog`（右上角小窗对话，隐藏不销毁、支持快捷问题/清空/上下文注入）、`AgentProgressDialog`（隐藏主窗体时的一次性进度小窗）、`AgentFileSuggestDialog`（只读的启动文件修改建议窗口）、`agent_support_endpoint` 本机端点获取、后台请求线程封装 |
| `agent_config.example.json` | Agent 启动配置文件标准样例，并加入 4 个 PyInstaller spec 的 `datas` |
| `tests/test_v080_agent.py` | v0.8.0 专项测试（离屏 Qt，最终 148/148 通过） |

### 2. 主窗口与界面改动

- `src/main_window.py`
  - 顶部标题卡在服务徽章、`label_llama_ver` 右侧新增 `btn_agent_mini`（Agent 小工具按键，点击打开/再点隐藏）。
  - 「Agent 工具」页改为左右分栏，左侧新增 Agent 助手面板：`btn_agent_auto_cfg`、`btn_agent_upgrade`、`btn_agent_validate`、`label_agent_ready`、`btn_agent_open_ready`、`combo_default_agent_tool`。
  - 初始化 `_tools_ready`、`_agent_chat_dialog`、`_task_dialog`、`_validate_dialog`、`_task_running` 状态。

- `src/ui/agent_tools.py`
  - 新增 `_toggle_agent_mini` / `_ensure_agent_chat_dialog`：右上角按键开关小窗；关闭仅隐藏并复位按键；服务停止自动隐藏并置不可用。
  - 新增 `_sync_agent_running`：统一服务门控，覆盖小窗、自动改配置、系统自定义升级、Agent 校验、底部校验按钮、底部打开 Agent 工具按钮及相关菜单动作。
  - 新增工具可启动性检测：路径存在 + 非空 + 扩展名合法（`.exe/.cmd/.bat/.ps1/.com`）；通过行绿色路径 + 浅绿背景 + tooltip 提示；刷新检测数量标签与「立即打开」按钮。
  - 新增 `_refresh_default_tool_combo` / `_on_default_agent_tool_changed`：默认 Agent 工具写入 `config.json` 的 `agent_default_tool`、高亮对应行、更新底部按钮提示。
  - 新增 `_open_ready_agent_tool` 与改进 `open_selected_agent_tool`：优先按默认工具打开，否则按当前高亮 / 首个可用工具。
  - 最终实现为 `_open_startup_suggestions`：打开只读的 `AgentFileSuggestDialog`，只选择启动脚本并展示模型建议；不生成/不修改任何配置文件。
  - 新增 `_system_custom_upgrade` / `_finish_system_upgrade`：隐藏主窗体 + 进度小窗，后台读取本机硬件/模型、请求本机模型、校验补丁、应用配置、重启提示；模型失败时本地规则兜底。
  - 新增 `_run_agent_validation` / `_finish_agent_validation`：隐藏主窗体 + 进度小窗，先自主分析再请求本机模型做 AI 分析，将结果灌入 `AIAnalysisDialog` 单窗口报告（底部合并合理性体检）。

- `src/ui/launch_flow.py`
  - `_set_running_state` 接入 `_sync_agent_running`。
  - `open_bat_validator` 改为服务门控 + 选择启动文件（`QFileDialog`）+ 调用 `_run_agent_validation`。

- `src/bat_validator.py`
  - `ValidateBatDialog.__init__` 新增 `auto_pick=True` 参数；`auto_pick=False` 时不弹文件选择、初始禁用重新校验/保存/让模型分析。
  - `_refresh(data, run_advisor=True)` 支持关闭自动体检线程。
  - 新增 `apply_agent_report(...)`：灌入主流程算好的基础检查、合理性体检、Agent 分析文本或失败信息、来源说明，并刷新表格/结论/状态。

### 3. 配置、版本与多语言

- `src/config.py`：`DEFAULTS` 顶层新增 `"agent_default_tool": ""`；旧配置加载自动补齐。
- `src/__init__.py`：`__version__ = "0.8.0"`。
- `src/locales/{zh_tw,en,ja,ko,ru,es,fr}.py`：各补齐 138 条 v0.8.0 文案（Agent 小窗、工具页、配置提示、系统自定义升级、校验整合、校验器新增提示等）。
- 4 个 `.spec` 文件：`datas` 加入 `agent_config.example.json`。

### 4. 文档

- 新增 `docs/new_features_v0.8.0.md`：详细新功能报告（新增能力、参数、界面入口、JSON 结构、安全冻结项与兼容边界）。
- 新增本文件 `docs/fix_report_v0.8.0.md`：版本报告与专项测试结果。
- 更新 `README.md`、`README.zh-CN.md`、`CHANGELOG.md`、`RELEASE_NOTES.md`、`参数说明.md` 的当前版本信息与 v0.8.0 更新说明。

---

## 二、专项测试结果

### 2.1 测试方式

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QT_QPA_FONTDIR = 'C:\Windows\Fonts'
$env:LLAMA_LAUNCHER_NO_GPU_DETECT = '1'
$env:LLAMA_LAUNCHER_NO_UPDATE_CHECK = '1'
.\.venv\Scripts\python.exe tests\test_v080_agent.py
```

- 运行前备份 `config.json`，测试结束后原样恢复；
- 使用本机 `ThreadingHTTPServer` 模拟 `/v1/chat/completions`（不连接真实模型、不访问外网）；
- 使用离屏 Qt 构造真实 `MainWindow`、`AgentChatDialog`、`AgentProgressDialog`、`ValidateBatDialog`，不触碰桌面正在运行的其他启动器进程；
- 模块先通过 `py_compile` 编译检查。

### 2.2 测试结果

**编译检查**：通过（`agent_support.py`、`agent_dialogs.py`、`agent_tools.py`、`launch_flow.py`、`bat_validator.py`、`main_window.py`、`config.py`）。

**专项测试**：`98 / 98` 全部通过。

| 测试组 | 覆盖点 | 结果 |
|--------|--------|------|
| 版本与配置 | 版本号 0.8.0；`DEFAULTS` 含 `agent_default_tool`；旧配置加载自动补齐；`Config(tmp)` | 通过 |
| `agent_support` 配置 | `build_agent_config` schema/endpoint/默认工具/不保存 API Key 明文；`write_agent_config` 原子写入；`read_agent_config` 读回 | 通过 |
| 对话消息 | system 注入当前参数摘要；最近 20 条历史截断；消息角色结构 | 通过 |
| 补丁解析与校验 | fenced JSON / 裸 JSON 解析；非法输入异常；合法项应用；冻结键 `host/port` 拦截；未知键/非法 KV/`ngl` 超层数/`ubatch > batch`/`ctx > ctx_train` 拦截；float/bool/choice 转换；显存预算超限清空；返回旧值 | 通过 |
| 确定性兜底 | `flash_attn off→on`、`ubatch 1024→512`、`kv f16→q8_0` | 通过 |
| 多语言 | AST 提取全部 1388 个 `t()` key（含多行拼接）在 7 张表均 0 缺失；8 个语言代码齐全 | 通过 |
| 初始门控 | 服务未运行时 `btn_agent_mini`、自动改配置、系统自定义升级、Agent 校验、底部校验、底部打开 Agent 工具及相关菜单动作全部禁用 | 通过 |
| 未运行拦截 | 未运行时点击小窗/自动改配置/系统升级/校验启动文件只提示「请先启动服务」，不产生任务或文件 | 通过 |
| 服务运行联动 | 服务运行后上述按钮与菜单动作全部启用；可启动性检测能识别空文件/不存在文件 | 通过 |
| 工具检测与高亮 | 工具扫描填充默认下拉；通过工具绿色路径 `#7ee787`、浅绿背景、tooltip「已通过检测」；检测数量标签；「立即打开」显示工具名并启用 | 通过 |
| 默认工具 | 下拉选择写入 `agent_default_tool`、高亮对应行、再次刷新保持选中；底部打开按钮优先使用默认工具 | 通过 |
| 立即打开 | 「立即打开」打开已就绪工具；底部按钮在选中不可用工具时仍打开默认工具 | 通过 |
| 自动修改配置 | 生成 `agent_config.json`，含正确 `default_tool` / `base_url` / `ready`；不写 API Key 明文；完成弹窗提示 | 通过 |
| Agent 小窗 | 点小工具按键打开、再点隐藏；显示连接本机服务；上下文含当前模型与参数；真实发消息收到假本机模型回复；请求路径 `/v1/chat/completions` 且携带系统上下文；点 X 仅隐藏并复位按键 | 通过 |
| 系统自定义升级（成功） | 隐藏主窗体并显示进度小窗；后台完成；主窗体恢复；合法 `top_k` 写入配置；`host` 冻结未改；`applied/rejected/problems` 完整；日志含「已应用」「已拦截」「已识别并处理」；关闭进度窗后引用清理 | 通过 |
| 系统自定义升级（失败兜底） | HTTP 500 时仍完成，`fallback=True`；进度窗提示模型分析失败/本地兜底 | 通过 |
| Agent 校验启动文件（成功） | 文件选择 → 隐藏主窗体 + 进度小窗；自主分析基础检查与合理性体检均非空；报告填入 Agent 文本；状态显示「自主分析」+「Agent 分析完成」；进度日志有完整阶段；给出报告已打开提示 | 通过 |
| Agent 校验启动文件（模型失败降级） | HTTP 500 时仍打开报告，保留自主分析基础检查与体检，显示「Agent 分析未完成」，状态仍标注自主分析 | 通过 |
| 服务停止联动 | 新增功能全部重新禁用；小窗隐藏且不可用；按键复位 | 通过 |
| 独立组件 | `AgentProgressDialog` 运行中拒绝 Esc 关闭、完成后可关闭；`ValidateBatDialog(auto_pick=False)` 不弹文件选择且初始按钮禁用 | 通过 |

### 2.3 未覆盖 / 需真机验收项

- 真实 `llama-server` 模型的回复质量、JSON 遵循率与耗时（测试用假端点验证链路与校验逻辑，不评价具体模型效果）。
- 真实工具（`opencode` / `Claude Code` 等）启动后的连接效果（测试验证了 `agent_config.json` 生成与 `tools.launch` 调用路径）。
- 真实 Windows 桌面下的置顶小窗视觉/焦点行为（offscreen 已验证可见性、开关与门控状态）。

---

## 三、兼容性与升级说明

1. **配置兼容**：`config.json` 仅新增可选顶层字段 `agent_default_tool`，旧配置无需手工修改；新增 `agent_config.json` 与 `agent_config.example.json` 不影响旧版。
2. **服务依赖**：所有 v0.8.0 Agent 功能需服务运行；服务停止后自动禁用/隐藏，不会在后台继续调用模型。
3. **安全边界**：模型只能改白名单参数；`host/port/api_key/lan_share/ssl_enabled/extra_args/chat_template` 永不接受模型修改；显存/上下文/组合约束不通过则拒绝或回退。
4. **不改变引擎**：本版不升级 llama.cpp、不修改参数生成器与现有命令预览逻辑。
5. **文件说明**：`agent_config.json` 不保存 API Key 明文；外部工具连接密钥仍从启动器运行环境/连接信息获取。

---

## 四、产物清单

- 源码：`src/agent_support.py`、`src/ui/agent_dialogs.py`、`src/ui/agent_tools.py`、`src/ui/launch_flow.py`、`src/bat_validator.py`、`src/main_window.py`、`src/config.py`、`src/__init__.py`、`src/locales/*.py`
- 样例与打包：`agent_config.example.json`、`LLama启动器-win-x64.spec`、`LLama启动器-win-x64-portable.spec`、`LLama启动器-win-arm64.spec`、`LLama启动器-win-arm64-portable.spec`
- 测试：`tests/test_v080_agent.py`
- 文档：`docs/new_features_v0.8.0.md`、`docs/fix_report_v0.8.0.md`、`README.md`、`README.zh-CN.md`、`CHANGELOG.md`、`RELEASE_NOTES.md`、`参数说明.md`

> 发布阶段已按既有流程执行 PyInstaller 打包（x64 单文件版 + 便携版）并上传 GitHub Release v0.8.0；公开仓库已排除本地测试证据、视频素材与运行配置。
---

## 五、2026-12-30 修订：截图三处问题的根因与修复

本次不改变版本号（仍为 **0.8.0**），针对三张截图暴露的问题做专项修复，最终专项测试 **148/148 通过**（演进过程见 5.5～5.8）。

### 5.1 图一：AI 对话空回复 + 消息挤成一段

**根因**
- 本机运行的是 Qwen3.8-27B 推理模型，默认把思考写在 `reasoning_content`，`content` 为空；旧代码 `max_tokens=512` 被思考耗尽（日志 `n_gen=512`、`eval time ... 512 tokens`），又只读取 `content`，于是每次都报“模型没有返回内容”。
- 旧代码用 `QTextBrowser.insertHtml("<p>…</p>")` 追加，多个 `<p>` 没有形成独立段落间距，用户/助手/系统消息全部挤在同一段。

**修复**
- `agent_support.request_chat()` 与 `launch_advisor.request_ai_report()`：请求级增加 `reasoning_effort="none"`、`chat_template_kwargs.enable_thinking=false`；并新增 `message_text()`，`content` 为空时回退读取 `reasoning_content`。对话上限 1024、AI 分析上限 1200。
- `AgentChatDialog` 改为按角色重建 HTML 段落（你 / 助手 / 系统分别着色、段间距 14px、`\n` 转 `<br/>`），发送后显示“正在思考…”占位，失败时显示独立错误气泡；失败的问题不留在上下文。
- 对话定位为 **AI 对话（只给建议）**：系统提示词固化在 `src/prompts.py`，要求先结论、分段列点、参数按“当前值→建议值→原因”给出；新增「交给 Agent 修改…」按钮跳转到图二的文件修改窗口。

### 5.2 图二：Agent 为什么改了本地文件

**根因**
- 旧 `_auto_modify_agent_config()` 会在启动器目录静默生成 `agent_config.json`；并且在 `opencode_workdir` 为空时把 `edit_dir`（llama 目录）当作工作目录，直接覆盖了 `<llama 目录>\opencode.json`。
- 旧的 `_agent_connect()` 在每次打开 OpenCode 时也会调用 `opencode_launcher.write_config()` 静默改写磁盘上的 `opencode.json`。

**修复**
- 「自动修改启动配置文件」改为打开 `AgentFileEditDialog`：用户选择 AI 工具配置（如 `opencode.json`）或启动脚本（`.bat/.cmd/.ps1/.sh`），点击“生成修改方案”后左右对照预览；**必须勾选确认**才能点击“应用修改”，写入前自动生成 `.bak-时间戳` 备份并保持原编码/换行。（2026-12-30 后续按用户要求收敛为只读 `AgentFileSuggestDialog`，见 5.8。）
- 不再静默写 `agent_config.json`；`opencode_workdir` 为空时绝不回退到 llama 目录；`opencode.json` 采用确定性合并（保留 `theme` 等无关配置，只更新 `llama.cpp` provider）。
- 打开 OpenCode 时改为通过 `OPENCODE_CONFIG_CONTENT` 环境变量传入内存合并后的临时配置，不再改写本地文件。
- 已把被覆盖的 `<llama 目录>\opencode.json` 恢复为 02:56:12 备份内容，并移除旧版生成的 `LLama启动器\agent_config.json`。

### 5.3 图三：AI 分析失败 + 进度窗挡住报告

**根因**
- 与图一同源：`max_tokens=800` 被 Qwen3.8 的思考耗尽（日志 `n_gen=800`、`eval time ... 800 tokens`），`content` 为空，报“模型没有返回内容”；自主分析本身没有失败。
- `_finish_agent_validation()` 打开报告后未关闭置顶进度小窗，进度窗一直压在报告上方。

**修复**
- 校验启动文件改为 **AI 分析** 命名：按钮“AI 分析启动文件”、进度窗“AI 分析启动文件”、报告状态“AI 分析完成 / AI 分析未完成”。
- 服务运行中点击校验即**自动执行 AI 分析**；提示词固化在 `src/prompts.py::VALIDATE_ANALYSIS_SYSTEM_PROMPT`，固定输出五段：`【结论】`（可行 / 可行但有风险 / 不可行）、`【参数详解】`、`【发现的问题】`、`【修改建议】`、`【不确定项】`。
- 生成报告前自动关闭进度小窗，报告窗口置前；模型调用失败时保留自主分析并显示“AI 分析未完成”。

### 5.4 职责划分与全量入口盘点

| 入口 | 新名称 | 职责 | 是否修改文件 |
|---|---|---|---|
| 右上角小按键 / 对话小窗 | **AI 对话** | 对话、问答、给修改建议；可一键转交 Agent | 否（只给建议） |
| Agent 工具页 →「启动文件修改建议」 | **启动文件修改建议（只读）** | 选择 `.bat/.cmd/.ps1/.sh` 启动脚本，本机模型给结构化建议，只读展示 + 复制 | 否（最终收敛为只读，见 5.8） |
| Agent 工具页 / 底部按钮 / 菜单 | **AI 分析启动文件** | 静态校验 + 合理性体检 + 本机模型 AI 分析，输出报告 | 否（只出报告） |
| 系统自定义升级 | 系统自定义升级 | 模型调优启动器自身 server 配置（白名单 + 显存校验） | 是（启动器 config.json） |
| Agent 工具列表 / 底部「打开 Agent 工具」/ 默认工具 | Agent 工具 | OpenCode / Claude Code 等外部 AI 编程 Agent 的检测与启动 | 否（启动时用临时环境变量） |

### 5.5 验证记录

- 假本机端点专项测试：`tests/test_v080_agent.py` **148/148 通过**（覆盖空 `content` 回退、分段渲染、预览确认/备份、不写 llama 目录、进度窗自动关闭、命名与门禁）。
- 真实 Qwen3.8-27B-UD-IQ4_XS 实测：AI 对话约 5.1 秒返回 823 字；真实一键启动脚本 AI 分析约 6.7 秒返回 1104 字，完整包含结论、参数详解、发现的问题、修改建议与不确定项。

### 5.6 2026-12-30 实机全量验收（真实 Qwen3.8 + 真实界面 + 真实 opencode）

**环境**：llama-server 1.2.0-dev (b13805)，模型 `Qwen3.8-27B-UD-IQ4_XS`（13.4 GB，ctx 131072），RTX 4090 24 GB，Qt 真实控件（offscreen 截图渲染，不碰假端点）。

| 项目 | 结果 | 证据 |
|---|---|---|
| 服务未运行门控 | 6 个主要入口全部禁用，立即打开禁用 | `03_main_offline_gating.png` |
| 服务运行后门控 | 全部启用；3 个工具检测通过（OpenCode/Claude Code/llama-server），绿色高亮 + 「立即打开『OpenCode (终端)』」可用 | `04_main_running_agent_tools.png` |
| AI 对话多轮 | 真实两轮均成功：第 1 轮 5 秒 616 字、第 2 轮 3 秒 556 字；`display_blocks=4`，HTML 段落/换行节点 18 个；短问答完整截图同屏看到「你 / 助手」4 个消息块 | `06`～`08`、`16`、`17` |
| Agent 修改 opencode.json | 预览左右差异：原 `models."".name=""` → `models.Qwen3.8-27B-UD-IQ4_XS`，baseURL `http://127.0.0.1:8080/v1`；未勾选时应用禁用，勾选后启用；应用前自动生成 `.bak-20261230033512`；弹窗显示修改路径与备份路径 | `09`～`12` |
| opencode 实测启动 | 修改后用 `OPENCODE_CONFIG=<llama 目录>\opencode.json` 运行：`opencode models llama.cpp` 输出 `llama.cpp/Qwen3.8-27B-UD-IQ4_XS`；`opencode run -m llama.cpp/Qwen3.8-27B-UD-IQ4_XS "只回复两个字符：OK"` 退出码 0、16 秒返回 `OK` | `opencode_models_modified.txt`、`opencode_run_modified_config.txt` |
| AI 分析启动文件 | 隐藏主窗体 + 进度窗；真实一键启动脚本自主分析 14 项通过 / 2 项需注意，自动 AI 分析约 8 秒返回 1364 字，含 `【结论】`「可行但有风险」、`【参数详解】`、`【发现的问题】`、`【修改建议】`、`【不确定项】`；进度窗在报告前自动关闭、主窗体恢复 | `13`～`15` |
| 报告内「重新 AI 分析」 | 首轮 1406 字，点击 `重新 AI 分析` 后 14 秒返回 1256 字，含 `【结论】`，状态「AI 分析完成」 | `21_ai_report_reanalysis.png` |
| 系统自定义升级 | 真实 GPU 探测为 RTX 4090；模型建议 `ctx 131072→32768、batch 4096→2048、ubatch 512→256`，白名单/范围/显存预算校验通过并写入；测试后已还原 config.json | `18_system_upgrade_progress_real.png`、`19_system_upgrade_done_real.png`、`live_test_result_upgrade_real.json` |
| 还原与无副作用 | `<llama 目录>\opencode.json` 已按测试前字节还原，SHA256 `E6E9E4B595CAAC08780682A0AE20DCA752A22647588A560BAC6BEF4A6F848F08`；`config.json`、`stats.json` 同步还原；删除测试专用 `.bak-20261230033512`；无 `agent_config.json` 残留；llama-server 已停止 | 见 `opencode_models_restored_original.txt` 与本文哈希记录 |
| 专项离线测试 | `tests/test_v080_agent.py` 148/148 通过 | 实跑输出 |

**备注**：测试前原始 `<llama 目录>\opencode.json` 本身就是 `models: {"": {"name": ""}}`（`opencode models llama.cpp` 只输出 `llama.cpp/`），不是本轮造成的；通过启动器「打开/立即打开 OpenCode」时会在内存合并当前模型别名并通过 `OPENCODE_CONFIG_CONTENT` 传入，不受此影响。若要文件本身也带上模型别名，请手工编辑 `opencode.json`（v0.8.0 最终版启动器只提供只读启动文件建议，不再改写该文件）。

---

## 5.7 重启设计：AI 分析启动文件（2026-12-30）

### 问题现象
用户反馈：模型启动后点击「AI 分析启动文件」，没有看到分析结果，最后弹出一个“传统界面”。

### 根因
1. **端口进程启动 ≠ 模型就绪**：`server.running` 在进程拉起后即为 True，但模型加载期间 `/health` 返回 503；旧流程直接发 `/v1/chat/completions`，可能拿到 503 或空回复，最终显示“AI 分析未完成”。
2. **结果被传统界面盖住**：旧流程固定弹出 `ValidateBatDialog`（默认停在「逐行解析」表格页），AI 文本被放在第二个标签页底部的小 `ai_view` 里，用户第一眼只看到传统双栏表格，误以为没有结果。

### 新方案
- 新增 `src/ui/ai_analysis_dialog.py::AIAnalysisDialog` 作为分析结果主窗口：
  - 顶部结论徽标：`可行` / `可行但有风险` / `不可行` / `AI 分析未完成`；
  - 按 `【结论】/【参数详解】/【发现的问题】/【修改建议】/【不确定项】` 五段分块着色渲染，直接显示模型报告；
  - 「复制报告」「重新 AI 分析」「关闭」；无结果时显示醒目的错误卡片与「重试 AI 分析」；
  - 旧的 `ValidateBatDialog` 不再从该流程弹出；**合理性体检合并在 `AIAnalysisDialog` 底部**（上下可拖动分隔），逐行解析表格已移除；底部保留 `重新校验`（整份文件重新分析）、`复制报告`、`重新 AI 分析` / `重试 AI 分析`、`关闭`。
- AI 输出上限由 `max_tokens=1200` 提升到 **4096**，`request_ai_report` 超时提升到 240 秒；固化提示词要求「内容完整、宁多勿缺、禁止写到一半中断」，避免长报告被截断。
- `src/agent_support.py` 新增 `service_health_ok()` / `wait_for_health()`：AI 分析前先轮询 `/health`，只有返回 200 才请求模型；进度小窗依次显示「等待模型加载完成…」「模型仍在加载（已等待 N 秒）…」「模型已就绪，正在生成 AI 分析报告…」，不提前发送请求，也不白等。
- 报告内「重新 AI 分析」同样先等 `/health` 就绪再请求，成功后原地刷新徽标与报告。
- 7 张语言表同步新增 17 条文案；`CHANGELOG.md`、`docs/new_features_v0.8.0.md` 已同步。

### 验证结果
- 离线专项测试 `tests/test_v080_agent.py`：**148/148 通过**（新增 AI 报告结论提取/HTML 分块、单窗口体检合并、重新校验回调、失败卡片重试、`/health=503` 等待期间不发请求、4096 token 上限等用例）。
- 真实 Qwen3.8 实测（`live_test_ai_analysis_new.json`）：
  - 服务进程已启动但 `health_ready=False` 时立即点 AI 分析；
  - 进度窗先进入「等待模型加载完成 / 模型仍在加载（已等待 0 秒）」，随后「模型已就绪」并自动完成；
  - 新窗口 `AIAnalysisDialog` 显示结论徽标「可行但有风险」，AI 文本 **2451 字**（五段完整），状态「自主分析：14 项通过 / 2 项需注意 · AI 分析完成」；
  - 同一窗口底部显示合理性体检表 16 行（14 通过 / 2 需注意），无「逐行解析」、无详情按钮；底部「重新校验 / 复制报告 / 重新 AI 分析 / 关闭」均可用；
  - 截图：`22_ai_analysis_waiting_progress.png`、`23_ai_analysis_new_report_top.png`、`24_ai_analysis_new_report_bottom.png`、`25_ai_analysis_merged_checks_bottom.png`。
- 测试后已还原 `opencode.json`、`config.json`、`stats.json` 并校验 SHA256 与测试前一致；`llama-server` 已停止。


---

## 5.8 最终收敛：启动文件建议只读化、速度块紧凑布局与发布（2026-12-30）

- **启动文件修改建议（只读）**：旧 `AgentFileEditDialog`（选 opencode.json / 脚本、左右 diff、勾选确认、写盘、自动 `.bak`）已整体替换为 `AgentFileSuggestDialog`。入口「启动文件修改建议」只选择 `.bat/.cmd/.ps1/.sh` 启动脚本，调用本机模型生成 `【总体判断】/【修改建议】/【可选优化】/【注意事项】`，只读展示并可复制；无写盘 / 备份 / 确认控件，不预填 `opencode.json`。Agent 对话小窗的跳转按钮同步改为「启动文件修改建议…」，提示词改为 `STARTUP_SUGGEST_SYSTEM_PROMPT`（只给建议，不输出完整文件）。
- **速度块两行布局**：侧栏速度块四行文字挤掉底部迷你曲线的问题已修复：输出/输入各一行、11px Segoe UI 紧凑字体、速度块最小宽度 148；迷你曲线高度恢复约 58px，8 国语言、长数值、1.2 倍字号缩放均无裁切。
- **测试**：`tests/test_v080_agent.py` 最终 **148/148 通过**；验证生成启动文件建议前后 `.bat` 字节不变、无 `.bak` 文件。测试后 `config.json`、`stats.json`、`<llama 目录>/opencode.json` 均已还原并核对哈希一致。
- **发布准备**：公开仓库忽略 `docs/test_evidence_*/`、`讲解/`、`推广视频/`、`.build_tmp/`、`build_log.txt` 等含本机截图 / 日志 / 视频素材的目录；文档中的本机路径统一替换为占位符，测试脚本改用相对项目根目录；Git 作者邮箱仅使用 GitHub noreply 地址；配置、日志、证书、模型与发布压缩包均不入库。
