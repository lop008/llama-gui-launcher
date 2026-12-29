# -*- coding: utf-8 -*-
"""Agent 工具就绪状态、快捷启动与对话入口（从 agent_tools.py 拆出）。"""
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



class AgentToolActionsMixin:
    def _update_agent_ready_ui(self, running=None):
        """刷新左侧：可启动工具数、高亮行、立即打开按钮、表格内打开按钮可用性。"""
        if not hasattr(self, "btn_agent_open_ready"):
            return
        if running is None:
            running = bool(getattr(self.server, "running", False))
        running = bool(running)
        # 表格行内按钮：路径存在但服务未启动时禁用；未找到路径仍允许“指定路径”
        for r, td in enumerate(getattr(self, "_tool_rows", [])):
            w = self.tool_table.cellWidget(r, 4)
            if w is None:
                continue
            tid = td.get("id")
            path = self._tools_found.get(tid) or td.get("path") or ""
            w.setEnabled(bool(path and running) or not path)
            if path and not running:
                w.setToolTip(t('请先启动服务，再打开 Agent 工具自动连接'))
        ready = self._ready_tool_ids()
        if ready:
            self.label_agent_ready.setText(
                t('检测到 {0} 个可正常启动的工具：{1}').format(
                    len(ready), "、".join(
                        next((x.get("name", x) for x in self._tool_rows if x.get("id") == i), i)
                        for i in ready[:3]) + ("…" if len(ready) > 3 else "")))
            # 优先当前选中 / 默认工具，否则第一个可启动工具
            cur = self._current_tool()
            pick = None
            if cur is not None and self._tools_ready.get(cur.get("id")):
                pick = cur
            if pick is None:
                did = str(self.cfg.data.get("agent_default_tool") or "").strip()
                pick = next((x for x in self._tool_rows
                             if x.get("id") == did and self._tools_ready.get(x.get("id"))), None)
            if pick is None:
                pick = next(x for x in self._tool_rows if self._tools_ready.get(x.get("id")))
            self.btn_agent_open_ready.setText(t('立即打开「{0}」').format(pick.get("name", pick.get("id"))))
            self.btn_agent_open_ready.setEnabled(running)
            self.btn_agent_open_ready.setToolTip(
                t('打开已通过检测的 Agent 工具：{0}').format(pick.get("name", pick.get("id")))
                if running else t('请先启动服务，再打开 Agent 工具'))
            self._ready_pick_id = pick.get("id")
        else:
            self.label_agent_ready.setText(t('未检测到可正常启动的工具，请先指定可执行文件路径。'))
            self.btn_agent_open_ready.setText(t('立即打开'))
            self.btn_agent_open_ready.setEnabled(False)
            self.btn_agent_open_ready.setToolTip(t('没有可正常启动的 Agent 工具'))
            self._ready_pick_id = None

    def _open_ready_agent_tool(self):
        if not getattr(self.server, "running", False):
            QMessageBox.information(self, t('提示'), t('请先启动服务，再打开 Agent 工具（会自动连接本机模型）。'))
            return
        cur = self._current_tool()
        tid = None
        if cur is not None and self._tools_ready.get(cur.get("id")):
            tid = cur.get("id")
        if not tid:
            tid = getattr(self, "_ready_pick_id", None)
        if not tid:
            ready = self._ready_tool_ids()
            tid = ready[0] if ready else None
        if tid:
            self._tool_open(tid)
        else:
            QMessageBox.information(self, t('提示'), t('没有检测到可正常启动的 Agent 工具，请先指定路径。'))

    def _sync_agent_running(self, running):
        """服务启停联动：所有 v0.8.0 Agent 能力只在服务运行后可执行。"""
        running = bool(running)
        for name in ("btn_agent_mini", "btn_agent_suggest", "btn_agent_upgrade",
                     "btn_agent_validate", "btn_validate_bat", "btn_agent",
                     "act_validate_bat", "act_open_agent"):
            w = getattr(self, name, None)
            if w is not None:
                w.setEnabled(running)
        if running:
            self.btn_agent_mini.setToolTip(t('打开/隐藏 AI 对话小窗（已连接本机服务）'))
            self.btn_validate_bat.setToolTip(
                t('隐藏主窗体运行：先自主分析，再由本机模型做 AI 分析，最后打开启动文件校验报告'))
        else:
            self.btn_agent_mini.setToolTip(t('打开/隐藏 AI 对话小窗（请先启动服务）'))
            if self._agent_chat_dialog is not None:
                self._agent_chat_dialog.set_endpoint(None)
                self._agent_chat_dialog.hide()
            ed = getattr(self, "_agent_suggest_dialog", None)
            if ed is not None and ed.isVisible() and not getattr(ed, "_busy", False):
                ed.hide()
            if hasattr(self, "btn_agent_mini"):
                self.btn_agent_mini.setChecked(False)
        self._update_agent_ready_ui(running)

    def _ensure_agent_chat_dialog(self):
        if self._agent_chat_dialog is None:
            self._agent_chat_dialog = AgentChatDialog(self)
            self._agent_chat_dialog.on_hidden = lambda: self.btn_agent_mini.setChecked(False)
        return self._agent_chat_dialog

    def _toggle_agent_mini(self, _checked=False):
        """右上角小工具按键：点击打开，再点击隐藏。"""
        if not getattr(self.server, "running", False):
            self.btn_agent_mini.setChecked(False)
            self._status_tip(t('请先启动服务，再使用 AI 对话'), 3000)
            return
        dlg = self._ensure_agent_chat_dialog()
        if dlg.isVisible():
            dlg.hide()
            self.btn_agent_mini.setChecked(False)
            return
        dlg.set_endpoint(agent_support_endpoint(self))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        self.btn_agent_mini.setChecked(True)

    def _agent_tools_info(self):
        info = []
        for td in getattr(self, "_tool_rows", []):
            tid = td.get("id")
            info.append({
                "id": tid,
                "name": td.get("name", tid),
                "category": td.get("category", "app"),
                "path": self._tools_found.get(tid) or td.get("path") or "",
                "ready": bool(self._tools_ready.get(tid)),
            })
        return info

    def _open_startup_suggestions(self):
        """打开启动文件修改建议窗口：只选启动脚本并生成只读建议，不改写文件。"""
        if not getattr(self.server, "running", False):
            QMessageBox.information(self, t('提示'), t('请先启动服务，再查看启动文件修改建议。'))
            return
        if agent_support is None:
            QMessageBox.warning(self, t('提示'), t('Agent 支持模块不可用'))
            return
        if self._task_dialog is not None:
            try:
                self._task_dialog.close()
            except Exception:
                pass
        if not getattr(self, "_agent_suggest_dialog", None) is None and self._agent_suggest_dialog.isVisible():
            self._agent_suggest_dialog.raise_()
            self._agent_suggest_dialog.activateWindow()
            return
        dlg = AgentFileSuggestDialog(self)
        self._agent_suggest_dialog = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    # ------------------------------------------------ 系统自定义升级（模型调优）
