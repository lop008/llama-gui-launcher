# -*- coding: utf-8 -*-
"""模型下载 Tab 组合入口：检索展示与下载队列已拆为独立 Mixin。"""
import os
import threading

from PyQt6.QtCore import Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QDesktopServices
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import hf_browse
from .model_downloader import ModelDownloader
from .model_scanner import human_size, natural_key
from .i18n import t
from .ui.kit import Badge, Card, ColumnResizer, SectionHeader

# 常用的 GGUF 发布组织/作者（仍允许手动输入任意值）
COMMON_AUTHORS = [
    "unsloth", "ggml-org", "bartowski", "Qwen", "google", "meta-llama",
    "mistralai", "deepseek-ai", "microsoft", "nvidia", "TheBloke",
]



from .hf_search import HfSearchMixin, html_escape
from .hf_tasks import HfTasksMixin


class HFDownloadTab(HfSearchMixin, HfTasksMixin, QWidget):
    """嵌入主窗口底部 Tab 区的下载面板。"""

    models_changed = pyqtSignal()   # 有文件下载完成，提示主窗口刷新模型列表
    _search_done = pyqtSignal()     # 后台检索完成（回主线程）
    _files_done = pyqtSignal()      # 后台取仓库文件列表完成（回主线程）

    # 仓库表列 → 排序键
    _REPO_COLS = {0: "id", 1: "downloads", 2: "likes", 3: "last_modified"}

    def __init__(self, main_win, parent=None):
        super().__init__(parent)
        self.mw = main_win
        self.downloader = ModelDownloader()
        self._repo_files_cache = {}
        self._repos_all = []
        self._limit = 50
        self._building = False
        self._cur_repo_id = ""
        self._file_state = {}          # key -> {item, progress, status, dest, path, installed}
        self._cur_files = []           # 当前仓库文件（排序后重绘用）
        self._sort_key = "downloads"   # 仓库排序键
        self._sort_desc = True
        self._file_sort_key = "name"   # 文件排序键
        self._file_sort_desc = False
        self._auto_save_dir = True     # 保存目录是否跟随主页模型目录

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        # ---- 搜索卡 ----
        search_card = Card(padding=10, spacing=6)
        search_head = SectionHeader(t('模型下载'),
                                    t('在 HuggingFace 上检索 GGUF 仓库；右侧按目录分组，可整组下载。'))
        search_card.add(search_head)
        search = QHBoxLayout()
        search.setSpacing(6)
        search.addWidget(QLabel(t('组织/作者:')))
        self.edit_org = QComboBox()
        self.edit_org.setEditable(True)
        self.edit_org.addItems(COMMON_AUTHORS)
        self.edit_org.setCurrentText("unsloth")
        self.edit_org.setMinimumWidth(120)
        self.edit_org.setToolTip(
            t('按发布者/组织过滤仓库（对应 HF author 参数）。可直接输入任意作者，\n'
              '也可从常用作者下拉中选择；默认 unsloth。'))
        search.addWidget(self.edit_org, 1)

        search.addWidget(QLabel(t('模型名称/版本:')))
        self.edit_name = QLineEdit()
        self.edit_name.setPlaceholderText(t('B 模型名称/版本，如 Qwen3-8B'))
        self.edit_name.setToolTip(t('按仓库名称/版本关键词检索（对应 HF search 参数），例如 Qwen3-8B、GLM-4.5。'))
        search.addWidget(self.edit_name, 1)

        search.addWidget(QLabel(t('辅助关键词:')))
        self.edit_kw = QLineEdit()
        self.edit_kw.setPlaceholderText(t('C 辅助关键词，如 GGUF'))
        self.edit_kw.setToolTip(t('辅助过滤词：在返回的仓库名中再做一次本地过滤，用于收窄结果。'))
        search.addWidget(self.edit_kw, 1)

        search.addWidget(QLabel(t('匹配:')))
        self.combo_match = QComboBox()
        self.combo_match.addItems([t('并（同时满足）'), t('或（任一满足）')])
        self.combo_match.setToolTip(t('A/B/C 三个条件的组合方式：并=全部满足；或=任一满足。'))
        search.addWidget(self.combo_match)

        self.btn_search = QPushButton(t('检索仓库'))
        self.btn_search.setProperty("variant", "primary")
        self.btn_search.setToolTip(t('在 HuggingFace 上按 A/B/C 条件检索 GGUF 模型仓库（联网）'))
        self.btn_search.clicked.connect(self.do_search)
        search.addWidget(self.btn_search)
        search_card.add_layout(search)
        root.addWidget(search_card)

        # ---- 工具栏 ----
        bar_card = Card(padding=8, spacing=4)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.btn_more = QPushButton(t('↓ 加载更多'))
        self.btn_more.setProperty("variant", "ghost")
        self.btn_more.setToolTip(t('增大每页数量，追加更多仓库结果（最多 1000 条）'))
        self.btn_open_dir = QPushButton(t('打开下载目录'))
        self.btn_open_dir.setProperty("variant", "ghost")
        self.btn_open_dir.setToolTip(t('打开模型下载目录（已选仓库时打开其子目录）'))
        self.btn_cancel = QPushButton(t('取消当前'))
        self.btn_cancel.setProperty("variant", "ghost")
        self.btn_cancel.setToolTip(t('停止当前下载（保留已下载的 .part，下次可续传）'))
        self.btn_clearq = QPushButton(t('清空队列'))
        self.btn_clearq.setProperty("variant", "ghost")
        for b in (self.btn_more, self.btn_open_dir, self.btn_cancel, self.btn_clearq):
            bar.addWidget(b)
        bar.addStretch(1)
        bar.addWidget(QLabel(t('每页:')))
        self.combo_page = QComboBox()
        for n in (20, 50, 100, 200, 500):
            self.combo_page.addItem(str(n), n)
        self.combo_page.setCurrentText("50")
        self.combo_page.setToolTip(t('每次检索显示的仓库数量（点击「检索仓库」后生效；「加载更多」按此数量累加）'))
        bar.addWidget(self.combo_page)
        bar.addWidget(QLabel(t('排序:')))
        self.combo_sort = QComboBox()
        for name in (t('下载量 ↓'), t('点赞 ↓'), t('名称 ↑'), t('最近更新')):
            self.combo_sort.addItem(name)
        self.combo_sort.setCurrentText(t('下载量 ↓'))
        self.combo_sort.setToolTip(t('与点击仓库表表头排序等效'))
        bar.addWidget(self.combo_sort)
        self.label_status = Badge(t('就绪'), "info")
        bar.addWidget(self.label_status)
        bar_card.add_layout(bar)
        root.addWidget(bar_card)

        # ---- 上下可拖动分栏：上=左右双列，下=保存目录/仓库信息/操作日志 ----
        vsplit = QSplitter(Qt.Orientation.Vertical)
        vsplit.setChildrenCollapsible(False)

        hsplit = QSplitter(Qt.Orientation.Horizontal)
        hsplit.setChildrenCollapsible(False)

        left = Card(padding=8, spacing=4)
        left.add(SectionHeader(t('模型仓库'), t('点击表头可排序；选中一行查看右侧文件。')))
        self.table_repo = QTableWidget(0, 4)
        self.table_repo.setHorizontalHeaderLabels([t('模型仓库'), t('下载量'), t('点赞'), t('最近更新')])
        self._setup_table(self.table_repo, [190, 84, 56, 86])
        self.table_repo.horizontalHeader().setSectionsClickable(True)
        self.table_repo.horizontalHeader().sectionClicked.connect(self._on_repo_header_clicked)
        self.table_repo.horizontalHeader().sectionDoubleClicked.connect(
            lambda c: self.table_repo.resizeColumnToContents(c))
        self.table_repo.horizontalHeaderItem(3).setToolTip(
            t('仓库在 HuggingFace 上最近一次提交更新的日期（lastModified）'))
        left.add(self.table_repo, 1)
        hsplit.addWidget(left)

        right = Card(padding=8, spacing=4)
        right_head = SectionHeader(t('仓库目录'), t('勾选文件夹 = 整组下载；勾选单个文件 = 只下该分片。'))
        self.btn_download_sel = QPushButton(t('下载选中'))
        self.btn_download_sel.setProperty("variant", "primary")
        self.btn_download_sel.clicked.connect(self._download_checked)
        self.chk_all_files = QCheckBox(t('全选'))
        self.chk_all_files.toggled.connect(self._toggle_all_files)
        self.btn_expand = QPushButton(t('展开/折叠'))
        self.btn_expand.setProperty("variant", "ghost")
        self.btn_expand.clicked.connect(self._toggle_expand)
        right_head.add_action(self.chk_all_files)
        right_head.add_action(self.btn_download_sel)
        right_head.add_action(self.btn_expand)
        right.add(right_head)

        self.label_repo_files = QLabel(t('未选择仓库'))
        self.label_repo_files.setObjectName("Muted")
        right.add(self.label_repo_files)

        self.tree_files = QTreeWidget()
        self.tree_files.setColumnCount(4)
        self.tree_files.setHeaderLabels([t('名称'), t('大小'), t('状态'), t('进度')])
        self.tree_files.setAlternatingRowColors(True)
        self.tree_files.setRootIsDecorated(True)
        self.tree_files.setUniformRowHeights(True)
        # 名称列原先是 Stretch：Stretch 列 Qt 不允许拖动，四列里最需要的反而调不了。
        # 改成全部可拖 + 由 ColumnResizer 把视口剩余宽度补给名称列。
        self._tree_resizer = ColumnResizer(
            self.tree_files, [420, 90, 96, 150], fill_col=0, min_width=70)
        self.tree_files.itemChanged.connect(self._on_tree_item_changed)
        self.tree_files.itemDoubleClicked.connect(self._on_file_double)
        right.add(self.tree_files, 1)
        hsplit.addWidget(right)

        hsplit.setStretchFactor(0, 1)
        hsplit.setStretchFactor(1, 1)
        hsplit.setSizes([420, 620])
        vsplit.addWidget(hsplit)

        # ---- 下半部分：保存目录 + 仓库信息 + 操作日志 ----
        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(6)

        dir_row = QHBoxLayout()
        dir_row.addWidget(QLabel(t('保存到:')))
        self.edit_save_dir = QLineEdit()
        self.edit_save_dir.setPlaceholderText(t('默认 = 主页的模型目录；下载时按仓库名建子文件夹'))
        self.edit_save_dir.setToolTip(
            t('模型下载根目录。默认显示主页「模型目录」；下载时会在其下按「仓库名」建立子文件夹。'))
        btn_browse = QPushButton(t('浏览…'))
        btn_browse.setProperty("variant", "ghost")
        dir_row.addWidget(self.edit_save_dir, 1)
        dir_row.addWidget(btn_browse)
        bl.addLayout(dir_row)

        info_log = QHBoxLayout()
        info_log.setSpacing(6)
        self.group_repo_info = QGroupBox(t('仓库信息'))
        gv = QVBoxLayout(self.group_repo_info)
        gv.setContentsMargins(6, 4, 6, 4)
        self.repo_info_view = QTextBrowser()
        self.repo_info_view.setOpenExternalLinks(True)
        self.repo_info_view.setPlaceholderText(t('点击左侧仓库查看信息'))
        gv.addWidget(self.repo_info_view)
        info_log.addWidget(self.group_repo_info, 1)

        self.group_log = QGroupBox(t('操作日志'))
        gl = QVBoxLayout(self.group_log)
        gl.setContentsMargins(6, 4, 6, 4)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        gl.addWidget(self.log_view)
        info_log.addWidget(self.group_log, 1)
        bl.addLayout(info_log)

        bottom.setMinimumHeight(130)
        vsplit.addWidget(bottom)
        vsplit.setStretchFactor(0, 3)
        vsplit.setStretchFactor(1, 1)
        vsplit.setSizes([380, 170])
        root.addWidget(vsplit, 1)

        # ---- 连接 ----
        self.btn_more.clicked.connect(self.load_more)
        self.btn_open_dir.clicked.connect(self._open_download_dir)
        self.combo_page.currentIndexChanged.connect(self._on_page_size_changed)
        self.btn_cancel.clicked.connect(
            lambda: (self.downloader.cancel_current(), self._log(t('已请求取消当前下载'))))
        self.btn_clearq.clicked.connect(
            lambda: (self.downloader.clear_queue(), self._log(t('队列已清空'))))
        self.combo_sort.currentIndexChanged.connect(self._on_sort_combo)
        self.table_repo.currentItemChanged.connect(self._on_repo_selected)
        btn_browse.clicked.connect(self._browse_dir)
        self.edit_save_dir.textEdited.connect(self._on_save_dir_edited)
        # v0.7.5：检索偏好落盘（匹配方式 / 每页数量 / 排序）；搜索关键词保持瞬态
        self.combo_page.currentIndexChanged.connect(
            lambda _=0: self._save_search_prefs())
        self.combo_match.currentIndexChanged.connect(
            lambda _=0: self._save_search_prefs())
        self.combo_sort.currentIndexChanged.connect(
            lambda _=0: self._save_search_prefs())
        # 启动恢复上次偏好（blockSignals 防恢复过程反向触发保存）
        self.combo_match.blockSignals(True)
        self.combo_page.blockSignals(True)
        self.combo_sort.blockSignals(True)
        try:
            d = self.mw.cfg.data
            self.combo_match.setCurrentIndex(max(
                0, min(self.combo_match.count() - 1,
                       int(d.get("hf_match", 0) or 0))))
            pidx = self.combo_page.findData(int(d.get("hf_page_size", 50) or 50))
            if pidx >= 0:
                self.combo_page.setCurrentIndex(pidx)
            sidx = int(d.get("hf_sort", 0) or 0)
            if 0 <= sidx < self.combo_sort.count():
                self.combo_sort.setCurrentIndex(sidx)
        except (AttributeError, TypeError, ValueError):
            pass
        finally:
            self.combo_match.blockSignals(False)
            self.combo_page.blockSignals(False)
            self.combo_sort.blockSignals(False)

        d = self.downloader
        d.task_started.connect(self._on_task_started)
        d.progress.connect(self._on_progress)
        d.task_done.connect(self._on_task_done)
        d.task_failed.connect(self._on_task_failed)
        d.queue_empty.connect(self._on_queue_empty)

        self._search_done.connect(self._on_search_done)
        self._files_done.connect(self._on_files_done)

        # 保存目录默认跟随主页「模型目录」
        if hasattr(self.mw, "edit_dir"):
            self.mw.edit_dir.textChanged.connect(lambda _t: self.sync_default_dir())
        self.sync_default_dir()

    @staticmethod
    def _setup_table(tbl, widths, fill_col=0):
        """通用表格外观 + 列宽策略：每列都能手动拖动，fill_col 吸收视口剩余宽度。"""
        tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        tbl.verticalHeader().setVisible(False)
        tbl.setAlternatingRowColors(True)
        ColumnResizer(tbl, widths, fill_col=fill_col, min_width=40)
