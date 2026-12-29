# -*- coding: utf-8 -*-
"""启动文件「合理性评估」：静态参数体检 + 硬件/模型资源估算（+ 可选的本机模型深度分析）。

本模块保留组合入口、上下文构建与 AI 分析请求/工作线程；参数扫描与资源评估已拆到
``advisor_flags.py`` / ``advisor_memory.py``，并在这里 re-export，保持原有 API 不变。
"""
import json
import os
import threading
import urllib.error
import urllib.request

from . import prompts
from .bat_validator import _resolve, parse_script
from .gguf_reader import human_params
from .i18n import t
from .advisor_flags import (
    CREATE_NO_WINDOW, _CANON, _FLAG_RE, _NUM_FLAGS, canon,
    check_param_names, check_param_values, engine_flags, engine_flags_cached,
    iter_script_flags, prefetch_engine_flags, replacement, supports_flag, _suggest,
)
from .advisor_memory import (
    _ATTN_BYTES_PER_TOKEN_CTX, _ATTN_OVERHEAD, _ATTN_PER_TOKEN_MIB,
    _COMPUTE_BUFFER_RATIO, _FA_CTX_RATIO, _FA_PER_TOKEN_MIB, _KV_BYTES,
    assess, attn_scratch_gib, kv_cache_gib, machine_profile, memory_budget,
    model_profile, platform_processor, probe_vram_free_mb, probe_vram_mb,
    suggest_ubatch, _find_mmproj,
)

def local_endpoint(win):
    """主窗口的服务在跑 → (base_url, api_key, model_id)；没跑 → None。

    「让模型分析」只在手动点击时走这里，地址永远是启动器自己拉起的本机服务。
    """
    if win is None:
        return None
    srv = getattr(win, "server", None)
    try:
        if srv is None or not srv.running:
            return None
        url = str(getattr(srv, "url", "") or "")
    except Exception:
        return None
    if not url:
        return None
    api_key, model_id = "", ""
    try:
        cfg = win._gather_server_cfg()
        api_key = str(cfg.get("api_key", "") or "")
        # llama-server 的 /v1/chat/completions 用 --alias 作为模型名
        model_id = str(cfg.get("alias", "") or "")
    except Exception:
        pass
    return url, api_key, model_id


def guess_launcher_exe(script_path="", model_dir=""):
    """找不到 llama-server 时按常见摆放顺序猜：脚本同目录 → 模型目录 → 软件目录。

    用户的 .bat 通常和 llama-server.exe 放在一起，所以脚本目录排在最前。
    实在找不到返回空串：此时跳过「未知参数」判定，绝不拿别的版本的参数表冤枉用户。
    """
    names = ("llama-server.exe", "llama_server.exe")
    dirs = [os.path.dirname(os.path.abspath(script_path)) if script_path else "",
            str(model_dir or "")]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        from .config import Config
        cfg = Config(root)
        cfg_exe = str(cfg.data.get("launcher_exe") or "")
        if cfg_exe and os.path.isfile(cfg_exe):
            return cfg_exe
        dirs.append(str(cfg.data.get("llama_dir") or ""))
    except Exception:
        pass
    dirs += [root, os.path.dirname(root)]
    for d in dirs:
        for name in names:
            cand = os.path.join(d, name) if d else ""
            if cand and os.path.isfile(cand):
                return cand
    return ""


def context_from_window(win):
    """体检需要的环境信息（GPU 名单 / 显存 / 模型目录 / llama-server 路径 / 本机服务）。

    `win` 为 None（独立调用或单测）时给出能给的，缺的留空，评估文案会如实说明。
    """
    ctx = {"exe": "", "gpus": [], "vram_total_mb": 0.0, "model_dir": "", "win": win}
    if win is None:
        return ctx
    try:
        ctx["exe"] = win._launcher_exe()
    except Exception:
        pass
    devs, _err = getattr(win, "_gpu_result", ([], None)) or ([], None)
    ctx["gpus"] = ["%s %s" % (n, (d or "").split(" (")[0]) for n, d in (devs or [])]
    ctx["model_dir"] = str(getattr(win, "edit_dir", None).text().strip()
                           if getattr(win, "edit_dir", None) is not None else "")
    return ctx


def build_report(script_path, text, ctx=None, engine=None):
    """跑完整内置体检：参数有效性 + 取值 + 硬件/模型资源评估。

    返回 (检查项列表, 结构化上下文)；上下文交给 `build_payload` 生成 AI 分析输入。
    """
    ctx = ctx or {}
    items = []
    raw = iter_script_flags(text, script_path)
    params = {}
    for _flag, name, value in parse_script(text, script_path):
        if name:
            params[name] = value
    model_path = _resolve(script_path, params.get("model", "")) if params.get("model") else ""

    machine = ctx.get("machine") or machine_profile(
        gpus=ctx.get("gpus"), vram_total_mb=ctx.get("vram_total_mb") or probe_vram_mb(),
        model_dir=ctx.get("model_dir") or os.path.dirname(script_path or ""))
    model = model_profile(model_path)
    vals, nums = check_param_values(params)
    spec_on = bool(params.get("spec_type"))

    eng = engine if engine is not None else engine_flags(
        ctx.get("exe") or guess_launcher_exe(script_path, ctx.get("model_dir")))
    items.extend(check_param_names(raw, eng))
    items.extend(vals)
    items.extend(assess(machine, model, params, nums, spec_on))
    unknown = sorted({r["flag"] for r in raw if eng is not None and r["flag"] not in eng})
    info = {"machine": machine, "model": model, "params": params, "nums": nums,
            "unknown": unknown}
    return items, info


# ------------------------------------------------------------------ 汇总与 AI 分析
def build_payload(script_path, machine, model, params, checks):
    """送给模型的结构化摘要（**不含 API Key**：解析阶段就已打码）。"""
    return {
        "用途": t('评估这个 llama-server 启动文件是否合理，并给出可执行的调整建议'),
        "启动文件": script_path or "",
        "本机": {
            "CPU": machine.get("cpu") or "",
            "逻辑核心": machine.get("cores_logical"),
            "内存总量_GiB": round(float(machine.get("ram_total_gb") or 0), 1),
            "内存可用_GiB": round(float(machine.get("ram_avail_gb") or 0), 1),
            "显存总量_GiB": round(float(machine.get("vram_total_gb") or 0), 1),
            "GPU": machine.get("gpus") or [],
            "磁盘剩余_GiB": round(float(machine.get("disk_free_gb") or 0), 1),
        },
        "模型": {
            "文件": os.path.basename(str(model.get("path") or "")),
            "体积_GiB": round(float(model.get("size_bytes") or 0) / 2 ** 30, 2),
            "架构": model.get("arch") or "",
            "参数量": human_params(model["params"]) if model.get("params") else "",
            "层数": model.get("layers") or 0,
            "KV头": model.get("head_kv") or 0,
            "头维度": model.get("head_dim") or 0,
            "训练上下文上限": model.get("ctx_train") or 0,
            "专家数": model.get("experts") or 0,
            "每token激活专家": model.get("experts_used") or 0,
            "量化": model.get("quant") or "",
            "自带MTP层": model.get("nextn") or 0,
        },
        "启动参数": {k: v for k, v in (params or {}).items()},
        "启动器已做的静态检查": [
            f"{_ICON.get(st, '?')} {name}：{desc}" for name, st, desc in (checks or [])],
    }


_ICON = {"ok": "✔", "warn": "⚠", "fail": "✘"}

_SYSTEM_PROMPT = prompts.VALIDATE_ANALYSIS_SYSTEM_PROMPT


def request_ai_report(base_url, payload, api_key="", model_id="", timeout=240,
                      max_tokens=4096):
    """把体检数据交给**本机**正在运行的模型做 AI 分析，返回 (报告文本, 错误)。

    v0.8.0 修订：Qwen3.8 等推理模型默认输出 `reasoning_content`，`max_tokens=800`
    会被思考吃光导致 `content` 为空（图三“AI 分析失败”的根因）。这里请求级关闭
    深度思考（reasoning_effort=none / enable_thinking=false），并在 content 为空时
    回退读取 reasoning_content，避免再次出现空回复。
    """
    # 传进来的可能是 http://127.0.0.1:8080，也可能已经带 /v1：两种都接，避免拼成 /v1/v1
    base = str(base_url or "").rstrip("/")
    url = (base + "/chat/completions") if base.endswith("/v1") else (base + "/v1/chat/completions")
    body = {
        "temperature": 0.2,
        "max_tokens": int(max_tokens),
        "stream": False,
        "reasoning_effort": "none",
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=1)},
        ],
    }
    if model_id:
        body["model"] = model_id
    req = urllib.request.Request(
        url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    if api_key:
        req.add_header("Authorization", "Bearer " + str(api_key))
    # 强制直连：目标是本机服务，走系统代理（例如 127.0.0.1:7897）反而连不上
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        from .agent_support import message_text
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
        return "", t('连不上本机服务（{0}）：请先启动服务再分析').format(exc)
    except Exception as exc:                       # 解析异常也不该让整个对话框挂掉
        return "", t('分析失败：{0}').format(exc)


class AiReportWorker(threading.Thread):
    """后台跑 AI 分析：模型可能要几十秒，不能让对话框假死。"""

    def __init__(self, base_url, payload, api_key="", model_id="", timeout=180):
        super().__init__(daemon=True)
        self.args_ = (base_url, payload, api_key, model_id, timeout)
        self.result = ("", "")
        self.callback = None

    def run(self):
        try:
            self.result = request_ai_report(*self.args_)
        except Exception as exc:                    # 线程内异常必须吃掉
            self.result = ("", t('分析线程出错：{0}').format(exc))
        if self.callback:
            try:
                self.callback(*self.result)
            except Exception:
                pass
