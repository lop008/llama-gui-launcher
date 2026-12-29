# -*- coding: utf-8 -*-
"""Agent 工作区：系统自定义升级与启动文件校验（从 agent_tools.py 拆出）。"""
"""Agent 工具页：本机工具扫描、表格渲染、添加/编辑/删除、自动描述。"""
import json
import os
import threading
import time
import uuid

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor
from PyQt6.QtWidgets import (
    QApplication, QFileDialog, QMessageBox, QPushButton, QTableWidgetItem,
)
from ..cmd_builder import model_alias
from ..i18n import t
from .agent_dialogs import (AgentChatDialog, AgentFileSuggestDialog, AgentProgressDialog,
                            agent_support_endpoint)
from .agent_edit import AgentEditDialog

try:
    from .. import tools as tools_mod
    from .. import opencode_launcher
    from .. import agent_support
    from .. import launch_advisor as advisor
except Exception:
    tools_mod = None
    opencode_launcher = None
    agent_support = None
    advisor = None



class AgentWorkspaceMixin:
    def _system_custom_upgrade(self):
        if self._task_running:
            return
        if self._task_dialog is not None:
            try:
                self._task_dialog.close()
            except Exception:
                pass
        if not getattr(self.server, "running", False):
            QMessageBox.information(self, t('提示'), t('请先启动服务，再使用系统自定义升级。'))
            return
        ep = agent_support_endpoint(self)
        if not ep or agent_support is None or advisor is None:
            QMessageBox.information(self, t('提示'), t('本机服务端点不可用，无法调用模型分析。'))
            return
        base_url, api_key, model_id = ep
        try:
            cur_cfg = self._gather_server_cfg()
        except Exception:
            cur_cfg = dict(self.cfg.data.get("server") or {})
        cur_keys = {k: cur_cfg.get(k) for k in agent_support.UPGRADE_KEYS if k in cur_cfg}
        model_path = self.combo_model.currentData() or ""
        llama_dir = self.edit_dir.text().strip()
        exe = self._launcher_exe()
        gpu_ctx = advisor.context_from_window(self)

        self._task_running = True
        self.hide()
        dlg = AgentProgressDialog(self, t('系统自定义升级'), t('正在读取本机配置与模型元数据…'))
        self._task_dialog = dlg

        def work():
            steps = []
            try:
                machine = advisor.machine_profile(
                    gpus=gpu_ctx.get("gpus"), vram_total_mb=advisor.probe_vram_mb(),
                    model_dir=llama_dir)
                model = advisor.model_profile(model_path)
                dlg.emit_step(t('正在分析本机硬件与模型资源…'))
                def _fmt_spec(spec):
                    typ = spec[0]
                    if typ in ("int", "float"):
                        return [spec[1], spec[2]]
                    if typ == "choice":
                        return list(spec[1])
                    if typ == "bool":
                        return "true/false"
                    if typ == "ngl":
                        return "'all' 或 0~模型层数"
                    return ""
                context = {
                    "任务": t('分析当前 llama-server 配置并给出更合理的修改建议'),
                    "本机": {
                        "CPU": machine.get("cpu") or "",
                        "逻辑核心": machine.get("cores_logical"),
                        "内存总量_GiB": round(float(machine.get("ram_total_gb") or 0), 1),
                        "内存可用_GiB": round(float(machine.get("ram_avail_gb") or 0), 1),
                        "显存总量_GiB": round(float(machine.get("vram_total_gb") or 0), 1),
                        "GPU": machine.get("gpus") or [],
                    },
                    "模型": {
                        "文件": os.path.basename(str(model.get("path") or "")),
                        "体积_GiB": round(float(model.get("size_bytes") or 0) / 2 ** 30, 2),
                        "架构": model.get("arch") or "",
                        "层数": model.get("layers") or 0,
                        "训练上下文上限": model.get("ctx_train") or 0,
                        "KV头": model.get("head_kv") or 0,
                        "专家数": model.get("experts") or 0,
                        "量化": model.get("quant") or "",
                    },
                    "当前配置": cur_keys,
                    "allowed_keys": {k: _fmt_spec(v) for k, v in agent_support.UPGRADE_KEYS.items()},
                    "约束": t('不得修改 host/port/api_key/extra_args/chat_template；'
                             'ctx 不超过模型训练上限；ubatch 不大于 batch；'
                             '修改必须符合本机显存与内存；无把握就返回空 changes。'),
                }
                dlg.emit_step(t('正在把本机配置交给大模型分析…'))
                text, err = agent_support.request_chat(
                    base_url, agent_support.upgrade_messages(context),
                    api_key=api_key, model_id=model_id, timeout=120,
                    max_tokens=700, temperature=0.2)
                fallback = False
                reasons, model_problems = {}, []
                if not err:
                    try:
                        patch, reasons, model_problems = agent_support.parse_llm_patch(text)
                    except Exception as exc:
                        err = t('模型输出不是合法 JSON：{0}').format(exc)
                        patch = {}
                else:
                    patch = {}
                if err:
                    msg = t('模型分析失败：{0}；改用本地安全规则兜底').format(err)
                    steps.append(msg)
                    dlg.emit_step(msg)
                    patch = agent_support.deterministic_patch(cur_keys, model, machine)
                    fallback = True
                res = agent_support.validate_upgrade_patch(patch, cur_keys, model, machine)
                applied, rejected = res.get("applied") or {}, res.get("rejected") or []
                if not applied and fallback:
                    msg = t('本地规则也未找到需要调整的参数')
                    steps.append(msg)
                    dlg.emit_step(msg)
                # 把校验拦截项与改动整理成进度日志
                old = res.get("old") or {}
                applied_lines = []
                for k, v in applied.items():
                    ov = old.get(k, cur_keys.get(k))
                    why = ""
                    if isinstance(reasons, dict) and reasons.get(k):
                        why = " —— " + str(reasons.get(k))
                    line = t('已应用 {0}: {1} → {2}{3}').format(k, ov, v, why)
                    applied_lines.append(line)
                    dlg.emit_step(line)
                for r in rejected:
                    line = t('已拦截不合规项 {0}={1}：{2}').format(
                        r.get("key"), r.get("value"), r.get("reason"))
                    steps.append(line)
                    dlg.emit_step(line)
                problems = []
                if isinstance(model_problems, list):
                    problems = [str(x) for x in model_problems if str(x).strip()]
                for p in problems:
                    line = t('已识别并处理：{0}').format(p)
                    steps.append(line)
                    dlg.emit_step(line)
                if applied:
                    summary = t('系统自定义升级完成：应用 {0} 项调整（重启服务后生效）').format(len(applied))
                elif rejected:
                    summary = t('系统自定义升级完成：没有应用改动（已拦截 {0} 项不合规建议）').format(len(rejected))
                else:
                    summary = t('系统自定义升级完成：当前配置已较合理，无需修改')
                dlg.emit_step(t('正在校验并写入配置…'))
                result = {"applied": applied, "rejected": rejected, "old": old,
                          "reasons": reasons if isinstance(reasons, dict) else {},
                          "problems": problems, "steps": steps,
                          "fallback": fallback, "summary": summary}
                dlg.finish(result, summary)
            except Exception as exc:
                result = {"error": str(exc), "applied": {}, "rejected": [],
                          "summary": t('系统自定义升级失败：{0}').format(exc)}
                dlg.finish(result, result["summary"])

        dlg.done_signal.connect(lambda payload, d=dlg: self._finish_system_upgrade(d, payload))
        dlg.finished.connect(lambda _code=0, d=dlg: self._clear_task_dialog(d))
        self._task_dlg_thread = threading.Thread(target=work, daemon=True)
        self._task_dlg_thread.start()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _clear_task_dialog(self, dlg):
        if getattr(self, "_task_dialog", None) is dlg:
            self._task_dialog = None
        self._task_running = False

    def _finish_system_upgrade(self, dlg, payload):
        self._task_running = False
        res = (payload or {}).get("result") or {}
        if not getattr(self, "_closing", False):
            self.show()
            self.raise_()
        if res.get("error"):
            dlg.append_log(t('失败：{0}').format(res.get("error")))
            self._status_tip(t('系统自定义升级失败：{0}').format(res.get("error")), 6000)
            return
        applied = res.get("applied") or {}
        summary = res.get("summary") or t('系统自定义升级完成')
        if applied:
            try:
                srv = self.cfg.data.setdefault("server", {})
                srv.update(applied)
                self._apply_config()
                self.save_config()
                self.update_preview()
            except Exception as exc:
                dlg.append_log(t('写入配置失败：{0}').format(exc))
                self._status_tip(t('写入配置失败：{0}').format(exc), 6000)
                return
            self._log_file(t('系统自定义升级：{0}').format(
                ", ".join(f"{k}={v}" for k, v in applied.items())))
        self.statusBar().showMessage(summary, 7000)
        dlg.append_log("")
        dlg.append_log(t('已完成：') + summary)
        if applied:
            dlg.append_log(t('已应用 {0} 项，重启服务后生效；原配置已备份在 config.json。').format(len(applied)))

    # ------------------------------------------------ AI 分析启动文件（隐藏主窗）
    def _run_agent_validation(self, path):
        if getattr(self, "_task_running", False):
            return
        if self._task_dialog is not None:
            try:
                self._task_dialog.close()
            except Exception:
                pass
        if not getattr(self.server, "running", False):
            QMessageBox.information(self, t('提示'), t('请先启动服务，再校验启动文件（AI 分析需要本机模型）。'))
            return
        from .. import bat_validator as bv
        ep = agent_support_endpoint(self)
        ctx = advisor.context_from_window(self) if advisor is not None else {}
        self._task_running = True
        self.hide()
        dlg = AgentProgressDialog(self, t('AI 分析启动文件'), t('正在读取并自主分析启动文件…'))
        self._task_dialog = dlg

        def work():
            try:
                with open(path, "rb") as f:
                    raw = f.read()
                base_items = bv.validate_script(raw, path)
                dlg.emit_step(t('自主分析完成：基础检查 {0} 项').format(len(base_items)))
                text, _enc = bv._decode_bytes(raw)
                if text is None:
                    text = ""
                try:
                    adv_items, adv_info = advisor.build_report(path, text, ctx)
                except Exception as exc:
                    adv_items = [(t('合理性体检'), "warn", t('体检未完成：{0}').format(exc))]
                    adv_info = {}
                dlg.emit_step(t('自主分析完成：合理性体检 {0} 项').format(len(adv_items)))
                ai_text, ai_err = "", ""
                if not ep:
                    ai_err = t('本机服务端点不可用')
                else:
                    try:
                        payload = advisor.build_payload(
                            path, adv_info.get("machine"), adv_info.get("model"),
                            adv_info.get("params"), adv_items)
                        # 进程 running 只代表已启动；模型加载期间 /health 还是 503，
                        # 此时直接请求会失败并显示“AI 分析未完成”。先等模型真正就绪。
                        dlg.emit_step(t('等待模型加载完成（模型就绪后会自动开始 AI 分析）…'))
                        ready, _waited = agent_support.wait_for_health(
                            ep[0], timeout=240,
                            on_wait=lambda sec: dlg.emit_step(
                                t('模型仍在加载（已等待 {0} 秒）…').format(sec)))
                        if not ready:
                            ai_err = t('模型加载超时，未能开始 AI 分析（自主分析结果仍然有效）')
                        else:
                            dlg.emit_step(t('模型已就绪，正在生成 AI 分析报告…'))
                            dlg.emit_step(t('正在进行 AI 分析（本机模型可能耗时几十秒）…'))
                            ai_text, ai_err = advisor.request_ai_report(
                                ep[0], payload, api_key=ep[1], model_id=ep[2],
                                timeout=240, max_tokens=4096)
                    except Exception as exc:
                        ai_err = str(exc)
                if ai_text:
                    dlg.emit_step(t('AI 分析完成'))
                    note = t('自主分析 + AI 分析（{0}）').format(os.path.basename(path))
                    summary = t('校验完成：自主分析 + AI 分析报告已生成')
                else:
                    dlg.emit_step(t('AI 分析未完成：{0}（自主分析结果仍然有效）').format(ai_err))
                    note = t('自主分析完成，AI 分析未完成（{0}）').format(os.path.basename(path))
                    summary = t('校验完成：已生成自主分析报告（AI 分析失败）')
                result = {"path": path, "raw_bytes": raw, "base_items": base_items,
                          "adv_items": adv_items, "adv_info": adv_info,
                          "ai_text": ai_text, "ai_err": ai_err,
                          "note": note, "summary": summary}
                dlg.finish(result, summary)
            except Exception as exc:
                result = {"error": str(exc),
                          "summary": t('校验失败：{0}').format(exc)}
                dlg.finish(result, result["summary"])

        dlg.done_signal.connect(lambda payload, d=dlg: self._finish_agent_validation(d, payload))
        dlg.finished.connect(lambda _code=0, d=dlg: self._clear_task_dialog(d))
        self._task_val_thread = threading.Thread(target=work, daemon=True)
        self._task_val_thread.start()
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _finish_agent_validation(self, dlg, payload):
        self._task_running = False
        res = (payload or {}).get("result") or {}
        if not getattr(self, "_closing", False):
            self.show()
            self.raise_()
        if res.get("error"):
            dlg.append_log(t('失败：{0}').format(res.get("error")))
            self._status_tip(t('启动文件校验失败：{0}').format(res.get("error")), 6000)
            QMessageBox.warning(self, t('错误'), t('启动文件校验失败：{0}').format(res.get("error")))
            return
        from .ai_analysis_dialog import AIAnalysisDialog
        # 先关掉置顶进度小窗，再打开 AI 优先的新报告窗口（旧双列表格不再自动弹出）
        try:
            dlg.append_log(t('已打开启动文件校验报告窗口。'))
            dlg.accept()
        except Exception:
            pass
        try:
            if self._validate_dialog is not None:
                self._validate_dialog.close()
        except Exception:
            pass
        rep = AIAnalysisDialog(self, result=res, revalidate_callback=self._run_agent_validation)
        self._validate_dialog = rep
        rep.show()
        rep.raise_()
        rep.activateWindow()
        self._sync_agent_running(bool(getattr(self.server, "running", False)))
        self.statusBar().showMessage(res.get("summary") or t('启动文件校验完成'), 6000)
        self._log_file(t('启动文件校验：{0}').format(res.get("summary") or ""))
