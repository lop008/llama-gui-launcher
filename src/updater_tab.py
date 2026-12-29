"""更新 llama.cpp（v0.6）：卡片式版本浏览 + 可见筛选 + 批量下载 + 已下载扫描。

- 从 GitHub Release 拉取 Windows 预编译包；没有 Windows 资产的版本（如 v1.1.0）
  也会保留一行，明确标注原因并给 Release 链接，不再整条消失；
- 「全部 / 仅稳定 / 仅预发布」用分段控件，选中态清晰可见；
- 每行复选框 + 全选 + 下载选中；表格状态列直接显示「当前版本 / 已下载 / 可下载 / 无包」；
- 递归扫描下载目录，统计已下载版本数与包数；
- 断点续传下载、安全安装、占用文件延迟替换沿用原逻辑。
"""
import html
import os
import tempfile

from PyQt6.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QDesktopServices, QTextCursor
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QGridLayout, QHBoxLayout, QLabel,
    QMessageBox, QProgressBar, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
    QTextBrowser, QVBoxLayout, QWidget,
)

from .llama_updater import (BACKENDS, MODE_ALL, MODE_SERVER, UpdaterError, all_assets,
                            asset_backend, asset_platform, backup_launcher_dir, backends_in,
                            fetch_nightly_tag, get_local_version_info, install_from_zip,
                            is_platform_asset, latest_stable_release,
                            list_releases, release_web_url, runtime_assets, schedule_self_update)
from .model_downloader import ModelDownloader
from .model_scanner import human_size
from .i18n import t
from .ui.kit import (Badge, Card, CheckComboBox, ColumnResizer, SectionHeader,
                     SegmentedControl, StatCard)

PER_PAGE = 30
#: 官方发布页（⑫：说明文字旁给一个一键打开的入口）
RELEASES_URL = "https://github.com/ggml-org/llama.cpp/releases"


from .updater_workers import (PER_PAGE, RELEASES_URL, _InstallWorker, _ListWorker,
                              _VersionWorker, _show_result)
from .updater_list import UpdaterListMixin
from .updater_actions import UpdaterActionsMixin


class UpdaterTab(UpdaterListMixin, UpdaterActionsMixin, QWidget):
    def __init__(self, main_win=None):
        super().__init__()
        self.mw = main_win
        self._releases = []
        self._page = 0
        self._row_meta = {}
        self._state = {}
        self._download_index = {}
        self._current_version = {}
        self._downloader = ModelDownloader()
        self._list_worker = None
        self._install_worker = None
        self._version_worker = None

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # ---------------- 顶部概览卡 ----------------
        hero = Card()
        head = SectionHeader(t('更新 llama.cpp'),
                             t('从官方 GitHub Release 下载预编译包（CUDA / Vulkan / ROCm 等都有）；'
                               '模型、配置不受影响。'))
        self.btn_refresh = QPushButton(t('刷新'))
        self.btn_refresh.setProperty("variant", "primary")
        self.btn_refresh.clicked.connect(self.refresh)
        self.btn_releases = QPushButton(t('打开 llama.cpp 下载页'))
        self.btn_releases.setProperty("variant", "ghost")
        self.btn_releases.setToolTip(t('在浏览器打开官方 Releases 页面：{0}').format(RELEASES_URL))
        self.btn_releases.clicked.connect(
            lambda *_: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
        self.btn_open_dl = QPushButton(t('打开下载目录'))
        self.btn_open_dl.setProperty("variant", "ghost")
        self.btn_open_dl.setToolTip(t('打开更新包下载目录'))
        self.btn_open_dl.clicked.connect(self._open_dl_dir)
        head.add_action(self.btn_refresh)
        head.add_action(self.btn_releases)
        head.add_action(self.btn_open_dl)
        hero.add(head)

        stats = QGridLayout()
        stats.setHorizontalSpacing(8)
        stats.setVerticalSpacing(8)
        self.card_current = StatCard(t('当前 llama.cpp'), '—', t('本地 llama-server'))
        self.card_latest = StatCard(t('最新稳定版'), '—', t('GitHub 最新非预发布'))
        self.card_downloaded = StatCard(t('已下载'), '0', t('下载目录里的版本 / 包'))
        stats.addWidget(self.card_current, 0, 0)
        stats.addWidget(self.card_latest, 0, 1)
        stats.addWidget(self.card_downloaded, 0, 2)
        for c in range(3):
            stats.setColumnStretch(c, 1)
        hero.add_layout(stats)
        root.addWidget(hero)

        # ---------------- 筛选卡 ----------------
        filt = Card(padding=10, spacing=6)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel(t('发布通道:')))
        self.seg_channel = SegmentedControl([
            ("all", t('全部')), ("stable", t('仅稳定')), ("pre", t('仅预发布'))])
        self.seg_channel.changed.connect(lambda _v: self._apply_filter())
        row.addWidget(self.seg_channel)
        self.chk_downloaded = QCheckBox(t('仅显示已下载'))
        self.chk_downloaded.toggled.connect(lambda _=False: self._filter_changed(save=True))
        row.addWidget(self.chk_downloaded)
        self.chk_win = QCheckBox(t('仅显示有 Windows 包'))
        # 官方每个版本同时发 win / ubuntu / macos / android 好几套包，默认只看 Windows；
        # 想看别的平台就把这里的勾去掉（数据本来就全部取回，只是界面先筛掉）。
        self.chk_win.setChecked(bool(self._pref("upd_only_win", True)))
        self.chk_win.toggled.connect(lambda _=False: self._filter_changed(save=True))
        row.addWidget(self.chk_win)
        row.addSpacing(6)
        row.addWidget(QLabel(t('后端:')))
        self.combo_backend = CheckComboBox(t('全部后端'))
        self.combo_backend.setToolTip(
            t('按推理后端筛选（可多选，多选之间是「或」）：取自官方包名里的 '
              'cuda / cpu / vulkan / rocm / sycl / openvino 等。\n'
              '与上面的「仅显示有 Windows 包」同时生效；一个都不勾 = 不限后端。'))
        self.combo_backend.setMinimumWidth(118)
        self.combo_backend.set_options(list(BACKENDS))
        self.combo_backend.set_checked(list(self._pref("upd_backends", []) or []))
        self.combo_backend.changed.connect(lambda: self._filter_changed(save=True))
        row.addWidget(self.combo_backend)
        row.addSpacing(8)
        self.chk_all_rows = QCheckBox(t('全选'))
        self.chk_all_rows.toggled.connect(self._toggle_all_rows)
        row.addWidget(self.chk_all_rows)
        self.btn_download_sel = QPushButton(t('下载选中'))
        self.btn_download_sel.setProperty("variant", "primary")
        self.btn_download_sel.clicked.connect(self.download_selected)
        row.addWidget(self.btn_download_sel)
        row.addStretch(1)
        self.label_status = QLabel("")
        self.label_status.setObjectName("Muted")
        row.addWidget(self.label_status)
        self.btn_more = QPushButton(t('↓ 加载更多'))
        self.btn_more.setProperty("variant", "ghost")
        self.btn_more.clicked.connect(self.load_more)
        row.addWidget(self.btn_more)
        filt.add_layout(row)

        opt = QHBoxLayout()
        opt.setSpacing(8)
        self.chk_all_files = QCheckBox(t('安装 zip 内全部文件（含工具/示例，默认仅 server+DLL）'))
        opt.addWidget(self.chk_all_files)
        # v0.7.5：安装范围偏好落盘（setChecked 触发的保存写回同值，无循环）
        self.chk_all_files.toggled.connect(lambda _=False: self._save_install_pref())
        self.chk_all_files.setChecked(bool(self._pref("upd_install_all", False)))
        opt.addStretch(1)
        self.badge_local = Badge(t('就绪'), "info")
        opt.addWidget(self.badge_local)
        filt.add_layout(opt)
        root.addWidget(filt)

        # ---------------- 版本表 ----------------
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            [t('选择'), t('文件名'), t('版本'), t('日期'), t('通道'), t('状态'), t('操作')])
        # 列宽策略：全部可手动拖动；多余宽度补给文件名列。
        # 文件名不再给到 340px（官方包名长但看开头就够辨认后端），把宽度让给操作列，
        # 「下载 / 进度 / 安装」才不会被裁；操作列实际宽度由 _fit_op_column 按按钮实测值定。
        self._col_resizer = ColumnResizer(
            self.table, [42, 240, 96, 96, 88, 104, 320], fill_col=1, min_width=56)
        self.table.verticalHeader().setVisible(False)
        # 行高要装得下「下载 / 进度条 / 安装」这一排控件（默认行高会把按钮文字裁掉）
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setMinimumHeight(260)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.itemClicked.connect(self._on_row_clicked)
        # ---------------- 版本表 / 版本信息 / 操作日志：三块之间可拖动分隔 ----------------
        # 原来详情区写死 maximumHeight，拖不动也长不大；改成竖向分栏后
        # 「看版本说明」「看日志」「看列表」各自能占到需要的高度。
        self.split = QSplitter(Qt.Orientation.Vertical, self)
        self.split.setChildrenCollapsible(False)
        self.split.setHandleWidth(6)
        self.split.addWidget(self.table)
        root.addWidget(self.split, 1)

        # ---------------- 详情 / 日志 ----------------
        self.detail_view = QTextBrowser()
        self.detail_view.setOpenExternalLinks(True)
        self.detail_view.setPlaceholderText(t('点击某一行查看该版本信息'))
        self.split.addWidget(self.detail_view)

        self.log_view = QTextBrowser()
        self.log_view.setPlaceholderText(t('操作日志…'))
        self.split.addWidget(self.log_view)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 0)
        self.split.setStretchFactor(2, 0)
        self.split.setSizes([520, 96, 112])

        self._downloader.task_started.connect(self._on_task_started)
        self._downloader.progress.connect(self._on_progress)
        self._downloader.task_done.connect(self._on_task_done)
        self._downloader.task_failed.connect(self._on_task_failed)

        self._download_index = self._scan_downloaded()
