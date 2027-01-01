# -*- coding: utf-8 -*-
"""v0.8.0 Agent 小工具的核心支撑（无 Qt 依赖，便于单测）。

职责：
- 调用本机正在运行的 llama-server（OpenAI 兼容 /v1/chat/completions）；
- 写入 Agent 工具连接配置 agent_config.json；
- 解析并校验大模型给出的“系统自定义升级”配置补丁（只允许本机支持且安全的参数）；
- 生成对话与调优 messages。
"""
import copy
import json
import os
import re
import shutil
import time
import urllib.error
import urllib.request

from .i18n import t
from . import prompts

AGENT_CONFIG_FILE = "agent_config.json"

# 允许系统自定义升级修改的配置键（server 段）及约束
KV_TYPES = ["f16", "bf16", "f32", "f8_e4m3", "q8_0", "q4_0", "q4_1", "iq4_nl", "q5_0", "q5_1"]
UPGRADE_KEYS = {
    "ctx": ("int", 512, 1048576),
    "n_predict": ("int", 64, 65536),
    "batch": ("int", 64, 8192),
    "ubatch": ("int", 32, 4096),
    "threads": ("int", -1, 512),
    "slots": ("int", -1, 16),
    "kv_cache_k": ("choice", KV_TYPES),
    "kv_cache_v": ("choice", KV_TYPES),
    "flash_attn": ("choice", ["on", "off", "auto"]),
    "moe_mode": ("choice", ["off", "cpu", "n"]),
    "moe_layers": ("int", 0, 512),
    "moe_cache_mib": ("int", 0, 65536),
    "moe_cache_host_mib": ("int", 0, 131072),
    "moe_cache_fit": ("bool",),
    "moe_cache_cpu_share": ("float", 0.0, 1.0),
    "act_type": ("choice", ["", "f32", "bf16"]),
    "cache_ram": ("int", -1, 1048576),
    "cache_disk_max_size": ("int", -1, 1048576),
    "cache_disk_min_tokens": ("int", 0, 1048576),
    "kv_unified_preempt": ("choice", ["", "on", "off"]),
    "prompt_hints": ("choice", ["", "on", "off"]),
    "temp": ("float", 0.0, 2.0),
    "top_p": ("float", 0.0, 1.0),
    "top_k": ("int", 0, 200),
    "repeat_penalty": ("float", 0.0, 2.0),
    "ctx_checkpoints": ("int", 0, 64),
    "cache_reuse": ("int", 0, 65536),
    "kv_unified": ("choice", ["", "on", "off"]),
    "jinja": ("bool",),
    "cont_batching": ("bool",),
    "ngl": ("ngl",),
}

# 会被写进升级上下文、但绝不允许模型直接修改的键（主机/网络/密钥）
FROZEN_KEYS = ("host", "port", "api_key", "lan_share", "ssl_enabled", "extra_args", "chat_template", "cache_disk")


def message_text(message):
    """从 assistant message 中取出可见文本。

    Qwen3.8 等推理模型默认把思考放进 `reasoning_content`；当 max_tokens 被思考耗尽时
    `content` 会是空串（v0.8.0 首次发布时图一/图三“模型没有返回内容”的根因）。
    这里先读 `content`（兼容字符串或分段数组），为空时再回退 `reasoning_content`。
    """
    msg = message or {}
    content = msg.get("content")
    if isinstance(content, list):
        parts = []
        for p in content:
            if isinstance(p, dict) and p.get("type") in ("text", "output_text") and p.get("text"):
                parts.append(str(p.get("text")))
            elif isinstance(p, str):
                parts.append(p)
        content = "".join(parts)
    text = str(content or "").strip()
    if text:
        return text
    for key in ("reasoning_content", "reasoning"):
        alt = str(msg.get(key) or "").strip()
        if alt:
            # 去掉 <think>...</think> 包裹，保留可用的思考文本作为兜底
            alt = re.sub(r"^\s*<think>|</think>\s*$", "", alt).strip()
            if alt:
                return alt
    return ""


def request_chat(base_url, messages, api_key="", model_id="", timeout=120,
                 max_tokens=1024, temperature=0.5, disable_thinking=True):
    """向本机 llama-server 发一次 chat/completions，返回 (文本, 错误)。

    强制直连，避免系统代理把 127.0.0.1 请求带走。只应在用户操作时调用。
    `reasoning_effort="none"` 让 Qwen3.8 等推理模型跳过深度思考直接回答，既避免
    max_tokens 被思考吃光导致 content 为空，也明显缩短等待时间。
    """
    base = str(base_url or "").rstrip("/")
    if not base:
        return "", t('服务未运行')
    url = (base + "/chat/completions") if base.endswith("/v1") else (base + "/v1/chat/completions")
    body = {
        "messages": list(messages or []),
        "temperature": float(temperature),
        "max_tokens": int(max_tokens),
        "stream": False,
    }
    if disable_thinking:
        body["reasoning_effort"] = "none"
        body["chat_template_kwargs"] = {"enable_thinking": False}
    if model_id:
        body["model"] = model_id
    req = urllib.request.Request(
        url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    if api_key:
        req.add_header("Authorization", "Bearer " + str(api_key))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        msg = ((data.get("choices") or [{}])[0].get("message") or {})
        text = message_text(msg)
        if not text:
            return "", t('模型没有返回可见回答（若为推理模型，请确认服务已关闭深度思考）')
        return text, ""
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:300]
        except Exception:
            pass
        return "", t('模型返回 HTTP {0}{1}').format(exc.code, ('：' + detail) if detail else "")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return "", t('连不上本机服务（{0}）').format(exc)
    except Exception as exc:
        return "", t('请求失败：{0}').format(exc)


def service_health_ok(base_url, timeout=2.0):
    """服务是否已真正就绪：GET /health 返回 200。

    进程刚拉起时 /health 通常是 503（模型还在加载），此时不能立刻发 AI 请求。
    """
    base = str(base_url or "").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    if not base:
        return False
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(base + "/health", timeout=float(timeout)) as resp:
            return int(getattr(resp, "status", 200)) == 200
    except Exception:
        return False


def wait_for_health(base_url, timeout=240.0, interval=0.5, on_wait=None, should_stop=None):
    """等待 llama-server 模型加载完成。

    返回 (ready, waited_seconds)。on_wait(waited_sec) 每隔约 5 秒回调一次，
    供进度小窗显示“模型仍在加载…”。
    """
    start = time.time()
    deadline = start + max(0.0, float(timeout))
    last_note = -10
    while time.time() <= deadline:
        if should_stop and should_stop():
            return False, time.time() - start
        if service_health_ok(base_url):
            return True, time.time() - start
        waited = time.time() - start
        if on_wait and int(waited) >= last_note + 5:
            last_note = int(waited)
            try:
                on_wait(int(waited))
            except Exception:
                pass
        time.sleep(max(0.05, float(interval)))
    return False, time.time() - start


def chat_messages(history, user_text, context_note=""):
    """组装 AI 对话消息：固定系统提示 + 最近 10 轮历史 + 新问题。"""
    sys = prompts.CHAT_SYSTEM_PROMPT
    if context_note:
        sys += "\n\n" + str(context_note)
    msgs = [{"role": "system", "content": sys}]
    hist = list(history or [])[-20:]
    for role, text in hist:
        if role in ("user", "assistant") and text:
            msgs.append({"role": role, "content": str(text)})
    msgs.append({"role": "user", "content": str(user_text)})
    return msgs


# ------------------------------------------------------------------ Agent 配置
def build_agent_config(server_cfg, model_name="", tools=None, default_tool=""):
    """生成 agent_config.json 的结构（不写盘；不保存 API Key 明文）。"""
    host = str((server_cfg or {}).get("host") or "127.0.0.1")
    scheme = "https" if (server_cfg or {}).get("ssl_enabled") else "http"
    port = int((server_cfg or {}).get("port") or 8080)
    return {
        "schema": "llama-launcher-agent-config/1",
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "endpoint": {
            "base_url": f"{scheme}://{host}:{port}/v1",
            "model": str(model_name or ""),
            "api_key_configured": bool((server_cfg or {}).get("api_key")),
        },
        "default_tool": str(default_tool or ""),
        "tools": list(tools or []),
    }


def write_agent_config(base_dir, data):
    """原子写入 agent_config.json，返回路径。"""
    path = os.path.join(base_dir, AGENT_CONFIG_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path


def read_agent_config(base_dir):
    path = os.path.join(base_dir, AGENT_CONFIG_FILE)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


# ------------------------------------------------------------------ 启动文件读取与修改建议（只读）
def read_text_file(path):
    """读取启动脚本，返回 (文本, 元信息)。元信息记录原编码与换行，便于原样展示。"""
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xef\xbb\xbf"):
        enc = "utf-8-sig"
    elif raw.startswith(b"\xff\xfe"):
        enc = "utf-16"
    elif raw.startswith(b"\xfe\xff"):
        enc = "utf-16"
    else:
        try:
            raw.decode("utf-8")
            enc = "utf-8"
        except UnicodeDecodeError:
            enc = "gbk"
    text = raw.decode(enc, "replace")
    newline = "\r\n" if "\r\n" in text else "\n"
    return text, {"encoding": enc, "newline": newline}


def _normalize_newlines(text, newline):
    s = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    return s.replace("\n", newline) if newline == "\r\n" else s


def write_text_backup(path, new_text, meta=None):
    """先备份原文件，再原子写入。返回 (path, backup_path)；备份失败会抛出异常。"""
    meta = meta or {}
    enc = meta.get("encoding") or "utf-8"
    newline = meta.get("newline") or "\n"
    backup = ""
    if os.path.exists(path):
        backup = path + ".bak-" + time.strftime("%Y%m%d%H%M%S")
        shutil.copy2(path, backup)
    data = _normalize_newlines(new_text, newline).encode(enc)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return path, backup


def merge_opencode_config(existing, fresh):
    """把当前 llama.cpp provider 合并进已有 opencode 配置（纯内存，不写盘）。"""
    data = copy.deepcopy(existing) if isinstance(existing, dict) else {}
    data.setdefault("$schema", (fresh or {}).get("$schema"))
    providers = data.get("provider")
    if not isinstance(providers, dict):
        providers = {}
    providers["llama.cpp"] = (fresh or {})["provider"]["llama.cpp"]
    data["provider"] = providers
    return data


def plan_opencode_edit(path, server_cfg, model_name="", ctx=0, n_predict=0, api_key=""):
    """生成 opencode.json 的修改方案（不写盘）：保留其他配置，只更新 llama.cpp provider。"""
    from . import opencode_launcher

    existing_text = ""
    if os.path.isfile(path):
        existing_text, _meta = read_text_file(path)
    existing = {}
    if existing_text.strip():
        try:
            existing = json.loads(existing_text)
        except Exception as exc:
            raise ValueError(t('现有 opencode.json 不是合法 JSON：{0}').format(exc))
        if not isinstance(existing, dict):
            raise ValueError(t('现有 opencode.json 顶层必须是 JSON 对象'))
    s = server_cfg or {}
    host = str(s.get("host") or "127.0.0.1")
    port = int(s.get("port") or 8080)
    scheme = "https" if s.get("ssl_enabled") else "http"
    alias = str(model_name or "")
    fresh = opencode_launcher.build_config(
        host, port, alias, ctx or s.get("ctx") or 0, n_predict or s.get("n_predict") or 8192,
        api_key or s.get("api_key") or "", scheme=scheme)
    data = merge_opencode_config(existing, fresh)
    new_text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    summary = t('将 opencode.json 的 llama.cpp provider 更新为当前本机服务：{0}，模型 {1}，上下文 {2}。').format(
        fresh["provider"]["llama.cpp"]["options"]["baseURL"], alias or t('(空)'), ctx or s.get("ctx") or 0)
    return new_text, summary


def strip_code_fence(text):
    s = str(text or "").strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        s = "\n".join(lines).strip("\n")
    return s


def startup_suggest_messages(path, script_text, context_note=""):
    """交给本机模型生成启动脚本修改建议的固定消息（只读建议，不输出完整文件）。"""
    sys = prompts.STARTUP_SUGGEST_SYSTEM_PROMPT
    if context_note:
        sys += "\n\n" + str(context_note)
    user = (
        "启动文件：{0}\n\n当前完整内容如下：\n{1}\n\n"
        "请按固定格式输出修改建议，只给建议，不要输出完整文件。"
    ).format(path, script_text)
    return [{"role": "system", "content": sys}, {"role": "user", "content": user}]


# ------------------------------------------------------------------ 系统自定义升级
def _coerce(key, val, model=None):
    spec = UPGRADE_KEYS.get(key)
    if not spec:
        raise ValueError(t('不支持的参数'))
    kind = spec[0]
    if kind == "bool":
        if isinstance(val, bool):
            return val
        s = str(val).strip().lower()
        if s in ("true", "1", "yes", "on"):
            return True
        if s in ("false", "0", "no", "off"):
            return False
        raise ValueError(t('布尔值不合法'))
    if kind == "choice":
        s = str(val).strip().lower()
        if s not in spec[1]:
            raise ValueError(t('取值不在支持列表 {0}').format(spec[1]))
        return s
    if kind == "int":
        if isinstance(val, bool):
            raise ValueError(t('需要整数'))
        # 避免模型输出 131072.0 这类浮点表示
        if isinstance(val, float) and not val.is_integer():
            raise ValueError(t('需要整数'))
        n = int(val)
        lo, hi = spec[1], spec[2]
        if not (lo <= n <= hi):
            raise ValueError(t('超出允许范围 {0}~{1}').format(lo, hi))
        return n
    if kind == "float":
        if isinstance(val, bool):
            raise ValueError(t('需要数字'))
        n = float(val)
        lo, hi = spec[1], spec[2]
        if not (lo <= n <= hi):
            raise ValueError(t('超出允许范围 {0}~{1}').format(lo, hi))
        return round(n, 4)
    if kind == "ngl":
        if str(val).strip().lower() == "all":
            return "all"
        n = int(val)
        layers = int((model or {}).get("layers") or 0) or 999
        if not (0 <= n <= layers):
            raise ValueError(t('GPU 层数超出模型层数范围 0~{0}').format(layers))
        return n
    raise ValueError(t('参数类型未知'))


def parse_llm_patch(text):
    """解析模型返回的 JSON 补丁，容忍 ```json 包裹与前后解释文字。"""
    raw = str(text or "").strip()
    if not raw:
        raise ValueError(t('模型没有返回内容'))
    if "```" in raw:
        blocks = []
        parts = raw.split("```")
        for p in parts[1::2]:
            p = p.strip()
            if p.lower().startswith("json"):
                p = p[4:].strip()
            blocks.append(p)
        raw = next((b for b in blocks if "{" in b), raw)
    s = raw.find("{")
    e = raw.rfind("}")
    if s < 0 or e <= s:
        raise ValueError(t('没有找到 JSON 对象'))
    data = json.loads(raw[s:e + 1])
    if not isinstance(data, dict):
        raise ValueError(t('JSON 顶层必须是对象'))
    if isinstance(data.get("changes"), dict):
        return data["changes"], data.get("reasons") or {}, data.get("problems") or []
    return {k: v for k, v in data.items() if k in UPGRADE_KEYS}, {}, []


def validate_upgrade_patch(patch, current, model=None, machine=None):
    """校验配置补丁：只接受白名单键、合法值、不超模型上限、不超显存预算。

    返回 {"applied": {k: v}, "rejected": [{"key","value","reason"}], "notes": [str], "old": {k:v}}。
    任一检查失败只拒绝该项，其余合法项仍可应用。
    """
    current = dict(current or {})
    model = model or {}
    machine = machine or {}
    applied, rejected, old = {}, [], {}
    if not isinstance(patch, dict):
        return {"applied": {}, "rejected": [{"key": "*", "value": patch,
                                             "reason": t('补丁必须是 JSON 对象')}],
                "notes": [], "old": {}}
    for key, val in patch.items():
        if key in FROZEN_KEYS:
            rejected.append({"key": key, "value": val,
                             "reason": t('主机/网络/密钥类配置不允许由模型修改')})
            continue
        try:
            nv = _coerce(key, val, model)
        except Exception as exc:
            rejected.append({"key": key, "value": val, "reason": str(exc)})
            continue
        ov = current.get(key)
        if nv == ov:
            continue
        if key == "ctx":
            train = int(model.get("ctx_train") or 0)
            if train and nv > train:
                rejected.append({"key": key, "value": nv,
                                 "reason": t('超过模型训练上下文上限 {0}').format(train)})
                continue
        applied[key] = nv
        old[key] = ov

    # 组合约束：ubatch <= batch
    merged = dict(current)
    merged.update(applied)
    try:
        batch = int(merged.get("batch") or 2048)
        ubatch = int(merged.get("ubatch") or 512)
        if ubatch > batch:
            if "ubatch" in applied:
                nv = min(ubatch, batch)
                if nv != current.get("ubatch"):
                    applied["ubatch"] = nv
                    old.setdefault("ubatch", current.get("ubatch"))
                else:
                    applied.pop("ubatch", None)
                    old.pop("ubatch", None)
            else:
                applied.pop("batch", None)
                old.pop("batch", None)
            rejected.append({"key": "ubatch", "value": ubatch,
                             "reason": t('微批不能大于批大小，已按 {0} 修正或忽略').format(batch)})
            merged.update(applied)
    except Exception:
        pass

    # 显存预算：只在拿到模型体积与显存总量时判断
    size = float(model.get("size_bytes") or 0)
    vram_gb = float(machine.get("vram_total_gb") or 0)
    if size > 0 and vram_gb > 0 and applied:
        try:
            from . import launch_advisor as advisor
            ctx = int(merged.get("ctx") or 0)
            b = int(merged.get("batch") or 2048)
            ub = int(merged.get("ubatch") or 512)
            slots = int(merged.get("slots") or 1)
            if slots < 1:
                slots = 1
            kv = str(merged.get("kv_cache_k") or "f16")
            fa = str(merged.get("flash_attn") or "auto")
            budget = advisor.memory_budget(model, ctx, batch=b, ubatch=ub,
                                           slots=slots, kv_type=kv, fa=fa)
            need = float(budget.get("total") or 0)
            if need > vram_gb * 1.02:
                # 优先恢复影响显存最大的键
                for k in ("ctx", "kv_cache_k", "ubatch", "slots", "flash_attn"):
                    if k in applied:
                        applied.pop(k)
                        old.pop(k, None)
                        rejected.append({"key": k, "value": patch.get(k),
                                         "reason": t('估算显存 {0:.1f} GiB 超过本机 {1:.1f} GiB，已拒绝')
                                                   .format(need, vram_gb)})
                        break
                else:
                    applied.clear()
                    old.clear()
                    rejected.append({"key": "*", "value": patch,
                                     "reason": t('估算显存 {0:.1f} GiB 超过本机 {1:.1f} GiB，已拒绝')
                                               .format(need, vram_gb)})
        except Exception:
            pass

    notes = []
    if applied:
        notes.append(t('已校验 {0} 项合法配置').format(len(applied)))
    return {"applied": applied, "rejected": rejected, "notes": notes, "old": old}


def deterministic_patch(current, model=None, machine=None):
    """无模型/模型失败时的安全兜底：只做低风险通用修正。"""
    cur = dict(current or {})
    p = {}
    if str(cur.get("flash_attn") or "").lower() == "off":
        p["flash_attn"] = "on"
    try:
        if int(cur.get("ubatch") or 512) > 512:
            p["ubatch"] = 512
    except Exception:
        pass
    if str(cur.get("kv_cache_k") or "f16") in ("f16", "f32") and int(model.get("ctx_train") or 0) >= 32768:
        p["kv_cache_k"] = "q8_0"
        p["kv_cache_v"] = "q8_0"
    if not p:
        return {}
    res = validate_upgrade_patch(p, cur, model, machine)
    return res["applied"]


def upgrade_messages(context):
    """系统自定义升级的提示词（要求输出严格 JSON）。"""
    sys = (
        "你是 llama.cpp 部署优化工程师。根据用户提供的本机硬件、模型元数据、当前 server 配置和"
        "可用参数白名单，给出更合理的配置修改。必须只输出一个 JSON 对象，格式：\n"
        '{"changes":{"参数名":新值},"reasons":{"参数名":"理由"},"problems":["已识别并解决的问题"]}\n'
        "规则：\n"
        "1) 只能使用 allowed_keys 中的键；绝不要输出 host/port/api_key/extra_args/chat_template；\n"
        "2) ctx 不得超过模型 ctx_train，ubatch 不得大于 batch，数值必须在约束内；\n"
        "3) 修改必须针对本机显存/内存/模型结构，不能照搬其他机器配置；\n"
        "4) 没有把握或无需修改时 changes 返回空对象 {}；\n"
        "5) 最多修改 4 项，优先显存安全、稳定性和明显收益；不要解释 JSON 以外的内容。"
    )
    return [{"role": "system", "content": sys},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False, indent=2)}]