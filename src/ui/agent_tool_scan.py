# -*- coding: utf-8 -*-
"""Agent 工具扫描、表格与增删改（从 agent_tools.py 拆出）。"""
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



class AgentToolScanMixin:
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
