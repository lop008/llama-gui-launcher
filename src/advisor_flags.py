# -*- coding: utf-8 -*-
"""启动脚本参数扫描与引擎参数核对（launch_advisor 拆分模块）。

包含参数别名归一、脚本参数提取、``llama-server --help`` 引擎参数缓存、
未知/改名/重复/取值检查。原 ``launch_advisor`` 继续 re-export 所有符号。
"""
import difflib
import os
import re
import subprocess
import threading

from .bat_validator import (_FLAG_FLAGS, _PARAM_FLAGS, _resolve, _tokenize,
                            normalize_script, parse_script)
from .i18n import t

CREATE_NO_WINDOW = 0x08000000

#: 别名归一表：`-c` 与 `--ctx-size` 是同一个参数，重复检查必须按归一后的名字算
_CANON = {}
for _k, _v in _PARAM_FLAGS.items():
    _CANON[_k] = _v
for _k, _v in _FLAG_FLAGS.items():
    _CANON[_k] = _v


def canon(flag):
    """参数别名归一（不在表里的原样返回，未知参数按字面判重）。"""
    return _CANON.get(str(flag).lower(), str(flag).lower())

#: 看起来像命令行参数的 token（-m / --cpu-moe / --port=8080）
_FLAG_RE = re.compile(r"^-{1,2}[A-Za-z][\w-]*$")
#: 数值型参数：值不是整数/`all` 就是写错了
_NUM_FLAGS = ("-c", "--ctx-size", "-ngl", "--n-gpu-layers", "--gpu-layers",
              "-b", "--batch-size", "-ub", "--ubatch-size", "-t", "--threads",
              "--port", "-np", "--parallel", "-n", "--predict", "--n-predict",
              "--timeout", "-ctk", "-ctv",
              "--cache-ram", "-cram", "--cache-disk-max-size", "--cache-disk-min-tokens")
#: KV 缓存每元素字节数（按 ggml 块大小折算：q8_0 34/32≈1.0625、q4_0/q4_1/iq4_nl 约 0.56~0.63、
#: q5_0 26/32≈0.8125、q5_1 28/32=0.875、f8_e4m3 1.0；f16/bf16 2.0、f32 4.0）
_KV_BYTES = {"f16": 2.0, "bf16": 2.0, "f8_e4m3": 1.0, "q8_0": 1.06, "q4_0": 0.56,
             "q4_1": 0.60, "iq4_nl": 0.55, "q5_0": 0.8125, "q5_1": 0.875, "f32": 4.0}
#: 计算缓存（激活值、CUDA 上下文等）相对权重体积的经验占比（仅在拿不到 KV 头数时兜底）
_COMPUTE_BUFFER_RATIO = 0.12
#: 非 FA 路径物化两份：KQ 分数 + softmax 结果，每元素 4 字节（fp32）
_ATTN_BYTES_PER_TOKEN_CTX = 8.0
#: 实测倍率（Qwen3-0.6B Q8_0；ctx 8192 -ub 128…4096、ctx 2048…32768 共 13 个点，
#: 理论式与实测的比值稳定在 1.06）
_ATTN_OVERHEAD = 1.06
#: 每个「微批 token」的固定开销（MiB）：实测 ctx→0 时 0.5703 MiB/ub 的截距
_ATTN_PER_TOKEN_MIB = 0.04
#: Flash Attention 下 ctx 相关项只剩约 3%（实测 32K/ub512：1108→58.5 MiB），
#: 但每 token 的固定开销还在（约 0.05 MiB/ub），因为 FA 仍按块处理整批 token
_FA_CTX_RATIO = 0.031
_FA_PER_TOKEN_MIB = 0.053


# ------------------------------------------------------------------ 脚本侧扫描
def iter_script_flags(text, path=""):
    """抓出脚本里**所有**像参数的 token（不做白名单过滤，废弃/改名项靠这里暴露）。

    返回 `[{"flag": "--cpu-moe", "value": "8", "attached": True, "line": 12}, …]`；
    `attached=False` 表示值是「下一个独立 token」，对布尔开关来说它其实不是值，
    所以取值合法性判定只信 `attached=True` 与已知取值参数（见 check_param_values）。
    """
    _vars, phys = normalize_script(text, path)
    out = []
    for kind, eff in phys:
        if kind != "head" or not eff.strip():
            continue
        line_no = eff[1] if isinstance(eff, tuple) else 0
        toks = _tokenize(eff[0] if isinstance(eff, tuple) else eff)
        for i, tok in enumerate(toks):
            head, sep, tail = tok.partition("=")
            if sep and _FLAG_RE.match(head):
                out.append({"flag": head.lower(), "value": tail.strip('"'),
                            "attached": True, "line": line_no})
                continue
            if not _FLAG_RE.match(tok):
                continue
            nxt = toks[i + 1] if i + 1 < len(toks) else ""
            nxt_is_flag = bool(_FLAG_RE.match(nxt)) or nxt.startswith('"-')
            out.append({"flag": tok.lower(),
                        "value": "" if nxt_is_flag else nxt.strip('"'),
                        "attached": False, "line": line_no})
    return out


def engine_flags(exe, refresh=False):
    """本机 `llama-server --help` 认识的参数名集合；拿不到返回 None（此时不做未知判定）。

    缓存键含文件修改时间与大小：更新过 llama.cpp 后缓存自动失效，
    不会拿旧版本的参数表去判新二进制「不认识」。
    """
    if not exe or not os.path.isfile(exe):
        return None
    try:
        st = os.stat(exe)
        key = (os.path.abspath(exe), int(st.st_mtime), st.st_size)
    except OSError:
        return None
    cache = getattr(engine_flags, "_cache", None)
    if cache is None:
        cache = engine_flags._cache = {}
    if not refresh and key in cache:
        return cache[key]
    flags = None
    try:
        proc = subprocess.run([exe, "--help"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=20,
                              creationflags=CREATE_NO_WINDOW)
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        found = set()
        for raw in re.findall(r"-{1,2}[A-Za-z][\w-]*", text):
            name = raw.rstrip(".,:;)][=")
            if len(name) >= 2:
                found.add(name.lower())
        flags = found or None
    except (OSError, subprocess.SubprocessError):
        flags = None
    cache[key] = flags
    return flags


def engine_flags_cached(exe):
    """只读缓存版 `engine_flags`：给「生成命令行」这种界面路径调用，绝不子进程阻塞。

    缓存还没预热好时返回 None，调用方按旧写法处理即可（不是错误）。
    """
    if not exe or not os.path.isfile(exe):
        return None
    try:
        st = os.stat(exe)
        key = (os.path.abspath(exe), int(st.st_mtime), st.st_size)
    except OSError:
        return None
    return (getattr(engine_flags, "_cache", None) or {}).get(key)


def prefetch_engine_flags(exe):
    """后台线程预热 `--help` 参数表（启动时调用一次），界面生成命令时就不用等。"""
    if not exe or not os.path.isfile(exe):
        return

    def work():
        try:
            engine_flags(exe)
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def supports_flag(exe, flag):
    """本机版本是否认识某个参数；缓存未就绪返回 None（未知，按支持处理）。"""
    engine = engine_flags_cached(exe)
    if engine is None:
        return None
    return flag.lower() in engine


#: 官方已删除的参数 → 新版写法。llama.cpp 0.4.1（2026-09）把
#: `--mmap/--no-mmap/--mlock/--direct-io` 合并成 `-lm/--load-mode`
#: （取值 auto / none / mmap / mlock / mmap+mlock / dio），
#: 老参数在新版本上是 `error: invalid argument`，所以必须明确告诉用户怎么改。
REMOVED = {
    "--mlock": "-lm mmap+mlock",
    "--mmap": "-lm mmap",
    "--no-mmap": "-lm none",
    "-dio": "-lm dio",
    "--direct-io": "-lm dio",
}


def _suggest(flag, engine):
    """在本机认识的参数里找「最可能是写错了」的名字；不可信就返回空。

    只认「长度包含关系」的近似：`--ctx-sizee` → `--ctx-size` 这种是打错字；
    而 `--no-mmap` 与 `--no-mmproj` 相似度也很高，却完全是两个功能，
    这种宁可不说，也不要给用户一条把方向带偏的建议。
    """
    if not engine:
        return ""
    hits = difflib.get_close_matches(flag, sorted(engine), n=3, cutoff=0.7)
    best = ""
    for cand in hits:
        if cand == flag:
            continue
        if cand.startswith(flag) or flag.startswith(cand):
            if abs(len(cand) - len(flag)) <= 3 and len(cand) > len(best):
                best = cand
    return best


def replacement(flag, engine):
    """官方已删除参数的新写法。

    `engine` 为 None（没取到本机参数表）时按新版给建议；本机没有
    `-lm/--load-mode`（旧版 llama.cpp）时返回空——旧版本来认 `--mlock`，
    不能建议一个本机同样不认的参数。
    """
    new = REMOVED.get(str(flag).lower())
    if not new:
        return ""
    if engine is None:
        return new
    return new if "--load-mode" in engine else ""


def check_param_names(raw_flags, engine):
    """参数有效性检查：本机不认识 / 疑似改名 / 重复设置。

    返回 [(检查项, 状态, 说明)]。`engine` 为 None（拿不到 --help）时只查重，
    绝不因为「我没查到参数表」就判用户的脚本有问题。
    """
    items = []
    uniq_flags = list(dict.fromkeys(r["flag"] for r in raw_flags))
    unknown = [f for f in uniq_flags if engine is not None and f not in engine]
    if unknown:
        lines = []
        for flag in unknown:
            new = replacement(flag, engine)
            if new:
                # 官方删掉的参数（如 --mlock → -lm mmap+mlock）：直接给新写法，
                # 比只说「不认识」有用得多，也免得用户去搜到过时的答案
                lines.append(t('{0} 已被新版 llama.cpp 删除，请改用 {1}').format(flag, new))
            else:
                hint = _suggest(flag, engine)
                lines.append(t('{0} → 本机不认识（是不是想写 {1}？）').format(flag, hint)
                             if hint else t('{0} → 本机不认识').format(flag))
        items.append((t('废弃/未知参数'), "warn", "\n".join(lines)))
    elif engine is None:
        items.append((t('废弃/未知参数'), "ok",
                      t('未取到本机参数表（llama-server --help），跳过未知项检查')))
    else:
        items.append((t('废弃/未知参数'), "ok",
                      t('脚本里的 {0} 个参数本机 llama-server 都认识').format(len(uniq_flags))))

    # 重复设置：按归一后的参数名算（-c 4096 与 --ctx-size 8192 是同一个参数），
    # llama-server 是「后面出现的覆盖前面」，所以直接把最终值告诉用户。
    order, groups = [], {}
    for rec in raw_flags:
        key = canon(rec["flag"])
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(rec)
    dups = []
    for key in order:
        recs = groups[key]
        if len(recs) > 1:
            spell = "、".join(sorted({r["flag"] for r in recs}))
            final = next((r["value"] for r in reversed(recs) if r["value"]), "")
            dups.append(t('{0}（{1}）设置了 {2} 次，最终生效值 {3}').format(
                spell, key, len(recs), final or t('(无值)')))
    if dups:
        items.append((t('重复参数'), "warn", "\n".join(dups)))
    else:
        items.append((t('重复参数'), "ok", t('没有重复设置的参数')))
    return items


def check_param_values(params):
    """取值合法性与互相矛盾的检查（只查能确定口径的几项，不做猜测式批评）。

    `params` 用 `parse_script` 的规范参数名（ctx / batch / ubatch / threads / port…）。
    返回 (items, 解析出的数字)，后者交给资源评估复用，避免同一个值解析两遍口径不一。
    """
    items = []
    bad = []

    def _num(key, flag):
        raw = str(params.get(key, "") or "").strip()
        if not raw:
            return None
        if raw.lower() == "all":
            return -1                       # -ngl all = 全部层进显存
        try:
            return int(float(raw))
        except ValueError:
            bad.append(t('{0} 的取值不是数字：{1}').format(flag, raw))
            return None

    ctx = _num("ctx", "-c/--ctx-size")
    batch = _num("batch", "-b/--batch-size")
    ubatch = _num("ubatch", "-ub")
    ngl = _num("ngl", "-ngl")
    threads = _num("threads", "-t/--threads")
    slots = _num("slots", "-np/--parallel")
    port = _num("port", "--port")
    if port is not None and not (1 <= port <= 65535):
        bad.append(t('--port 超出 1-65535：{0}').format(port))
    if ubatch and batch and ubatch > batch:
        bad.append(t('-ub（{0}）大于 -b（{1}）：微批不应超过批大小').format(ubatch, batch))
    cores = os.cpu_count() or 0
    if threads and cores and threads > cores:
        bad.append(t('-t {0} 超过本机逻辑核心数 {1}，只会增加线程切换开销').format(threads, cores))
    if ctx is not None and ctx < 0:
        bad.append(t('-c 不能是负数：{0}').format(params.get("ctx")))
    if slots is not None and slots > 8:
        bad.append(t('-np {0} 会让 KV 缓存按倍数增长，个人机器建议 ≤ 8').format(slots))
    if bad:
        items.append((t('参数取值'), "warn", "\n".join(bad)))
    else:
        items.append((t('参数取值'), "ok", t('上下文/批大小/线程/端口等取值范围正常')))
    return items, {"ctx": ctx, "batch": batch, "ubatch": ubatch, "ngl": ngl,
                   "threads": threads, "slots": slots, "port": port}
