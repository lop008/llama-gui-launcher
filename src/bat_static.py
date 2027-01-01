# -*- coding: utf-8 -*-
"""启动文件静态校验纯逻辑（不依赖 Qt）。

从 ``bat_validator.py`` 拆出：参数识别表、.bat/.ps1/.sh 解析、变量替换、
静态校验规则与整体结论。原模块继续 re-export 这些符号，保持兼容。
"""
import os
import re
import shutil
import socket

from .i18n import t

_PARAM_FLAGS = {
    "-m": "model", "--model": "model",
    "-c": "ctx", "--ctx-size": "ctx",
    "--port": "port",
    "--host": "host",
    "-ngl": "ngl", "--n-gpu-layers": "ngl", "--gpu-layers": "ngl",
    "-b": "batch", "--batch-size": "batch",
    "-ub": "ubatch", "--ubatch-size": "ubatch",
    "-t": "threads", "--threads": "threads",
    "-n": "predict", "--predict": "predict", "--n-predict": "predict",
    "--api-key": "api_key",
    "--spec-type": "spec_type",
    "--tensor-split": "tensor_split", "-ts": "tensor_split",
    "--mmproj": "mmproj",
    "-fa": "flash_attn", "--flash-attn": "flash_attn",
    "-dev": "device",
    "-ctk": "kv_k", "-ctv": "kv_v",
    "--temp": "temp",
    "--top-k": "top_k",
    "--top-p": "top_p",
    "-rea": "reasoning_mode", "--reasoning": "reasoning_mode",
    "--reasoning-format": "reasoning_format",
    "--reasoning-effort": "reasoning_effort",
    "--chat-template-kwargs": "chat_template_kwargs",
    "--chat-template": "chat_template",
    "--chat-template-file": "chat_template_file",
    "--reasoning-budget": "reasoning_budget",
    "--ssl-key-file": "ssl_key_file",
    "--ssl-cert-file": "ssl_cert_file",
    "--tools": "tools",
    "--ctx-checkpoints": "ctx_checkpoints",
    "-ctxcp": "ctx_checkpoints",
    "--swa-checkpoints": "ctx_checkpoints",
    "--cache-reuse": "cache_reuse",
    "--slot-prompt-similarity": "slot_prompt_similarity",
    "--override-tensor": "override_tensor", "-ot": "override_tensor",
    "--n-cpu-ffn": "n_cpu_ffn",
    "--moe-cache-mib": "moe_cache_mib",
    "--moe-cache-host-mib": "moe_cache_host_mib",
    "--moe-cache-cpu-share": "moe_cache_cpu_share",
    "--n-cpu-moe": "moe_layers", "-ncmoe": "moe_layers",
    # llama.cpp 0.4.1 起用 -lm/--load-mode 取代 --mlock/--mmap/--no-mmap/--direct-io
    "-lm": "load_mode", "--load-mode": "load_mode",
    # v0.8.2：llama.cpp v1.3.0 新增参数
    "--act-type": "act_type",
    "--cache-ram": "cache_ram", "-cram": "cache_ram",
    "--cache-disk": "cache_disk", "-cdisk": "cache_disk",
    "--cache-disk-max-size": "cache_disk_max_size",
    "--cache-disk-min-tokens": "cache_disk_min_tokens",
    "--prompt-hints": "prompt_hints",
}

# 布尔开关（不带值）：识别后不吞掉下一个 token。
_FLAG_FLAGS = {
    "--cont-batching": "cont_batching",
    "-cmoe": "cmoe",
    "--context-shift": "context_shift",
    "--mlock": "mlock",
    "--no-mmap": "no_mmap",
    "--direct-io": "direct_io",
    "--jinja": "jinja",
    "--no-jinja": "no_jinja",
    "--no-cont-batching": "no_cont_batching",
    "--no-chat-input-special": "no_chat_input_special",
    "--no-webui": "no_webui",
    "--kv-unified": "kv_unified",
    "--no-kv-unified": "no_kv_unified",
    "--kv-unified-preempt": "kv_unified_preempt",
    "--no-kv-unified-preempt": "no_kv_unified_preempt",
    "--mmproj-offload": "mmproj_offload",
    "--no-mmproj-offload": "no_mmproj_offload",
    "--moe-cache-fit": "moe_cache_fit",
    "--metrics": "metrics",
}

_PARAM_LABELS = {
    "model": t('模型'), "ctx": t('上下文长度'), "port": t('端口'), "host": t('监听地址'),
    "ngl": t('GPU层数'), "batch": t('批大小'), "ubatch": t('微批(-ub)'), "threads": t('线程'),
    "predict": t('预测Token'), "api_key": "API Key", "spec_type": "MTP(--spec-type)",
    "tensor_split": "tensor-split", "mmproj": t('视觉模型'), "flash_attn": t('闪存注意力'),
    "device": t('设备(-dev)'), "kv_k": t('KV缓存K(-ctk)'), "kv_v": t('KV缓存V(-ctv)'),
    "temp": t('温度'), "top_k": "Top-K", "top_p": "Top-P",
    "repeat_penalty": t('重复惩罚'), "timeout": t('超时(秒)'), "alias": t('模型别名(-a)'),
    "slots": t('并行slots(-np)'), "split_mode": t('拆分模式(-sm)'), "main_gpu": t('主GPU(-mg)'),
    "reasoning_mode": t('推理模式(-rea)'),
    "reasoning_format": t('推理格式'),
    "reasoning_effort": t('思考强度(--reasoning-effort)'),
    "load_mode": t('加载模式(-lm)'),
    "tools": t('内置工具(--tools)'),
    "ctx_checkpoints": t('上下文检查点(--ctx-checkpoints)'),
    "cache_reuse": t('KV缓存复用(--cache-reuse)'),
    "slot_prompt_similarity": t('槽位相似度(--slot-prompt-similarity)'),
    "override_tensor": t('张量覆盖(--override-tensor)'),
    "n_cpu_ffn": t('FFN层放CPU(--n-cpu-ffn)'),
    "moe_cache_mib": t('专家缓存(--moe-cache-mib)'),
    "moe_cache_host_mib": t('Host缓存(--moe-cache-host-mib)'),
    "moe_cache_cpu_share": t('MoE缓存CPU计算占比(--moe-cache-cpu-share)'),
    "moe_layers": t('MoE卸载层数(--n-cpu-moe)'),
    "chat_template_kwargs": t('模板参数(--chat-template-kwargs)'),
    "chat_template": t('自定义对话模板(--chat-template)'),
    "chat_template_file": t('模板文件(--chat-template-file)'),
    "reasoning_budget": t('推理预算(--reasoning-budget)'),
    "ssl_key_file": t('SSL私钥(--ssl-key-file)'),
    "ssl_cert_file": t('SSL证书(--ssl-cert-file)'),
    "cont_batching": t('连续批处理'), "cmoe": t('MoE加速(-cmoe)'),
    "context_shift": t('上下文移位'), "mlock": t('锁定内存(--mlock)'),
    "no_mmap": t('禁用mmap(--no-mmap)'), "direct_io": t('DirectIO直读(--direct-io)'),
    "jinja": t('Jinja模板(--jinja)'), "no_jinja": t('禁用Jinja模板(--no-jinja)'),
    "no_cont_batching": t('禁用连续批处理(--no-cont-batching)'),
    "no_chat_input_special": t('禁止解析输入特殊token(--no-chat-input-special)'),
    "no_webui": t('禁用内置聊天界面(--no-webui)'),
    "kv_unified": t('统一KV缓存(--kv-unified)'),
    "no_kv_unified": t('关闭统一KV缓存(--no-kv-unified)'),
    "kv_unified_preempt": t('统一KV满时抢占(--kv-unified-preempt)'),
    "no_kv_unified_preempt": t('关闭统一KV抢占(--no-kv-unified-preempt)'),
    "mmproj_offload": t('视觉投影器放GPU(--mmproj-offload)'),
    "no_mmproj_offload": t('视觉投影器放CPU(--no-mmproj-offload)'),
    "moe_cache_fit": t('MoE缓存自动适配(--moe-cache-fit)'),
    "metrics": t('指标统计(--metrics)'),
    "act_type": t('激活类型(--act-type)'),
    "cache_ram": t('提示词缓存RAM(--cache-ram)'),
    "cache_disk": t('磁盘提示词缓存(--cache-disk)'),
    "cache_disk_max_size": t('磁盘缓存上限(--cache-disk-max-size)'),
    "cache_disk_min_tokens": t('磁盘缓存最小Token(--cache-disk-min-tokens)'),
    "prompt_hints": t('工具选择提示(--prompt-hints)'),
}

_EXE_RE = re.compile(r"llama-(server|cli)\.exe$", re.IGNORECASE)

# 查找可执行文件时跳过的批处理内建语句（首 token，小写）
_BAT_BUILTINS = {
    "set", "echo", "cd", "chcp", "rem", "pause", "cls", "title",
    "if", "for", "goto", "shift", "exit", "setlocal", "endlocal",
}

def _unquote(tok):
    t = tok.strip()
    if len(t) >= 2 and t[0] == '"' and t[-1] == '"':
        return t[1:-1]
    return t


def _tokenize(line):
    """按空白切分 token；引号内的子串（含空格路径）保持为一个 token，保留原引号。"""
    toks, cur, in_q = [], "", False
    for ch in line:
        if ch == '"':
            in_q = not in_q
            cur += ch
        elif ch.isspace() and not in_q:
            if cur:
                toks.append(cur)
                cur = ""
        else:
            cur += ch
    if cur:
        toks.append(cur)
    return toks


def _mask_api_key(v):
    """API Key 打码：只显示前 4 位。"""
    v = str(v)
    if len(v) <= 4:
        return "*" * max(len(v), 1)
    return v[:4] + "****"


# ---------------------------------------------------------------- bat 规范化
_SET_RE = re.compile(r"^set\s+(?P<rest>\S.*)$", re.IGNORECASE | re.DOTALL)
_VAR_REF_RE = re.compile(r"%([A-Za-z_~][A-Za-z0-9_]*)%")


def _collect_set(line, vars_map):
    """从 `set VAR=value` / `set "VAR=value"` 收集变量（忽略 set /a、/p 等带开关形式）。"""
    m = _SET_RE.match(line.strip())
    if not m:
        return
    rest = m.group("rest").strip()
    if rest.startswith("/"):          # set /a X=1+2、set /p VAR=... 等，跳过
        return
    body = rest
    if rest.startswith('"'):
        endq = rest.find('"', 1)
        if endq < 0:
            return
        body = rest[1:endq]
    m2 = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", body, re.DOTALL)
    if not m2:
        return
    vars_map[m2.group(1).upper()] = m2.group(2).strip()


def _substitute(text, vars_map, script_dir):
    """替换 %VAR%：脚本变量 → 环境变量（Windows 不区分大小写）→ %~dp0=脚本目录；%% 还原为字面 %。"""
    text = text.replace("%%", "\x00")

    def repl(m):
        name = m.group(1)
        if name.startswith("~"):
            base = name[1:]
            if base.lower().startswith("dp") and base[2:].strip() in ("", "0"):
                return script_dir or ""
            return m.group(0)
        up = name.upper()
        if up in vars_map:
            return vars_map[up]
        for k, v in os.environ.items():
            if k.upper() == up:
                return v
        return m.group(0)   # 未知变量原样保留

    text = _VAR_REF_RE.sub(repl, text)
    return text.replace("\x00", "%")


def normalize_script(text, path=""):
    """把脚本文本规范化为 (vars_map, phys_info)。

    - vars_map：脚本内 `set` 定义的变量（大写键 → 值，已做迭代解析）；
    - phys_info：与原始物理行一一对应的列表，每项为
      ("head", 合并续行并替换变量后的完整命令行) / ("cont", None) / ("comment", None)。
    """
    lines = [ln.rstrip("\r") for ln in (text or "").splitlines()]

    # 1) 注释行（REM / ::）
    is_comment = []
    for ln in lines:
        s = ln.strip()
        low = s.lower()
        is_comment.append(s.startswith("::") or re.match(r"^rem\b", low) is not None)

    # 2) set 变量收集（在续行合并前，按原始行）
    vars_map = {}
    for i, ln in enumerate(lines):
        if not is_comment[i]:
            _collect_set(ln, vars_map)
    # 迭代解析：值里可能引用其它已定义变量（set A=%B%x），最多 5 轮
    script_dir = os.path.dirname(path) + "\\" if path else ""
    for _ in range(5):
        changed = False
        for k, v in list(vars_map.items()):
            nv = _substitute(v, vars_map, script_dir)
            if nv != v:
                vars_map[k] = nv
                changed = True
        if not changed:
            break

    # 3) 续行合并（行尾奇数个 ^ → 与下一行拼接；偶数个为字面量不合并）+ 变量替换
    phys_info = []
    i, n = 0, len(lines)
    while i < n:
        if is_comment[i]:
            phys_info.append(("comment", None))
            i += 1
            continue
        parts = []
        head_i = i
        cur = lines[i]
        while True:
            c = cur.rstrip()
            carets = len(c) - len(c.rstrip("^"))
            if carets % 2 == 1 and c.endswith("^"):
                parts.append(c[:-1])          # 去掉续行符，接下一物理行
                i += 1
                if i >= n:
                    break
                cur = lines[i]
                continue
            parts.append(c)
            i += 1
            break
        eff = " ".join(p.strip() for p in parts if p.strip())
        # head 行记录合并后的完整命令；被并入的后续物理行标记为 cont（保持一一对应）
        phys_info.append(("head", _substitute(eff, vars_map, script_dir)))
        while len(phys_info) < i:
            phys_info.append(("cont", None))
    return vars_map, phys_info


def _parse_line(line):
    """解析单行中的所有 llama 参数 → [(原始片段, 参数名, 值), ...]。

    支持 -m xxx / --port=8080 / 引号路径；布尔开关（--cont-batching 等）不吞下一个 token。
    （%VAR% 应在调用前由 normalize_script 替换完毕。）
    """
    toks = _tokenize(line)
    out = []
    i = 0
    while i < len(toks):
        tok = toks[i]
        low = tok.lower()
        name, value, frag = None, "", tok

        if low in _FLAG_FLAGS:
            # 布尔开关：只记录标志本身，不消费后续 token
            out.append((tok, _FLAG_FLAGS[low], ""))
            i += 1
            continue

        if "=" in tok and not tok.startswith('"'):
            head, _, tail = low.partition("=")
            if head in _PARAM_FLAGS:
                name = _PARAM_FLAGS[head]
                value = tail.strip().strip('"')
        elif low in _PARAM_FLAGS:
            name = _PARAM_FLAGS[low]
            if i + 1 < len(toks):
                value = _unquote(toks[i + 1])
                frag = f"{tok} {value}"
                i += 2
                if name == "api_key" and value:
                    value = _mask_api_key(value)
                out.append((frag, name, value))
                continue
        if name is not None:
            if name == "api_key" and value:
                value = _mask_api_key(value)
            out.append((frag, name, value))
        i += 1
    return out


def parse_script(text, path=""):
    """从脚本文本提取 llama-server/llama-cli 相关参数。

    先做 bat 规范化（set 变量替换 / ^ 续行合并 / REM 注释跳过），再逐条命令解析。
    返回 [(原始片段, 参数名, 值), ...]，按出现顺序：
    - 含参数的命令行 → 每个参数一条；
    - 未识别的命令行 → (整行, "", "")，原样保留。
    """
    _vars, phys_info = normalize_script(text, path)
    out = []
    for kind, eff in phys_info:
        if kind != "head" or not eff.strip():
            continue
        found = _parse_line(eff)
        if found:
            out.extend(found)
        else:
            out.append((eff, "", ""))
    return out


def _decode_bytes(data):
    """UTF-8(含 BOM) → GBK 依次尝试解码。返回 (text, 编码名)；失败返回 (None, None)。"""
    for enc in ("utf-8-sig", "gbk"):
        try:
            return data.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    return None, None


def _resolve(base_path, p):
    """相对路径按脚本所在目录解析；%VAR% 先展开环境变量。"""
    p = os.path.expandvars(str(p))
    if os.path.isabs(p) or not base_path:
        return p
    return os.path.normpath(os.path.join(os.path.dirname(base_path), p))


def _find_exe(eff_lines):
    """在规范化后的命令行中找第一个可执行文件 token（llama-server.exe 等）。

    跳过 set/echo/cd/chcp 等内建语句行，避免把 `set EXE=llama-server.exe` 误当成主命令。
    返回 (exe_token, 所在完整命令行)；找不到返回 (None, "")。
    """
    for s in eff_lines:
        if not s.strip():
            continue
        toks = _tokenize(s)
        if toks and toks[0].lower().strip('"') in _BAT_BUILTINS:
            continue
        for tok in toks:
            t = _unquote(tok)
            tl = t.lower()
            if tl.endswith(".exe") or _EXE_RE.search(tl):
                return t, s
    return None, ""


def validate_script(text, path=""):
    """静态校验脚本，返回 [(项目名, 状态 ok/warn/fail, 说明), ...]。

    text 可为 str（跳过解码检查）或 bytes（执行 UTF-8→GBK 解码检查；
    失败视为二进制文件，报告后终止后续解析）。
    bat/cmd 会先做规范化：set 变量替换、^ 续行合并、REM/:: 注释跳过。
    """
    items = []

    # a. 文件存在且可读
    if path:
        if os.path.isfile(path) and os.access(path, os.R_OK):
            items.append((t('文件存在且可读'), "ok", t('文件存在且可读：{0}').format(path)))
        else:
            items.append((t('文件存在且可读'), "fail", t('文件不存在或不可读：{0}').format(path)))
    else:
        items.append((t('文件存在且可读'), "warn", t('未提供文件路径，跳过存在性检查')))

    # b. 文本可解码（bytes 输入时执行；二进制则终止后续解析）
    if isinstance(text, (bytes, bytearray)):
        data = bytes(text)
        decoded, enc = _decode_bytes(data)
        if decoded is None:
            items.append((t('文本可解码'), "fail", t('二进制文件，仅校验存在性与大小')))
            return items
        text = decoded
    else:
        enc = "str"
    items.append((t('文本可解码'), "ok", t('文本可解码（{0}）').format(enc)))

    # 规范化：变量替换 + 续行合并 + 注释跳过
    _vars, phys_info = normalize_script(text, path)
    eff_lines = [eff for kind, eff in phys_info if kind == "head"]

    # c. 脚本引用的可执行文件是否存在
    exe, exe_line = _find_exe(eff_lines)
    if not exe:
        items.append((t('可执行文件'), "warn", t('未找到 llama-server/llama-cli 可执行命令行')))
    else:
        if os.path.isabs(exe):
            exists = os.path.isfile(exe)
        else:
            cand = _resolve(path, exe)
            exists = os.path.isfile(cand) or shutil.which(exe) is not None
        if exists:
            items.append((t('可执行文件'), "ok", t('可执行文件存在：{0}').format(exe)))
        else:
            items.append((t('可执行文件'), "fail",
                           t('可执行文件不存在：{0}（请检查路径或先安装 llama.cpp）').format(exe)))

    # 参数提取（c/d/e 共用）
    params = {}
    for _frag, name, value in parse_script(text, path):
        if name and name not in params:
            params[name] = value

    # d. -m 模型文件是否存在
    model = params.get("model", "")
    if not model:
        items.append((t('数据模型'), "warn", t('脚本未指定 -m/--model 模型参数')))
    else:
        mp = _resolve(path, model)
        exists = os.path.isfile(mp)
        yes_no = t('是') if exists else t('否')
        items.append((t('数据模型'), "ok" if exists else "fail",
                      t('数据模型是否已就位（能否加载）：{0}（{1}）').format(yes_no, mp)))

    # d2. --mmproj 视觉模型文件是否存在
    mm = params.get("mmproj", "")
    if mm:
        mp = _resolve(path, mm)
        exists = os.path.isfile(mp)
        items.append((t('视觉模型'), "ok" if exists else "fail",
                      t('视觉模型是否已就位：{0}（{1}）').format(t('是') if exists else t('否'), mp)))

    # e. --port 合法性 + socket 绑定测试当前是否空闲
    port = params.get("port", "")
    if not port:
        items.append((t('端口'), "ok", t('脚本未指定 --port（llama-server 默认使用 8080）')))
    elif not str(port).isdigit():
        items.append((t('端口'), "fail", t('--port 值不是合法数字：{0}').format(port)))
    else:
        p = int(port)
        # 端口必须落在 1-65535：越界值直接 bind() 会抛 OverflowError（不是 OSError），
        # 会把整个校验流程带崩，所以先做范围判断。
        if not 1 <= p <= 65535:
            items.append((t('端口'), "fail", t('--port 超出合法范围（1-65535）：{0}').format(p)))
        else:
            free = True
            s = None
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.bind(("127.0.0.1", p))
            except OSError:
                free = False
            finally:
                if s is not None:
                    s.close()
            if free:
                items.append((t('端口'), "ok", t('端口 {0}（当前空闲）').format(p)))
            else:
                items.append((t('端口'), "warn",
                              t('端口 {0} 当前被占用，启动时会失败（可先释放该端口或改用其他端口）').format(p)))

    # f. bat 基本语法检查（存在主命令行即可，不做强校验）
    if exe_line:
        head = exe_line if len(exe_line) <= 60 else exe_line[:57] + "..."
        items.append((t('脚本语法'), "ok", t('存在主命令行：{0}').format(head)))
    else:
        items.append((t('脚本语法'), "fail", t('未找到可执行的主命令行')))

    return items


def overall_conclusion(items):
    """整体结论：全部 ok → ✔；有 warn → ⚠ 可运行但有问题；有 fail → ✘。"""
    st = [s for _n, s, _d in items]
    if "fail" in st:
        return t('✘ 无法正常运行')
    if "warn" in st:
        return t('⚠ 可运行但有问题')
    return t('✔ 可以正常运行')


# ---------------------------------------------------------------- 报告对话框
