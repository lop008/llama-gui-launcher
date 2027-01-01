# -*- coding: utf-8 -*-
"""「命令预览」的逐条拆解：把最终命令行翻译成「这个参数是干什么的」。

只读不写：命令行始终由 cmd_builder 唯一决定，本模块按 token 解析它的产物，
所以「界面上的解释」和「真正下发的参数」永远是同一套口径，不会各说各话。

用法：
    from .cmd_explainer import explain_command
    for flag, value, meaning in explain_command(cmd_text):
        ...
"""
import re

from .i18n import t

# 需要跟一个取值的参数（布尔开关不在这里）。判断「这个参数带不带值」靠它，
# 而不是「下一个 token 是不是以 - 开头」—— 后者会被 -2.0 这类负数取值骗到。
VALUE_FLAGS = {
    "-m", "--model", "--mmproj", "-ngl", "-c", "-np", "-fa", "-b", "-ub", "-t", "--threads",
    "-ctk", "-ctv", "-sm", "-ts", "-dev", "-a", "-n", "--temp", "--top-k",
    "--top-p", "--repeat-penalty", "--host", "--port", "--api-key", "--timeout",
    "--reasoning", "--reasoning-budget", "--chat-template-kwargs", "--spec-type",
    "--spec-draft-model", "--spec-draft-n-max", "--n-cpu-moe", "--moe-cache-mib",
    "--ssl-key-file", "--ssl-cert-file", "--chat-template", "--chat-template-file",
    # v0.7.5 新增收录
    "--tools", "--ctx-checkpoints", "--cache-reuse", "--slot-prompt-similarity",
    "--n-cpu-ffn", "--override-tensor", "-ot", "--moe-cache-host-mib",
    "--reasoning-effort", "-lm", "--load-mode",
    # v0.8.2 新收录（llama.cpp v1.3.0）
    "--act-type", "--cache-ram", "-cram", "--cache-disk", "-cdisk",
    "--cache-disk-max-size", "--cache-disk-min-tokens", "--prompt-hints",
    "--moe-cache-cpu-share", "-ctxcp", "--swa-checkpoints",
}

# 长写法 → 表内 key，避免同一条说明写两遍
ALIAS = {
    "--model": "-m", "--load-mode": "-lm", "--override-tensor": "-ot", "--threads": "-t",
    "-cram": "--cache-ram", "-cdisk": "--cache-disk", "-ctxcp": "--ctx-checkpoints",
    "--swa-checkpoints": "--ctx-checkpoints",
}

# 参数作用说明。key 用中文原文（界面语言由 t() 在取用时才翻译，切语言立即生效）。
DESC = {
    "-m": "主模型：本次服务加载的 GGUF 权重，决定回答质量，也决定要占多少显存/内存。",
    "--mmproj": "视觉投影文件：把图片编码成模型能读的向量，带上它模型才看得懂图。",
    "-ngl": "卸载到 GPU 的层数。数值越大越快，也越吃显存。",
    "-c": "上下文窗口长度（token）：一次能装下多长的对话与检索内容，越大 KV 缓存越占显存。",
    "-np": "最大并行请求数：多少个客户端可以同时对话，每一路都要占一份 KV 缓存。",
    "-fa": "Flash Attention：长上下文时更快、更省显存，新硬件建议开启。",
    "-b": "批大小：处理 prompt 时一次喂给模型的 token 数，越大读长文越快。",
    "-ub": "单批 token 上限：与 -b 配合，在吞吐和显存之间找平衡。",
    "-t": "用于计算的 CPU 线程数（-t）。\n-1 = 自动（使用全部逻辑核心）。",
    "-ctk": "K 缓存量化格式：KV 缓存的一半，用一点精度换大量显存，长上下文时收益最明显。",
    "-ctv": "V 缓存量化格式：KV 缓存的另一半，作用与 -ctk 相同。",
    "-sm": "多显卡切分方式：按层切（layer）/ 按行切（row）/ 不切（none）。",
    "-ts": "各显卡承担的权重比例：两张卡显存不一样大时用它调整分配。",
    "-dev": "指定推理设备：哪些层走 GPU、哪些走 CPU，或多张卡分别用什么。",
    "-a": "模型别名：客户端请求里 model 字段就填这个名字，不用写一长串文件路径。",
    "-n": "单次回复最多生成多少 token，超了就停。",
    "--temp": "温度：越低回答越确定保守，越高越发散有创意。",
    "--top-k": "每步只从概率最高的 K 个词里挑，压住低概率的胡言乱语。",
    "--top-p": "核采样：累计概率达到 p 的词才有机会被选中，兼顾多样性与稳定。",
    "--repeat-penalty": "重复惩罚：太低容易复读，太高分寸失当、话说一半。",
    "--host": "监听地址：127.0.0.1 只允许本机访问，0.0.0.0 让局域网其他设备也能连。",
    "--port": "监听端口：API 地址就是 http://<本机地址>:<端口>/v1。",
    "--api-key": "访问令牌：客户端必须带上 Authorization 才允许调用。",
    "--timeout": "单个请求的超时秒数，超时就断开，避免长尾请求卡住服务。",
    "--metrics": "开放 /metrics 指标端点，启动器的实时 tok/s、请求数等监控靠它取数。",
    "--jinja": "使用模型内置的 Jinja 对话模板：新模型基本必须开启，否则思考标签、工具调用会错乱。",
    "--reasoning": "思考开关：on 强制先思考，off 直接回答，auto 由模型自己判断。",
    "--reasoning-budget": "思考预算：限制思考阶段最多花掉多少 token，防止它想太久。",
    "--chat-template-kwargs": "传给对话模板的额外变量，例如 {\"reasoning_effort\":\"medium\"} 用来控制思考深度。",
    "--chat-template": "自定义 Jinja 对话模板：整段覆盖模型内置的对话格式，模型没带模板或模板坏了时的救急通道。",
    "--chat-template-file": "从文件读取自定义 Jinja 对话模板：内容与 --chat-template 相同，只是模板放在外置文件里（导出 .bat 时用这种方式，避免换行和引号被 cmd 弄坏）。",
    "--spec-type": "投机解码方式：先让小草稿猜一串 token，再由主模型一次性验证，提速但不降低质量。",
    "--spec-draft-model": "草稿模型：负责猜 token 的小权重，必须与主模型同词表、同架构族。",
    "--spec-draft-n-max": "一次最多猜多少个 token：猜得多收益高，猜错时回退也更多。",
    "--cpu-moe": "把所有 MoE 专家放进 CPU 内存：显存装不下专家时的整包方案，代价是速度下降。",
    "--n-cpu-moe": "把前 N 层的 MoE 专家放到 CPU：细粒度腾出显存，MoE 模型最常用的开关。",
    "--moe-cache-mib": "给留在 CPU 的专家预留一块 GPU 缓存（MiB），缓解 --n-cpu-moe 带来的掉速。",
    "--mlock": "把模型锁在内存中，禁止被系统换出到磁盘：更稳定，但内存占用实打实。",
    "--no-mmap": "关闭内存映射加载：读盘更慢，但内存占用更可控，个别环境能改善稳定性。",
    "--cont-batching": "连续批处理：长短请求交替执行，并行时不再互相干等。",
    "--ssl-key-file": "HTTPS 私钥文件，与证书配合对外提供 https:// 访问。",
    "--ssl-cert-file": "HTTPS 证书文件（自签名），客户端需要信任它或跳过校验。",
    # ---- v0.7.5 对齐 llama.cpp v1.2.0 / master 新增 ----
    "--no-jinja": "停用模型内置的 Jinja 对话模板：llama.cpp 现在默认启用 Jinja，取消勾选时发这个开关，改用内置硬编码模板。",
    "--no-cont-batching": "关闭连续批处理：llama.cpp 默认开启连续批处理，取消勾选时发这个开关。",
    "--no-chat-input-special": "禁止把用户输入里的特殊 token 当特殊标记解析（v1.2.0+）：按普通文本处理，防止提示词注入/越权切换角色。",
    "--no-webui": "关闭 llama-server 自带的 Llama Chat 网页界面，只提供 API。",
    "--tools": "开启内置 Agent 工具（all = 读文件/写文件/搜索/执行命令等；实验性功能，仅限可信本机环境）。",
    "--ctx-checkpoints": "每个 slot 最多保留的上下文检查点数，用于多轮长对话快速回退/复用中间状态；越大越吃内存。",
    "--cache-reuse": "KV 缓存复用最小块大小：命中前面内容时通过 KV 移位复用缓存，减少重复预填充。",
    "--kv-unified": "所有并行 slot 共用一个统一 KV 缓冲，内存利用率更高，但各 slot 上下文会互相挤占。",
    "--no-kv-unified": "关闭统一 KV 缓冲：每个 slot 各自持有独立 KV 缓存。",
    "--slot-prompt-similarity": "请求与某个 slot 历史提示词的最低相似度，达到阈值才复用该 slot 已缓存的提示词。",
    "--no-mmproj-offload": "视觉投影器（mmproj）不放到 GPU，留在 CPU：省显存，但读图变慢。",
    "--n-cpu-ffn": "把前 N 层稠密 FFN 权重放到 CPU，显存不够时比整层放 CPU 更细粒度（只对稠密模型有效）。",
    "-ot": "手动指定某类张量放到哪种设备，例如 blk\\.0\\.ffn_.*=CPU。",
    "-lm": "模型加载模式：auto / none / mmap / mlock / mmap+mlock / dio，决定是否 mmap、是否锁定内存。",
    "--moe-cache-fit": "让引擎按空闲显存/内存自动挑选 MoE 缓存参数（只补全未显式填写的项，需较新的 nightly 引擎）。",
    "--moe-cache-host-mib": "MoE 缓存的 host 内存层大小（MiB）：模型连内存都放不下时，在专家缓存与模型文件之间加一层缓冲。",
    "--reasoning-effort": "思考强度（新引擎原生参数）：控制模型思考深度，取值如 minimal/low/medium/high 等，需启用 Jinja。",
    # ---- v0.8.2 对齐 llama.cpp v1.3.0 新增 ----
    "--act-type": "激活值数据类型（v1.3.0 新增）：可选 f32 或 bf16；bf16 在模型与设备支持时减少激活显存占用，否则自动回退 f32。",
    "--cache-ram": "提示词内存缓存上限（MiB）：0 = 关闭，-1 = 不限制；默认由引擎决定（8192 MiB）。",
    "--cache-disk": "持久化磁盘提示词缓存目录（v1.3.0 新增，实验性）：从内存缓存淘汰的提示词会保存到该目录，重启后仍可复用；需要提示词缓存未关闭。",
    "--cache-disk-max-size": "磁盘提示词缓存目录的最大占用（MiB）：超出后优先删除最旧的文件；-1 或不传表示不限制。",
    "--cache-disk-min-tokens": "写入/读取磁盘提示词缓存的最小 token 数：太短的提示词重新计算更快；默认 1024。",
    "--kv-unified-preempt": "统一 KV 缓存满时暂停最新请求，等腾出空间后再重新计算，而不是直接报错失败（v1.3.0 新增，默认开启）。",
    "--no-kv-unified-preempt": "关闭统一 KV 满时的抢占重算调度：缓存满时新请求会直接失败（v1.3.0 新增）。",
    "--prompt-hints": "是否在对话提示词里加入工具选择提示（v1.3.0 新增，取 on/off，默认 on）：帮助模型更稳定地决定何时调用工具。",
    "--moe-cache-cpu-share": "MoE 缓存已满时，未命中的专家改为由 CPU 从 host 缓存直接计算的比例（0~1，默认 0 = 上传给 GPU 计算）。",
}

# 少数参数值得把「当前取值」也讲清楚，否则用户看不出这个数字意味着什么
VALUE_HINT = {
    "-ngl": "当前：最多 {0} 层进显存（大于等于模型总层数就等于全部层都在 GPU 上）。",
    "-c": "当前：{0} token 的上下文，约占 KV 显存随模型大小一起增长。",
    "-np": "当前：最多 {0} 路并行。",
    "--port": "当前端口 {0}，浏览器与 Agent 工具都连这个口。",
    "--n-cpu-moe": "当前：前 {0} 层的专家放 CPU（数值越大越省显存、也越慢）。",
    "--moe-cache-mib": "当前：为 CPU 专家缓存 {0} MiB。",
    "--spec-draft-n-max": "当前：每轮最多猜 {0} 个 token。",
    "-lm": "当前加载模式：{0}。",
    "--reasoning-effort": "当前思考强度：{0}（需要模型模板支持 reasoning_effort）。",
    "--ctx-checkpoints": "当前：每个 slot 最多保留 {0} 个上下文检查点。",
    "--cache-reuse": "当前：KV 缓存复用块大小 {0}。",
    "--slot-prompt-similarity": "当前：提示词相似度阈值 {0}。",
    "--n-cpu-ffn": "当前：前 {0} 层的稠密 FFN 放在 CPU。",
    "--moe-cache-host-mib": "当前：host 内存缓存层 {0} MiB。",
    "--tools": "当前工具集：{0}。",
    # v0.8.2（llama.cpp v1.3.0）
    "--act-type": "当前激活类型：{0}。",
    "--cache-ram": "当前：提示词内存缓存 {0} MiB（-1 = 不限，0 = 关闭）。",
    "--cache-disk": "当前磁盘提示词缓存目录：{0}。",
    "--cache-disk-max-size": "当前：磁盘提示词缓存上限 {0} MiB。",
    "--cache-disk-min-tokens": "当前：写入磁盘缓存的最小 token 数 {0}。",
    "--prompt-hints": "当前工具选择提示：{0}。",
    "--moe-cache-cpu-share": "当前：缓存未命中时交由 CPU 直接计算的比例 {0}。",
}

UNKNOWN = "未收录的参数：原样交给 llama-server 处理。"
EXE_LINE = "启动的程序本体（llama-server 或它的包装脚本），后面的参数都是给它看的。"

# "..."（内部可含 \" 转义）或 非空白串；POSIX 反斜杠规则不适用 Windows 命令行
_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[^\s]+')


def _unquote(tok):
    """去掉 Windows 命令行的外层引号，并还原内部转义引号。"""
    if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
        return tok[1:-1].replace('\\"', '"')
    return tok


def split_command(cmd_text):
    """按 Windows 命令行规则切 token（保留值内部的空格与转义引号）。"""
    return [m.group(0) for m in _TOKEN.finditer(cmd_text or "")]


def _is_value(tok):
    """下一个 token 是取值还是新参数：负数（-0.5）也是值，不是参数。"""
    if not tok.startswith("-"):
        return True
    try:
        float(tok)
        return True
    except ValueError:
        return False


def explain_command(cmd_text):
    """把一行命令拆成 [(参数, 取值, 中文说明)]，顺序与命令行一致。

    - 第 0 个 token 是可执行文件，说明固定为 EXE_LINE；
    - 参数不在表里时说明写 UNKNOWN，绝不猜一个听起来像的解释糊弄用户。
    """
    toks = split_command(cmd_text)
    total = len(toks)
    rows = []
    i = 0
    while i < total:                     # 必须用下标循环：吃掉取值后游标要跨两格
        tok = toks[i]
        if i == 0 and not tok.startswith("-"):
            rows.append((_unquote(tok), "", t(EXE_LINE)))
            i += 1
            continue
        if tok.startswith("-"):
            key = ALIAS.get(tok, tok)
            value = ""
            nxt = toks[i + 1] if i + 1 < total else None
            if key in VALUE_FLAGS and nxt is not None and _is_value(nxt):
                value = _unquote(nxt)
                i += 1                   # 取值已被吃掉
            rows.append((tok, value, _meaning(key, value)))
        else:
            rows.append(("", _unquote(tok), t(UNKNOWN)))
        i += 1
    return rows


def _meaning(key, value):
    """说明正文 + 取值补充（如果有）。缺参数说明时回退到 UNKNOWN。"""
    text = t(DESC.get(key, UNKNOWN))
    hint = VALUE_HINT.get(key)
    if hint and value:
        text = text + "\n" + t(hint).format(value)
    return text
