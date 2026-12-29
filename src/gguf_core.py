# -*- coding: utf-8 -*-
"""GGUF 低层读取：文件头、元数据 KV、张量表与专家权重映射（gguf_reader 拆分模块）。

纯二进制解析，不依赖 Qt；原 ``gguf_reader`` 继续 re-export 这些符号。
"""
import os
import re
import struct
from .i18n import t

GGUF_MAGIC = b"GGUF"

UINT8, INT8, UINT16, INT16, UINT32, INT32, FLOAT32, BOOL = 0, 1, 2, 3, 4, 5, 6, 7
STRING, ARRAY, UINT64, INT64, FLOAT64 = 8, 9, 10, 11, 12

FILE_TYPE_NAMES = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1", 4: "Q4_1_SOME_F16", 5: "Q8_0",
    6: "Q5_0", 7: "Q5_1", 8: "Q2_K", 9: "Q3_K_S", 10: "Q3_K_M", 11: "Q3_K_L",
    12: "Q4_K_S", 13: "Q4_K_M", 14: "Q5_K_S", 15: "Q5_K_M", 16: "Q6_K",
    17: "Q8_K", 18: "IQ2_XXS", 19: "IQ2_XS", 20: "IQ3_XXS", 21: "IQ1_S",
    22: "IQ4_NL", 23: "IQ3_S", 24: "IQ3_M", 25: "IQ2_S", 26: "IQ2_M",
    27: "IQ4_XS", 28: "IQ1_M", 29: "BF16", 30: "Q4_0_4_4", 31: "Q4_0_4_8",
    32: "Q4_0_8_8", 33: "TQ1_0", 34: "TQ2_0",
}

# 量化标识：覆盖 llama.cpp 标准名、Unsloth 动态量化（UD-*，常带 _XL/_XXL）等。
# 注意：通用 K 量化用 `Q\d+_K(?:_[A-Z0-9]+)*` 以便匹配 Q4_K_XL/Q5_K_XXL 这类后缀。
QUANT_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9])"
    r"(MXFP4"
    r"|IQ\d+(?:_[A-Z0-9]+)+"
    r"|Q\d+_K(?:_[A-Z0-9]+)*"
    r"|Q\d+_\d+(?:_\d+)*"
    r"|TQ\d+_\d+"
    r"|BF16|F16|F32)"
)

# 超大数组键：解析信息时直接跳过（不读入几十万条词表/合并表，明显加快速度）
_SKIP_ARRAY_KEYS = {
    "tokenizer.ggml.tokens",
    "tokenizer.ggml.token_type",
    "tokenizer.ggml.merges",
    "tokenizer.ggml.scores",
}

_ARRAY_ELEM_SIZE = {
    UINT8: 1, INT8: 1, UINT16: 2, INT16: 2, UINT32: 4, INT32: 4,
    FLOAT32: 4, BOOL: 1, UINT64: 8, INT64: 8, FLOAT64: 8,
}

# 固定键 → info 短名
_SIMPLE_KEYS = {
    "general.architecture": "general.architecture",
    "general.name": "general.name",
    "general.file_type": "general.file_type",
    "general.description": "general.description",
    "general.license": "general.license",
    "general.quantized_by": "general.quantized_by",
    "general.size_label": "general.size_label",
    "general.repo_url": "general.repo_url",
    "general.base_model.0.name": "base_model_name",
    "general.base_model.0.organization": "base_model_org",
    "general.base_model.0.repo_url": "base_model_url",
    "tokenizer.ggml.model": "tokenizer.ggml.model",
}

# 架构前缀键（如 qwen35.xxx / llama.xxx）按后缀匹配 → info 短名
_SUFFIX_MAP = (
    ("attention.head_count_kv", "head_count_kv"),
    ("attention.head_count", "head_count"),
    ("attention.key_length", "key_length"),
    ("attention.value_length", "value_length"),
    ("context_length", "context_length"),
    ("embedding_length", "embedding_length"),
    ("feed_forward_length", "feed_forward_length"),
    ("block_count", "block_count"),
    ("rope.freq_base", "rope_freq_base"),
    ("rope.dimension_count", "rope_dim"),
    ("nextn_predict_layers", "nextn_layers"),
    ("ssm.state_size", "ssm_state"),
    ("parameter_count", "parameter_count"),
    ("expert_count", "expert_count"),
    ("expert_used_count", "expert_used_count"),
    ("expert_feed_forward_length", "expert_feed_forward_length"),
    ("expert_shared_count", "expert_shared_count"),
    ("projection_dim", "projection_dim"),
)


def _scalarize(value):
    """把 KV 值收成标量；收不出来返回 None。

    有的架构把**逐层参数**写成数组（实测 Inkling-2：
    `inkling2_loop.attention.head_count = [24]×24`、`head_count_kv = [8]×24`），
    原样塞进 info 会让每个 `int(info[...])` 的调用方当场 `TypeError`
    ——「合理性体检」在 Inkling-2 上就是这么崩的。归约规则：
      - 元素全相同 → 就是那个值；
      - 不全相同 → 取最大值（KV / 显存估算宁可高估，不要装作不需要）。
    """
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float, str)):
        return value
    if isinstance(value, (list, tuple)):
        nums = [v for v in value
                if isinstance(v, (int, float)) and not isinstance(v, bool)]
        return max(nums) if nums else None
    return None


def _capture(info, key, value):
    """把解析到的 KV 归入 info 的短名键（只取首个匹配，架构前缀不敏感）。"""
    if key in _SIMPLE_KEYS:
        info[_SIMPLE_KEYS[key]] = value
        return
    lk = key.lower()
    for suffix, name in _SUFFIX_MAP:
        if lk.endswith(suffix) and name not in info:
            val = _scalarize(value)
            if val is not None:
                info[name] = val
            return



def _u32(f):
    return struct.unpack("<I", f.read(4))[0]


def _u64(f):
    return struct.unpack("<Q", f.read(8))[0]


def _read_string(f):
    (length,) = struct.unpack("<Q", f.read(8))
    raw = f.read(length)
    return raw.decode("utf-8", errors="replace")


def _read_scalar(f, vtype):
    if vtype == UINT8:
        return struct.unpack("<B", f.read(1))[0]
    if vtype == INT8:
        return struct.unpack("<b", f.read(1))[0]
    if vtype == UINT16:
        return struct.unpack("<H", f.read(2))[0]
    if vtype == INT16:
        return struct.unpack("<h", f.read(2))[0]
    if vtype == UINT32:
        return struct.unpack("<I", f.read(4))[0]
    if vtype == INT32:
        return struct.unpack("<i", f.read(4))[0]
    if vtype == FLOAT32:
        return struct.unpack("<f", f.read(4))[0]
    if vtype == BOOL:
        return bool(struct.unpack("<B", f.read(1))[0])
    if vtype == UINT64:
        return struct.unpack("<Q", f.read(8))[0]
    if vtype == INT64:
        return struct.unpack("<q", f.read(8))[0]
    if vtype == FLOAT64:
        return struct.unpack("<d", f.read(8))[0]
    return None


def _read_value(f, vtype):
    if vtype == STRING:
        return _read_string(f)
    if vtype == ARRAY:
        elem_type = _u32(f)
        count = _u64(f)
        if elem_type == STRING:
            return [_read_string(f) for _ in range(count)]
        data = [_read_scalar(f, elem_type) for _ in range(count)]
        return data
    return _read_scalar(f, vtype)


def _skip_array(f):
    """跳过数组值并返回元素个数（字符串数组逐条跳过长度，不读入内容）。"""
    elem_type = _u32(f)
    count = _u64(f)
    if elem_type == STRING:
        for _ in range(count):
            (length,) = struct.unpack("<Q", f.read(8))
            f.seek(length, os.SEEK_CUR)
    else:
        size = _ARRAY_ELEM_SIZE.get(elem_type)
        if size is None:
            raise ValueError("unknown array element type")
        f.seek(size * count, os.SEEK_CUR)
    return count


def read_gguf_info(path):
    info = None
    try:
        with open(path, "rb") as f:
            magic = f.read(4)
            if magic != GGUF_MAGIC:
                return None
            version = _u32(f)
            tensor_count = _u64(f)
            kv_count = _u64(f)
            info = {"version": version, "tensor_count": tensor_count}
            for _ in range(kv_count):
                key = _read_string(f)
                vtype = _u32(f)
                if vtype == ARRAY and key in _SKIP_ARRAY_KEYS:
                    count = _skip_array(f)
                    if key == "tokenizer.ggml.tokens":
                        info["vocab_size"] = count
                    continue
                value = _read_value(f, vtype)
                _capture(info, key, value)
    except Exception:
        return None
    return info


def scan_tensor_names(path):
    """读取 GGUF 头部的全部张量名（不读权重数据，速度快）。

    返回 list[str]；文件无效/解析失败返回 None。
    多文件分片模型只需扫描第一个分片（其头部含完整张量表）。
    """
    try:
        with open(path, "rb") as f:
            if f.read(4) != GGUF_MAGIC:
                return None
            _u32(f)                      # version
            tensor_count = _u64(f)
            kv_count = _u64(f)
            for _ in range(kv_count):    # 跳过 KV 元数据
                _read_string(f)
                vtype = _u32(f)
                _read_value(f, vtype)
            names = []
            for _ in range(tensor_count):
                name = _read_string(f)
                n_dims = _u32(f)
                f.seek(n_dims * 8, os.SEEK_CUR)   # dims
                f.read(4)                          # ggml type
                f.read(8)                          # offset
                names.append(name)
            return names
    except Exception:
        return None


def _shard_group_files(path):
    """返回 path 所在分片组的全部文件（含自身）。

    新版 llama.cpp 分片中，第 1 个文件可能只含元数据（tensor_count=0），
    张量表分布在各分片中，因此必须扫描整组才能判断 MTP。
    """
    import glob as _glob
    base = os.path.basename(path)
    m = re.match(r'^(.+)-\d{5}-of-\d{5}\.gguf$', base, re.IGNORECASE)
    if not m:
        return [path]
    pattern = os.path.join(os.path.dirname(path), f"{m.group(1)}-*-*.gguf")
    files = sorted(_glob.glob(pattern))
    return files or [path]


# ------------------------------------------------------------ 专家权重按层统计
def _read_tensor_table(path):
    """读单个 GGUF 文件的张量表，返回 (对齐值, [(名字, 维度, 类型, 偏移)], 数据区起点)。

    偏移是**相对本文件数据区起点**的。多分片模型每个分片各有一份表，且每份表只列
    自己实际装的那些张量（实测 Qwen3.8-Flash-Next 四分片：第 1 片 72 条、第 2 片 768 条，
    互不重名），所以统计权重规模必须逐分片读——只看第 1 片会得出完全错误的结论。

    文件无效返回 (0, None, 0)。
    """
    try:
        with open(path, "rb") as f:
            if f.read(4) != GGUF_MAGIC:
                return 0, None, 0
            _u32(f)                      # version
            tensor_count = _u64(f)
            kv_count = _u64(f)
            alignment = 32               # GGUF 规范默认值
            for _ in range(kv_count):
                key = _read_string(f)
                vtype = _u32(f)
                if vtype == ARRAY:
                    _skip_array(f)       # 词表这类大数组直接跳过，不读进内存
                    continue
                value = _read_value(f, vtype)
                if key == "general.alignment" and isinstance(value, int) and value > 0:
                    alignment = value
            infos = []
            for _ in range(tensor_count):
                name = _read_string(f)
                n_dims = _u32(f)
                dims = [_u64(f) for _ in range(n_dims)]
                dtype = _u32(f)
                offset = _u64(f)
                infos.append((name, dims, dtype, offset))
            # 张量表之后先按 alignment 补齐，才是数据区起点
            align = max(1, alignment)
            data_start = -(-f.tell() // align) * align
            return alignment, infos, data_start
    except Exception:
        return 0, None, 0


# llama.cpp 的 MoE 专家权重张名都带 exps / experts（实测 Inkling-2 是
# ffn_gate_up_exps / ffn_down_exps，gpt-oss、qwen3moe 一族是 ffn_gate_exps /
# ffn_up_exps / ffn_down_exps，各自再带 .weight 与 .scale）。
_EXPERT_TENSOR_RX = re.compile(r"(?i)(?:ffn_[a-z0-9_]*exps\b|\.experts?\b|_experts?\b)")
# 名字里带 exp 但**不参与** --n-cpu-moe 卸载的东西：路由器与偏置，都很小
_NON_EXPERT_RX = re.compile(r"(?i)(gate_inp|exp_probs|router)")


def expert_weight_map(path):
    """按层统计「专家权重」字节数：MoE 该卸载几层、缓存给多大，全靠这个算。

    返回 dict：
      per_layer  {层号: 该层专家权重字节}，**只包含真的有专家张量的层**——混合 MoE
                 是稀疏的（实测 Inkling-2-Mini 24 层里只有 22 层带专家）；
      expert     专家权重合计字节；
      weights    全部权重合计字节（专家 + 注意力 / norm / 词表等非专家）；
      layers     张量表里出现过的最大层号 + 1；
      shards     实际读到的分片文件数。
    读不出返回 None。

    大小算法：同文件内按偏移排序，张量大小 = 后一个的偏移 − 自己的偏移；最后一个用
    「文件大小 − 数据区起点 − 偏移」收尾。偏移差含对齐填充，每个张量最多算多
    alignment−1 字节（默认 32 B），对 GB 级统计可忽略。
    **不能**用「文件总大小 ÷ 层数」代替：UD 动态量化每层专家大小差一倍以上
    （实测 Inkling-2-Mini：中位 547 MiB、最大 1033 MiB），那样算出来的 N 是错的。
    """
    files = _shard_group_files(str(path))
    per_layer, expert, weights, max_layer, shards = {}, 0, 0, 0, 0
    for fp in files:
        _align, infos, data_start = _read_tensor_table(fp)
        if not infos:
            continue
        shards += 1
        try:
            file_size = os.path.getsize(fp)
        except OSError:
            continue
        ordered = sorted(infos, key=lambda x: x[3])
        for i, item in enumerate(ordered):
            name, off = item[0], item[3]
            nxt = ordered[i + 1][3] if i + 1 < len(ordered) else max(0, file_size - data_start)
            size = max(0, nxt - off)
            weights += size
            if _EXPERT_TENSOR_RX.search(name) and not _NON_EXPERT_RX.search(name):
                m = re.match(r"blk\.(\d+)\.", name)
                if m:
                    li = int(m.group(1))
                    per_layer[li] = per_layer.get(li, 0) + size
                    if li + 1 > max_layer:
                        max_layer = li + 1
                expert += size
    if not weights:
        return None
    return {"per_layer": per_layer, "expert": expert, "weights": weights,
            "layers": max_layer, "shards": shards}


# MTP 张量名常见模式：不同模型架构命名不同
#   - mtp.*                      （部分 Qwen / 通用实现）
#   - nextn / next_n.*           （DeepSeek / GLM 等 NextN 预测层）
#   - eh_proj / shared_head      （DeepSeek MTP 层特有张量）
MTP_TENSOR_PATTERNS = ("mtp", "nextn", "next_n", "eh_proj", "shared_head")
