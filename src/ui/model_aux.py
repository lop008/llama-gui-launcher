# -*- coding: utf-8 -*-
"""模型辅助文件、模型信息与 HF 查询 Mixin（从 model_probe.py 拆出）。"""
"""模型目录列表与能力检测：投机解码（MTP/DFlash/n-gram）/ 对话模板 / 视觉投影配对 / 模型信息 / HF 查询。"""

import html
import os
import re
import threading

from collections import Counter
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)
from .. import hf_info
from ..gguf_reader import (classify_gguf, detect_chat_capabilities, detect_chat_features,
                           format_gguf_info, read_gguf_info)
from ..i18n import t
from ..model_scanner import (
    ROLE_DRAFT, ROLE_IMATRIX, ROLE_MMPROJ, ROLE_MODEL, drafts_for, find_mmproj_for, human_size,
    role_label, scan_models, sort_models,
)
from ..spec_decode import (
    SPEC_CLI, SPEC_IDS, ST_NEED_DRAFT, ST_NO, ST_NO_ENGINE, ST_OK, draft_matches_model,
    engine_spec_types, model_spec_support, pick_auto, spec_label, spec_selectable,
)
from .draft_download import DraftDownloadDialog
from .widgets import SpecOrderDialog


CREATE_NO_WINDOW = 0x08000000


class ModelAuxMixin:
    # ---------------------------------------------------------- 辅助文件清单
    def _update_aux_summary(self):
        """模型区下方那行「辅助文件: …（查看）」的文案。"""
        if not hasattr(self, "btn_aux"):
            return
        mm, dr, im = self._aux_summary()
        parts = []
        if mm:
            parts.append(f"{role_label(ROLE_MMPROJ)} {mm}")
        if dr:
            parts.append(f"{role_label(ROLE_DRAFT)} {dr}")
        if im:
            parts.append(f"{role_label(ROLE_IMATRIX)} {im}")
        self.btn_aux.setText(t('辅助文件: 无') if not parts
                             else t('辅助文件: {0}（查看）').format(" · ".join(parts)))

    def _show_aux_files(self):
        """辅助文件清单：类型 / 文件名 / 大小 / 所在目录（给哪个主模型用）。"""
        aux = sorted(getattr(self, "_aux", []) or [], key=lambda a: (a.role, a.dir, a.name))
        if not aux:
            QMessageBox.information(self, t('辅助文件'), t('当前模型目录下没有辅助文件。'))
            return
        by_dir = {}
        for m in getattr(self, "_models", []) or []:
            by_dir.setdefault(m.dir, []).append(m.name)

        dlg = QDialog(self)
        dlg.setWindowTitle(t('辅助文件（{0} 个）').format(len(aux)))
        dlg.resize(1000, 520)
        lay = QVBoxLayout(dlg)
        tip = QLabel(t('这些文件不是独立模型，所以不出现在主模型列表里：'
                       '视觉投影负责看图，投机草稿头用于加速，量化标定文件只在制作量化模型时用。'))
        tip.setWordWrap(True)
        lay.addWidget(tip)

        table = QTableWidget(len(aux), 4)
        table.setHorizontalHeaderLabels(
            [t('类型'), t('文件名'), t('大小'), t('所在目录（对应主模型）')])
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        head = table.horizontalHeader()
        head.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        head.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        table.setColumnWidth(0, 160)
        table.setColumnWidth(2, 90)
        for row, a in enumerate(aux):
            names = by_dir.get(a.dir) or []
            who = "、".join(names[:2]) + ("…" if len(names) > 2 else "") or t('（同目录没有主模型）')
            cells = (role_label(a.role, a.kind), a.name, human_size(a.size),
                     f"{a.dir}  [{who}]" if names else a.dir)
            for col, text in enumerate(cells):
                it = QTableWidgetItem(text)
                it.setData(Qt.ItemDataRole.UserRole, a.path)
                it.setToolTip(a.path)
                table.setItem(row, col, it)
        table.setCurrentCell(0, 0)
        # 必须把表格挂进布局：以前只是创建了 QTableWidget 没 addWidget，
        # 于是这个对话框打开后只有说明文字和两个按钮，明细表整个不见了。
        lay.addWidget(table, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        open_btn = QPushButton(t('打开所在目录'))

        def open_dir():
            it = table.currentItem()
            path = it.data(Qt.ItemDataRole.UserRole) if it is not None else ""
            d = os.path.dirname(str(path or ""))
            if d and os.path.isdir(d):
                os.startfile(d)  # noqa: S606
            else:
                QMessageBox.information(self, t('提示'), t('目录无效'))

        open_btn.clicked.connect(open_dir)
        close_btn = QPushButton(t('关闭'))
        close_btn.clicked.connect(dlg.accept)
        btns.addWidget(open_btn)
        btns.addWidget(close_btn)
        lay.addLayout(btns)
        dlg.exec()

    def _open_draft_downloader(self):
        """「下载草稿」：打开候选对话框（找草稿 → 下到主模型目录 → 自动配对）。"""
        model = self.combo_model.currentData() if hasattr(self, "combo_model") else None
        if not model:
            QMessageBox.information(self, t('提示'), t('请先选择模型'))
            return
        # 严格隔离：对话框打开期间禁用主窗口，彻底避免鼠标/回车穿透到下面的下载页
        self.setEnabled(False)
        try:
            DraftDownloadDialog(self, model).exec()
        finally:
            self.setEnabled(True)

    def _download_spec_draft(self, query=""):
        """兜底路径：切到「模型下载」页并预填关键词（草稿对话框里「在模型下载页找」用的）。

        草稿头基本与主模型同名（官方 GGUF 仓库里的 MTP/、DFLASH/ 目录，或独立的草稿仓库），
        所以用 GGUF 元数据里的基础模型名去搜最准；下载页自己按下载量排序，官方仓库在前。
        """
        model = self.combo_model.currentData() if hasattr(self, "combo_model") else None
        if not model:
            QMessageBox.information(self, t('提示'), t('请先选择模型'))
            return
        if not query:
            try:
                info = read_gguf_info(model) or {}
                query = info.get("base_model_name") or info.get("general.name") or ""
            except Exception:
                query = ""
        if not query:
            query = re.sub(r"\.gguf$", "", os.path.basename(model), flags=re.IGNORECASE)
        tab = getattr(self, "download_tab", None)
        if tab is None:
            return
        tab.edit_name.setText(query)
        tab.edit_kw.setText("GGUF")
        self.tabs.setCurrentWidget(tab)
        self._status_tip(t('已在「模型下载」页按 {0} 预填检索，选带 MTP/DFlash 等目录的仓库').format(query),
                         6000)

    def _load_model_info(self, path):
        def work():
            text = format_gguf_info(path)
            try:
                self.model_info.emit(path, text)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _clear_info(self):
        self._base_info_text = ""
        self.info_view.setHtml(f"<p>{html.escape(t('未选择模型'))}</p>")

    def _refresh_info_view(self):
        """检测结果回来后再补一次：把投机解码/思考能力追加到模型信息底部。"""
        try:
            if hasattr(self, "info_view") and getattr(self, "_base_info_text", ""):
                self.info_view.setHtml(self._build_info_html(self._base_info_text))
        except Exception:
            pass

    def _build_info_html(self, base_text):
        path = self.combo_model.currentData() if hasattr(self, "combo_model") else None
        parts = [f"<pre style='white-space:pre-wrap;font-family:Consolas,monospace;'>"
                 f"{html.escape(base_text or '')}</pre>"]

        caps = (getattr(self, "_chat_caps", None) or {}) if path else {}
        if caps:
            parts.append("<hr><h3>" + html.escape(t('模型能力')) + "</h3><table cellspacing='0' cellpadding='4'>")
            if caps.get("has_template") is True:
                if caps.get("effort"):
                    lv = " / ".join(caps.get("efforts") or [])
                    think = t('思考开关 + 思考强度（{0}）').format(lv)
                elif caps.get("thinking"):
                    think = t('思考开关（不支持档位）')
                else:
                    think = t('无思考能力')
                parts.append(f"<tr><td>{html.escape(t('对话模板'))}</td><td>✔ Jinja</td></tr>")
                parts.append(f"<tr><td>{html.escape(t('思考能力'))}</td><td>{html.escape(think)}</td></tr>")
            elif caps.get("has_template") is False:
                parts.append(f"<tr><td>{html.escape(t('对话模板'))}</td><td>✖ {html.escape(t('无内置模板'))}</td></tr>")
            parts.append("</table>")

        rows = self._spec_rows() if path else []
        if rows:
            parts.append("<hr><h3>" + html.escape(t('投机解码支持')) + "</h3>")
            parts.append("<table cellspacing='0' cellpadding='4' width='100%'>")
            parts.append("<tr><th align='left'>" + html.escape(t('方式')) +
                         "</th><th align='left'>" + html.escape(t('状态')) +
                         "</th><th align='left'>" + html.escape(t('说明')) + "</th></tr>")
            for r in rows:
                state = r.get("state")
                if state == ST_OK and r.get("valid", True):
                    mark, color = "✔", "#2ecc71"
                    reason = r.get("reason") or ""
                elif state == ST_OK and not r.get("valid", True):
                    mark, color = "⚠", "#f39c12"
                    reason = r.get("match_reason") or t('草稿与主模型不匹配')
                elif state == ST_NEED_DRAFT:
                    mark, color = "⚠", "#f39c12"
                    reason = r.get("reason") or ""
                elif state == ST_NO_ENGINE:
                    mark, color = "✖", "#e74c3c"
                    reason = r.get("reason") or ""
                else:
                    mark, color = "—", "#95a5a6"
                    reason = r.get("reason") or ""
                if r.get("draft"):
                    reason += "<br><span style='color:#888;'>" + html.escape(str(r["draft"])) + "</span>"
                parts.append(
                    f"<tr><td>{html.escape(r.get('label') or r.get('id') or '')}</td>"
                    f"<td><span style='color:{color};font-weight:bold;'>{mark}</span></td>"
                    f"<td>{reason}</td></tr>")
            parts.append("</table>")

        # 仓库链接：优先用 GGUF 元数据里的 base_model_url；没有就按模型名给 HF 搜索链接
        repo = ""
        try:
            info = read_gguf_info(path) if path else {}
            repo = (info or {}).get("base_model_url") or (info or {}).get("general.repo_url") or ""
        except Exception:
            repo = ""
        if not repo and path:
            q = re.sub(r"\.gguf$", "", os.path.basename(path), flags=re.IGNORECASE)
            q = re.sub(r"[-_.](Q\d.*|BF16|F16|F32)$", "", q, flags=re.IGNORECASE)
            from urllib.parse import quote
            repo = "https://huggingface.co/models?search=" + quote(q)
        if repo:
            parts.append("<p><a href='{0}'>{1}</a></p>".format(
                html.escape(repo, quote=True), html.escape(t('打开模型主页 / HuggingFace 搜索'))))
        return "".join(parts)

    def _on_model_info(self, path, text):
        """本地 GGUF 信息就绪：先显示，若勾选了「联网查询」再自动补充 HF 信息。"""
        if getattr(self, "_closing", False):
            return
        if path and self.combo_model.currentData() and os.path.abspath(path) != os.path.abspath(self.combo_model.currentData()):
            return
        self._base_info_text = text
        self.info_view.setHtml(self._build_info_html(text))
        if getattr(self, "check_hf_query", None) is not None and self.check_hf_query.isChecked():
            self._query_hf_info()

    def _on_hf_query_toggled(self, checked):
        if self._loading:
            return
        self.cfg.data["hf_query_enabled"] = bool(checked)
        self.cfg.save()
        if checked and self.combo_model.currentData():
            self._query_hf_info()

    def _query_hf_info(self):
        model = self.combo_model.currentData()
        if not model:
            QMessageBox.information(self, t('提示'), t('请先选择模型'))
            return
        # 查询词优先用 GGUF 里的基础模型名（更贴近 HF 仓库名），否则退回文件名去量化后缀
        query = ""
        try:
            info = read_gguf_info(model) or {}
            query = info.get("base_model_name") or info.get("general.name") or ""
        except Exception:
            query = ""
        if not query:
            query = os.path.basename(model)
            if query.lower().endswith(".gguf"):
                query = query[:-5]
        self.statusBar().showMessage(t('正在联网查询 {0} …').format(query), 3000)

        def work():
            text = hf_info.format_info(self._data_dir(), query)
            try:
                self.hf_info_done.emit(text)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _on_hf_info(self, text):
        self.info_view.append("\n\n" + text)
