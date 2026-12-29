# -*- coding: utf-8 -*-
"""v0.8.0 重新设计的「AI 分析启动文件」结果窗口。

设计目标：
- AI 分析结果是主角：顶部结论徽标 + 按【结论/参数详解/发现的问题/修改建议/不确定项】分块排版。
- 合理性体检（自主分析）合并在同一窗口底部，用可拖动分隔条与报告同屏展示；
  不再显示无必要的逐行解析表格，也不再弹出第二个传统窗口。
- 底部保留两个窗口的必要操作：重新校验（整份文件重新走自主 + AI 分析）、
  复制报告、重新/重试 AI 分析、关闭。
- 模型仍在加载导致 AI 未完成时，给出明确错误卡片和显眼的「重试 AI 分析」按钮；重试会先等待
  /health 就绪再请求，不再直接失败。
"""
import html
import os
import re
import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QHBoxLayout, QHeaderView, QLabel,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser,
    QVBoxLayout, QWidget,
)

from ..i18n import t
from .. import agent_support


_SECTION_COLORS = {
    "结论": "#d29922",
    "参数详解": "#79c0ff",
    "发现的问题": "#ff7f6a",
    "修改建议": "#7ee787",
    "不确定项": "#bc8cff",
}
_VERDICT_STYLE = {
    "可行": ("#3fb950", "rgba(63,185,80,0.16)"),
    "可行但有风险": ("#d29922", "rgba(210,153,34,0.16)"),
    "不可行": ("#f85149", "rgba(248,81,73,0.16)"),
}
_STATUS_ICON = {"ok": "✔", "warn": "⚠", "fail": "✘"}


def extract_verdict(text):
    """从固定格式报告里提取【结论】首行结论；返回 可行 / 可行但有风险 / 不可行 / ''。"""
    s = str(text or "")
    m = re.search(r"【结论】\s*([^\n]+)", s)
    line = (m.group(1) if m else s).strip()
    if "不可行" in line:
        return "不可行"
    if "可行但有风险" in line:
        return "可行但有风险"
    if "可行" in line:
        return "可行"
    return ""


def build_report_html(text):
    """把固定五段格式的 AI 报告渲染为分块 HTML（QTextBrowser 可直接显示）。"""
    raw = str(text or "").strip()
    if not raw:
        return ""
    pat = re.compile(r"【(结论|参数详解|发现的问题|修改建议|不确定项)】")
    matches = list(pat.finditer(raw))
    blocks = []
    if not matches:
        blocks.append(("AI 分析", raw))
    else:
        if matches[0].start() > 0 and raw[:matches[0].start()].strip():
            blocks.append(("AI 分析", raw[:matches[0].start()].strip()))
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
            blocks.append((m.group(1), raw[m.end():end].strip()))
    out = []
    for name, body in blocks:
        color = _SECTION_COLORS.get(name, "#79c0ff")
        body_html = html.escape(body).replace("\n\n", "\n").replace("\n", "<br/>")
        out.append(
            f"<div style='margin:0 0 12px 0; padding:10px 14px; "
            f"background-color:#161b22; border:1px solid #30363d; "
            f"border-left:4px solid {color};'>"
            f"<div style='color:{color}; font-size:14px; font-weight:700; margin-bottom:4px;'>【{name}】</div>"
            f"<div style='color:#e6edf3; font-size:14px; line-height:165%;'>{body_html}</div>"
            f"</div>")
    return ("<html><body style='background-color:#0d1117; color:#e6edf3; margin:0;'>"
            + "".join(out) + "</body></html>")


def merged_checks(base_items, adv_items):
    """基础检查 + 体检项（同名以体检项为准，体检项说明更具体）。"""
    merged = [(n, s, d) for n, s, d in (base_items or [])]
    names = {n for n, _s, _d in merged}
    for n, s, d in (adv_items or []):
        if n in names:
            merged = [(n2, s2, d2) if n2 != n else (n, s, d) for n2, s2, d2 in merged]
        else:
            merged.append((n, s, d))
            names.add(n)
    return merged


def _merged_counts(base_items, adv_items):
    """与 ValidateBatDialog 同口径：基础检查 + 体检项按名称合并后统计。"""
    rows = merged_checks(base_items, adv_items)
    ok = sum(1 for _n, st, _d in rows if st == "ok")
    return ok, len(rows) - ok


class AIAnalysisDialog(QDialog):
    """AI 分析报告 + 合理性体检合并窗口（单窗口，无逐行解析）。"""

    retry_done = pyqtSignal(str, str)

    def __init__(self, parent=None, result=None, revalidate_callback=None):
        super().__init__(parent)
        self.setWindowTitle(t('AI 分析报告'))
        self.resize(1040, 860)
        self.setMinimumSize(860, 680)
        self.result_data = dict(result or {})
        self.revalidate_callback = revalidate_callback
        self._busy = False
        self._worker = None

        self._base_checks = list(self.result_data.get("base_items") or [])
        self._adv_items = list(self.result_data.get("adv_items") or [])
        self._adv_info = dict(self.result_data.get("adv_info") or {})

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(10)

        # ---------- 头部：标题 + 结论徽标 ----------
        head = QHBoxLayout()
        head.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(2)
        title = QLabel(t('AI 分析报告'))
        title.setStyleSheet("font-size: 20px; font-weight: 700; color: #e6edf3;")
        left.addWidget(title)
        path = str(self.result_data.get("path") or "")
        self.label_file = QLabel(t('启动文件：{0}').format(os.path.basename(path) or path))
        self.label_file.setObjectName("Muted")
        self.label_file.setToolTip(path)
        self.label_file.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        left.addWidget(self.label_file)
        head.addLayout(left, 1)
        self.badge = QLabel("")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setMinimumWidth(128)
        self.badge.setStyleSheet("padding: 5px 12px; border-radius: 10px; font-weight: 700;")
        head.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)

        # ---------- 状态行 ----------
        self.label_status = QLabel("")
        self.label_status.setObjectName("Muted")
        self.label_status.setWordWrap(True)
        root.addWidget(self.label_status)

        # ---------- 可拖动上下分区：上 AI 报告 / 下 合理性体检 ----------
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)

        self.report_view = QTextBrowser()
        self.report_view.setOpenExternalLinks(False)
        self.report_view.setStyleSheet(
            "QTextBrowser { background-color: #0d1117; border: 1px solid #30363d; border-radius: 6px; }")
        self.ai_view = self.report_view          # 兼容旧属性名
        splitter.addWidget(self.report_view)

        checks_wrap = QWidget()
        checks_lay = QVBoxLayout(checks_wrap)
        checks_lay.setContentsMargins(0, 2, 0, 0)
        checks_lay.setSpacing(5)
        self.label_checks = QLabel(t('合理性体检'))
        self.label_checks.setStyleSheet("font-size: 14px; font-weight: 700; color: #d29922;")
        checks_lay.addWidget(self.label_checks)

        self.table_checks = QTableWidget(0, 2)
        self.table_checks.setHorizontalHeaderLabels([t('检查项'), t('说明与建议')])
        th = self.table_checks.horizontalHeader()
        th.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        th.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_checks.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_checks.setWordWrap(True)
        self.table_checks.verticalHeader().setVisible(False)
        self.table_checks.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_checks.setStyleSheet(
            "QTableWidget { background-color: #0d1117; border: 1px solid #30363d; border-radius: 6px; }")
        checks_lay.addWidget(self.table_checks, 1)
        splitter.addWidget(checks_wrap)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([560, 210])
        root.addWidget(splitter, 1)

        # ---------- 底部操作栏：重新校验 / 复制 / 重试 / 关闭 ----------
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.btn_revalidate = QPushButton(t('重新校验'))
        self.btn_revalidate.setProperty("variant", "ghost")
        self.btn_revalidate.clicked.connect(self._revalidate)
        foot.addWidget(self.btn_revalidate)
        self.btn_copy = QPushButton(t('复制报告'))
        self.btn_copy.setProperty("variant", "ghost")
        self.btn_copy.clicked.connect(self._copy_report)
        foot.addWidget(self.btn_copy)
        foot.addStretch(1)
        self.btn_retry = QPushButton(t('重新 AI 分析'))
        self.btn_retry.setProperty("variant", "primary")
        self.btn_retry.clicked.connect(self._retry)
        foot.addWidget(self.btn_retry)
        self.btn_close = QPushButton(t('关闭'))
        self.btn_close.clicked.connect(self.accept)
        foot.addWidget(self.btn_close)
        root.addLayout(foot)

        self.retry_done.connect(self._on_retry_done)
        self._populate_checks()
        self._render()

    # ------------------------------------------------------------ 合理性体检
    def _populate_checks(self):
        rows = merged_checks(self._base_checks, self._adv_items)
        self.table_checks.setRowCount(len(rows))
        for r, (name, st, desc) in enumerate(rows):
            it0 = QTableWidgetItem("%s %s" % (_STATUS_ICON.get(st, '?'), name))
            it1 = QTableWidgetItem(desc)
            if st != "ok":
                color = "#ff8a8a" if st == "fail" else "#ffcf7a"
                it0.setForeground(QBrush(QColor(color)))
                it1.setForeground(QBrush(QColor(color)))
            self.table_checks.setItem(r, 0, it0)
            self.table_checks.setItem(r, 1, it1)
        self.table_checks.resizeRowsToContents()
        ok, warn = _merged_counts(self._base_checks, self._adv_items)
        self.label_checks.setText(
            f"{t('合理性体检')}　·　{t('自主分析：{0} 项通过 / {1} 项需注意').format(ok, warn)}")

    # ------------------------------------------------------------ 渲染
    def _set_badge(self, verdict):
        if verdict in _VERDICT_STYLE:
            fg, bg = _VERDICT_STYLE[verdict]
            self.badge.setText(verdict)
        elif verdict == "pending":
            fg, bg = "#8b949e", "rgba(139,148,158,0.16)"
            self.badge.setText("…")
        elif verdict == "failed":
            fg, bg = "#f85149", "rgba(248,81,73,0.16)"
            self.badge.setText(t('AI 分析未完成'))
        else:
            fg, bg = "#79c0ff", "rgba(121,192,255,0.14)"
            self.badge.setText(t('AI 分析完成'))
        self.badge.setStyleSheet(
            f"padding: 5px 12px; border-radius: 10px; font-weight: 700; "
            f"color: {fg}; background-color: {bg}; border: 1px solid {fg};")

    def _static_line(self):
        ok, warn = _merged_counts(self._base_checks, self._adv_items)
        return t('自主分析：{0} 项通过 / {1} 项需注意').format(ok, warn)

    def _render(self):
        if self._busy:
            self._set_badge("pending")
            self.label_status.setText(t('正在重新分析…'))
            return
        text = str(self.result_data.get("ai_text") or "").strip()
        err = str(self.result_data.get("ai_err") or "").strip()
        if text:
            verdict = extract_verdict(text)
            self._set_badge(verdict)
            self.label_status.setText(f"{self._static_line()}　·　{t('AI 分析完成')}")
            self.report_view.setHtml(build_report_html(text))
            self.btn_retry.setText(t('重新 AI 分析'))
            self.btn_copy.setEnabled(True)
            self.btn_retry.setEnabled(True)
            return
        # 无结果：给出清晰错误卡片 + 重试入口，而不是空白
        self._set_badge("failed")
        self.label_status.setText(f"{self._static_line()}　·　{t('AI 分析未完成')}")
        reason = err or t('模型没有返回可见回答')
        html_doc = (
            "<html><body style='background-color:#0d1117; color:#e6edf3; margin:0;'>"
            "<div style='padding:14px 16px; background-color:#1a1113; "
            "border:1px solid #6e2b2b; border-left:4px solid #f85149;'>"
            f"<div style='color:#ff9b94; font-size:15px; font-weight:700; margin-bottom:6px;'>"
            f"{html.escape(t('AI 分析未完成：{0}').format(reason))}</div>"
            f"<div style='color:#c9d1d9; font-size:13px; line-height:160%;'>"
            f"{html.escape(t('可能是模型仍在加载、请求超时或输出被截断；可直接点击「重试 AI 分析」。'))}</div>"
            "</div></body></html>")
        self.report_view.setHtml(html_doc)
        self.btn_retry.setText(t('重试 AI 分析'))
        self.btn_retry.setEnabled(True)
        self.btn_copy.setEnabled(False)

    # ------------------------------------------------------------ 操作
    def _revalidate(self):
        if not callable(self.revalidate_callback):
            return
        path = str(self.result_data.get("path") or "")
        self.accept()
        self.revalidate_callback(path)

    def _copy_report(self):
        text = str(self.result_data.get("ai_text") or "").strip()
        try:
            QApplication.clipboard().setText(text)
            self.label_status.setText(f"{self._static_line()}　·　{t('AI 分析完成')}　·　{t('复制成功')}")
        except Exception:
            self.label_status.setText(t('无法复制报告'))

    def _set_busy(self, busy):
        self._busy = bool(busy)
        self.btn_retry.setEnabled(not busy)
        self.btn_revalidate.setEnabled(not busy)
        self.btn_copy.setEnabled(not busy and bool(self.result_data.get("ai_text")))
        if busy:
            self._set_badge("pending")
            self.label_status.setText(t('正在重新分析…'))
        else:
            self._render()

    def _retry(self):
        if self._busy:
            return
        ep = agent_support_endpoint(self.parent())
        if not ep:
            self.result_data["ai_text"] = ""
            self.result_data["ai_err"] = t('服务未运行，无法重新分析')
            self._render()
            return
        try:
            from .. import launch_advisor as advisor
            info = self.result_data.get("adv_info") or {}
            payload = advisor.build_payload(
                self.result_data.get("path", ""), info.get("machine"), info.get("model"),
                info.get("params"), self.result_data.get("adv_items") or [])
        except Exception as exc:
            self.result_data["ai_text"] = ""
            self.result_data["ai_err"] = str(exc)
            self._render()
            return
        base_url, api_key, model_id = ep
        self._set_busy(True)

        def work():
            try:
                from .. import launch_advisor as advisor
                ready, _waited = agent_support.wait_for_health(base_url, timeout=240)
                if not ready:
                    self.retry_done.emit("", t('模型加载超时，未能开始 AI 分析（自主分析结果仍然有效）'))
                    return
                text, err = advisor.request_ai_report(
                    base_url, payload, api_key=api_key, model_id=model_id,
                    timeout=240, max_tokens=4096)
                self.retry_done.emit(text or "", err or "")
            except Exception as exc:
                self.retry_done.emit("", str(exc))

        self._worker = threading.Thread(target=work, daemon=True)
        self._worker.start()

    def _on_retry_done(self, text, err):
        self._busy = False
        if text:
            self.result_data["ai_text"] = text
            self.result_data["ai_err"] = ""
            self.result_data["note"] = t('自主分析 + AI 分析（{0}）').format(
                os.path.basename(self.result_data.get("path", "")))
        else:
            self.result_data["ai_text"] = ""
            self.result_data["ai_err"] = err or t('未获得模型输出')
        self._render()


def agent_support_endpoint(win):
    if win is None:
        return None
    try:
        from ..launch_advisor import local_endpoint
        return local_endpoint(win)
    except Exception:
        return None