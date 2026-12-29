# -*- coding: utf-8 -*-
"""GGUF 信息展示格式化（gguf_reader 拆分模块）。"""
import os

from .i18n import t
from .gguf_core import FILE_TYPE_NAMES, QUANT_RE, read_gguf_info

def _quant_label(name, info):
    """量化格式：优先文件名，其次元数据 general.file_type。

    Unsloth UD 动态量化的 general.file_type 常写成统一的名义值（如把 Q4_K_XL
    标成 Q5_K_S），因此文件名更可靠。返回 (标签, 是否来自文件名)。"""
    m = QUANT_RE.search(name or "")
    if m:
        return m.group(1).upper(), True
    ft = info.get("general.file_type")
    if ft is not None:
        return FILE_TYPE_NAMES.get(ft, t('未知')), False
    return None, False


def format_gguf_info(path):
    info = read_gguf_info(path)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    name = os.path.basename(path)
    abs_path = os.path.abspath(path)   # A6: 首行包含绝对路径，保留原「模型文件」行
    if info is None:
        return (t('文件路径: {0}\n模型文件: {1}\n无法解析 GGUF 头部（可能不是有效的 GGUF 文件）。\n文件大小: {2}').format(abs_path, name, human_size(size)))

    lines = [t('文件路径: {0}').format(abs_path), t('模型文件: {0}').format(name),
             t('文件大小: {0}').format(human_size(size))]

    arch = info.get("general.architecture")
    if arch:
        lines.append(t('架构: {0}').format(arch))
    gname = info.get("general.name")
    if gname:
        lines.append(t('模型名称: {0}').format(gname))

    qname, from_name = _quant_label(name, info)
    qt = t('量化格式: {0}').format(qname or t('未知'))
    if from_name:
        qt += t('（取自文件名）')
    elif info.get("general.file_type") is not None:
        qt += t('（取自元数据，动态量化可能不准）')
    lines.append(qt)

    if info.get("general.quantized_by"):
        lines.append(t('量化者: {0}').format(info['general.quantized_by']))

    if info.get("parameter_count"):
        lines.append(t('参数量: {0}').format(human_params(info['parameter_count'])))
    elif info.get("general.size_label"):
        lines.append(t('参数量: {0}').format(info['general.size_label']))

    if info.get("general.license"):
        lines.append(t('许可证: {0}').format(info['general.license']))

    bm = " / ".join(x for x in (info.get("base_model_org"), info.get("base_model_name")) if x)
    if bm:
        lines.append(t('基础模型: {0}').format(bm))

    ctx = info.get("context_length")
    if ctx is not None:
        lines.append(t('模型训练上下文(token): {0}').format(ctx))
        lines.append(t('（即模型本身原生支持的最大上下文长度，供参考）'))

    if info.get("block_count") is not None:
        lines.append(t('层数(block): {0}').format(info['block_count']))
    if info.get("embedding_length") is not None:
        lines.append(t('嵌入维度: {0}').format(info['embedding_length']))
    if info.get("feed_forward_length") is not None:
        lines.append(t('前馈维度: {0}').format(info['feed_forward_length']))
    experts = info.get("expert_count")
    if experts:
        used = info.get("expert_used_count")
        if used:
            lines.append(t('模型类型: MoE（{0} 个专家，每 token 激活 {1} 个）').format(experts, used))
        else:
            lines.append(t('模型类型: MoE（{0} 个专家）').format(experts))
        if info.get("expert_feed_forward_length") is not None:
            lines.append(t('专家前馈维度: {0}').format(info['expert_feed_forward_length']))
        lines.append(t('提示: -ngl all 会把全部专家权重放进显存；显存不足请在「高级参数 → MoE 专家」设为前 N 层放 CPU。'))
    else:
        lines.append(t('模型类型: 稠密（Dense）'))

    def _first_int(v):
        if isinstance(v, (list, tuple)):
            v = v[0] if v else None
        return v if isinstance(v, int) else None

    hc, hkv = _first_int(info.get("head_count")), _first_int(info.get("head_count_kv"))
    if hc is not None:
        extra = ""
        if hkv and hkv != hc:
            gqa = (hc // hkv) if hkv else 0
            extra = f"（KV {hkv}，GQA {gqa}x）"
        lines.append(t('注意力头: {0}{1}').format(hc, extra))
    if info.get("key_length") is not None and info.get("value_length") is not None:
        lines.append(t('头维度: K {0} / V {1}').format(info['key_length'], info['value_length']))
    if info.get("rope_freq_base") is not None:
        try:
            lines.append(t('RoPE 频率基数: {0}').format(int(info['rope_freq_base'])))
        except (TypeError, ValueError):
            pass

    if info.get("nextn_layers"):
        lines.append(t('MTP/NextN 预测层: {0}').format(info['nextn_layers']))
    if info.get("ssm_state") is not None:
        lines.append(t('状态空间(SSM) state: {0}').format(info['ssm_state']))
    if info.get("vocab_size"):
        lines.append(t('词表大小: {0}').format(info['vocab_size']))
    if info.get("tensor_count"):
        lines.append(t('张量数量: {0}').format(info['tensor_count']))
    if info.get("version") is not None:
        lines.append(t('GGUF 版本: {0}').format(info['version']))

    if info.get("general.description"):
        lines.append(t('模型简介: {0}').format(info['general.description']))

    repo = info.get("base_model_url") or info.get("general.repo_url")
    if repo:
        lines.append(t('模型主页: {0}').format(repo))

    return "\n".join(lines)


def human_size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024
    return f"{n:.1f} PB"


def human_params(n):
    for unit in ("", "K", "M", "B", "T"):
        if n < 1000:
            return f"{n:.2f}{unit}" if unit else f"{int(n)}"
        n /= 1000
    return f"{n:.2f}T"
