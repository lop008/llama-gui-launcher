# -*- coding: utf-8 -*-
"""启动文件校验器（任务 C2）：静态校验纯逻辑已拆到 ``bat_static.py``，
本模块保留 ValidateBatDialog（Qt 报告窗口）并 re-export 原静态 API，保持兼容。

纯函数 normalize_script / parse_script / validate_script / overall_conclusion
仍在模块命名空间可直接导入（便于测试与外部调用）。
"""
import os
import re
import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTabWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)
from .i18n import t
from .bat_static import (
    _BAT_BUILTINS, _EXE_RE, _FLAG_FLAGS, _PARAM_FLAGS, _PARAM_LABELS,
    _SET_RE, _VAR_REF_RE, _collect_set, _decode_bytes, _find_exe, _mask_api_key,
    _parse_line, _resolve, _substitute, _tokenize, _unquote,
    normalize_script, overall_conclusion, parse_script, validate_script,
)

# 「所有单元格随时可编辑」：旧版 PyQt6 有 AllCells 常量；Qt 6.11+ 移除了它，
# 改用全部触发标志按位或（CurrentChanged|DoubleClicked|SelectedClicked|EditKeyPressed|AnyKeyPressed）。
try:
    _ALL_CELLS_EDIT = QAbstractItemView.EditTrigger.AllCells
except AttributeError:
    _ALL_CELLS_EDIT = (QAbstractItemView.EditTrigger.CurrentChanged |
                       QAbstractItemView.EditTrigger.DoubleClicked |
                       QAbstractItemView.EditTrigger.SelectedClicked |
                       QAbstractItemView.EditTrigger.EditKeyPressed |
                       QAbstractItemView.EditTrigger.AnyKeyPressed)


_STATUS_ICON = {"ok": "✔", "warn": "⚠", "fail": "✘"}


class ValidateBatDialog(QDialog):
    """启动文件校验报告：①逐行解析（源文件 / 说明）②合理性体检（检查项 / 说明与建议）。

    「合理性体检」是内置规则引擎，完全离线：拿本机 `llama-server --help` 核对参数、
    按 GGUF 元数据 + 本机 CPU/内存/显存/磁盘估算资源。
    「让模型分析」是**可选**增强：只有本机服务在跑、且用户手动点击时，才把体检数据
    （已打码，不含 API Key）发给本机模型要一份报告；不点就绝不出网、也不调用模型。
    """

    advisor_ready = pyqtSignal(list, dict)
    ai_done = pyqtSignal(str, str)

    def __init__(self, parent=None, path="", auto_pick=True):
        super().__init__(parent)
        self.setWindowTitle(t('启动文件校验报告'))
        self.setMinimumWidth(720)
        self.resize(900, 600)
        self._path = ""
        self._encoding = "gbk"     # 原始解码所用编码；保存时优先沿用
        self._raw_bytes = b""
        self._line_rows = []
        self._base_checks = []
        self._adv_items = []
        self._adv_info = {}
        self._adv_worker = None
        self._ai_worker = None

        lay = QVBoxLayout(self)

        self.label_summary = QLabel()
        self.label_summary.setWordWrap(True)
        lay.addWidget(self.label_summary)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([t('源文件'), t('说明')])
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(_ALL_CELLS_EDIT)   # 所有单元格随时可编辑（兼容 Qt 6.11+）

        # 原来报告只有「逐行解析」，看不到「这份文件到底能不能跑、怎么改更好」；
        # 体检结果单独一栏，两栏各司其职，不把表格撑成看不完的长列。
        self.tabs = QTabWidget()
        self.tabs.addTab(self.table, t('逐行解析'))
        self.tab_checks, self.table_checks, self.ai_view = self._build_checks_tab()
        self.tabs.addTab(self.tab_checks, t('合理性体检'))
        lay.addWidget(self.tabs, 1)

        row = QHBoxLayout()
        self.btn_revalidate = QPushButton(t('重新校验'))
        self.btn_revalidate.setToolTip(
            t('读取左列当前编辑后的文本，重新解析并刷新右列说明与整体结论。\n支持 bat 变量（set VAR=… / %VAR%）、^ 续行合并、REM/:: 注释跳过。'))
        self.btn_revalidate.clicked.connect(self._revalidate)
        self.btn_save_cfg = QPushButton(t('保存配置'))
        self.btn_save_cfg.setToolTip(t('把左列各行按原顺序写回源文件（bat 在中文 Windows 下建议 GBK 编码写出）'))
        self.btn_save_cfg.clicked.connect(self._save_back)
        self.btn_ai = QPushButton(t('AI 分析'))
        self.btn_ai.setToolTip(t('把体检数据（机器配置 + 模型元数据 + 参数，不含 API Key）交给\n'
                                 '本机正在运行的 llama-server 生成一份分析报告。\n'
                                 '服务未运行时不可点击；不点就不会调用任何模型。'))
        self.btn_ai.clicked.connect(self._on_ai)
        row.addWidget(self.btn_revalidate)
        row.addWidget(self.btn_save_cfg)
        row.addWidget(self.btn_ai)
        row.addStretch(1)
        self.label_status = QLabel("")
        self.label_status.setStyleSheet("color: #8fd0ff;")
        row.addWidget(self.label_status, 1)
        lay.addLayout(row)

        self.advisor_ready.connect(self._on_advisor_ready)
        self.ai_done.connect(self._on_ai_done)
        if path:
            if not self.load_path(path):
                self.close()
        elif auto_pick:
            self._pick_file()
        else:
            self.label_summary.setText(t('等待 AI 分析结果…'))
            self.btn_revalidate.setEnabled(False)
            self.btn_save_cfg.setEnabled(False)
            self.btn_ai.setEnabled(False)

    # ------------------------------------------------------- 合理性体检这一栏
    def _build_checks_tab(self):
        tab = QVBoxLayout()
        tab.setContentsMargins(6, 6, 6, 6)
        table = QTableWidget(0, 2)
        table.setHorizontalHeaderLabels([t('检查项'), t('说明与建议')])
        th = table.horizontalHeader()
        th.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        th.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setWordWrap(True)
        table.verticalHeader().setVisible(False)

        self.ai_view = QPlainTextEdit()
        self.ai_view.setReadOnly(True)
        self.ai_view.setPlaceholderText(
            t('这里显示 AI 分析的报告。\n服务运行时会自动分析；本页其余结论来自内置规则引擎，不经过任何模型。'))
        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(table)
        split.addWidget(self.ai_view)
        split.setSizes([420, 180])
        split.setChildrenCollapsible(False)
        tab.addWidget(split)
        widget = QDialog()          # 只是容器：QTabWidget 需要一个 QWidget 页
        widget.setLayout(tab)
        return widget, table, self.ai_view

    def _advisor_ctx(self):
        """体检环境（GPU / 显存 / 模型目录 / llama-server 路径）。"""
        from . import launch_advisor as advisor     # 延迟导入：launch_advisor 依赖本模块
        return advisor.context_from_window(self.parent())

    def _merged_checks(self):
        """基础检查 + 体检项（同名以体检项为准，体检项说明更具体）。"""
        merged = [(n, s, d) for n, s, d in (self._base_checks or [])]
        names = {n for n, _s, _d in merged}
        for n, s, d in (self._adv_items or []):
            if n in names:
                merged = [(n2, s2, d2) if n2 != n else (n, s, d) for n2, s2, d2 in merged]
            else:
                merged.append((n, s, d))
                names.add(n)
        return merged

    def _render_checks(self, pending=False):
        rows = self._merged_checks()
        if pending:
            rows = rows + [(t('合理性体检'), "warn", t('正在核对参数表与本机硬件，请稍候…'))]
        self.table_checks.setRowCount(len(rows))
        warn = 0
        for r, (name, st, desc) in enumerate(rows):
            it0 = QTableWidgetItem("%s %s" % (_STATUS_ICON.get(st, '?'), name))
            it1 = QTableWidgetItem(desc)
            if st != "ok":
                warn += 1
                color = "#ff8a8a" if st == "fail" else "#ffcf7a"
                it0.setForeground(QBrush(QColor(color)))
                it1.setForeground(QBrush(QColor(color)))
            self.table_checks.setItem(r, 0, it0)
            self.table_checks.setItem(r, 1, it1)
        self.table_checks.resizeRowsToContents()
        return len(rows) - warn, warn

    def _run_advisor(self, text):
        """后台跑体检（要跑 --help 与 nvidia-smi，别卡住界面），完成后填表。"""
        from . import launch_advisor as advisor

        self._render_checks(pending=True)
        path = self._path

        def work():
            try:
                items, info = advisor.build_report(path, text, self._advisor_ctx())
            except Exception as exc:                # 体检失败不能带崩对话框
                items, info = [(t('合理性体检'), "warn", t('体检未完成：{0}').format(exc))], {}
            try:
                self.advisor_ready.emit(items, info)
            except RuntimeError:
                pass                                # 对话框已关闭

        self._adv_worker = threading.Thread(target=work, daemon=True)
        self._adv_worker.start()

    def _on_advisor_ready(self, items, info):
        self._adv_items, self._adv_info = items, info
        ok, warn = self._render_checks()
        self.label_status.setText(
            t('体检完成：{0} 项通过 / {1} 项需要注意').format(ok, warn))
        self._render_lines()
        self._sync_ai_button()

    def _sync_ai_button(self):
        """服务没在跑就明确告诉用户为什么不能点，而不是点了弹个莫名错误。"""
        from . import launch_advisor as advisor

        ep = advisor.local_endpoint(self.parent())
        self.btn_ai.setEnabled(bool(ep))
        if ep:
            self.btn_ai.setToolTip(t('发送给本机服务 {0} 分析（数据不含 API Key）').format(ep[0]))
        else:
            self.btn_ai.setToolTip(t('需要先在主界面启动服务：分析用的是本机正在运行的模型，'
                                     '不会联网调用任何外部模型'))

    # ------------------------------------------------------------- AI 分析
    def _on_ai(self):
        from . import launch_advisor as advisor

        if not self._adv_info:
            QMessageBox.information(self, t('提示'), t('体检还没完成，请稍候再试。'))
            return
        ep = advisor.local_endpoint(self.parent())
        if not ep:
            QMessageBox.information(
                self, t('提示'),
                t('「AI 分析」需要本机服务正在运行：\n'
                  '先在主界面点「启动服务」，再回来点这里。\n'
                  '（本页的内置体检结论不依赖模型，现在就能看。）'))
            return
        payload = advisor.build_payload(self._path, self._adv_info.get("machine"),
                                       self._adv_info.get("model"),
                                       self._adv_info.get("params"), self._adv_items)
        self.btn_ai.setEnabled(False)
        self.btn_ai.setText(t('AI 分析中…'))
        self.ai_view.setPlainText(t('正在让本机模型做 AI 分析，可能需要几十秒…'))
        worker = advisor.AiReportWorker(ep[0], payload, api_key=ep[1], model_id=ep[2])

        def done(text, err):
            try:
                self.ai_done.emit(text, err)
            except RuntimeError:
                pass

        worker.callback = done
        self._ai_worker = worker
        worker.start()

    def _on_ai_done(self, text, err):
        self.btn_ai.setEnabled(True)
        self.btn_ai.setText(t('AI 分析'))
        if text:
            self.ai_view.setPlainText(text)
            self.label_status.setText(t('AI 分析完成'))
        else:
            self.ai_view.setPlainText(t('AI 分析失败：{0}\n\n'
                                        '「合理性体检」表格里的内置结论与这条无关，仍然有效。').format(err))
            self.label_status.setText(t('AI 分析失败'))

    # ---------------------------------------------------------- 文件选择/刷新
    def _pick_file(self):
        start = os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, t('选择启动文件'), start,
            t('文本脚本 (*.bat *.cmd *.ps1 *.sh *.txt);;所有文件 (*.*)'))
        if not path:
            self.close()
            return
        if not self.load_path(path):
            self.close()

    def load_path(self, path):
        """读取并校验指定文件（单独拆出来：菜单选文件与测试走同一条路）。"""
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            QMessageBox.critical(self, t('错误'), t('读取文件失败：{0}').format(e))
            return False
        self._path = path
        self._raw_bytes = data
        self._refresh(data)
        return True

    def _refresh(self, data, run_advisor=True):
        """按 bytes 重新校验并刷新表格/结论。"""
        items = validate_script(data, self._path)   # bytes → 含解码检查
        concl = overall_conclusion(items)
        checks = {name: (st, desc) for name, st, desc in items}
        # 基础检查（文件/编码/模型是否存在/端口…）与体检项合并显示在「合理性体检」页，
        # 顶部只留一行整体结论，避免同一份结论在两个地方各写一遍。
        self._base_checks = items
        self.label_summary.setText(concl)

        text, enc = _decode_bytes(data) if isinstance(data, (bytes, bytearray)) else (data, "utf-8")
        if text is None:
            # 二进制文件：仅展示存在性与大小，禁用保存
            self.table.setRowCount(1)
            it_l = QTableWidgetItem(t('<二进制文件>'))
            it_r = QTableWidgetItem(t('二进制文件，仅校验存在性与大小'))
            it_r.setFlags(it_r.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(0, 0, it_l)
            self.table.setItem(0, 1, it_r)
            self.btn_save_cfg.setEnabled(False)
            self.table_checks.setRowCount(1)
            self.table_checks.setItem(0, 0, QTableWidgetItem(t('合理性体检')))
            self.table_checks.setItem(0, 1, QTableWidgetItem(t('二进制文件，无法解析参数，跳过体检')))
            self.btn_ai.setEnabled(False)
            return
        self._encoding = enc or "gbk"
        self.btn_save_cfg.setEnabled(True)

        # 左列 = 原始物理行（可编辑、可原样保存）；右列按规范化结果逐行说明
        raw_lines = text.splitlines()
        _vars, phys_info = normalize_script(text, self._path)
        rows = []
        for idx, raw in enumerate(raw_lines):
            kind, eff = (phys_info[idx] if idx < len(phys_info) else ("head", None))
            left = raw.rstrip("\r")
            if kind == "comment":
                right = t('注释行（REM/::，校验时忽略）')
            elif kind == "cont":
                right = t('续行（^ 与上一行合并为一条命令解析）')
            else:
                found = _parse_line(eff or "")
                descs = [self._describe_param(name, value, checks) for _f, name, value in found]
                right = "；".join(descs) if descs else (t('未识别/普通语句') if left.strip() else "")
            rows.append((left, right))

        self._line_rows = rows
        self._render_lines()
        if run_advisor:
            self._run_advisor(text)

    def apply_agent_report(self, path, raw_bytes, base_items, adv_items, adv_info,
                           ai_text="", ai_err="", agent_note=""):
        """v0.8.0：灌入主流程隐藏运行时算好的『自主分析 + AI 分析』结果，不再重复起线程。"""
        self._path = path or ""
        self._raw_bytes = raw_bytes or b""
        self._refresh(self._raw_bytes, run_advisor=False)
        self._base_checks = list(base_items or self._base_checks)
        self._adv_items = list(adv_items or [])
        self._adv_info = dict(adv_info or {})
        concl = overall_conclusion(self._base_checks)
        if agent_note:
            concl = concl + "\n" + agent_note
        self.label_summary.setText(concl)
        self.btn_revalidate.setEnabled(True)
        self.btn_save_cfg.setEnabled(self.btn_save_cfg.isEnabled())
        if not self._line_rows and not self.table.rowCount():
            # 二进制或无法解码：沿用 _refresh 的占位展示
            pass
        else:
            ok, warn = self._render_checks()
            self._render_lines()
            self.label_status.setText(
                t('自主分析：{0} 项通过 / {1} 项需注意').format(ok, warn))
        self.btn_ai.setText(t('重新 AI 分析'))
        if ai_text:
            self.ai_view.setPlainText(ai_text)
            self.label_status.setText(self.label_status.text() + "　·　" + t('AI 分析完成'))
        else:
            self.ai_view.setPlainText(
                t('AI 分析未完成：{0}\n\n上方『合理性体检』的自主分析结论仍然有效。').format(ai_err or t('未获得模型输出')))
            self.label_status.setText(self.label_status.text() + "　·　" + t('AI 分析未完成'))
        self._sync_ai_button()

    def _render_lines(self):
        """按 `_line_rows` 重画逐行说明；体检出的未知参数在对应行就地标注。"""
        unknown = [f for f in (self._adv_info.get("unknown") or []) if f]
        self.table.setRowCount(len(self._line_rows))
        for r, (left, right) in enumerate(self._line_rows):
            hits = [f for f in unknown if f in left]
            if hits:
                # 未知参数以前会被白名单静默丢掉（用户根本看不到），现在逐行也点出来
                right = (right + "；" if right else "") + t('本机不认识：{0}').format("、".join(hits))
            it_l = QTableWidgetItem(left)
            it_r = QTableWidgetItem(right)
            it_r.setFlags(it_r.flags() & ~Qt.ItemFlag.ItemIsEditable)  # 右列只读
            if hits:
                it_r.setForeground(QBrush(QColor("#ffcf7a")))
            self.table.setItem(r, 0, it_l)
            self.table.setItem(r, 1, it_r)

    def _describe_param(self, name, value, checks):
        """单个参数在右列的说明文本（模型/视觉模型/端口附带校验状态）。"""
        label = _PARAM_LABELS.get(name, name or t('未识别'))
        if name == "model":
            st = (checks.get(t('数据模型')) or ("", ""))[0]
            base = os.path.basename(value) or value
            return t('{0}: {1} —— 文件存在 {2}').format(label, base, '✔' if st == 'ok' else '✘')
        if name == "mmproj":
            st = (checks.get(t('视觉模型')) or ("", ""))[0]
            base = os.path.basename(value) or value
            return t('{0}: {1} —— 文件存在 {2}').format(label, base, '✔' if st == 'ok' else '✘')
        if name == "port":
            desc = (checks.get(t('端口')) or ("", ""))[1]
            free = t('空闲') in desc and t('被占用') not in desc
            return t('{0}: {1}（{2}）').format(
                label, value, t('当前空闲') if free else t('被占用/未检查'))
        if value == "":
            return t('{0}: 已开启').format(label)
        return f"{label}: {value}"

    # ---------------------------------------------------------- 重新校验 / 保存
    def _revalidate(self):
        """读取左列当前编辑后的文本，重新 parse + validate。"""
        lines = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            lines.append(it.text() if it else "")
        new_text = "\n".join(lines)
        try:
            data = new_text.encode(self._encoding or "gbk")
        except (UnicodeEncodeError, LookupError):
            data = new_text.encode("utf-8-sig")   # 含 BOM，保证可解码检查通过
        self._raw_bytes = data
        self._refresh(data)
        self.label_status.setText(t('已重新校验'))

    def _save_back(self):
        """把左列各行按原顺序写回源文件（先确认；优先沿用原编码，bat 建议 GBK）。"""
        if not self._path:
            return
        ret = QMessageBox.question(
            self, t('确认写回源文件'),
            t('将左列当前内容按原顺序写回：\n{0}\n\n（bat 在中文 Windows 下建议 GBK 编码写出，避免乱码）\n确定继续？').format(self._path),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret != QMessageBox.StandardButton.Yes:
            return
        lines = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            lines.append(it.text() if it else "")
        text = "\r\n".join(lines)   # bat 习惯 CRLF
        enc = self._encoding or "gbk"
        try:
            data = text.encode(enc)
        except (UnicodeEncodeError, LookupError):
            enc = "utf-8-sig"       # 原编码写不下时退回 UTF-8 with BOM
            data = text.encode("utf-8-sig")
        try:
            with open(self._path, "wb") as f:
                f.write(data)
        except OSError as e:
            QMessageBox.critical(self, t('错误'), t('写回失败：{0}').format(e))
            return
        self.label_status.setText(t('已保存（{0}）：{1}').format(enc, self._path))
