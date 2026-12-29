# LLama 万能启动器 v0.7.5 修复报告

本轮处理用户提出的 **P0 3 条 + P1 15 条 + P2 4 条**，外加顺手补齐的真实缺陷与多语言缺口。
当前状态：**已定版为 `0.7.5`（`src/__init__.py`）**；未单独发布的内部迭代 v0.7.1（下载页 / 更新页偏好落盘）与本报告全部改动一并并入 v0.7.5。本版已完成 x64 两包（单文件 + 便携）打包、封面生成、推送与 GitHub Release 发布。

验证口径：工作区自测套件 `test_v075.py` **120 项断言全部通过**；离屏 GUI 冒烟启动通过（`_gather_server_cfg` 正常返回，加载模式下拉 7 项、统一 KV 下拉 3 项）；七张语言表扫描 1336 个 `t()` key，**缺失 0**。

---

## 第 1 批：P0（引擎语义与估算错漏）

## ① 取消勾选「启用 Jinja 模板」在服务端不生效

- **诉求**：界面取消勾选 Jinja 后，启动命令里什么都不带，而 llama.cpp 的 `use_jinja` 默认就是 `true`，取消勾选毫无作用；提示文案还写着「默认用内置硬编码模板」，与新版引擎相反。
- **根因**：`src/cmd_builder.py` 只在勾选时加 `--jinja`，不勾时不下发；`src/config.py` 的 `jinja` 默认 `False`，与 `common.h` 的 `use_jinja=true` 默认值不一致。
- **改法**：`build_args` 改为有 `--no-jinja` 能力时显式下发 `--no-jinja`（引擎不认识则不下发，避免启动报错）；`DEFAULTS["server"]["jinja"]` 改 `True`；`config_io._apply_config` 缺省回显改 `True`；界面 tooltip 改为描述新版默认启用语义；旧配置显式 `jinja: false` 仍尊敬地下发 `--no-jinja`。
- **验证**：`test_v075.py` 断言 `新引擎下发 --no-jinja`、`jinja=True 发 --jinja`、`jinja 默认 True` 均通过。

## ② 取消勾选「连续批处理」在服务端不生效

- **诉求**：取消勾选连续批处理后服务端依然保持默认开启。
- **根因**：`llama.cpp` 的 `cont_batching=true` 是默认值，`build_args` 只在勾选时加 `--cont-batching`，不勾时什么都不传。
- **改法**：`cont_batching` 默认 `True`，勾选时 `--cont-batching`；取消勾选且引擎 `--help` 认识 `--no-cont-batching` 时下发 `--no-cont-batching`；旧引擎不支持该开关时不乱发；tooltip 同步说明。
- **验证**：`test_v075.py` 断言新引擎 `--no-cont-batching`、旧引擎不支持时两者都不发。

## ③ KV 缓存量化缺 `f8_e4m3` 且显存估算表缺项

- **诉求**：llama.cpp（本机 b13077 与 v1.2.0）已支持 `-ctk/-ctv f8_e4m3`，但启动器 KV 类型列表里没有；体检显存估算遇到新类型会按 2 字节/Q5 系列兜底翻倍。
- **根因**：`KV_CACHE_TYPES` 缺少 `f8_e4m3`；`launch_advisor._KV_BYTES` 只有 f16/bf16/q8_0/q4_0/q4_1/iq4_nl/f32，且 q4_1 旧值 0.56 不准确、缺 q5_0/q5_1。
- **改法**：`KV_CACHE_TYPES = ["f16","bf16","f32","f8_e4m3","q8_0","q4_0","q4_1","iq4_nl","q5_0","q5_1"]`；`_KV_BYTES` 更新为 `{f16:2.0, bf16:2.0, f8_e4m3:1.0, q8_0:1.06, q4_0:0.56, q4_1:0.60, iq4_nl:0.55, q5_0:0.8125, q5_1:0.875, f32:4.0}`；内存告警的「锁定内存」判定同时兼容新下拉 `load_mode` 含 `mlock`。
- **验证**：`test_v075.py` 断言 `KV_CACHE_TYPES 含 f8_e4m3`、`_KV_BYTES f8_e4m3=1.0`、`q5_0/q5_1` 精确匹配。

## 第 2 批：P1（对齐 llama.cpp v1.2.0 / 最新 nightly 参数）

## ④ 模型加载模式：mlock/禁用 mmap 两勾选框改为六档下拉（含 `dio`）

- **诉求**：旧界面只有「mlock 锁定内存」「禁用 mmap」两个复选框，没有 `auto/none/mmap/mlock/mmap+mlock/dio` 六档，也没有 `dio`（DirectIO）。
- **根因**：旧实现只做「双布尔 → 旧参数」翻译；新版 llama.cpp 已统一为 `-lm/--load-mode`。
- **改法**：`cmd_builder` 新增 `LOAD_MODES` 与 `load_mode_cli(mode, exe)`：新引擎直接下发 `-lm <mode>`；旧引擎按兼容表翻译（auto/mmap→不传，none→`--no-mmap`，mmap+mlock→`--mlock`，mlock→`--mlock --no-mmap`，dio→`--direct-io`）；取不到引擎时按旧写法兜底。配置新增 `load_mode`（默认 `""` = 不传参数），`_migrate` 自动把旧 `mlock/no_mmap` 折算成新取值；`config_io` 收集配置时同时写回旧布尔派生值保持兼容。界面第 1 行改为「连续批处理 + 加载模式下拉（7 项）」。
- **验证**：`test_v075.py` 12 项断言覆盖新旧引擎六档与非法值；`配置迁移` 5 项断言全过。

## ⑤ 接入 `-lm/--load-mode`、`--reasoning-effort`、`--no-chat-input-special`、`--no-webui`、`--tools all`

- **诉求**：把 v1.2.0 / 最新 nightly 原生参数纳入界面、配置、命令预览、bat 导入 / 校验与八国语言。
- **根因**：旧版界面未暴露这些参数；`--reasoning-effort` 旧实现只回退 `--chat-template-kwargs`。
- **改法**：
  - `--reasoning-effort`：新引擎（`--help` 认识）用原生参数；旧引擎回退 `--chat-template-kwargs {"reasoning_effort":"..."}`；仅在启用 Jinja 时下发。
  - `--no-chat-input-special`（v1.2.0+）：新增复选框「禁止解析输入特殊token」，旧引擎 strict 门控不下发。
  - `--no-webui`：新增复选框「禁用内置聊天界面」。
  - `--tools all`：新增复选框「启用内置工具(all)」，tooltip 明确写安全警告（可读写文件/执行命令，限制 CORS 到 localhost）；只自动下发 `all`，其它白名单走附加参数。
  - 上述开关均写入 `config.json`、`config_io` 收集与回填、`bat_io` 导入回填、`cmd_explainer` 说明、`bat_validator` 识别表与标签。
- **验证**：`test_v075.py` 断言新引擎 16 组下发、旧引擎 12 项门控、关闭态 6 项不下发全部通过；`bat_validator` 16 个参数识别断言全过；`cmd_explainer` 新参数零 UNKNOWN。

## ⑥ 暴露引擎已有但界面未收录的参数

- **诉求**：`--ctx-checkpoints`、`--cache-reuse`、`--kv-unified/--no-kv-unified`、`--slot-prompt-similarity`、`--mmproj-offload/--no-mmproj-offload`、`--n-cpu-ffn`、`--override-tensor(-ot)` 都已在 llama.cpp 中存在，但界面无法设置。
- **根因**：旧版启动器未暴露这些控件与配置键。
- **改法**：新增配置键 `ctx_checkpoints`（0=不设置，上限 1024）、`cache_reuse`（0=不设置）、`kv_unified`（""/"on"/"off"）、`slot_prompt_similarity`（-1=不设置，0~1，两位小数）、`mmproj_offload`（默认 True，取消勾选下发 `--no-mmproj-offload`）、`n_cpu_ffn`（0=不设置，上限 512）、`override_tensor`（文本，占位示例 `blk\.0\.ffn_.*=CPU`）。界面第 5/6/7 行新增对应控件并顺延原有自定义模板 / 附加参数行；`cmd_builder` 按引擎 `--help` 能力非 strict 门控下发；`bat_validator` 与 `cmd_explainer` 同步收录。
- **验证**：`test_v075.py` 断言新引擎对应 12 个参数全部下发、旧引擎全部门控、关闭态不发 `--ctx-checkpoints/--cache-reuse/--slot-prompt-similarity/-lm`；`cmd_explainer` 全部可解释。

## ⑦ MoE 新 nightly 参数：`--moe-cache-fit` 与 `--moe-cache-host-mib`

- **诉求**：v1.2.0 之后的 nightly 新增 `--moe-cache-fit` 与 `--moe-cache-host-mib`，需要界面、配置与命令生成支持。
- **根因**：旧版只支持 `--n-cpu-moe` / `--moe-cache-mib`；且稠密模型门控只在选择卸载模式时生效。
- **改法**：`config` 新增 `moe_cache_fit`（默认 False）、`moe_cache_host_mib`（默认 0，上限 1048576）；生成参数区第 5 行新增「MoE缓存自动适配」复选框与「Host缓存(MiB)」数字框，稠密模型置灰；`_moe_args` 改为**先判定是否真有专家权重**，稠密模型整套 MoE 参数一律不下发；`--moe-cache-fit`、`--moe-cache-host-mib` 使用 strict 门控（引擎明确支持才发）；`_on_moe_changed` 联动 host 缓存启用条件（有缓存模式或勾了自动适配）；`bat_validator` / `cmd_explainer` / 8 国语言同步。
- **验证**：`test_v075.py` 断言新引擎下发 `--moe-cache-fit` 与 `--moe-cache-host-mib 1024`，旧引擎均不下发。

## 第 3 批：P2（更新器 / 监控 / 校验器）

## ⑧ 更新页对只有 `nightly-tag.txt` 指针的稳定版只显示「无预编译包」

- **诉求**：v1.2.0 这类稳定版 Release 不附预编译包，更新页显示「（该版本未提供预编译包）」，不告诉用户该去哪下。
- **根因**：`all_assets()` 过滤后为空直接走 `_append_placeholder_row`，未解析 Release 里的 `nightly-tag.txt` 指针（实测内容格式为 `b13368\n`）。
- **改法**：`llama_updater` 新增 `nightly_pointer_asset()` 与 `fetch_nightly_tag()`（读取指针文本并解析出 `bXXXX`）；`_ListWorker.run` 在后台线程对 `v*` 且无预编译包的 Release 解析指针写入 `rel["nightly_tag"]`；`_append_placeholder_row` 有指针时显示「（该版本未提供预编译包，指向 nightly bXXXX）」，状态列显示「指向 nightly bXXXX」，按钮变为「前往 bXXXX」并打开对应 Release 页；解析失败回退原占位行。
- **验证**：`test_v075.py` 断言离线桩 `b13368\n` 解析、404 返回空、无指针返回空。

## ⑨ `cudart-*` CUDA 运行库包无法列出也无法安装

- **诉求**：官方附带的 `cudart-llama-bin-win-cuda-*.zip` 是可选运行库，旧更新页直接过滤掉，用户无法在启动器内下载安装。
- **根因**：`is_platform_asset()` 显式排除 `cudart-` 开头资产；`_on_install()` 用 `asset_platform(name) != "win"` 拒绝，而 cudart 包名不符合普通包正则，平台被判为 `other`。
- **改法**：`llama_updater` 新增 `is_runtime_asset()`、`runtime_assets()`（按本机架构优先排序，保留全部 cudart-win zip）；`_on_list_ok` 同时取 `all_assets` 与 `runtime_assets`；`_append_asset_row` 增加 `kind="runtime"`：行内显示「运行库（可选）」，视为 win/cuda，允许下载安装但不进批量勾选；`_apply_filter` 对运行库行跳过平台/后端过滤；`_row_status` 运行库不判「当前版本」；`_on_install` 放行 `kind=="runtime"`；tooltip 说明用途（同目录安装即可补齐 cudart DLL）。
- **验证**：`test_v075.py` 断言普通包不误判、cudart 识别、x64/arm64 两种架构排序。

## ⑩ `/slots` 实时速度读取的 `n_decoded` 在新版是死代码

- **诉求**：系统监视器的实时速度在较新 llama.cpp 上取不到 `/slots` 的已解码计数。
- **根因**：本机 b13077 与 v1.2.0 的 `/slots` 把 `n_decoded` 放在 `next_token` 数组项里（`next_token: [{..., "n_decoded": N}]`），顶层只有 id/n_ctx/speculative/is_processing 等字段，旧代码只读顶层 `s["n_decoded"]`。
- **改法**：`SystemMonitor` 新增静态方法 `_slot_decoded_count(s)`，优先读顶层 `n_decoded`（兼容老引擎），否则读 `next_token`（支持 list 或 dict 两种形态并累加）；`_slots_speed_update` 改用该助手。
- **验证**：`test_v075.py` 4 项断言：next_token list、next_token dict、顶层兼容、无计数。

## ⑪ `bat_validator` 参数表错误与缺项

- **诉求**：导入 `.bat` 校验时 `-rea` 被错认成推理格式，且大量新参数无法识别。
- **根因**：`-rea` 是 `--reasoning` 的别名（推理模式 on/off/auto），`--reasoning-format` 独立存在；表里还缺本轮新增参数与开关。
- **改法**：`_PARAM_FLAGS` 修正 `-rea/--reasoning → reasoning_mode`，保留 `--reasoning-format → reasoning_format`；新增 `--reasoning-effort`、`--tools`、`--ctx-checkpoints`、`--cache-reuse`、`--slot-prompt-similarity`、`--override-tensor/-ot`、`--n-cpu-ffn`、`--moe-cache-mib`、`--moe-cache-host-mib`、`--n-cpu-moe/-ncmoe`；`_FLAG_FLAGS` 新增 `--no-jinja`、`--no-cont-batching`、`--no-chat-input-special`、`--no-webui`、`--kv-unified`、`--no-kv-unified`、`--mmproj-offload`、`--no-mmproj-offload`、`--moe-cache-fit`、`--direct-io`；`_PARAM_LABELS` 新增对应中文标签（同步进 7 张语言表）。`bat_io` 导入回填删掉旧 `check_mlock/check_mmap` 引用，统一折算到 `combo_load_mode`，并新增全部新参数回填。
- **验证**：`test_v075.py` 16 项 `parse_script` 断言全部通过（含 `-rea on`、`--reasoning-format deepseek` 同时存在）。

## 顺手查出并修掉的真实 bug

- **附加参数安全门控未覆盖稠密模型**：`_moe_args` 过去只在 `moe_mode` 为 cpu/n 时检查 `model_has_experts`，稠密模型仍可能被下发 `--moe-cache-mib` 等缓存参数；v0.7.5 改为进入 `_moe_args` 先判定专家权重，稠密模型整套 MoE 参数返回空。验证：`test_v075.py` 新/旧引擎 MoE 断言与默认配置冒烟通过。
- **`load_mode_cli` 对未知引擎的兜底**：引擎 `--help` 缓存未就绪（None）时统一按旧写法翻译，`dio` 落到 `--direct-io`，不会静默丢弃用户的加载模式选择。
- **语言表现存 6 个零碎 key 长期缺失**（`" · "`、`"GPU"`、`"llama: {0}"`、`"{0} {1}：{2}"`、`"{0}: {1}（{2}）"`、`"、"`）：本轮随新增 key 一并补齐。

## 多语言

- 本版新增 / 补齐界面与提示文案 **106 条 key**（分类：启动器控件标签与选项、Jinja / 加载模式 / MoE 缓存 / 上下文检查点等 tooltip、`cmd_explainer` 新参数说明与取值提示、`bat_validator` 新参数标签、更新器 nightly 指针与 cudart 运行库提示）。
- 七张语言表（繁中 / 英 / 日 / 韩 / 俄 / 西 / 法）各 **1343 条**；扫描 1336 个 `t()` key，**缺失 0**；格式占位符 `{0}/{1}/{2}` 与原文一致性校验 **7 语言 0 错误**。

## 已知边界（如实说明，不当成已实现）

- `--spec-type` 仍为界面单选，未做多类型组合 UI；组合场景可在「附加参数」写 `--spec-type a,b` 并把「投机方式」选为不启用（启动器不再额外下发 `--spec-type`）。
- 新参数中 `--no-chat-input-special`、`--tools`、`--n-cpu-ffn`、`--moe-cache-fit`、`--moe-cache-host-mib` 采用 strict 门控：本机 `llama-server --help` 缓存未预热或找不到可执行文件时不会下发，需等待后台预热完成或升级引擎后再在预览中确认。
- 引擎升级（下载 / 安装新版 llama.cpp）由用户自行处理；本版已生成 `docs/cover-v0.7.5.png` 并打包发布 x64 两个 zip（单文件 + 便携），ARM64 包按需另发；`docs/screenshots/` 沿用脱敏后的 main/advanced，未单独重拍。
- `docs/参数说明.html` 属本地隐私文件，不入库、未同步。

## 交付清单（本版实际产出）

| 类型 | 文件 |
|------|------|
| 代码 | `src/cmd_builder.py`、`src/launch_advisor.py`、`src/config.py`、`src/ui/layout_basic.py`、`src/ui/config_io.py`、`src/ui/bat_io.py`、`src/main_window.py`、`src/cmd_explainer.py`、`src/bat_validator.py`、`src/system_monitor.py`、`src/llama_updater.py`、`src/updater_tab.py`、`src/__init__.py`、`src/locales/{zh_tw,en,ja,ko,ru,es,fr}.py` |
| 测试 | 工作区 `test_v075.py`（120 项断言，不入库） |
| 文档 | `README.md` / `README.zh-CN.md` / `CHANGELOG.md` / `RELEASE_NOTES.md` / `参数说明.md` / `docs/fix_report_v0.7.5.md` / `docs/release_body_v0.7.5.md` |
| 发版物料 | `docs/release_body_v0.7.5.md`、`docs/cover-v0.7.5.png`、`release/LLama-Launcher-v0.7.5-win-x64.zip`、`release/LLama-Launcher-v0.7.5-win-x64-portable.zip`（均已上传 Release） |

---

## 补充：全功能测试与后续修复（v0.7.5 定版复验）

详细的新功能清单见 [`docs/new_features_v0.7.5.md`](new_features_v0.7.5.md)。模块自测与 GUI 离屏全功能测试已全部跑通：

| 测试套件 | 覆盖范围 | 结果 |
|----------|----------|------|
| `test_v075.py` | 新参数、旧引擎门控、加载模式、KV 估算、BAT 解析/校验、MoE 屏蔽、配置迁移 | **PASS=120 / FAIL=0** |
| `full_module_tests.py` | 版本/Config 迁移、8 语言表、6 主题、cmd_builder、cmd_explainer、bat_validator、launch_advisor、moe_advisor、gguf_reader、model_scanner、spec_decode、draft_hub、hf_browse/info、llama_updater、usage_stats/presets | **PASS=201 / FAIL=0** |
| `full_gui_tests.py`（离屏） | 6 标签页、全部 v0.7.5 控件与初值、模型能力联动（Qwen3.8 稠密 / Qwen4 MoE）、预览全参数与门控、配置保存/回填/迁移/派生旧键、BAT 导出与导入全部新参数、校验器/关于/统计/主题/字号/折叠/语言、更新页 mock nightly/cudart、下载页 mock 检索排序与偏好、统计面板、托盘小窗 | **PASS=153 / FAIL=0** |
| `full_gui_launch_e2e.py`（真实启动） | 临时配置下 GUI 启动 Qwen3.8 IQ4_XS → /health 200 → /v1/models → 对话 → 监控 `/slots` 嵌套 n_decoded 实时速度生效 → 停止 → 无残留进程 → 未改动真实 config | **PASS=14 / FAIL=0** |
| 编译检查 | `python -m compileall src` | **exit 0** |

全功能测试期间另修复两个真实小缺陷：

1. `src/cmd_explainer.py`：`-t` / `--threads` 未收录，预览解释会把它当成未知参数并拆坏取值；已补 `VALUE_FLAGS`、`ALIAS` 并为 `-t` 补多语言说明复用。
2. `src/config.py`：旧配置 `mtp: true` 迁移到 `spec_mode` 因默认值 `off` 先填充而失效；已修复（仅在 `spec_mode` 为空或为 `off` 且旧 `mtp=true` 时迁移，显式 `spec_mode` 不被覆盖）。