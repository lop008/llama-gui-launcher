# LLama 万能启动器 v0.7.5 新功能详解

本版在 `0.7.4` 的基础上完成 P0 / P1 / P2 改造：**补齐新版 llama.cpp 的加载、对话模板、KV 缓存、并行槽位与 MoE 缓存参数，重做加载模式与思考强度交互，修复下载/更新页与监控统计，并把新增能力全部贯通到界面、配置、BAT 导入导出、参数解释器和 8 国语言界面。**

> 说明：版本号 `0.7.5` 已写入 `src/__init__.py`；本版未打包、未提交、未发布 GitHub Release。

---

## 一、新增与变更总览

| 类别 | 内容 | 入口 |
|------|------|------|
| 语义修正 | 「启用 Jinja 模板」默认开启；取消勾选真正下发 `--no-jinja` | 生成参数 → 启用 Jinja 模板 |
| 语义修正 | 「连续批处理」默认开启；取消勾选真正下发 `--no-cont-batching` | 生成参数 → 连续批处理 |
| 交互重做 | 「锁定内存 / 禁用 mmap」两个复选框合并为「加载模式」6 档下拉（界面共 7 项） | 生成参数 → 加载模式 |
| 思考控制 | 新引擎原生 `--reasoning-effort`，旧引擎自动回退 `--chat-template-kwargs` | 生成参数 → 思考强度 |
| KV 缓存 | KV 类型新增 `f8_e4m3`；显存估算补齐 `q5_0/q5_1` 并修正 `q4_1` | 高级 → KV 缓存类型 K/V |
| 新参数 | `--no-chat-input-special`、`--no-webui`、`--tools all` | 高级 → 对话/界面/工具 |
| 新参数 | `--ctx-checkpoints`、`--cache-reuse`、`--kv-unified` / `--no-kv-unified`、`--slot-prompt-similarity` | 生成/高级参数 |
| 新参数 | `--no-mmproj-offload` | GPU → 视觉投影器放 GPU（反向开关） |
| 新参数 | `--n-cpu-ffn`、`--override-tensor` / `-ot` | 高级 → CPU FFN / 张量覆盖 |
| MoE 缓存 | `--moe-cache-fit`、`--moe-cache-host-mib`；稠密模型整套 MoE 参数自动屏蔽 | 高级 → MoE 缓存 |
| 更新器 | 解析 `nightly-tag.txt` 指针；`cudart-*.zip` 运行库单列可安装 | 更新 llama.cpp 页 |
| 监控 | `/slots` 兼容嵌套 `next_token[].n_decoded`；内存告警识别 `-lm mlock/mmap+mlock` | 自动生效 |
| 工具链 | BAT 导入/导出、命令预览、参数解释器、BAT 校验器全量支持新参数；`-rea` 修正 | 预览 / 导出 / 导入 / 校验 |
| 多语言 | 7 张译文表各 +106 条（共 1343 条），`t()` 扫描 1336 key 零缺失 | 全部界面 |
| 稳定性 | 并入 v0.7.1 的下载/更新偏好持久化；修复旧 `mtp: true` 配置迁移失效 | 下载页 / 更新页 / 配置 |

---

## 二、P0：引擎语义修正

### 2.1 Jinja 模板真正可关

- **之前的现象**：界面不勾「启用 Jinja 模板」时，命令行什么都不带；但新版 llama.cpp 的 `use_jinja` 默认就是开，取消勾选等于没取消。
- **现在的行为**：
  - 配置默认值 `server.jinja = true`，界面默认勾选。
  - 勾选：新引擎明确下发 `--jinja`。
  - 取消勾选：若本机 `llama-server --help` 支持 `--no-jinja`，下发 `--no-jinja`；旧引擎不认识该开关时不下发，避免启动报错。
  - 老配置里显式写了 `jinja: false` 的，会真正关闭 Jinja。
- **联动**：取消 Jinja 后「思考强度」置灰；同时思考开关/预算仍按模型能力展示。

### 2.2 连续批处理真正可关

- 配置默认 `server.cont_batching = true`，界面默认勾选。
- 勾选：下发 `--cont-batching`。
- 取消勾选：支持 `--no-cont-batching` 的新引擎下发该开关；旧引擎不支持时不乱发，避免 `unknown argument`。

---

## 三、加载模式六档下拉（替换旧复选框）

原「锁定内存（mlock）」「禁用 mmap（no_mmap）」两个复选框已删除，改为一个「**加载模式**」下拉：

| 下拉项 | 配置值 `load_mode` | 新引擎（认识 `-lm/--load-mode`） | 旧引擎翻译 |
|--------|--------------------|--------------------------------|-----------|
| 默认（不传参数） | `""` | 不下发（引擎默认 auto） | 不下发 |
| auto（默认自动） | `auto` | `-lm auto` | 不下发 |
| none（不使用 mmap） | `none` | `-lm none` | `--no-mmap` |
| mmap（内存映射） | `mmap` | `-lm mmap` | 不下发 |
| mlock（锁定内存） | `mlock` | `-lm mlock` | `--mlock --no-mmap` |
| mmap+mlock（映射并锁定） | `mmap+mlock` | `-lm mmap+mlock` | `--mlock` |
| dio（DirectIO 直读） | `dio` | `-lm dio` | `--direct-io` |

配置与兼容细节：

- 保存时同步派生旧键，便于老脚本/旧导入器读取：
  - `mlock = (load_mode in {mlock, mmap+mlock})`
  - `no_mmap = (load_mode in {mlock, none})`
- 回填迁移：老配置 `load_mode` 为空、只写了 `mlock`/`no_mmap` 的，界面自动折算成对应档位（如 `mlock=true, no_mmap=false → mmap+mlock`；`no_mmap=true, mlock=false → none`）。
- 引擎 `--help` 缓存尚未就绪时，按旧写法翻译兜底，不会静默丢掉用户的选择。
- `load_mode_cli()` 中 `mmap+mlock` 含 `+` 号，预览/BAT 里会带引号（如 `-lm "mmap+mlock"`），这是正常转义，传入进程后仍是同一个值。

---

## 四、思考强度：原生参数 + 自动回退

原「思考强度」实际上只通过 `--chat-template-kwargs {"reasoning_effort":"..."}` 传给模板；新版 llama.cpp 提供了原生 `--reasoning-effort`。

- **新引擎（支持 `--reasoning-effort`）**：下拉选择 `low / medium / high / xhigh / minimal / max`（具体档位按模型模板实际支持的取值重建），生成 `--reasoning-effort <档位>`。
- **旧引擎或引擎 `--help` 缓存未预热**：自动回退 `--chat-template-kwargs {"reasoning_effort":"<档位>"}`，保证老引擎也能用。
- **不设置**：不下发任何思考强度参数，使用模板默认值。
- **模型不支持 effort**（如 Qwen3.5 只有思考开关、模板没有 `reasoning_effort` 变量）：下拉置灰并自动清回「不设置」，避免下发无效参数；仍支持 `--reasoning on/off/auto`（思考开关）与 `--reasoning-budget`。
- **必须先开启 Jinja**：取消 Jinja 时思考强度置灰并提示先勾选「启用 Jinja 模板」。

---

## 五、KV 缓存与显存估算

- KV 缓存类型新增 **`f8_e4m3`**（FP8 E4M3），K/V 可分别选择；原有 `f16 / q8_0 / q4_0 / q4_1 / q5_0 / q5_1` 保留。
- 修复 `q4_1` 的每元素字节数估算错误，并补齐 `q5_0`（20/32 字节）、`q5_1`（24/32 字节）估算。
- 显存预算、上下文估算、MoE 自适应、启动前显存检查均使用同一套 KV 字节估算；`f16 > q8_0 >= f8_e4m3 > q5_1 >= q5_0 > q4_1 > q4_0` 的大小关系已由测试覆盖。

---

## 六、新增参数详解（界面 / 配置 / 下发规则）

| 参数 | 配置键 | 界面位置与控件 | 当前行为与门控 |
|------|--------|----------------|----------------|
| `--no-chat-input-special` | `no_chat_input_special` | 高级 → 禁止解析输入特殊 token 复选框 | strict 门控：仅当本机引擎 `--help` 明确支持才下发。本机 b13077 实测不支持，预览中不会出现 |
| `--no-webui` | `no_webui` | 高级 → 禁用内置聊天界面 复选框 | 非 strict：勾选即下发 |
| `--tools all` | `tools_enabled` | 高级 → 启用内置工具(all) 复选框 | strict 门控；本机 b13077 支持。勾选后提示「仅用于可信本机环境，模型可读写文件/执行 shell 命令」；需要白名单时请改用「附加参数」手写 `--tools read_file,get_info`，不要同时勾选本项 |
| `--ctx-checkpoints N` | `ctx_checkpoints` | 高级 → 上下文检查点 SpinBox | `0` = 不下发；`>0` 下发 `--ctx-checkpoints N` |
| `--cache-reuse N` | `cache_reuse` | 高级 → 缓存复用 SpinBox | `0` = 不下发（引擎默认）；`>0` 下发 `--cache-reuse N` |
| `--kv-unified` / `--no-kv-unified` | `kv_unified` | 生成参数 → 统一 KV 缓冲 下拉（默认/开启/关闭） | 默认不下发；开启下发 `--kv-unified`；关闭下发 `--no-kv-unified` |
| `--slot-prompt-similarity X` | `slot_prompt_similarity` | 高级 → 槽位相似度 DoubleSpinBox | 默认 `-1` = 不下发；可设 `0.05 ~ 1.0`，支持 `0` 等值 |
| `--no-mmproj-offload` | `mmproj_offload` | GPU → 视觉投影器放 GPU 复选框 | 默认勾选（下发 `--mmproj` 默认驻 GPU）；取消勾选下发 `--no-mmproj-offload`（投影器放 CPU） |
| `--n-cpu-ffn N` | `n_cpu_ffn` | 高级 → CPU FFN 层数 SpinBox | `0` = 不下发；`>0` 下发 `--n-cpu-ffn N`；strict 门控（本机 b13077 支持） |
| `--override-tensor` / `-ot` | `override_tensor` | 高级 → 张量覆盖 输入框 | 非空下发 `--override-tensor <表达式>`；支持张量名正则，如 `blk\.0\.ffn_.*=CPU` |
| `--moe-cache-fit` | `moe_cache_fit` | 高级 → MoE缓存自动适配 复选框 | strict 门控；仅 MoE 模型可用，稠密模型置灰且不下发；本机 b13077 `--help` 无此项，预览不会出现 |
| `--moe-cache-host-mib N` | `moe_cache_host_mib` | 高级 → MoE 宿主缓存 SpinBox | strict 门控；`0` 不下发；仅 MoE 模型可用；MoE 模式关闭且未勾选自动适配时置灰；本机 b13077 暂不支持 |

配套约束：

- **稠密模型屏蔽 MoE 参数**：`model_has_experts()` 判定为稠密模型后，`--moe-cache-fit`、`--moe-cache-host-mib`、`--moe-cache-mib`、`--n-cpu-moe` 等整套 MoE 参数都不会下发；界面相关控件置灰并给出说明。切回 MoE 模型时用户原来的设置保留。
- **MoE 模式联动**：「前 N 层放 CPU」才启用层数；任意非关闭模式或勾选自动适配时启用宿主缓存 MIB；MoE 预设按本机显存与模型专家分布估算 N。
- **strict 门控**：`--no-chat-input-special`、`--tools`、`--n-cpu-ffn`、`--moe-cache-fit`、`--moe-cache-host-mib` 必须由本机 `llama-server --help` 确认存在才下发；引擎特性缓存预热约 3 秒，刚换引擎后可稍等再点预览确认。

---

## 七、界面、预设与交互改进

1. **控件分组**：新参数分别落在「生成参数」「高级」「GPU」折叠区，不把所有选项堆在一屏；高级/GPU 可折叠展开。
2. **联动提示**：
   - 思考开关/思考强度随模型模板能力与 Jinja 开关动态启用/置灰。
   - 加载模式下拉自带各档说明 tooltip。
   - MoE 控件随模型是否为 MoE 动态启用/置灰，并在提示条说明是否生效。
   - `--tools all` 复选框 tooltip 附安全警告。
3. **采样/上下文预设**：采样预设切换会同步温度等参数，手动改参数自动回到「自定义」；上下文预设含 32768 等档位，手改后回自定义。
4. **页面记忆**：6 个标签页（日志 / 命令预览 / 工具 / 模型信息 / 下载 / 更新）支持拖动排序并记忆；统计面板范围切换、托盘悬浮小窗正常。
5. **配置回填**：`save_config()` / `_apply_config()` 完整覆盖所有新键，并在测试中验证了「改乱控件 → 回填恢复」。

---

## 八、配置格式与迁移

新增配置键（均位于 `server` 下）：

```json
{
  "load_mode": "",
  "no_chat_input_special": false,
  "no_webui": false,
  "tools_enabled": false,
  "mmproj_offload": true,
  "ctx_checkpoints": 0,
  "cache_reuse": 0,
  "kv_unified": "",
  "slot_prompt_similarity": -1.0,
  "n_cpu_ffn": 0,
  "override_tensor": "",
  "moe_cache_fit": false,
  "moe_cache_host_mib": 0,
  "reasoning_effort": ""
}
```

同时保留/派生旧键：`jinja` 默认 `true`、`cont_batching` 默认 `true`、`mlock` / `no_mmap` 由 `load_mode` 派生；`spec_mode` 取代旧 `mtp` 布尔值。

**修复的迁移 bug**：旧配置若只有 `mtp: true` 而没有 `spec_mode`，原迁移逻辑因先被默认值 `spec_mode = "off"` 填满而永不触发，导致旧的 MTP 设置丢失。现在改为：`spec_mode` 为空或为 `off` 且旧 `mtp=true` 时迁移为 `mtp`；显式设置了 `spec_mode="dflash2"` 等值的不被覆盖。

另外并入 v0.7.1 的偏好持久化：下载页 `hf_match`、`hf_page_size`、`hf_sort`；更新页 `upd_install_all`。

---

## 九、BAT 导出/导入、命令预览、参数解释与校验

- **导出**：
  - `export_bat()` 生成的 `.bat` 包含所有新参数；加载模式优先 `-lm <mode>`（旧引擎翻译为旧写法）。
  - `export_preview_bat()` 可将当前命令预览原样导出为 `.bat`。
- **导入**：
  - `import_bat()` 支持本次全部新参数回填：`--load-mode/-lm`（包括 `mmap+mlock`、`dio` 等）、`--jinja/--no-jinja`、`--cont-batching/--no-cont-batching`、`--reasoning-effort`、`--reasoning on/off/auto`、`--reasoning-format`（保留）、`--no-webui`、`--tools all`、`--ctx-checkpoints`、`--cache-reuse`、`--kv-unified/--no-kv-unified`、`--slot-prompt-similarity`、`--no-mmproj-offload`、`--n-cpu-ffn`、`--override-tensor/-ot`、`--n-cpu-moe/-ncmoe`、`--moe-cache-mib`、`--moe-cache-host-mib`、`--moe-cache-fit` 等。
  - 旧写法 `--mlock/--no-mmap/--direct-io` 自动折算到加载模式下拉。
- **命令预览与解释器**：
  - 预览树按参数分组展示，新增 `--ctx-checkpoints`、`--cache-reuse`、`--kv-unified`、`--override-tensor` 等行。
  - 修复 `-t` / `--threads` 未被参数解释器收录的问题：之前预览解释会把 `-t 12` 当成「未收录参数」并拆坏取值，现已正确解释为「用于计算的 CPU 线程数」。
- **BAT 校验器（`bat_validator`）**：
  - 修正 `-rea` / `--reasoning` 被误判为推理格式的问题：现在正确映射到 `reasoning_mode`，`--reasoning-format` 单独保留。
  - 补充全部新参数与开关白名单/中文标签，导入 `.bat` 校验不再把新参数报成未知。
- **附加参数**：`edit_extra_args` 原样追加，未收录参数（如 `--verbose`）仍可正常下发，不影响新参数。

---

## 十、更新器（P2）

1. **nightly 指针占位行**：当稳定版 Release 只有源码/说明文件、没有预编译包时，解析其 `nightly-tag.txt` 得到对应 nightly 构建号（如 `b13077`），表格显示「（该版本未提供预编译包，指向 nightly bXXXX）」并附带「前往 bXXXX」按钮，不再只给一句「无预编译包」。
2. **Windows CUDA 运行库单列**：`cudart-llama-bin-win-cuda-*.zip` 作为「运行库（可选）」单独一行，提供下载/安装按钮；其勾选框禁用、不参与批量勾选，平台/后端筛选也会跳过 runtime 行。
3. **安装范围**：仅安装 `llama-server.exe` 与所需 DLL（`MODE_SERVER`），不再把无关工具 exe 塞进目录。
4. **持久化**：`upd_install_all` 记住更新页安装范围选项。

---

## 十一、系统监控（P2）

- **`/slots` 实时速度**：新版 llama.cpp 的 `/slots` 把已解码计数放在嵌套的 `next_token` 数组/对象里（`next_token: [{..., "n_decoded": N}]`），顶层不再给 `n_decoded`。`SystemMonitor._slot_decoded_count()` 现优先读顶层（兼容老引擎），读不到则解析 `next_token` 并累加；实时 tok/s 在 b13077 与 v1.2.0 上恢复可用。
- **内存告警**：识别加载模式 `-lm mlock` / `-lm mmap+mlock` 及旧翻译后的 `--mlock`，给出对应的内存占用提醒。
- **启动前显存估算**：使用修正后的 KV 字节估算和统一 KV/Slot 模型计算，与真实启动占用一致性改善。

---

## 十二、多语言

- 7 张译文表（繁体中文、英语、日语、韩语、俄语、西班牙语、法语）各新增/补齐 **106 条**，每张 **1343 条**。
- 扫描源码 1336 个 `t()` key：**缺失 0**；`{0}/{1}/{2}` 占位符一致性检查 7 语言 **0 错误**。
- 新增文案覆盖：控件标签与下拉项、Jinja / 加载模式 / 思考强度 / MoE 缓存 / 上下文检查点 / 张量覆盖 tooltip、`cmd_explainer` 新参数说明、`bat_validator` 新参数标签、更新器 nightly 指针与 cudart 运行库提示。
- 语言切换：切换后写入配置并提示重启生效（需重启启动器加载新语言表）。

---

## 十三、实测与全功能测试结果

### 13.1 Jinja 对老模型兼容验证（Qwen3.5-4B）

- 对象：`Qwen3.5-4B-Q4_K_M.gguf`（架构 `qwen35`，有对话模板/thinking，无 `reasoning_effort`）。
- 结果：启动器生成的参数（`--jinja --reasoning auto`）启动正常，HTTP `/health` 200；对话返回 `content="你好"`、`reasoning_content` 667 字、`finish_reason=stop`，日志无错误。
- 对照：显式 `--jinja`、默认（b13077 默认开）、`--no-jinja` 均可正常启动；即使强制附加 `--reasoning-effort medium` 也未报错（模板忽略未知变量）。
- 结论：**`--jinja` 对 Qwen3.5 老模型不报错**。唯一注意：GGUF 若被剥离/损坏内置 chat template，`--jinja` 才会报错，启动器已有 `has_template` 检测并将相关控件置灰。

### 13.2 Qwen3.8-27B IQ4_XS 速度与能力实测

- 模型：`Qwen3.8-27B-UD-IQ4_XS.gguf`（13.37 GiB，27.32B 参数，65 层，262144 上下文） + `mmproj-BF16.gguf`；RTX 4090 24GB。
- 启动：使用启动器 `build_args` 生成参数，启动约 9.6 秒，显存占用约 17.7GB，4 slots，`n_ctx_slot=32768`，`kv_unified=true`。
- 速度：
  - 短提示：**51.70 tok/s**；
  - 流式生成：**52.37 tok/s**，首 token **0.121s**；
  - 长上下文：4968 prompt tokens 预填充 **3241 tok/s**（1.53s），解码 **51.60 tok/s**。
- 能力测试 **7/7 通过**：鸡兔同笼、瑞利散射、LRU 代码（编译 + 行为正确）、JSON 指令遵循、8444 字长文暗号 `紫水晶-4721` 精确检索、工具调用 `get_weather({"city":"杭州"})`、视觉图片数字 `42` 识别正确。
- 原生参数与监控验证：
  - 首次冷启动因引擎特性缓存未预热走兼容 `--chat-template-kwargs {"reasoning_effort":"medium"}`，启动与请求正常；
  - 预热后正确下发原生 `--reasoning-effort medium`，HTTP 200；
  - `/slots` 补测确认 b13077 顶层无 `n_decoded`、嵌套 `next_token[].n_decoded` 存在，`SystemMonitor._slot_decoded_count()` 返回 `(True, N)`，活动槽累计从 0 涨到 521，40 个采样点连续增长。

### 13.3 全功能自动化测试汇总

| 测试套件 | 覆盖内容 | 结果 |
|----------|----------|------|
| `test_v075.py`（模块回归） | 新参数下发、旧引擎门控、加载模式翻译、Jinja/连续批处理、KV 估算、BAT 校验、MoE 屏蔽、配置迁移 | **PASS=120 / FAIL=0** |
| `full_module_tests.py`（模块全功能） | 版本/Config 存取与迁移（含 redirect_data_dir）、8 语言表与占位符、6 主题 QSS 与字号缩放边界、cmd_builder 全参数/新旧引擎/稠密与 MoE/legacy 翻译/BAT 内容、cmd_explainer 全参数、bat_validator 解析与校验/API Key 打码、launch_advisor 显存/KV/预算/建议、moe_advisor 判定/扫描/预设、gguf_reader、model_scanner 主模型与 aux 分流/投影器匹配、spec_decode、draft_hub、hf_browse/info、llama_updater nightly 指针/cudart/安装模式、usage_stats/stats_state/presets | **PASS=201 / FAIL=0** |
| `full_gui_tests.py`（GUI 离屏全功能） | 窗口标题/6 标签页/拖动记忆、全部 v0.7.5 控件存在与初值、旧 mlock/mmap 控件已删除、引擎特性门控、Qwen3.8 稠密与 Qwen4 MoE 切换联动、预览全参数下发与关闭开关、预览树、命令解释、采样/上下文预设、配置保存/回填/旧配置迁移/派生旧键、BAT 导出与导入全部新参数、BAT 校验器/关于/统计/主题/字号/折叠/语言切换/工具扫描、更新页 mock nightly/cudart 渲染、下载页 mock 仓库检索/排序/偏好持久化、统计面板、托盘悬浮窗 | **PASS=153 / FAIL=0** |
| `full_gui_launch_e2e.py`（真实启动 E2E） | 临时配置下 GUI `start_server()` 启动 Qwen3.8 IQ4_XS、/health 200、/v1/models、启动/停止按钮状态、日志、非流式对话、usage 统计、监控 `/slots` 嵌套 n_decoded 生效、stop_server 后无残留 llama-server 进程、未改动真实 config | **PASS=14 / FAIL=0** |
| 语法编译检查 | `python -m compileall src` | **exit 0** |

**合计：488 项自动化断言全部通过（0 失败）。**

测试过程中顺手修复的两个真实缺陷：

1. `cmd_explainer.py`：`-t` / `--threads` 未收录，预览解释会把 `-t` 当未知参数并拆坏取值；已补 `VALUE_FLAGS`、`ALIAS` 与多语言说明复用。
2. `config.py`：旧配置 `mtp: true` 迁移到 `spec_mode` 失效（被默认值 `off` 抢先填充）；已修复并加回归断言。

---

## 十四、已知边界与使用建议

1. **strict 门控参数的可见性**：本机 b13077 `--help` 不含 `--no-chat-input-special`、`--moe-cache-fit`、`--moe-cache-host-mib`，这些项即使界面上勾选/填了也不会下发到命令；升级到支持它们的 llama.cpp 版本后，等待引擎特性缓存预热（约 3 秒）即可在命令预览中看到。`--tools all`、`--n-cpu-ffn` 在 b13077 已支持并会下发。
2. **新引擎首次启动**：引擎 `--help` 缓存未预热时，思考强度会回退到兼容写法 `--chat-template-kwargs`；预热后自动切到原生 `--reasoning-effort`。若想立即确认实际参数，可稍等几秒刷新预览。
3. **`--spec-type`**：仍为界面单选，未做多类型组合 UI；组合场景可在「附加参数」写 `--spec-type a,b` 并把「投机方式」选为不启用。
4. **旧引擎兼容**：加载模式、思考强度、`--no-jinja`、`--no-cont-batching` 等都会按旧引擎能力翻译或跳过；不建议把新参数硬写到旧引擎的命令行。
5. **工具模式安全**：`--tools all` 允许模型读写本机文件、执行命令，仅建议在可信本机环境使用；需要精细权限时在「附加参数」写 `--tools read_file,get_info` 并取消勾选界面上的「启用内置工具(all)」。
6. **未完成事项**：本版未打包可执行文件、未 commit/tag/push、未创建 GitHub Release；`docs/cover-v0.7.5.png` 未生成、截图未重拍。本机真实 `config.json` 未在测试中被修改（GUI 测试均使用临时目录副本）。

---

## 十五、本版交付文档

| 文档 | 用途 |
|------|------|
| `docs/new_features_v0.7.5.md` | 本文：详细新功能报告 |
| `docs/fix_report_v0.7.5.md` | P0/P1/P2 修复报告（含根因、改法、验证） |
| `docs/release_body_v0.7.5.md` | GitHub Release 说明文案 |
| `CHANGELOG.md` | 变更日志（v0.7.5 置顶） |
| `README.md` / `README.zh-CN.md` | 中英文使用说明（已同步新功能） |
| `参数说明.md` | 全部参数说明（含新增参数） |