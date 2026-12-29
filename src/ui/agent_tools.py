# -*- coding: utf-8 -*-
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


class AgentToolsMixin:
    # ------------------------------------------------------ Agent 工具
    def _tool_defs(self):
        """内置工具（应用覆盖/隐藏）+ 用户自定义工具。"""
        if tools_mod is None:
            return []
        cfg = self.cfg.data
        hidden = set(cfg.get("tools_hidden") or [])
        overrides = cfg.get("tools") or {}
        out = []
        for td in tools_mod.ALL:
            if td.get("id") in hidden:
                continue
            d = dict(td)
            ov = overrides.get(td.get("id")) or {}
            for key in ("name", "desc", "category"):
                if ov.get(key):
                    d[key] = ov[key]
            if ov.get("path"):
                d["path"] = ov["path"]
            d["_custom"] = False
            out.append(d)
        for ct in (cfg.get("custom_tools") or []):
            if not isinstance(ct, dict) or not ct.get("id"):
                continue
            d = dict(ct)
            d["_custom"] = True
            d.setdefault("category", "app")
            d.setdefault("desc", "")
            out.append(d)
        return out

    def scan_tools(self):
        defs = self._tool_defs()
        llama_dir = self.edit_dir.text().strip()
        launcher_exe = self.edit_launcher.text().strip()
        overrides = self.cfg.data.get("tools", {})

        def work():
            found = {}
            ready = {}
            for td in defs:
                tid = td.get("id")
                ov = overrides.get(tid) or {}
                if ov.get("path"):
                    found[tid] = ov["path"]
                elif td.get("path"):
                    found[tid] = td["path"]
                elif tools_mod is not None:
                    try:
                        found[tid] = tools_mod.find(td, llama_dir, launcher_exe)
                    except Exception:
                        found[tid] = None
                else:
                    found[tid] = None
                try:
                    ready[tid] = bool(found[tid] and self._is_tool_ready_path(found[tid]))
                except Exception:
                    ready[tid] = False
            self._tools_found = found
            self._tools_ready = ready
            try:
                self.tool_scan_done.emit()
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()
        self.statusBar().showMessage(t('正在检测工具…'), 2000)

    def _is_tool_ready_path(self, path):
        """可启动性检测：文件存在、非空、且扩展名属于可执行/脚本类型。"""
        try:
            if not path or not os.path.isfile(path):
                return False
            if os.path.getsize(path) <= 0:
                return False
            ext = os.path.splitext(str(path))[1].lower()
            return ext in (".exe", ".cmd", ".bat", ".ps1", ".com", "")
        except OSError:
            return False

    def _on_tool_scan_done(self):
        if getattr(self, "_closing", False):
            return
        self._fill_tool_table()
        self._refresh_default_tool_combo()
        n_ready = sum(1 for v in getattr(self, "_tools_ready", {}).values() if v)
        self._status_tip(t('工具检测完成：{0} 个可正常启动').format(n_ready), 3000)
        self._update_agent_ready_ui()

    def _ready_tool_ids(self):
        ids = []
        for td in getattr(self, "_tool_rows", []):
            tid = td.get("id")
            if getattr(self, "_tools_ready", {}).get(tid):
                ids.append(tid)
        return ids

    def _fill_tool_table(self):
        defs = self._tool_defs()
        self._tool_rows = defs
        self.tool_table.setRowCount(len(defs))
        running = bool(getattr(self.server, "running", False))
        for r, tool in enumerate(defs):
            tid = tool.get("id")
            path = self._tools_found.get(tid) or tool.get("path") or ""
            ready = bool(getattr(self, "_tools_ready", {}).get(tid)) or self._is_tool_ready_path(path)
            self._tools_ready[tid] = ready
            name_item = QTableWidgetItem(tool.get("name", tid or ""))
            name_item.setData(Qt.ItemDataRole.UserRole, tid)
            name_item.setToolTip(tool.get("desc", ""))
            cat = t('终端') if tool.get("category") == "terminal" else t('应用')
            type_item = QTableWidgetItem(cat)
            path_item = QTableWidgetItem(path or t('未找到（双击指定路径）'))
            path_item.setToolTip(path or t('未找到，双击行或点「编辑」指定可执行文件'))
            if not path:
                path_item.setForeground(QBrush(QColor("#ff9f6a")))
            elif ready:
                path_item.setForeground(QBrush(QColor("#7ee787")))  # 绿色：已验证可启动
                path_item.setToolTip(t('已通过检测，可正常启动：{0}').format(path))
            desc_item = QTableWidgetItem(tool.get("desc", ""))
            desc_item.setToolTip(tool.get("desc", ""))
            self.tool_table.setItem(r, 0, name_item)
            self.tool_table.setItem(r, 1, type_item)
            self.tool_table.setItem(r, 2, path_item)
            self.tool_table.setItem(r, 3, desc_item)
            if ready:
                for c in range(4):
                    it = self.tool_table.item(r, c)
                    if it is not None:
                        it.setBackground(QBrush(QColor(34, 197, 94, 28)))
            btn = QPushButton(t('打开') if path else t('指定路径'))
            btn.setProperty("variant", "ghost" if path else "primary")
            btn.setFixedWidth(76)
            if path and not running:
                btn.setEnabled(False)
                btn.setToolTip(t('请先启动服务，再打开 Agent 工具自动连接'))
            btn.clicked.connect(lambda _=False, id_=tid: self._tool_open(id_))
            self.tool_table.setCellWidget(r, 4, btn)
        self._preserve_tool_selection()

    def _preserve_tool_selection(self):
        """优先选中默认工具；否则上次选中；再否则第一个可启动工具。"""
        if not self._tool_rows:
            return
        default_id = str(self.cfg.data.get("agent_default_tool") or "").strip()
        last = default_id or getattr(self, "_last_selected_tool", None) or self.cfg.data.get("last_agent_tool", "")
        row = -1
        if last:
            for i, td in enumerate(self._tool_rows):
                if td.get("id") == last:
                    row = i
                    break
        if row < 0 or (default_id and not self._tools_ready.get(self._tool_rows[row].get("id"))):
            for i, td in enumerate(self._tool_rows):
                if self._tools_ready.get(td.get("id")):
                    row = i
                    break
        if row < 0:
            row = 0
        self.tool_table.selectRow(row)
        self.tool_table.setCurrentCell(row, 0)

    def _current_tool(self):
        row = self.tool_table.currentRow()
        if 0 <= row < len(self._tool_rows):
            return self._tool_rows[row]
        return None

    def _on_tool_cell_changed(self, row, _col, _pr, _pc):
        if 0 <= row < len(self._tool_rows):
            self._last_selected_tool = self._tool_rows[row]["id"]
            self.cfg.data["last_agent_tool"] = self._last_selected_tool
        self._update_agent_ready_ui()

    def _tool_table_double(self, index):
        if index.row() < len(self._tool_rows):
            self._tool_open(self._tool_rows[index.row()]["id"])

    def _tool_open(self, tid):
        if tools_mod is None:
            return
        if not getattr(self.server, "running", False):
            QMessageBox.information(self, t('提示'), t('请先启动服务，再打开 Agent 工具（会自动连接本机模型）。'))
            return
        tool = next((td for td in self._tool_rows if td.get("id") == tid), None)
        if tool is None:
            return
        self._last_selected_tool = tid
        self.cfg.data["last_agent_tool"] = tid
        path = self._tools_found.get(tid) or tool.get("path")
        override = self.cfg.data.get("tools", {}).get(tid)
        if override and override.get("path"):
            path = override["path"]
        if not path:
            self._prompt_add_path(tool)
            return
        if not self._is_tool_ready_path(path):
            QMessageBox.warning(self, t('提示'), t('工具文件不存在、为空或不是可执行文件，请重新指定路径：{0}').format(path))
            self._prompt_add_path(tool)
            return
        workdir = self.edit_dir.text().strip() or None
        args = override.get("args", "") if override else tool.get("args", "")
        env, conn_info, extra_args = self._agent_connect(tool, workdir)
        if extra_args:
            args = (args + " " + extra_args).strip()
        ok = tools_mod.launch(path, tool, args, workdir, env)
        if ok:
            msg = t('已打开 {0}').format(tool['name'])
            if conn_info:
                msg += f"　·　{conn_info}"
            self.statusBar().showMessage(msg, 6000)
            self._on_server_log(msg)
        else:
            QMessageBox.warning(self, t('提示'), t('启动失败，请检查路径'))

    def _agent_connect(self, tool, workdir=None):
        """打开 Agent 工具时自动配置其连接当前 llama 服务。
        返回 (env, 连接说明文本, 附加启动参数)；服务未运行返回 (None, '服务未运行，无法自动连接', '')。"""
        if not self.server.running:
            return None, t('服务未运行，无法自动连接'), ""
        s = self._gather_server_cfg()
        scheme = "https" if s.get("ssl_enabled") else "http"
        base = f"{scheme}://{s['host']}:{s['port']}"
        base_v1 = base + "/v1"
        alias = model_alias(self.combo_model.currentData() or "")
        api_key = s.get("api_key", "")
        key = api_key or "llama"
        tid = tool.get("id")
        model_path = self.combo_model.currentData()

        if tid == "opencode" and opencode_launcher is not None:
            cfg = opencode_launcher.build_config(
                s["host"], s["port"], alias, s["ctx"], s["n_predict"], s["api_key"],
                scheme=scheme)
            # 不再写盘：把当前 provider 合并进内存配置，通过环境变量传给本次启动的 opencode。
            # 打开 opencode 时只把 provider 合并进内存配置，不写盘；启动脚本建议走只读的「启动文件修改建议」。
            wd = (str(self.cfg.data.get("opencode_workdir") or "").strip()
                  or workdir or self.edit_dir.text().strip())
            merged = cfg
            if wd:
                p = os.path.join(wd, "opencode.json")
                if os.path.isfile(p):
                    try:
                        with open(p, "r", encoding="utf-8-sig") as f:
                            oc_existing = json.load(f)
                        if agent_support is not None and hasattr(agent_support, "merge_opencode_config"):
                            merged = agent_support.merge_opencode_config(oc_existing, cfg)
                    except Exception:
                        merged = cfg
            env = {"OPENCODE_CONFIG_CONTENT": json.dumps(merged, ensure_ascii=False)}
            return env, t('已通过临时配置连接 opencode {0}（模型 {1}，不改写本地文件）').format(base_v1, alias), ""
        if tid == "claude":
            return None, t('Claude Code 未自动连接（llama.cpp 的 Anthropic 接口兼容性有限），如需连接请手动配置 ANTHROPIC_BASE_URL'), ""
        if tid in ("codex", "aichat"):
            return {"OPENAI_BASE_URL": base_v1, "OPENAI_API_KEY": key,
                    "OPENAI_MODEL": alias}, t('已连接 {0}（OpenAI 接口，模型 {1}）').format(base_v1, alias), ""

        try:
            text = t('模型: {0}\nAPI: {1}\n').format(alias, base_v1)
            if model_path:
                text += t('文件: {0}\n').format(model_path)
            QApplication.clipboard().setText(text)
            return None, t('已复制连接信息到剪贴板（{0}，模型 {1}）').format(base_v1, alias), ""
        except Exception:
            return None, t('服务地址 {0}（模型 {1}）').format(base_v1, alias), ""

    def open_selected_agent_tool(self):
        """打开默认 Agent 工具（页面里设置的默认值优先），否则打开当前选中工具。"""
        if not getattr(self.server, "running", False):
            QMessageBox.information(self, t('提示'), t('请先启动服务，再打开 Agent 工具（会自动连接本机模型）。'))
            return
        if not self._tool_rows:
            QMessageBox.information(self, t('提示'), t('Agent 工具列表为空'))
            return
        tid = str(self.cfg.data.get("agent_default_tool") or "").strip()
        tool = next((td for td in self._tool_rows if td.get("id") == tid), None) if tid else None
        if tool is None:
            row = self.tool_table.currentRow()
            if row < 0 or row >= len(self._tool_rows):
                row = 0
            tool = self._tool_rows[row]
        self._tool_open(tool["id"])

    def _prompt_add_path(self, tool):
        ret = QMessageBox.question(
            self, t('未找到'), t('未找到「{0}」，是否手动指定可执行文件路径？').format(tool.get('name', tool.get('id'))),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        start = os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, t('选择 {0} 可执行文件').format(tool.get('name')), start,
            t('可执行文件 (*.exe *.cmd *.bat *.ps1);;所有文件 (*.*)'))
        if not path:
            return
        if tool.get("_custom"):
            for ct in (self.cfg.data.get("custom_tools") or []):
                if ct.get("id") == tool.get("id"):
                    ct["path"] = path
        else:
            self.cfg.data.setdefault("tools", {})[tool["id"]] = {
                "path": path, "args": tool.get("args", "")}
        self.cfg.save()
        self.scan_tools()

    # ------------------------------------------------------ 添加 / 编辑 / 删除
    def _add_agent_tool(self):
        dlg = AgentEditDialog(self, {})
        if dlg.exec() != AgentEditDialog.DialogCode.Accepted:
            return
        data = dlg.values()
        data["id"] = "custom-" + uuid.uuid4().hex[:10]
        data["_custom"] = True
        self.cfg.data.setdefault("custom_tools", []).append(data)
        self.cfg.save()
        self._status_tip(t('已添加 Agent 工具：{0}').format(data.get('name')), 4000)
        self.scan_tools()

    def _edit_agent_tool(self):
        tool = self._current_tool()
        if not tool:
            QMessageBox.information(self, t('提示'), t('请先选中一个工具。'))
            return
        tid = tool.get("id")
        data = dict(tool)
        data["_edit"] = True
        dlg = AgentEditDialog(self, data)
        if dlg.exec() != AgentEditDialog.DialogCode.Accepted:
            return
        vals = dlg.values()
        if tool.get("_custom"):
            for ct in (self.cfg.data.get("custom_tools") or []):
                if ct.get("id") == tid:
                    ct.update(vals)
        else:
            ov = self.cfg.data.setdefault("tools", {}).setdefault(tid, {})
            ov.update(vals)
        self.cfg.save()
        self._status_tip(t('已更新 Agent 工具：{0}').format(vals.get('name')), 4000)
        self.scan_tools()

    def _delete_agent_tool(self):
        tool = self._current_tool()
        if not tool:
            QMessageBox.information(self, t('提示'), t('请先选中一个工具。'))
            return
        name = tool.get("name", tool.get("id"))
        ret = QMessageBox.question(
            self, t('删除 Agent 工具'),
            t('确定从列表中删除「{0}」吗？\n（不会删除磁盘上的程序文件）').format(name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        tid = tool.get("id")
        if tool.get("_custom"):
            self.cfg.data["custom_tools"] = [
                ct for ct in (self.cfg.data.get("custom_tools") or [])
                if ct.get("id") != tid]
        else:
            hidden = list(self.cfg.data.get("tools_hidden") or [])
            if tid not in hidden:
                hidden.append(tid)
            self.cfg.data["tools_hidden"] = hidden
        self.cfg.save()
        self._status_tip(t('已删除 Agent 工具：{0}').format(name), 4000)
        self.scan_tools()

    def _auto_describe_tools(self):
        """从可执行文件的版本信息自动更新描述。"""
        if tools_mod is None:
            return
        updated = 0
        for tool in self._tool_defs():
            tid = tool.get("id")
            path = self._tools_found.get(tid) or tool.get("path")
            if not path:
                continue
            desc = tools_mod.describe_executable(path)
            if not desc or desc == tool.get("desc"):
                continue
            if tool.get("_custom"):
                for ct in (self.cfg.data.get("custom_tools") or []):
                    if ct.get("id") == tid:
                        ct["desc"] = desc
                        updated += 1
            else:
                ov = self.cfg.data.setdefault("tools", {}).setdefault(tid, {})
                ov["desc"] = desc
                updated += 1
        self.cfg.save()
        self._fill_tool_table()
        self._status_tip(t('已自动更新 {0} 个工具描述').format(updated), 5000)

    # ================================================== v0.8.0 AI 对话 / 启动文件修改建议
    def _refresh_default_tool_combo(self):
        combo = getattr(self, "combo_default_agent_tool", None)
        if combo is None:
            return
        cur = str(self.cfg.data.get("agent_default_tool") or "").strip()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(t('（按当前选中）'), "")
        for td in self._tool_rows:
            combo.addItem(td.get("name", td.get("id")), td.get("id"))
        idx = combo.findData(cur)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        combo.blockSignals(False)
        if hasattr(self, "btn_agent"):
            default_name = combo.currentText() if combo.currentIndex() > 0 else t('当前高亮工具')
            self.btn_agent.setToolTip(t('打开 Agent 工具（默认：{0}）').format(default_name))

    def _on_default_agent_tool_changed(self, _idx=0):
        combo = getattr(self, "combo_default_agent_tool", None)
        if combo is None:
            return
        tid = combo.currentData() or ""
        self.cfg.data["agent_default_tool"] = tid
        try:
            self.cfg.save()
        except Exception:
            pass
        name = combo.currentText() or t('当前高亮工具')
        if tid:
            self._select_tool_by_id(tid)
        self._update_agent_ready_ui()
        self._status_tip(t('已设为底部按钮默认打开的 Agent 工具：{0}').format(name), 4000)
        if hasattr(self, "btn_agent"):
            self.btn_agent.setToolTip(t('打开 Agent 工具（默认：{0}）').format(name))

    def _select_tool_by_id(self, tid):
        if not tid:
            return False
        for i, td in enumerate(self._tool_rows):
            if td.get("id") == tid:
                self.tool_table.selectRow(i)
                self.tool_table.setCurrentCell(i, 0)
                return True
        return False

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
