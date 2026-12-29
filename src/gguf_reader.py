# -*- coding: utf-8 -*-
"""GGUF 模型探测与能力识别：MTP、投机解码、对话模板/能力、模型分类。

低层解析已拆到 ``gguf_core.py``，展示格式化已拆到 ``gguf_format.py``；
本模块 re-export 原 ``gguf_reader`` 的全部符号，保持现有调用兼容。
"""
import os
import re
import struct

from .i18n import t
from .gguf_core import (
    UINT8, INT8, UINT16, INT16, UINT32, INT32, FLOAT32, BOOL, STRING, ARRAY, UINT64, INT64, FLOAT64,
    FILE_TYPE_NAMES,
    GGUF_MAGIC,
    MTP_TENSOR_PATTERNS,
    QUANT_RE,
    _ARRAY_ELEM_SIZE,
    _EXPERT_TENSOR_RX,
    _NON_EXPERT_RX,
    _SIMPLE_KEYS,
    _SKIP_ARRAY_KEYS,
    _SUFFIX_MAP,
    _capture,
    _read_scalar,
    _read_string,
    _read_tensor_table,
    _read_value,
    _scalarize,
    _shard_group_files,
    _skip_array,
    _u32,
    _u64,
    expert_weight_map,
    read_gguf_info,
    scan_tensor_names,
)
from .gguf_format import (
    _quant_label,
    format_gguf_info,
    human_params,
    human_size,
)

def _scan_mtp_meta(path):
    """扫描 GGUF 元数据，判断是否声明了 MTP / NextN 预测层。

    兼容 `*.nextn_predict_layers > 0` 以及键名含 mtp 且取值为真 的情况。
    """
    try:
        with open(path, "rb") as f:
            if f.read(4) != GGUF_MAGIC:
                return False
            _u32(f)          # version
            _u64(f)          # tensor_count
            kv_count = _u64(f)
            for _ in range(kv_count):
                key = _read_string(f)
                vtype = _u32(f)
                value = _read_value(f, vtype)
                lk = key.lower()
                if "nextn_predict_layers" in lk or "mtp" in lk:
                    try:
                        if int(value) > 0:
                            return True
                    except (TypeError, ValueError):
                        if value:
                            return True
    except Exception:
        return False
    return False


# ---------------------------------------------------------------- 文件角色判定
# 模型目录里除了「真模型」还常混着三类 GGUF：视觉投影（mmproj）、投机解码的草稿头
# （MTP / DFlash / DSpark / EAGLE 等）、量化标定文件（imatrix）。它们都不能当 -m 用，
# 混进主模型列表只会让人点错，所以扫描时要按内容分流。
#
# 判定优先级：**文件内容 > 文件名**；两者都判不出时按「主模型」处理（宁可多显示，不误杀）。
# 实测依据（unsloth / ggml-org 的 Qwen3.8-27B 一包四件）：
#   真模型        general.type=model，blk.0..63 齐全 + 词表；内嵌 MTP 时再多一个 blk.64.nextn.*
#   视觉投影      general.type=mmproj，general.architecture=clip，张量前缀全是 v./mm.
#   MTP 外挂头    general.type 也是 model（不可信），但**没有 blk.0**，只有 blk.64.* 十几条
#   imatrix       general.type=imatrix，只有 4 条 KV、没有任何 blk.0 之外的模型结构
ROLE_MODEL, ROLE_MMPROJ, ROLE_DRAFT, ROLE_IMATRIX = "model", "mmproj", "draft", "imatrix"

# 视觉投影的张量名前缀（clip/mmproj 转换产物固定这几种）
_VISION_TENSOR_PREFIXES = ("v.", "mm.", "mmpc.", "vpm.")

# 只可能是「投机草稿头」的架构名：llama.cpp 的 convert_hf_to_gguf 给 DFlash/DSpark/EAGLE
# 草稿打的 general.architecture 就是这些。实测 DSpark 草稿同时带完整词表、blk.0..2 齐全，
# 所以「没有 blk.0」只能识破 MTP 外挂头，识破这类草稿必须靠架构名。
_DRAFT_ARCHES = ("dflash", "dflash2", "dspark", "lilicorr", "eagle", "eagle3")

# 草稿头专属张量（架构名缺失时的兜底特征）。注意**不能**放 nextn./eh_proj/shared_head：
# 这些张量在「内嵌 MTP 的真模型」里也有，误用会把 16GB 的主模型判成草稿。
_DRAFT_TENSOR_MARKS = ("joint_proj", "markov_", "dspark_", "eagle_", "lilicorr")

# 文件名兜底判据：读不到 GGUF 头时用（顺序敏感，draft 放最后避免吃掉 mtp- 之外的名字）
_NAME_ROLES = (
    (re.compile(r"(?i)imatrix"), ROLE_IMATRIX, ""),
    (re.compile(r"(?i)(^|[-_.])(mmproj|mmpc)([-_.]|$)"), ROLE_MMPROJ, ""),
    (re.compile(r"(?i)(?:^|[-_.])(?P<kind>mtp|dflash2|dflash|dspark|lilicorr|eagle3|eagle|draft)"
                r"(?:[-_.]|$)"), ROLE_DRAFT, "kind"),
)


def _name_role(path):
    """仅凭文件名猜角色，返回 (role, kind)；猜不出返回 (ROLE_MODEL, "")。"""
    base = os.path.basename(str(path))
    for rx, role, mode in _NAME_ROLES:
        m = rx.search(base)
        if m:
            kind = (m.group("kind") or "").lower() if mode == "kind" else ""
            return role, kind
    return ROLE_MODEL, ""


def probe_gguf(path):
    """一次读完整 GGUF 头部（KV + 张量名表），返回角色判定所需事实；文件无效返回 None。

    只读头部、不碰权重数据，几十毫秒内返回；词表等超大数组直接跳过。
    """
    facts = {"version": 0, "tensor_count": 0, "type": "", "arch": "", "block_count": 0,
             "nextn_layers": 0, "has_tokenizer": False, "has_clip": False,
             "base": "", "base_model": "", "names": [],
             "vocab_size": 0, "embedding_length": 0, "expert_count": 0,
             "expert_used_count": 0}
    try:
        with open(path, "rb") as f:
            if f.read(4) != GGUF_MAGIC:
                return None
            facts["version"] = _u32(f)
            facts["tensor_count"] = _u64(f)
            kv_count = _u64(f)
            for _ in range(kv_count):
                key = _read_string(f)
                vtype = _u32(f)
                if vtype == ARRAY and key in _SKIP_ARRAY_KEYS:
                    count = _skip_array(f)
                    facts["has_tokenizer"] = True     # 有词表 => 一定是能对话的模型本体
                    if key == "tokenizer.ggml.tokens":
                        facts["vocab_size"] = count
                    continue
                value = _read_value(f, vtype)
                lk = key.lower()
                if lk.startswith("tokenizer."):
                    facts["has_tokenizer"] = True
                elif lk == "general.type":
                    facts["type"] = str(value).strip().lower()
                elif lk == "general.architecture":
                    facts["arch"] = str(value).strip().lower()
                elif lk == "general.basename":
                    facts["base"] = str(value)
                elif lk == "general.base_model.0.name":
                    facts["base_model"] = str(value)
                elif lk.endswith(".block_count"):
                    try:
                        facts["block_count"] = int(value)
                    except (TypeError, ValueError):
                        pass
                elif lk.endswith(".embedding_length"):
                    try:
                        facts["embedding_length"] = int(value)
                    except (TypeError, ValueError):
                        pass
                elif lk.endswith(".expert_count"):
                    try:
                        facts["expert_count"] = int(value)
                    except (TypeError, ValueError):
                        pass
                elif lk.endswith(".expert_used_count"):
                    try:
                        facts["expert_used_count"] = int(value)
                    except (TypeError, ValueError):
                        pass
                elif "nextn" in lk or "mtp" in lk:
                    try:
                        facts["nextn_layers"] = max(facts["nextn_layers"], int(value or 0))
                    except (TypeError, ValueError):
                        pass
                elif lk.startswith("clip."):
                    facts["has_clip"] = True
            names = []
            for _ in range(facts["tensor_count"]):
                name = _read_string(f)
                n_dims = _u32(f)
                f.seek(n_dims * 8, os.SEEK_CUR)      # dims
                f.read(4)                            # ggml type
                f.read(8)                            # offset
                names.append(name)
            facts["names"] = names
    except Exception:
        return None
    return facts


def probe_model_gguf(path):
    """合并多文件分片模型的事实（架构/MTP/词表/专家数）。

    新版 llama.cpp 的分片模型第 1 个文件可能只有元数据、张量表分散在各分片，
    只看第一个文件会漏掉内嵌 MTP / 张量名。这里把同组所有分片合并：
    标量取第一个非空值，张量名与 nextn 计数取并集/最大值。
    """
    files = _shard_group_files(path)
    merged = None
    names = []
    for fp in files:
        facts = probe_gguf(fp)
        if facts is None:
            continue
        if merged is None:
            merged = dict(facts)
            merged["names"] = []
        for key in ("version", "tensor_count", "type", "arch", "block_count",
                    "has_tokenizer", "has_clip", "base", "base_model",
                    "vocab_size", "embedding_length", "expert_count", "expert_used_count"):
            if not merged.get(key) and facts.get(key):
                merged[key] = facts[key]
        merged["nextn_layers"] = max(int(merged.get("nextn_layers") or 0),
                                     int(facts.get("nextn_layers") or 0))
        for n in facts.get("names") or ():
            if n not in names:
                names.append(n)
    if merged is None:
        return None
    merged["names"] = names
    merged["tensor_count"] = max(int(merged.get("tensor_count") or 0), len(names))
    return merged


def _blk_indexes(names):
    """张量名里的 blk 层号集合（判定「是不是从第 0 层开始」用）。"""
    out = set()
    for n in names:
        if not n.startswith("blk."):
            continue
        tail = n[4:].split(".", 1)
        if tail and tail[0].isdigit():
            out.add(int(tail[0]))
    return out


def _draft_kind(names, name_kind, nextn_layers, arch=""):
    """草稿头是哪种：架构名 > 专属张量 > 文件名 > nextn 特征。"""
    al = (arch or "").lower()
    if any(n.startswith("markov_") or n.startswith("dspark_") for n in names):
        return "dspark"          # dflash 架构 + Markov 头 = DSpark（实测 ggml-org 草稿就这样）
    for a in ("dflash2", "dflash", "dspark", "lilicorr"):
        if al.startswith(a):
            return a
    if al.startswith("eagle"):
        return "eagle3"
    kind = (name_kind or "").lower()
    if kind == "eagle":
        kind = "eagle3"
    if kind:
        return kind
    low = [n.lower() for n in names]
    if any("nextn" in n or "eh_proj" in n or "shared_head" in n for n in low):
        return "mtp"
    if nextn_layers:
        return "mtp"
    return "simple"


def classify_gguf(path, use_cache=True):
    """判定一个 .gguf 的角色，返回 (role, kind, reason)。

    role: model / mmproj / draft / imatrix；kind 仅对 draft 有意义
    （mtp / dflash / dflash2 / dspark / lilicorr / eagle3 / simple）。
    """
    key = os.path.abspath(str(path))
    cache = globals().setdefault("_CLASSIFY_CACHE", {})
    try:
        st = os.stat(key)
        stamp = (int(st.st_mtime), st.st_size)
    except OSError:
        return _name_role(key) + ("文件不存在",)
    hit = cache.get(key)
    if use_cache and hit and hit[0] == stamp:
        return hit[1]

    nrole, nkind = _name_role(key)
    facts = probe_gguf(key)
    if facts is None:
        result = (nrole, nkind, "无法读取头部，按文件名判定")
    else:
        names = facts["names"]
        blocks = _blk_indexes(names)
        if facts["type"] == "imatrix":
            res = (ROLE_IMATRIX, "", "general.type=imatrix（量化标定文件）")
        elif facts["type"] == "mmproj" or facts["has_clip"]:
            res = (ROLE_MMPROJ, "", "视觉投影（general.type=mmproj / clip）")
        elif names and not blocks and all(
                n.startswith(_VISION_TENSOR_PREFIXES) for n in names):
            res = (ROLE_MMPROJ, "", "视觉投影（张量全为 v./mm. 编码器）")
        elif (facts["arch"] in _DRAFT_ARCHES
              or any(any(m in n.lower() for m in _DRAFT_TENSOR_MARKS) for n in names)):
            # DFlash/DSpark/EAGLE 草稿：层号从 0 开始、词表也齐全，只有架构名/专属张量能识破
            res = (ROLE_DRAFT, _draft_kind(names, nkind, facts["nextn_layers"], facts["arch"]),
                   "架构 %s 为投机草稿头" % (facts["arch"] or "draft"))
        elif blocks and 0 not in blocks:
            # 没有第 0 层：只可能是外挂的草稿头 / 残片，绝不当主模型
            res = (ROLE_DRAFT, _draft_kind(names, nkind, facts["nextn_layers"], facts["arch"]),
                   "缺少 blk.0 层，只是草稿头/碎片")
        elif nrole == ROLE_DRAFT and not blocks:
            res = (ROLE_DRAFT, _draft_kind(names, nkind, facts["nextn_layers"], facts["arch"]),
                   "文件名标记为投机草稿头")
        elif facts["nextn_layers"] and not names:
            res = (ROLE_MODEL, "", "元数据声明 MTP")
        else:
            res = (ROLE_MODEL, "", "")
        result = res
    if len(cache) > 4096:
        cache.clear()
    if use_cache:
        cache[key] = (stamp, result)
    return result


def detect_mtp(path):
    """检测模型是否包含 MTP（多 token 预测）能力。

    同时参考张量名与元数据（nextn_predict_layers / mtp），并自动处理多文件分片模型。
    返回 (支持与否, 匹配到的张量名列表)。全部无法解析时返回 (None, [])。
    """
    files = _shard_group_files(path)
    hits, any_ok, meta = [], False, False
    for f in files:
        facts = probe_gguf(f)
        if facts is None:
            continue
        any_ok = True
        for n in facts["names"]:
            ln = n.lower()
            if any(p in ln for p in MTP_TENSOR_PATTERNS) and n not in hits:
                hits.append(n)
        if facts["nextn_layers"] > 0:
            meta = True
    if not meta:      # 解析不了张量表的老文件，退回纯元数据扫描
        meta = any(_scan_mtp_meta(f) for f in files)
    if meta and "metadata:nextn_predict_layers" not in hits:
        hits.append("metadata:nextn_predict_layers")
    if not any_ok:
        return (True, hits) if meta else (None, [])
    return len(hits) > 0, hits[:8]


def read_chat_template(path):
    """读取 GGUF 元数据中的对话模板字符串（tokenizer.chat_template）。

    返回 (parsed_ok, template)：
    - parsed_ok=False 表示文件无法解析（读不到头部）；
    - parsed_ok=True 但 template 为空表示模型确实没有内置对话模板。
    自动处理多文件分片模型。
    """
    files = _shard_group_files(path)
    parsed = False
    for fp in files:
        try:
            with open(fp, "rb") as f:
                if f.read(4) != GGUF_MAGIC:
                    continue
                parsed = True
                _u32(f)          # version
                _u64(f)          # tensor_count
                kv_count = _u64(f)
                for _ in range(kv_count):
                    key = _read_string(f)
                    vtype = _u32(f)
                    value = _read_value(f, vtype)
                    if key == "tokenizer.chat_template" and isinstance(value, str):
                        return True, value
        except Exception:
            continue
    return parsed, ""


def detect_chat_features(path):
    """检测模型的对话模板能力。

    返回 (has_template, has_reasoning)：
    - has_template: True=含 chat_template（可启用 --jinja）；False=无；None=无法检测；
    - has_reasoning: 模板是否真的支持「思考强度档位」（reasoning_effort）。

    注意：enable_thinking / thinking 只代表支持「思考开/关」，不代表支持
    low/medium/high 档位。两者混为一谈会把 Qwen3、Gemma 等误判成支持档位。
    """
    caps = detect_chat_capabilities(path)
    if not caps.get("has_template"):
        return caps.get("has_template"), False
    return True, bool(caps.get("effort"))


_EFFORT_LEVELS = ("minimal", "low", "medium", "high", "xhigh", "max")


def detect_chat_capabilities(path):
    """读取模板并区分「思考开关」与「思考档位」。

    返回 dict:
      has_template: True/False/None
      thinking: 模板是否接受思考开关（enable_thinking / thinking / reasoning）
      effort: 模板是否接受 reasoning_effort 档位
      efforts: 从模板中能确认的档位列表（至少包含常用 6 档）
      toggle_var: 找到的开关变量名（用于提示）
    """
    parsed, tpl = read_chat_template(path)
    if not parsed:
        return {"has_template": None, "thinking": False, "effort": False,
                "efforts": [], "toggle_var": ""}
    if not tpl:
        return {"has_template": False, "thinking": False, "effort": False,
                "efforts": [], "toggle_var": ""}
    low = tpl.lower()
    toggle = ""
    for var in ("enable_thinking", "thinking", "reasoning"):
        if var in low:
            toggle = var
            break
    effort = "reasoning_effort" in low
    efforts = []
    if effort:
        # 模板里出现过的档位名；没写全时补常用档位，避免界面只剩 low/high
        for lv in _EFFORT_LEVELS:
            if lv in low:
                efforts.append(lv)
        for lv in _EFFORT_LEVELS:
            if lv not in efforts:
                efforts.append(lv)
    return {"has_template": True, "thinking": bool(toggle), "effort": effort,
            "efforts": efforts, "toggle_var": toggle}
