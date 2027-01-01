# -*- coding: utf-8 -*-
r"""LLama 万能启动器 v0.8.0 专项测试（离屏 Qt，不触碰真实服务与桌面窗口）。

运行：
    set QT_QPA_PLATFORM=offscreen
    set QT_QPA_FONTDIR=C:\Windows\Fonts
    set LLAMA_LAUNCHER_NO_GPU_DETECT=1
    set LLAMA_LAUNCHER_NO_UPDATE_CHECK=1
    .venv\\Scripts\\python.exe tests\\test_v080_agent.py

测试覆盖：
  1) agent_support 纯逻辑：配置读写、对话消息、补丁解析/校验/拦截/兜底
  2) 主窗口 v0.8.0 状态门控、右上角 Agent 小窗开关与对话、工具就绪高亮/立即打开/默认值
  3) 启动文件修改建议（只读对话框：只给建议，不改写/不备份文件）
  4) 系统自定义升级（大模型合法补丁生效、非法项拦截、失败兜底、进度小窗）
  5) Agent 校验启动文件（隐藏主窗体进度、自主分析 + Agent 分析、失败降级、报告灌入）
  6) 8 国语言表覆盖、版本号 0.8.0、配置默认值
"""
import ast
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication, QFileDialog, QMessageBox

RESULTS = []


def check(name, cond, detail=""):
    if cond:
        RESULTS.append((name, True, ""))
        print("PASS", name)
    else:
        RESULTS.append((name, False, detail))
        print("FAIL", name, detail)
        raise AssertionError(name + " " + str(detail))


def wait_until(app, cond, timeout=25.0, label="condition"):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    app.processEvents()
    return bool(cond())


class FakeProc:
    def __init__(self):
        self._code = None

    def poll(self):
        return self._code

    def terminate(self):
        self._code = 0

    def kill(self):
        self._code = 0

    def wait(self, timeout=None):
        self._code = 0
        return 0


class FakeState:
    response_text = "ok"
    reasoning_text = ""
    status = 200
    health_status = 200
    requests = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.rstrip("/").endswith("/health"):
            code = int(FakeState.health_status)
            body = json.dumps({"status": "ok" if code == 200 else "loading model"}).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = b"not found"
        self.send_response(404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {}
        FakeState.requests.append({"path": self.path, "payload": payload,
                                   "auth": self.headers.get("Authorization", "")})
        if FakeState.status != 200:
            body = json.dumps({"error": "fake failure"}, ensure_ascii=False).encode("utf-8")
            self.send_response(FakeState.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = json.dumps({
            "choices": [{"message": {
                "content": FakeState.response_text,
                "reasoning_content": FakeState.reasoning_text,
            }}]
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run_unit_tests():
    from src import agent_support as ags
    from src.config import Config, DEFAULTS
    from src import __version__
    from src import launch_advisor as advisor

    check("版本号不低于 0.8.0",
          tuple(int(x) for x in __version__.split(".")) >= (0, 8, 0), __version__)
    check("配置默认值含 agent_default_tool", "agent_default_tool" in DEFAULTS)
    tmp = tempfile.mkdtemp(prefix="llama_cfg_test_")
    try:
        cfg = Config(tmp)
        check("旧配置加载自动补 agent_default_tool", "agent_default_tool" in cfg.data)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 配置生成/写入/读取
    data = ags.build_agent_config(
        {"host": "127.0.0.1", "port": 8080, "ssl_enabled": False, "api_key": "secret123"},
        "qwen-test",
        [{"id": "codex", "name": "Codex", "category": "terminal", "path": "C:/x/codex.exe", "ready": True}],
        "codex")
    check("Agent 配置 schema", data["schema"] == "llama-launcher-agent-config/1")
    check("Agent 配置 endpoint", data["endpoint"]["base_url"] == "http://127.0.0.1:8080/v1")
    check("Agent 配置不存 API Key 明文", data["endpoint"]["api_key_configured"] is True and "secret123" not in json.dumps(data))
    check("Agent 配置默认工具", data["default_tool"] == "codex" and data["tools"][0]["ready"] is True)
    tmp = tempfile.mkdtemp(prefix="llama_agent_cfg_")
    try:
        p = ags.write_agent_config(tmp, data)
        check("agent_config.json 已写入", os.path.isfile(p) and p.endswith("agent_config.json"))
        back = ags.read_agent_config(tmp)
        check("agent_config.json 可读回", back.get("default_tool") == "codex" and back.get("schema") == data["schema"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 对话消息
    msgs = ags.chat_messages([("user", "q1"), ("assistant", "a1")], "q2", "当前模型: X；上下文: 4096")
    check("对话消息结构", len(msgs) == 4 and msgs[0]["role"] == "system" and "当前模型: X" in msgs[0]["content"]
          and msgs[1] == {"role": "user", "content": "q1"} and msgs[-1] == {"role": "user", "content": "q2"})
    check("对话系统提示词要求分段与不直接改文件", "分段" in msgs[0]["content"] and "不直接改文件" in msgs[0]["content"])
    msgs20 = ags.chat_messages([("user", str(i)) for i in range(40)], "last")
    check("对话历史只保留最近 20 条", len(msgs20) == 1 + 20 + 1 and msgs20[1]["content"] == "20")

    # 推理模型空 content 的回退与启动文件修改建议纯逻辑
    check("message_text 优先 content", ags.message_text({"content": "答案", "reasoning_content": "思考"}) == "答案")
    check("message_text 空 content 回退 reasoning_content",
          ags.message_text({"content": "", "reasoning_content": "<think>思考内容</think>"}) == "思考内容")
    check("message_text 两者皆空返回空", ags.message_text({"content": "", "reasoning_content": ""}) == "")
    tmp = tempfile.mkdtemp(prefix="llama_suggest_")
    try:
        bat_path = os.path.join(tmp, "start.bat")
        with open(bat_path, "wb") as f:
            f.write(b"@echo off\r\nllama-server.exe --model old.gguf -c 4096\r\npause\r\n")
        txt, meta = ags.read_text_file(bat_path)
        msgs = ags.startup_suggest_messages(bat_path, txt, "本机模型: X")
        check("启动文件建议消息使用固定提示词并要求只给建议",
              "修改建议" in msgs[0]["content"] and "不输出完整文件" in msgs[0]["content"]
              and "本机模型: X" in msgs[0]["content"])
        check("启动文件建议消息附带脚本内容且不要求重写完整文件",
              "llama-server.exe --model old.gguf" in msgs[1]["content"]
              and "不要输出完整文件" in msgs[1]["content"])
        check("read_text_file 保持原编码元信息", meta.get("encoding") == "utf-8" and meta.get("newline") == "\r\n")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    check("AI 分析提示词已固化结论/参数详解/修改建议",
          all(x in advisor._SYSTEM_PROMPT for x in ("【结论】", "【参数详解】", "【修改建议】")))

    # 补丁解析
    p, reasons, problems = ags.parse_llm_patch(
        '说明文字\n```json\n{"changes":{"ctx":8192},"reasons":{"ctx":"更长上下文"},"problems":["显存够用"]}\n```\n结束')
    check("解析 fenced JSON 补丁", p == {"ctx": 8192} and reasons.get("ctx") == "更长上下文" and problems == ["显存够用"])
    p2, r2, pr2 = ags.parse_llm_patch('{"threads": 8, "unknown": 1}')
    check("解析裸 JSON 补丁且过滤未知键", p2 == {"threads": 8} and r2 == {} and pr2 == [])
    try:
        ags.parse_llm_patch("no json here")
        check("非法补丁抛出异常", False)
    except Exception:
        check("非法补丁抛出异常", True)

    model = {"size_bytes": 4 * 2 ** 30, "layers": 32, "ctx_train": 16384}
    machine = {"vram_total_gb": 24.0, "ram_total_gb": 64.0}
    cur = {"ctx": 4096, "threads": 8, "batch": 2048, "ubatch": 512, "flash_attn": "on",
           "kv_cache_k": "f16", "kv_cache_v": "f16", "ngl": "all", "host": "127.0.0.1", "port": 8080}
    res = ags.validate_upgrade_patch(
        {"ctx": 8192, "threads": 12, "host": "0.0.0.0", "port": 9090, "unknown_key": 1,
         "ubatch": 4096, "kv_cache_k": "not_a_type", "ngl": 99},
        cur, model, machine)
    app = res["applied"]
    rej = {r["key"]: r["reason"] for r in res["rejected"]}
    check("合法项 ctx/threads 应用", app.get("ctx") == 8192 and app.get("threads") == 12)
    check("冻结键 host/port 被拦截", "host" in rej and "port" in rej and "host" not in app and "port" not in app)
    check("未知键被拦截", "unknown_key" in rej)
    check("非法 KV 类型被拦截", "kv_cache_k" in rej)
    check("ngl 超层数被拦截", "ngl" in rej)
    check("ubatch > batch 被修正或拦截", "ubatch" in rej and app.get("ubatch") in (None, 2048))
    check("返回 old 原值", res["old"].get("ctx") == 4096 and res["old"].get("threads") == 8)

    res2 = ags.validate_upgrade_patch({"ctx": 32768}, cur, model, machine)
    check("ctx 超训练上限被拦截", res2["applied"] == {} and res2["rejected"][0]["key"] == "ctx")

    res3 = ags.validate_upgrade_patch({"kv_cache_k": "q8_0", "temp": 0.7, "jinja": "false"}, cur, model, machine)
    check("choice/float/bool 正常转换", res3["applied"].get("kv_cache_k") == "q8_0"
          and res3["applied"].get("temp") == 0.7 and res3["applied"].get("jinja") is False)

    res4 = ags.validate_upgrade_patch({"ctx": 16384}, cur, model, {"vram_total_gb": 2.0})
    check("显存预算超限被拒绝", res4["applied"] == {} and any("超过本机" in r["reason"] or "GiB" in r["reason"] for r in res4["rejected"]))

    dp = ags.deterministic_patch(
        {"flash_attn": "off", "ubatch": 1024, "kv_cache_k": "f16", "kv_cache_v": "f16",
         "batch": 2048, "ctx": 4096, "ngl": "all"},
        {"ctx_train": 32768, "layers": 32, "size_bytes": 2 * 2 ** 30}, {"vram_total_gb": 24.0})
    check("确定性兜底补丁", dp.get("flash_attn") == "on" and dp.get("ubatch") == 512
          and dp.get("kv_cache_k") == "q8_0" and dp.get("kv_cache_v") == "q8_0", dp)


def run_gui_tests(fake_url):
    from src import __version__, i18n
    from src import tools as tools_mod
    from src import launch_advisor as advisor
    from src.ui import launch_flow, agent_tools
    from src.ui.agent_dialogs import AgentChatDialog, AgentFileSuggestDialog, AgentProgressDialog
    from src.bat_validator import ValidateBatDialog
    from src.ui.ai_analysis_dialog import AIAnalysisDialog, extract_verdict, build_report_html, merged_checks
    from src.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)

    # AI 报告解析/渲染纯逻辑
    check("结论提取：可行但有风险优先", extract_verdict("【结论】可行但有风险，建议降 ctx") == "可行但有风险")
    check("结论提取：不可行", extract_verdict("【结论】不可行：显存不足") == "不可行")
    check("结论提取：可行", extract_verdict("【结论】可行\n【参数详解】...") == "可行")
    check("结论提取：无结论返回空", extract_verdict("自由文本回答") == "")
    rep_html = build_report_html("【结论】可行\n【参数详解】--ctx-size：4096\n【修改建议】无")
    check("AI 报告渲染为分块 HTML", "border-left:4px solid" in rep_html
          and "【参数详解】" in rep_html and "【修改建议】" in rep_html)

    # ---- 语言表覆盖：AST 提取所有 t('...')，7 张表逐条覆盖
    locales = ["zh_tw", "en", "ja", "ko", "ru", "es", "fr"]
    tables = {}
    for name in locales:
        mod = __import__("src.locales." + name, fromlist=["STRINGS"])
        tables[name] = mod.STRINGS
    keys = []
    for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "src")):
        if "locales" in os.path.split(dirpath):
            continue
        for f in files:
            if not f.endswith(".py"):
                continue
            tree = ast.parse(io.open(os.path.join(dirpath, f), encoding="utf-8").read())
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "t"
                        and node.args and isinstance(node.args[0], ast.Constant)
                        and isinstance(node.args[0].value, str)):
                    k = node.args[0].value
                    if k and k not in keys:
                        keys.append(k)
    for name in locales:
        miss = [k for k in keys if k not in tables[name]]
        check("语言表 %s 覆盖全部 t() 文案" % name, not miss, repr(miss[:5]))
    check("8 国语言代码齐全", [c for c, _ in i18n.LANGUAGES] == ["zh-CN", "zh-TW", "en", "ja", "ko", "ru", "es", "fr"])

    # ---- 构造主窗口（offscreen，不启动真实服务）
    w = MainWindow(ROOT)
    app.processEvents()
    check("窗口标题含当前版本号", ("v" + __version__) in w.windowTitle(), w.windowTitle())
    check("右上角 Agent 小工具按键存在且在版本号右侧", hasattr(w, "btn_agent_mini")
          and hasattr(w, "label_llama_ver"))
    check("Agent 页左侧控件齐全",
          all(hasattr(w, n) for n in ("btn_agent_suggest", "btn_agent_upgrade", "btn_agent_validate",
                                      "btn_agent_open_ready", "combo_default_agent_tool", "label_agent_ready")))
    check("职责命名区分：AI 对话 / 启动文件修改建议 / AI 分析",
          w.btn_agent_mini.text() == "AI 对话" and w.btn_agent_suggest.text() == "启动文件修改建议"
          and w.btn_agent_validate.text() == "AI 分析启动文件"
          and w.btn_validate_bat.text() == "AI 分析启动文件", w.btn_agent_validate.text())

    # 初始（服务未运行）全部禁用
    stopped_names = ["btn_agent_mini", "btn_agent_suggest", "btn_agent_upgrade", "btn_agent_validate",
                     "btn_validate_bat", "btn_agent"]
    check("服务未运行时新增功能全部禁用", all(not getattr(w, n).isEnabled() for n in stopped_names),
          {n: getattr(w, n).isEnabled() for n in stopped_names})
    check("服务未运行时相关菜单动作禁用", all(not getattr(w, n).isEnabled() for n in ("act_validate_bat", "act_open_agent")
                                      if hasattr(w, n)))
    check("服务未运行时小窗未创建或未显示", w._agent_chat_dialog is None)

    msg_calls = []
    orig_info = QMessageBox.information
    orig_warn = QMessageBox.warning
    orig_crit = QMessageBox.critical
    QMessageBox.information = staticmethod(lambda *a, **k: (msg_calls.append(("info",) + a[1:]), QMessageBox.StandardButton.Ok)[1])
    QMessageBox.warning = staticmethod(lambda *a, **k: (msg_calls.append(("warn",) + a[1:]), QMessageBox.StandardButton.Ok)[1])
    QMessageBox.critical = staticmethod(lambda *a, **k: (msg_calls.append(("crit",) + a[1:]), QMessageBox.StandardButton.Ok)[1])
    tmpdir = tempfile.mkdtemp(prefix="llama_v080_test_")
    old_launch = tools_mod.launch
    launched = []

    try:
        w.show()
        app.processEvents()
        # 未运行时各操作只提示、不产生副作用
        w._toggle_agent_mini(True)
        check("未运行时不能打开 Agent 小窗", w._agent_chat_dialog is None)
        msg_calls.clear()
        w._open_startup_suggestions()
        check("未运行时启动文件修改建议只提示", msg_calls and "请先启动服务" in str(msg_calls[-1])
              and not os.path.exists(os.path.join(tmpdir, "agent_config.json")))
        msg_calls.clear()
        w._system_custom_upgrade()
        check("未运行时系统自定义升级只提示", msg_calls and "请先启动服务" in str(msg_calls[-1]) and not w._task_running)
        msg_calls.clear()
        w.open_bat_validator()
        check("未运行时校验启动文件只提示", msg_calls and "请先启动服务" in str(msg_calls[-1]) and not w._task_running)
        wait_until(app, lambda: len(w._tool_rows) > 0 and w.combo_default_agent_tool.count() > 1, timeout=8)
        check("工具扫描完成并填充默认工具下拉", len(w._tool_rows) > 0 and w.combo_default_agent_tool.count() == len(w._tool_rows) + 1,
              (len(w._tool_rows), w.combo_default_agent_tool.count()))

        # 模拟服务运行（假进程 + 假本机 HTTP 端点）
        w.server.proc = FakeProc()
        w.server.url = fake_url
        w._set_running_state(True)
        app.processEvents()
        check("服务运行后新增功能全部启用", all(getattr(w, n).isEnabled() for n in stopped_names),
              {n: getattr(w, n).isEnabled() for n in stopped_names})
        check("服务运行后相关菜单动作启用", all(getattr(w, n).isEnabled() for n in ("act_validate_bat", "act_open_agent")
                                      if hasattr(w, n)))
        zero_file = os.path.join(tmpdir, "empty.exe")
        open(zero_file, "wb").close()
        check("可启动性检测识别空文件/非可执行文件", not w._is_tool_ready_path(zero_file)
              and not w._is_tool_ready_path(os.path.join(tmpdir, "missing.exe")))

        # 工具就绪检测 / 高亮 / 默认值 / 立即打开
        defs = w._tool_defs()
        check("内置工具定义非空", len(defs) >= 2)
        ready_tid = defs[0]["id"]
        fallback_tid = None
        for td in defs:
            if td["id"] != ready_tid:
                fallback_tid = td["id"]
                break
        fake_exe = os.path.join(tmpdir, "fake_ready_tool.exe")
        with open(fake_exe, "wb") as f:
            f.write(b"MZ")
        w._tools_found = {td["id"]: "" for td in defs}
        w._tools_ready = {td["id"]: False for td in defs}
        # 清除本机配置里可能存在的路径覆盖，保证测试用统一的假可执行文件
        w.cfg.data.setdefault("tools", {}).pop(ready_tid, None)
        w._tools_found[ready_tid] = fake_exe
        w._tools_ready[ready_tid] = True
        w._fill_tool_table()
        w._refresh_default_tool_combo()
        w._update_agent_ready_ui()
        app.processEvents()
        row_ready = next(i for i, td in enumerate(w._tool_rows) if td["id"] == ready_tid)
        path_item = w.tool_table.item(row_ready, 2)
        check("可启动工具行高亮绿色路径", path_item.foreground().color().name().lower() == "#7ee787",
              path_item.foreground().color().name())
        check("可启动工具行浅绿背景", path_item.background().color().alpha() > 0)
        check("可启动工具 tooltip 标明已验证", "已通过检测" in path_item.toolTip(), path_item.toolTip())
        check("可启动工具行按钮可用（服务运行）", w.tool_table.cellWidget(row_ready, 4).isEnabled())
        check("检测结果标签列出可启动工具", "1 个可正常启动" in w.label_agent_ready.text() or "可正常启动" in w.label_agent_ready.text(),
              w.label_agent_ready.text())
        ready_name = next(td.get("name") for td in defs if td["id"] == ready_tid)
        check("立即打开按钮显示工具名并启用", w.btn_agent_open_ready.isEnabled()
              and ready_name in w.btn_agent_open_ready.text(), w.btn_agent_open_ready.text())
        # 设为默认工具
        idx = w.combo_default_agent_tool.findData(ready_tid)
        w.combo_default_agent_tool.setCurrentIndex(idx)
        app.processEvents()
        check("默认工具写入配置并高亮", w.cfg.data.get("agent_default_tool") == ready_tid
              and w.combo_default_agent_tool.currentData() == ready_tid)
        check("设置默认工具后高亮对应行", w.tool_table.currentRow() == row_ready, w.tool_table.currentRow())
        check("默认工具组合再次刷新保持选中", (w._refresh_default_tool_combo() or w.combo_default_agent_tool.currentData()) == ready_tid)

        def fake_launch(path, tool, args, workdir, env):
            launched.append((path, tool.get("id")))
            return True
        tools_mod.launch = fake_launch
        w._open_ready_agent_tool()
        check("立即打开可启动工具", launched and launched[-1] == (fake_exe, ready_tid), launched)
        # 选中不可用工具时底部按钮仍按默认值打开
        if fallback_tid:
            w._select_tool_by_id(fallback_tid)
            app.processEvents()
            w.open_selected_agent_tool()
            check("底部打开按钮使用默认工具", launched[-1] == (fake_exe, ready_tid), launched[-1])
        # 服务停止状态切换后行按钮
        w.server.proc = None
        w._set_running_state(False)
        app.processEvents()
        check("服务停止后工具行打开按钮禁用", not w.tool_table.cellWidget(row_ready, 4).isEnabled())
        w.server.proc = FakeProc()
        w.server.url = fake_url
        w._set_running_state(True)
        app.processEvents()

        # 启动文件修改建议（只读）：只选启动脚本、生成建议，不修改或备份任何文件
        llama_opencode = os.path.join(os.path.dirname(w.edit_dir.text().strip()), "opencode.json")
        h_before = ""
        if os.path.isfile(llama_opencode):
            import hashlib
            h_before = hashlib.sha1(open(llama_opencode, "rb").read()).hexdigest()
        workdir = os.path.join(tmpdir, "proj")
        os.makedirs(workdir, exist_ok=True)
        opencode_path = os.path.join(workdir, "opencode.json")
        with open(opencode_path, "w", encoding="utf-8", newline="\r\n") as f:
            json.dump({"theme": "dark", "provider": {"other": {"x": 1},
                       "llama.cpp": {"old": True}}}, f, ensure_ascii=False, indent=2)
        w.cfg.data["opencode_workdir"] = workdir
        sdlg_pre = AgentFileSuggestDialog(w)
        check("启动文件修改建议窗口不预填 opencode.json", sdlg_pre.edit_path.text().strip() == "")
        check("启动文件修改建议窗口没有写入/确认控件",
              not hasattr(sdlg_pre, "btn_apply") and not hasattr(sdlg_pre, "chk_confirm")
              and not hasattr(sdlg_pre, "view_new"))
        sdlg_pre.close()
        msg_calls.clear()
        w._open_startup_suggestions()
        app.processEvents()
        sdlg = w._agent_suggest_dialog
        check("启动文件修改建议打开只读对话框", sdlg is not None and sdlg.isVisible())
        bat_edit = os.path.join(tmpdir, "启动脚本修改建议测试.bat")
        with open(bat_edit, "wb") as f:
            f.write(b"@echo off\r\nllama-server.exe --model old.gguf -c 4096\r\npause\r\n")
        orig_bytes = open(bat_edit, "rb").read()
        FakeState.status = 200
        FakeState.response_text = ("【总体判断】启动文件可优化。\n"
                                   "【修改建议】1. --ctx-size：4096 → 8192；显存允许。\n"
                                   "【可选优化】无\n【注意事项】修改前备份。")
        FakeState.reasoning_text = ""
        FakeState.requests.clear()
        sdlg.edit_path.setText(bat_edit)
        sdlg._on_path_changed()
        check("选择启动文件后提示可生成修改建议", "可生成修改建议" in sdlg.label_status.text())
        sdlg._generate()
        ok = wait_until(app, lambda: bool(sdlg._suggestion_text) and not sdlg._busy, timeout=8)
        check("Agent 可调用本机模型生成启动文件修改建议",
              ok and "【修改建议】" in sdlg.view_suggest.toPlainText(), sdlg.label_status.text())
        req = FakeState.requests[-1]["payload"] if FakeState.requests else {}
        check("建议请求关闭深度思考避免空回复", req.get("reasoning_effort") == "none"
              and req.get("chat_template_kwargs", {}).get("enable_thinking") is False, req.keys())
        sys_msg = req.get("messages", [{}])[0].get("content", "") if req else ""
        check("建议提示词要求只给建议且不输出完整文件",
              "只给出修改建议" in sys_msg and "不输出完整文件" in sys_msg, sys_msg[:80])
        check("生成建议后启动脚本字节原样未改", open(bat_edit, "rb").read() == orig_bytes)
        baks = [x for x in os.listdir(tmpdir) if ".bak-" in x]
        check("生成建议不产生任何备份文件", not baks, baks)
        check("复制建议按钮可用", sdlg.btn_copy.isEnabled())
        sdlg._copy()
        app.processEvents()
        check("复制修改建议提示", "已复制修改建议" in sdlg.label_status.text())
        sdlg.close()
        app.processEvents()
        w._agent_suggest_dialog = None
        # 打开 OpenCode 时只用临时环境变量，不再改写磁盘上的 opencode.json
        before_connect = open(opencode_path, "rb").read()
        env_oc, info_oc, _args_oc = w._agent_connect({"id": "opencode", "name": "OpenCode (终端)"}, workdir)
        check("打开 OpenCode 通过 OPENCODE_CONFIG_CONTENT 临时连接", isinstance(env_oc, dict)
              and "OPENCODE_CONFIG_CONTENT" in env_oc
              and json.loads(env_oc["OPENCODE_CONFIG_CONTENT"]).get("provider", {}).get("llama.cpp", {}).get("options", {}).get("baseURL", "").endswith("/v1")
              and "不改写本地文件" in info_oc, info_oc)
        check("打开 OpenCode 不改写本地 opencode.json", open(opencode_path, "rb").read() == before_connect)
        check("生成启动文件建议不改动工作区 opencode.json",
              json.load(open(opencode_path, encoding="utf-8")).get("provider", {}).get("llama.cpp") == {"old": True})
        if h_before:
            import hashlib
            check("未改动 llama 目录 opencode.json", hashlib.sha1(open(llama_opencode, "rb").read()).hexdigest() == h_before)

        # 右上角 AI 对话小窗：点击打开、再点击隐藏、分段渲染、空内容回退
        check("右上角按键改名为 AI 对话", w.btn_agent_mini.text() == "AI 对话", w.btn_agent_mini.text())
        w.btn_agent_mini.click()
        app.processEvents()
        dlg = w._agent_chat_dialog
        check("点击小工具按键打开 AI 对话小窗", dlg is not None and dlg.isVisible() and w.btn_agent_mini.isChecked())
        check("AI 对话窗口标题与角色区分", dlg.windowTitle() == "AI 对话" and dlg.btn_handoff.isEnabled())
        check("AI 对话小窗连接本机服务", dlg._available and dlg.btn_send.isEnabled())
        check("AI 对话上下文包含当前模型/参数", "当前模型" in dlg._context_note() and "上下文" in dlg._context_note())
        w.btn_agent_mini.click()
        app.processEvents()
        check("再次点击隐藏 AI 对话小窗", not dlg.isVisible() and not w.btn_agent_mini.isChecked())
        # 再次打开并真实发一条对话（走假本机 HTTP 服务）
        FakeState.status = 200
        FakeState.response_text = "测试回答：当前配置正常。\n\n1. 风险一\n2. 风险二"
        FakeState.reasoning_text = ""
        FakeState.requests.clear()
        w.btn_agent_mini.click()
        app.processEvents()
        dlg.edit.setText("当前配置有什么风险？")
        dlg._on_send()
        ok = wait_until(app, lambda: len(dlg._history) >= 2 and not dlg._busy, timeout=8)
        check("AI 对话收到本机模型回复", ok and dlg._history[-1] == ("assistant", FakeState.response_text),
              dlg._history)
        req = FakeState.requests[-1] if FakeState.requests else {"payload": {}}
        check("对话请求携带系统上下文并关闭深度思考", req["path"].endswith("/v1/chat/completions")
              and "当前模型" in json.dumps(req["payload"], ensure_ascii=False)
              and req["payload"].get("reasoning_effort") == "none"
              and req["payload"].get("chat_template_kwargs", {}).get("enable_thinking") is False)
        html_view = dlg.view.toHtml()
        check("AI 对话按角色分段换行渲染", html_view.count("<p") >= 4 and "你" in html_view and "助手" in html_view
              and "1. 风险一" in html_view and "2. 风险二" in html_view, html_view[:200])
        # content 为空但 reasoning_content 有内容时回退，不再提示“没有返回内容”
        FakeState.response_text = ""
        FakeState.reasoning_text = "回退回答：第一段\n\n第二段"
        dlg._send("再简短说一次")
        ok = wait_until(app, lambda: len(dlg._history) >= 4 and not dlg._busy, timeout=8)
        check("推理模型空 content 时回退 reasoning_content", ok
              and dlg._history[-1] == ("assistant", "回退回答：第一段\n\n第二段"), dlg._history)
        check("回退回答也按段落换行显示", "第二段" in dlg.view.toHtml() and "回退回答" in dlg.view.toHtml())
        # 两者都为空：显示系统错误，且不把未回答问题留在上下文
        FakeState.response_text = ""
        FakeState.reasoning_text = ""
        hist_n = len(dlg._history)
        dlg._send("这次会失败")
        ok = wait_until(app, lambda: not dlg._busy and dlg._display[-1][2] == "system", timeout=8)
        check("模型无可见回答时给出系统错误气泡", ok and "请求失败" in dlg._display[-1][1]
              and len(dlg._history) == hist_n, dlg._display[-1:])
        # 关闭小窗 = 隐藏并复位按钮
        dlg.close()
        app.processEvents()
        check("AI 对话小窗点 X 只隐藏并复位按键", not dlg.isVisible() and not w.btn_agent_mini.isChecked())

        # 系统自定义升级：合法补丁应用 + 非法项拦截 + 进度窗
        cur_s = w._gather_server_cfg()
        old_topk = int(cur_s.get("top_k") or 40)
        new_topk = 77 if old_topk != 77 else 55
        old_host = cur_s.get("host")
        FakeState.status = 200
        FakeState.requests.clear()
        FakeState.response_text = json.dumps({
            "changes": {"top_k": new_topk, "host": "0.0.0.0"},
            "reasons": {"top_k": "测试调优理由"},
            "problems": ["显存估算偏紧，已按安全值收敛"],
        }, ensure_ascii=False)
        w._system_custom_upgrade()
        check("系统自定义升级启动后隐藏主窗体并显示进度小窗", w._task_running and w._task_dialog is not None
              and not w.isVisible() and w._task_dialog.isVisible())
        prog = w._task_dialog
        ok = wait_until(app, lambda: (not w._task_running) and prog.btn_close.isEnabled(), timeout=20)
        check("系统自定义升级在后台完成", ok, prog.label_status.text())
        check("升级完成后主窗体恢复", w.isVisible())
        check("升级结果写入配置", w.cfg.data["server"].get("top_k") == new_topk, w.cfg.data["server"].get("top_k"))
        check("升级未修改 host 等冻结项", w.cfg.data["server"].get("host") == old_host, w.cfg.data["server"].get("host"))
        res = prog._result or {}
        check("升级结果含 applied/rejected/problems", res.get("applied", {}).get("top_k") == new_topk
              and any(r.get("key") == "host" for r in res.get("rejected", []))
              and "显存估算偏紧" in " ".join(res.get("problems", [])))
        logtxt = prog.log.toPlainText()
        check("进度窗记录已应用与拦截问题", "已应用 top_k" in logtxt and "已拦截不合规项 host" in logtxt
              and "显存估算偏紧" in logtxt, logtxt)
        check("进度窗显示完成摘要", "系统自定义升级完成" in prog.label_status.text())
        prog.btn_close.click()
        app.processEvents()
        check("关闭进度窗后引用清理", w._task_dialog is None)

        # 系统自定义升级失败兜底（HTTP 500 -> 本地规则兜底，不崩溃）
        FakeState.status = 500
        FakeState.response_text = ""
        w._system_custom_upgrade()
        prog2 = w._task_dialog
        ok = wait_until(app, lambda: (not w._task_running) and prog2 is not None and prog2.btn_close.isEnabled(), timeout=20)
        check("模型失败时升级仍完成（本地兜底）", ok and (prog2._result or {}).get("fallback") is True,
              (prog2._result if prog2 else None))
        check("兜底路径在进度窗有提示", "模型分析失败" in prog2.log.toPlainText() or "兜底" in prog2.log.toPlainText())
        prog2.btn_close.click()
        app.processEvents()

        # AI 分析启动文件：隐藏主窗体进度 + 自主分析 + AI 分析 + 自动关进度窗 + 报告
        bat_path = os.path.join(tmpdir, "启动测试.bat")
        with open(bat_path, "w", encoding="gbk", newline="\r\n") as f:
            f.write("@echo off\r\ncd /d \"%~dp0\"\r\n"
                    "llama-server.exe --model dummy.gguf -c 4096 -ngl 99 -b 2048 -ub 1024 --port 8080\r\npause\r\n")
        FakeState.status = 200
        FakeState.health_status = 200
        FakeState.requests.clear()
        FakeState.response_text = (
            "【结论】可行\n"
            "【参数详解】--ctx-size：4096，合理；-ngl 99：全量卸载层数。\n"
            "【发现的问题】未见阻塞启动的问题。\n"
            "【修改建议】暂无必须修改项。\n"
            "【不确定项】显存占用需以实机为准。")
        FakeState.reasoning_text = ""
        msg_calls.clear()
        old_get = QFileDialog.getOpenFileName
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (bat_path, ""))
        try:
            w.open_bat_validator()
        finally:
            QFileDialog.getOpenFileName = old_get
        check("AI 分析流程启动后隐藏主窗体并显示进度小窗", w._task_running and w._task_dialog is not None
              and not w.isVisible() and w._task_dialog.isVisible())
        vprog = w._task_dialog
        ok = wait_until(app, lambda: (not w._task_running) and w._validate_dialog is not None, timeout=25)
        check("AI 分析流程完成并打开报告窗口", ok and w._validate_dialog is not None, vprog.label_status.text())
        rep = w._validate_dialog
        check("校验完成后主窗体恢复", w.isVisible())
        check("进度小窗自动关闭不再遮挡报告", not vprog.isVisible(), vprog.isVisible())
        check("新报告窗口是 AI 分析主窗口（不再自动弹旧双栏表格）", isinstance(rep, AIAnalysisDialog),
              type(rep).__name__)
        check("AI 报告保留自主分析基础检查", len(rep._base_checks) > 0)
        check("AI 报告保留合理性体检", len(rep._adv_items) > 0)
        rep_txt = rep.report_view.toPlainText()
        check("AI 结论按徽标显示", rep.badge.text() == "可行", rep.badge.text())
        check("AI 报告分块渲染五个部分", all(s in rep_txt for s in ("【结论】", "【参数详解】", "【发现的问题】", "【修改建议】", "【不确定项】")),
              rep_txt[:200])
        check("AI 报告以富文本分块显示", rep.report_view.document().blockCount() >= 8
              and len(rep.report_view.toHtml()) > 500, rep.report_view.document().blockCount())
        check("报告状态显示自主 + AI 分析完成",
              "自主分析" in rep.label_status.text() and "AI 分析完成" in rep.label_status.text(),
              rep.label_status.text())
        check("AI 分析请求关闭深度思考并自动执行", FakeState.requests and
              FakeState.requests[-1]["payload"].get("reasoning_effort") == "none"
              and FakeState.requests[-1]["payload"].get("chat_template_kwargs", {}).get("enable_thinking") is False)
        check("AI 分析输出上限提升到 4096 token", FakeState.requests and
              FakeState.requests[-1]["payload"].get("max_tokens") == 4096,
              FakeState.requests[-1]["payload"].get("max_tokens") if FakeState.requests else None)
        logtxt1 = vprog.log.toPlainText()
        check("进度窗记录等待模型就绪与 AI 分析完成",
              "等待模型加载完成" in logtxt1 and "模型已就绪" in logtxt1
              and "AI 分析完成" in logtxt1, logtxt1)
        check("校验完成后给出报告已打开提示", "已打开启动文件校验报告窗口" in logtxt1)
        # 合理性体检已合并进 AI 报告窗口底部；不再有逐行解析/独立详情窗口
        check("合理性体检合并在同一窗口底部",
              rep.table_checks.rowCount() == len(merged_checks(rep._base_checks, rep._adv_items))
              and rep.table_checks.rowCount() > 5 and "合理性体检" in rep.label_checks.text(),
              rep.table_checks.rowCount())
        check("合并体检表含通过与需注意项", any("✔" in (rep.table_checks.item(r, 0).text() if rep.table_checks.item(r, 0) else "")
                                      for r in range(rep.table_checks.rowCount()))
              and any(("⚠" in (rep.table_checks.item(r, 0).text() if rep.table_checks.item(r, 0) else "")
                       or "✘" in (rep.table_checks.item(r, 0).text() if rep.table_checks.item(r, 0) else ""))
                      for r in range(rep.table_checks.rowCount())))
        check("不再提供逐行解析/详情按钮", not hasattr(rep, "btn_details")
              and "逐行解析" not in rep.windowTitle() and "逐行解析" not in rep.report_view.toPlainText())
        check("底部保留必要操作按钮", all(hasattr(rep, n) and getattr(rep, n).isEnabled()
                                   for n in ("btn_revalidate", "btn_copy", "btn_retry", "btn_close")))
        check("默认不创建旧版详情窗口", getattr(w, "_validate_detail_dialog", None) is None)
        # 重新校验按钮走整份文件重新分析回调
        rerun_paths = []
        old_rerun = w._run_agent_validation
        rep.revalidate_callback = lambda p: rerun_paths.append(p)
        rep.btn_revalidate.click()
        app.processEvents()
        check("重新校验按钮触发整份文件重跑", rerun_paths == [bat_path], rerun_paths)
        rep.revalidate_callback = w._run_agent_validation
        # 关闭后重新跑一次用于后续失败路径测试
        ok = wait_until(app, lambda: not w._task_running, timeout=5)
        rep.close()
        app.processEvents()
        w._validate_dialog = None

        # AI 分析失败降级：模型 500 时仍打开 AI 优先报告，显示错误卡片和重试按钮
        FakeState.status = 500
        w._run_agent_validation(bat_path)
        vprog2 = w._task_dialog
        ok = wait_until(app, lambda: (not w._task_running) and w._validate_dialog is not None, timeout=25)
        check("模型失败时仍生成 AI 优先报告窗口", ok and isinstance(w._validate_dialog, AIAnalysisDialog))
        rep2 = w._validate_dialog
        err_txt = rep2.report_view.toPlainText()
        check("模型失败降级标记（AI 分析未完成 + 错误卡片）",
              rep2.badge.text() == "AI 分析未完成" and "AI 分析未完成" in err_txt
              and "自主分析" in rep2.label_status.text(), rep2.label_status.text() + " | " + err_txt[:100])
        check("失败态提供显眼的重试按钮", rep2.btn_retry.isEnabled() and "重试" in rep2.btn_retry.text(),
              rep2.btn_retry.text())
        check("失败路径进度小窗也自动关闭", not vprog2.isVisible())
        # 在报告窗口内重试：模型恢复后应直接刷新为成功报告
        FakeState.status = 200
        FakeState.response_text = "【结论】可行但有风险\n【修改建议】建议把 --ctx-size 降到 2048。\n【不确定项】需实机确认。"
        FakeState.requests.clear()
        rep2.btn_retry.click()
        app.processEvents()
        ok = wait_until(app, lambda: (not rep2._busy) and bool(rep2.result_data.get("ai_text")), timeout=25)
        check("报告窗口重试后刷新为 AI 报告", ok and rep2.badge.text() == "可行但有风险"
              and "【修改建议】" in rep2.report_view.toPlainText(),
              rep2.badge.text() + " | " + rep2.report_view.toPlainText()[:100])
        check("重试请求同样关闭深度思考", FakeState.requests and
              FakeState.requests[-1]["payload"].get("reasoning_effort") == "none")
        rep2.close()
        app.processEvents()
        w._validate_dialog = None

        # 模型加载中（/health 503）先等待就绪再发 AI 请求，避免“没结果”
        FakeState.status = 200
        FakeState.health_status = 503
        FakeState.response_text = "【结论】可行\n【参数详解】--ctx-size：4096。\n【修改建议】无。"
        FakeState.requests.clear()
        w._run_agent_validation(bat_path)
        vprog3 = w._task_dialog
        ok = wait_until(app, lambda: "等待模型加载完成" in vprog3.log.toPlainText(), timeout=5)
        check("服务刚启动时先等待模型就绪", ok and not FakeState.requests, vprog3.log.toPlainText())
        time.sleep(0.8)
        app.processEvents()
        check("模型未就绪期间不提前发送 AI 请求", not FakeState.requests)
        FakeState.health_status = 200
        ok = wait_until(app, lambda: (not w._task_running) and w._validate_dialog is not None, timeout=25)
        rep3 = w._validate_dialog
        logtxt3 = vprog3.log.toPlainText()
        check("模型就绪后自动完成 AI 分析", ok and isinstance(rep3, AIAnalysisDialog)
              and bool(rep3.result_data.get("ai_text")) and "模型已就绪" in logtxt3,
              logtxt3)
        check("等待期间有加载进度提示", "模型仍在加载" in logtxt3, logtxt3)
        rep3.close()
        app.processEvents()
        w._validate_dialog = None

        # 服务停止联动
        w.server.proc = None
        w.server.url = fake_url
        w._set_running_state(False)
        app.processEvents()
        check("服务停止后新增功能全部禁用", all(not getattr(w, n).isEnabled() for n in stopped_names))
        check("服务停止后 Agent 小窗隐藏并不可用", w._agent_chat_dialog is not None and not w._agent_chat_dialog.isVisible()
              and not w._agent_chat_dialog._available and not w.btn_agent_mini.isChecked())

        # 独立组件：AgentProgressDialog 运行时不可关闭
        pd = AgentProgressDialog(w, "测试进度", "准备")
        pd.show()
        app.processEvents()
        pd.reject()
        app.processEvents()
        check("进度小窗运行中拒绝 Esc 关闭", pd.isVisible())
        pd.finish({}, "完成")
        pd.reject()
        app.processEvents()
        check("进度小窗完成后可关闭", not pd.isVisible())
        # 独立组件：ValidateBatDialog(auto_pick=False) 初始未加载
        vd = ValidateBatDialog(w, auto_pick=False)
        check("ValidateBatDialog auto_pick=False 不弹文件选择", vd._path == "" and not vd.btn_revalidate.isEnabled()
              and not vd.btn_save_cfg.isEnabled() and not vd.btn_ai.isEnabled()
              and "等待 AI 分析结果" in vd.label_summary.text(), vd.label_summary.text())
        vd.close()

    finally:
        tools_mod.launch = old_launch
        QMessageBox.information = orig_info
        QMessageBox.warning = orig_warn
        QMessageBox.critical = orig_crit
        try:
            if w._agent_chat_dialog is not None:
                w._agent_chat_dialog.hide()
            if getattr(w, "_agent_suggest_dialog", None) is not None:
                w._agent_suggest_dialog._busy = False
                w._agent_suggest_dialog.close()
            if w._task_dialog is not None:
                w._task_dialog._running = False
                w._task_dialog.close()
            if w._validate_dialog is not None:
                w._validate_dialog.close()
            if getattr(w, "server", None) is not None:
                w.server.proc = None
            w.hide()
            w.deleteLater()
            app.processEvents()
        except Exception:
            traceback.print_exc()
        shutil.rmtree(tmpdir, ignore_errors=True)


def main():
    cfg_path = os.path.join(ROOT, "config.json")
    cfg_backup = ""
    if os.path.isfile(cfg_path):
        cfg_backup = cfg_path + ".test_v080.bak"
        shutil.copy2(cfg_path, cfg_backup)
    run_unit_tests()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    fake_url = "http://127.0.0.1:%d" % port
    try:
        run_gui_tests(fake_url)
    finally:
        srv.shutdown()
        srv.server_close()
        if cfg_backup and os.path.isfile(cfg_backup):
            shutil.copy2(cfg_backup, cfg_path)
            try:
                os.remove(cfg_backup)
            except OSError:
                pass
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print("\n=== v0.8.0 专项测试：%d/%d 通过 ===" % (passed, len(RESULTS)))
    if passed != len(RESULTS):
        sys.exit(1)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()