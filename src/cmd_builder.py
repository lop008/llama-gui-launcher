import json
import os
import re
import shlex

from .spec_decode import SPEC_CLI


def get_llama_server(llama_dir, launcher_exe=None):
    if launcher_exe and os.path.isfile(launcher_exe):
        return launcher_exe
    return os.path.join(llama_dir, "llama-server.exe")


def model_alias(path):
    base = os.path.basename(path)
    if base.lower().endswith(".gguf"):
        base = base[:-5]
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return base


# KV 缓存量化类型（llama.cpp -ctk/-ctv 允许值；v0.7.5 起与 build b13077+ / v1.2.0 对齐，补 f8_e4m3）
KV_CACHE_TYPES = ["f16", "bf16", "f32", "f8_e4m3", "q8_0", "q4_0", "q4_1", "iq4_nl", "q5_0", "q5_1"]

# 模型加载模式（llama.cpp v0.4.1 起的 -lm/--load-mode 取值）
LOAD_MODES = ["auto", "none", "mmap", "mlock", "mmap+mlock", "dio"]

# GPU 拆分模式（llama.cpp -sm）
SPLIT_MODES = ["layer", "row", "tensor", "none"]


_SPEC_BY_CLI = {v[0]: (k, v[1]) for k, v in SPEC_CLI.items()}


def _engine_has(exe, flag, strict=False):
    """本机引擎参数表里是否认识 flag（v0.7.5）。

    参数表来自 launch_advisor.engine_flags_cached（后台预热的 llama-server --help 缓存）：
      - 缓存未就绪 / 取不到（None）：strict=False 按「支持」处理（兼容老行为、不凭空吞参数）；
        strict=True 按「不支持」处理（新增参数专用：宁可不下发，也不让旧引擎
        `error: invalid argument` 启动失败）。
    引擎明确认识 → True；明确不认识 → False。
    """
    try:
        from .launch_advisor import engine_flags_cached
        engine = engine_flags_cached(exe)
    except Exception:
        engine = None
    if engine is None:
        return not strict
    return flag.lower() in engine


def _spec_args(s):
    """投机解码参数（--spec-type / --spec-draft-model / --spec-draft-n-max）。

    界面负责把「自动」解析成具体方式并写进 spec_cli（模型/引擎检测在 UI 层做，
    这里只负责拼参数，保持可单测）；同时兼容 v0.5.14 及以前只有「启用 MTP」
    勾选框的配置。

    需要外部草稿的方式，如果草稿文件缺失或已被删除，就整体不传：宁可不加速，
    也不要让 llama-server 因为缺 -md 直接起不来。
    草稿层数 -ngld 交给引擎默认（auto），不传。
    """
    cli = str(s.get("spec_cli") or "").strip().lower()
    if not cli and s.get("mtp"):
        cli = "draft-mtp"
    if not cli or cli == "none" or cli not in _SPEC_BY_CLI:
        return []
    _sid, needs_draft = _SPEC_BY_CLI[cli]
    draft = str(s.get("spec_draft") or "").strip()
    draft_ok = bool(draft) and os.path.isfile(draft)
    if needs_draft and not draft_ok:
        return []
    args = ["--spec-type", cli]
    if draft_ok:
        args += ["--spec-draft-model", draft]
    try:
        n = int(s.get("spec_draft_n", 0) or 0)
    except (TypeError, ValueError):
        n = 0
    if n > 0:
        args += ["--spec-draft-n-max", str(n)]
    return args


def _kv_types(s):
    """返回 (K类型, V类型)。兼容旧配置的单键 kv_cache_type。"""
    legacy = str(s.get("kv_cache_type") or "").strip()
    k = str(s.get("kv_cache_k") or "").strip() or legacy or "f16"
    v = str(s.get("kv_cache_v") or "").strip() or legacy or "f16"
    if k not in KV_CACHE_TYPES:
        k = "f16"
    if v not in KV_CACHE_TYPES:
        v = "f16"
    return k, v


def model_has_experts(model_path):
    """当前模型有没有专家权重。

    返回 `True`（有）**或读不出**、`False`（确定是稠密）。读不出当成 True 是故意的：
    不能因为探测失败就把用户显式设置的卸载参数悄悄吞掉。
    """
    if not model_path:
        return True
    try:
        from .moe_advisor import is_moe
        state = is_moe(str(model_path))
    except Exception:
        return True
    return True if state is None else bool(state)


def _moe_args(s, model_path="", exe=""):
    """MoE 专家卸载参数。

    - moe_mode = "cpu"  ：--cpu-moe，全部专家权重放 CPU（最省显存）；
    - moe_mode = "n"    ：--n-cpu-moe N，前 N 层专家放 CPU（MoE 最常用）；
    - moe_cache_mib > 0 ：--moe-cache-mib N，CPU 专家缓存（llama.cpp 新参数）；
    - moe_cache_host_mib > 0：--moe-cache-host-mib N，host RAM 层（master/nightly 新增，需引擎支持）；
    - moe_cache_fit    ：--moe-cache-fit，引擎自动补全未显式设置的 MoE 缓存参数
      （v1.2.0 之后的 nightly 新增，需引擎明确支持才下发）。

    **只对真的有专家权重的模型下发**（v0.6.5 修的 bug）：这三个参数过去只看配置，
    而配置是跨模型留存的——跑完 Inkling-2（MoE）选了「前 N 层放 CPU」，切到
    Qwen3.8-27B（`expert_count=0`，稠密）照样带着 `--n-cpu-moe` 下去。
    稠密模型上没有专家可卸载，参数虽不报错但纯属误导，让人以为显存省下来了。
    判据取不到（模型文件读不出）时**宁可不猜**：保留用户设的值，不吞掉他显式要的参数。
    """
    args = []
    mode = str(s.get("moe_mode") or "off").strip().lower()
    if not model_has_experts(model_path):
        return []                         # 稠密模型 / 明确没有专家权重 → 一个都不下发
    if s.get("moe_cache_fit") and _engine_has(exe, "--moe-cache-fit", strict=True):
        # 官方语义：只补全「没有显式给出」的参数，手动填的 N/缓存/加载模式仍然优先
        args.append("--moe-cache-fit")
    if mode == "cpu":
        args.append("--cpu-moe")
    elif mode == "n":
        try:
            n = int(s.get("moe_layers", 0) or 0)
        except (TypeError, ValueError):
            n = 0
        if n > 0:
            args += ["--n-cpu-moe", str(n)]
    try:
        cache = int(s.get("moe_cache_mib", 0) or 0)
    except (TypeError, ValueError):
        cache = 0
    if cache > 0:
        args += ["--moe-cache-mib", str(cache)]
    try:
        host_cache = int(s.get("moe_cache_host_mib", 0) or 0)
    except (TypeError, ValueError):
        host_cache = 0
    if host_cache > 0 and _engine_has(exe, "--moe-cache-host-mib", strict=True):
        args += ["--moe-cache-host-mib", str(host_cache)]
    try:
        cpu_share = float(s.get("moe_cache_cpu_share", 0.0) or 0.0)
    except (TypeError, ValueError):
        cpu_share = 0.0
    if 0.0 < cpu_share <= 1.0 and _engine_has(exe, "--moe-cache-cpu-share", strict=True):
        args += ["--moe-cache-cpu-share", f"{cpu_share:.2f}"]
    return args


def _selected_devices(s):
    """返回选中的 GPU 设备列表（字符串）。"""
    devs = s.get("devices") or []
    out = [str(d).strip() for d in devs if str(d).strip()]
    # 去重且保序
    seen, res = set(), []
    for d in out:
        if d not in seen:
            seen.add(d)
            res.append(d)
    return res


def build_args(model_path, mmproj_path, s, llama_dir, launcher_exe=None):
    args = [get_llama_server(llama_dir, launcher_exe)]
    exe = args[0]
    args += ["-m", model_path]
    if mmproj_path:
        args += ["--mmproj", mmproj_path]
        # 视觉投影器默认放 GPU（引擎默认 true）；取消勾选 → --no-mmproj-offload（v0.7.5）
        if not s.get("mmproj_offload", True):
            if _engine_has(exe, "--no-mmproj-offload"):
                args.append("--no-mmproj-offload")

    ngl = str(s.get("ngl", "all")).strip()
    if ngl:
        args += ["-ngl", "all" if ngl.lower() == "all" else ngl]

    # ---- MoE 专家卸载（-cmoe / -ncmoe / --moe-cache-mib / --moe-cache-fit）----
    args += _moe_args(s, model_path, exe)

    ctx = int(s.get("ctx", 0) or 0)
    if ctx > 0:
        args += ["-c", str(ctx)]

    n_predict = int(s.get("n_predict", -1) or -1)
    if n_predict >= -1:
        args += ["-n", str(n_predict)]

    fa = str(s.get("flash_attn", "auto"))
    if fa in ("on", "off", "auto"):
        args += ["-fa", fa]

    # 连续批处理：引擎默认开启（common.h: cont_batching = true）。
    # v0.7.5 起取消勾选会真正发 --no-cont-batching，而不是什么都不传。
    if s.get("cont_batching", True):
        args += ["--cont-batching"]
    elif _engine_has(exe, "--no-cont-batching"):
        args += ["--no-cont-batching"]

    # ---- 多显卡（功能 3）：设备选择 / 拆分模式 / tensor-split / 主 GPU ----
    devices = _selected_devices(s)
    if devices:
        # 勾选 1 张 = 指定只用该卡；勾选 ≥2 张 = 多卡拆分
        args += ["-dev", ",".join(devices)]
        if len(devices) > 1:
            sm = str(s.get("split_mode") or "layer").strip()
            if sm in SPLIT_MODES and sm != "none":
                args += ["-sm", sm]
            ts = str(s.get("tensor_split") or "").strip().replace("，", ",")
            if ts:
                args += ["-ts", ts]
            try:
                mg = int(s.get("main_gpu", 0) or 0)
            except (TypeError, ValueError):
                mg = 0
            if mg > 0:
                args += ["-mg", str(mg)]

    # ---- 投机解码（--spec-type / 外部草稿 / 草稿长度；兼容旧配置的 mtp 开关）----
    args += _spec_args(s)

    args += ["--host", str(s.get("host", "127.0.0.1"))]
    args += ["--port", str(int(s.get("port", 8080)))]

    threads = int(s.get("threads", -1) or -1)
    if threads > 0:
        args += ["-t", str(threads)]

    batch = int(s.get("batch", 2048) or 0)
    if batch > 0:
        args += ["-b", str(batch)]

    # 物理微批（-ub）：一次真正进 GPU 计算的 token 数上限，llama.cpp 默认 512。
    # 它是硬约束——不能大于 -b，否则启动期直接报参数错误，所以这里按下发值取 min。
    # 关掉 Flash Attention 时，「微批 × 上下文」决定注意力分数矩阵有多大，
    # 长上下文下把 -ub 设大是「小模型也显存分配失败」的典型原因（体检里会算这一项）。
    ubatch = int(s.get("ubatch", 512) or 0)
    if ubatch > 0:
        args += ["-ub", str(min(ubatch, batch) if batch > 0 else ubatch)]

    slots = int(s.get("slots", -1) or -1)
    if slots > 0:
        args += ["-np", str(slots)]

    # ---- KV 缓存 K / V 独立类型（功能 2）----
    k_type, v_type = _kv_types(s)
    args += ["-ctk", k_type, "-ctv", v_type]

    temp = float(s.get("temp", 0.8) or 0.8)
    args += ["--temp", f"{temp:.2f}"]

    top_k = int(s.get("top_k", 40) or 0)
    if top_k > 0:
        args += ["--top-k", str(top_k)]

    top_p = float(s.get("top_p", 0.95) or 0.0)
    if top_p > 0:
        args += ["--top-p", f"{top_p:.2f}"]

    rp = float(s.get("repeat_penalty", 1.0) or 0.0)
    if rp > 0:
        args += ["--repeat-penalty", f"{rp:.2f}"]

    api_key = str(s.get("api_key", "") or "").strip()
    if api_key:
        args += ["--api-key", api_key]

    # ---- HTTPS（自签名证书）：私钥与证书成对存在时才启用 ----
    ssl_key = str(s.get("ssl_key_file", "") or "").strip()
    ssl_cert = str(s.get("ssl_cert_file", "") or "").strip()
    if ssl_key and ssl_cert:
        args += ["--ssl-key-file", ssl_key, "--ssl-cert-file", ssl_cert]

    # 模型加载模式（v0.7.5：界面改为「加载模式」下拉，含 auto/none/mmap/mlock/mmap+mlock/dio）；
    # 旧配置只带 mlock/no_mmap 两个布尔键 → 走原有自动翻译（见 load_mode_args）。
    lm = str(s.get("load_mode") or "").strip().lower()
    if lm:
        args += load_mode_cli(lm, exe)
    elif s.get("mlock") or s.get("no_mmap"):
        # 内存加载模式：llama.cpp 0.4.1（2026-09）删掉了 --mlock / --mmap / --no-mmap
        # / --direct-io，合并成 -lm/--load-mode。照旧写会直接 `error: invalid argument`
        # 启动失败，所以必须按本机版本翻译（本机 llama-server --help 是唯一依据）。
        args += load_mode_args(bool(s.get("mlock")), bool(s.get("no_mmap")), exe)

    args += ["--timeout", str(int(s.get("timeout", 3600) or 3600))]
    args += ["-a", model_alias(model_path)]
    # Prometheus 指标（/metrics）：悬浮窗实时 tok/s 依赖 tokens_predicted_total 计数器差分
    args += ["--metrics"]

    # ---- v0.7.5：对齐 llama.cpp v1.2.0 / master 的新增服务端参数 ----
    if s.get("no_chat_input_special") and _engine_has(exe, "--no-chat-input-special", strict=True):
        args.append("--no-chat-input-special")
    if s.get("no_webui") and _engine_has(exe, "--no-webui"):
        args.append("--no-webui")
    if s.get("tools_enabled") and _engine_has(exe, "--tools", strict=True):
        args += ["--tools", "all"]
    try:
        n_ctxcp = int(s.get("ctx_checkpoints", 0) or 0)
    except (TypeError, ValueError):
        n_ctxcp = 0
    if n_ctxcp > 0 and _engine_has(exe, "--ctx-checkpoints"):
        args += ["--ctx-checkpoints", str(n_ctxcp)]
    try:
        n_reuse = int(s.get("cache_reuse", 0) or 0)
    except (TypeError, ValueError):
        n_reuse = 0
    if n_reuse > 0 and _engine_has(exe, "--cache-reuse"):
        args += ["--cache-reuse", str(n_reuse)]
    kvu = str(s.get("kv_unified") or "").strip().lower()
    if kvu == "on":
        if _engine_has(exe, "--kv-unified"):
            args.append("--kv-unified")
    elif kvu == "off":
        if _engine_has(exe, "--no-kv-unified"):
            args.append("--no-kv-unified")
    # ---- v0.8.2：对齐 llama.cpp v1.3.0 新增服务端参数 ----
    # BF16 激活值（需引擎支持；旧引擎跳过，避免 invalid argument 启动失败）
    act = str(s.get("act_type") or "").strip().lower()
    if act in ("f32", "bf16") and _engine_has(exe, "--act-type", strict=True):
        args += ["--act-type", act]
    # 提示词内存缓存（--cache-ram，-1 = 不限，0 = 关闭；默认不传，引擎默认 8192 MiB）
    try:
        cram = int(s.get("cache_ram", -2))
    except (TypeError, ValueError):
        cram = -2
    if cram >= -1 and _engine_has(exe, "--cache-ram", strict=True):
        args += ["--cache-ram", str(cram)]
    # 持久化磁盘提示词缓存（--cache-disk 目录；需要 cache-ram 未关闭）
    cdisk = str(s.get("cache_disk") or "").strip()
    if cdisk and cram != 0 and _engine_has(exe, "--cache-disk", strict=True):
        args += ["--cache-disk", cdisk]
        try:
            cdisk_max = int(s.get("cache_disk_max_size", -1))
        except (TypeError, ValueError):
            cdisk_max = -1
        if cdisk_max >= 0 and _engine_has(exe, "--cache-disk-max-size", strict=True):
            args += ["--cache-disk-max-size", str(cdisk_max)]
        try:
            cdisk_min = int(s.get("cache_disk_min_tokens", 0) or 0)
        except (TypeError, ValueError):
            cdisk_min = 0
        if cdisk_min > 0 and _engine_has(exe, "--cache-disk-min-tokens", strict=True):
            args += ["--cache-disk-min-tokens", str(cdisk_min)]
    # 统一 KV 满时抢占调度（v1.3.0：暂停最新请求稍后重算，而不是直接失败）
    kvp = str(s.get("kv_unified_preempt") or "").strip().lower()
    if kvp == "on":
        if _engine_has(exe, "--kv-unified-preempt", strict=True):
            args.append("--kv-unified-preempt")
    elif kvp == "off":
        if _engine_has(exe, "--no-kv-unified-preempt", strict=True):
            args.append("--no-kv-unified-preempt")
    # 工具选择提示（v1.3.0：--prompt-hints on|off，默认 on）
    ph = str(s.get("prompt_hints") or "").strip().lower()
    if ph in ("on", "off") and _engine_has(exe, "--prompt-hints", strict=True):
        args += ["--prompt-hints", ph]
    try:
        sps = float(s.get("slot_prompt_similarity", -1))
    except (TypeError, ValueError):
        sps = -1.0
    if 0.0 <= sps <= 1.0 and _engine_has(exe, "--slot-prompt-similarity"):
        args += ["--slot-prompt-similarity", f"{sps:.2f}"]
    try:
        n_ffn = int(s.get("n_cpu_ffn", 0) or 0)
    except (TypeError, ValueError):
        n_ffn = 0
    if n_ffn > 0 and _engine_has(exe, "--n-cpu-ffn", strict=True):
        args += ["--n-cpu-ffn", str(n_ffn)]
    ot = str(s.get("override_tensor") or "").strip()
    if ot and _engine_has(exe, "--override-tensor"):
        args += ["--override-tensor", ot]

    # ---- 对话模板（功能 8）：Jinja 模板 / 思考开关 / 思考强度 / 推理预算 ----
    # Jinja：llama.cpp 的 use_jinja 默认 true（common.h），所以不勾选时真正要发 --no-jinja，
    # 否则「取消启用」在服务端毫无效果（v0.7.5 修）。
    if s.get("jinja", True):
        args += ["--jinja"]
    elif _engine_has(exe, "--no-jinja"):
        args += ["--no-jinja"]
    rmode = str(s.get("reasoning_mode") or "").strip().lower()
    if rmode in ("on", "off", "auto") and s.get("jinja", True):
        args += ["--reasoning", rmode]
    effort = str(s.get("reasoning_effort") or "").strip()
    # 思考强度是对话模板参数，必须配合 --jinja 才有效；v0.7.5 起新引擎优先用原生
    # --reasoning-effort（v1.2.0 支持 values: default/minimal/low/medium/high/xhigh/max），
    # 旧引擎回退 --chat-template-kwargs {"reasoning_effort": ...}。
    if effort and s.get("jinja", True):
        if _engine_has(exe, "--reasoning-effort", strict=True):
            args += ["--reasoning-effort", effort]
        else:
            kwargs = json.dumps({"reasoning_effort": effort}, ensure_ascii=False,
                                separators=(",", ":"))
            args += ["--chat-template-kwargs", kwargs]
    try:
        rbudget = int(s.get("reasoning_budget", -1) or -1)
    except (TypeError, ValueError):
        rbudget = -1
    if rbudget >= 0:
        args += ["--reasoning-budget", str(rbudget)]

    # ---- 自定义对话模板（v0.7.0）：--chat-template ----
    # 模型没带模板或自带模板坏了时的救急通道；空 = 不下发（用模型内置模板）。
    # 模板天生是多行 Jinja 文本：原样作为单个参数下发——启动路径是
    # subprocess 列表 → argv 级，换行安全；导出 .bat 时由 build_bat_content
    # 另走「随附模板文件」方案（cmd.exe 承载不了内联的换行/引号）。
    tpl = str(s.get("chat_template") or "").strip()
    if tpl:
        args += ["--chat-template", tpl]

    # ---- 自定义附加参数（v0.7.0 兜底）：原样追加到命令末尾 ----
    # 一个框覆盖界面尚未收录的全部 llama.cpp 参数（以及未来的新参数）：
    # 按 shell 规则拆分后原样追加；引号不配对时宁可不传，也不传半截 token。
    extra = str(s.get("extra_args") or "").strip()
    if extra:
        try:
            args += shlex.split(extra)
        except ValueError:
            pass
    return args


def load_mode_args(mlock, no_mmap, exe):
    """把「锁定内存 / 禁用 mmap」翻译成本机 llama.cpp 认得的加载模式写法。

    llama.cpp 0.4.1（2026-09）删掉了 `--mlock` / `--mmap` / `--no-mmap` / `--direct-io`，
    合并成 `-lm/--load-mode`（可选值 auto / none / mmap / mlock / mmap+mlock / dio）。
    旧写法在新版本上是 `error: invalid argument` 直接启动失败，所以不能照旧硬写；
    判断依据只有本机 `llama-server --help`（结果按 exe 缓存，不会每次都开子进程）。

      勾了锁定内存            新版 → -lm mmap+mlock     旧版 → --mlock
      勾了禁用 mmap           新版 → -lm none           旧版 → --no-mmap
      两个都勾                新版 → -lm mlock          旧版 → 两个都写
    """
    if not (mlock or no_mmap):
        return []
    try:
        # 用带缓存的 engine_flags：只有用户真勾了这两项才会走到这里，
        # 第一次 ~0.4s（启动时会后台预热），之后是纯查表。缓存必须命中，
        # 否则猜错写法就是 `error: invalid argument` 启动失败。
        from .launch_advisor import engine_flags
        engine = engine_flags(exe)
    except Exception:
        engine = None
    new = bool(engine) and "--load-mode" in engine
    if new:
        if mlock and no_mmap:
            return ["-lm", "mlock"]          # 锁内存且不 mmap
        if mlock:
            return ["-lm", "mmap+mlock"]     # 等价于老版 --mlock（仍然 mmap + 锁定）
        return ["-lm", "none"]               # 等价于老版 --no-mmap
    out = []
    if mlock:
        out.append("--mlock")
    if no_mmap:
        out.append("--no-mmap")
    return out


def load_mode_cli(mode, exe):
    """v0.7.5：把界面的「加载模式」下拉取值翻成 llama-server 参数。

    mode 取值见 LOAD_MODES（auto / none / mmap / mlock / mmap+mlock / dio），
    空串 = 不下发（引擎默认 auto）。

    新版引擎（`--help` 里认 --load-mode / -lm）：直接 `-lm <mode>`；
    旧版引擎（不认识 --load-mode）：翻译回旧写法——
      auto / mmap → 不传（旧版默认 mmap）
      none        → --no-mmap
      mmap+mlock  → --mlock
      mlock       → --mlock --no-mmap（锁定且不 mmap）
      dio         → --direct-io
    同理，engine 取不到时按旧写法处理（与 load_mode_args 的兜底口径一致）。
    """
    mode = str(mode or "").strip().lower()
    if mode not in LOAD_MODES:
        return []
    try:
        from .launch_advisor import engine_flags
        engine = engine_flags(exe)
    except Exception:
        engine = None
    new = bool(engine) and ("--load-mode" in engine or "-lm" in engine)
    if new:
        return ["-lm", mode]
    if mode in ("auto", "mmap"):
        return []
    if mode == "none":
        return ["--no-mmap"]
    if mode == "mmap+mlock":
        return ["--mlock"]
    if mode == "mlock":
        return ["--mlock", "--no-mmap"]
    if mode == "dio":
        return ["--direct-io"]
    return []


def quote_arg(a):
    if not a:
        return '""'
    if all(c.isalnum() or c in "._-:/\\@" for c in a):
        return a
    return '"' + a.replace('"', '\\"') + '"'


def build_command(args):
    return " ".join(quote_arg(a) for a in args)


def quote_bat(a):
    """为 cmd.exe 批处理安全引用一个参数（% 需加倍，含空格的用引号包裹，内部引号转义为 \\"）。"""
    a = str(a).replace("%", "%%")
    if not a:
        return '""'
    if all(c.isalnum() or c in "._-:/\\@" for c in a):
        return a
    return '"' + a.replace('"', '\\"') + '"'


def build_bat_content(model_path, mmproj_path, s, llama_dir, launcher_exe=None, bat_dest=None):
    """根据配置生成可直接双击启动 llama-server 的 .bat 内容（UTF-8）。

    bat_dest（v0.7.0）：.bat 的最终落盘路径。设置了自定义对话模板时，模板
    一律写成 bat 同目录的随附 <别名>_chat_template.jinja，并以
    --chat-template-file 引用——cmd.exe 按物理行截断引号串，模板里的换行/
    引号/百分号都会跟 cmd 解析打架，内联进 bat 必坏；随附文件按字节透传，
    没有任何转义问题。bat_dest 缺失（调用方不落盘）时退回内联 --chat-template。
    """
    args = build_args(model_path, mmproj_path, s, llama_dir, launcher_exe=launcher_exe)
    alias = model_alias(model_path)
    host = str(s.get("host", "127.0.0.1"))
    port = str(int(s.get("port", 8080) or 8080))
    scheme = "https" if (s.get("ssl_key_file") and s.get("ssl_cert_file")) else "http"

    L = ["@echo off", "chcp 65001 >nul", f"title LLama Server - {alias}", "echo."]
    L.append("echo ============================================================")
    L.append("echo   LLama Server 一键启动")
    L.append("echo   模型 : " + model_alias(model_path) + ".gguf")
    if mmproj_path:
        L.append("echo   视觉 : " + model_alias(mmproj_path))
    L.append(f"echo   API  : {scheme}://{host}:{port}/v1")
    L.append("echo   Ctrl+C 可停止服务")
    L.append("echo ============================================================")
    L.append("echo.")

    if s.get("auto_open_browser", True):
        L.append(f'start "" "{scheme}://{host}:{port}/"')

    # v0.7.0：自定义对话模板不内联进 bat（换行/引号/百分号都会弄坏 cmd 解析），
    # 改写随附 <别名>_chat_template.jinja 并以 --chat-template-file 引用；
    # %~dp0 不能过 quote_bat（% 会被加倍写坏），单独标记原样拼接。
    raw = set()
    tpl = str(s.get("chat_template") or "").strip()
    if tpl and bat_dest:
        try:
            i = args.index("--chat-template")
        except ValueError:
            i = -1
        if i >= 0 and i + 1 < len(args):
            sidecar = model_alias(model_path) + "_chat_template.jinja"
            sidecar_path = os.path.join(os.path.dirname(os.path.abspath(bat_dest)), sidecar)
            with open(sidecar_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(tpl)
            ref = '"%~dp0' + sidecar + '"'
            args[i:i + 2] = ["--chat-template-file", ref]
            raw.add(ref)
    L.append(" ".join((a if a in raw else quote_bat(a)) for a in args))
    L.append("echo.")
    L.append("pause")
    return "\r\n".join(L) + "\r\n"


def build_preview_bat(preview_text, title="LLama Server"):
    """把「命令预览」里的完整命令行原样导出为 .bat 内容（功能 6）。"""
    cmd = (preview_text or "").strip()
    L = ["@echo off", "chcp 65001 >nul", f"title {title}", "echo."]
    if cmd:
        L.append("echo 正在启动 llama-server …")
        L.append(cmd)
    else:
        L.append("echo （预览为空，未生成命令）")
    L += ["echo.", "pause"]
    return "\r\n".join(L) + "\r\n"
