import os
import sys

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QFont, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QMainWindow,
    QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QSystemTrayIcon,
    QTabWidget, QTableWidget, QTextBrowser, QTreeWidget, QVBoxLayout, QWidget,
)

from . import __version__
from .config import Config
from .hf_download_tab import HFDownloadTab
from .server import ServerManager
from .system_monitor import SystemMonitor
from .themes import THEMES
from .updater_tab import UpdaterTab
from .i18n import t
from .ui.widgets import MIN_TABS_H, MIN_WINDOW_H, CollapsibleBox, _AspectImageLabel, ui_min
from .ui.kit import Badge, Card, ColumnResizer
from .ui.workers import _LlamaVersionWorker
from .ui.gpu_probe import GpuMixin
from .ui.layout_basic import LayoutBasicMixin
from .ui.model_probe import ModelProbeMixin
from .ui.launch_flow import LaunchFlowMixin
from .ui.bat_io import BatIOMixin
from .ui.agent_tools import AgentToolsMixin
from .ui.tray_pill import TrayPillMixin
from .ui.app_prefs import AppPrefsMixin
from .ui.config_io import ConfigIOMixin
from .ui.menu_about import MenuAboutMixin
from .ui.stats_panel import StatsPanel
from .ui.moe_flow import MoeFlowMixin

try:
    from . import tools as tools_mod
    from . import opencode_launcher
except Exception:
    tools_mod = None
    opencode_launcher = None


# 主题/配色方案已抽离到 src/themes.py，切换主题不改变布局尺寸。


CREATE_NO_WINDOW = 0x08000000


class MainWindow(MenuAboutMixin, ConfigIOMixin, AppPrefsMixin, TrayPillMixin, AgentToolsMixin, BatIOMixin, LaunchFlowMixin,
                 ModelProbeMixin, MoeFlowMixin, LayoutBasicMixin, GpuMixin, QMainWindow):
    tool_scan_done = pyqtSignal()
    model_scan_done = pyqtSignal()
    model_info = pyqtSignal(str, str)
    hf_info_done = pyqtSignal(str)
    gpu_detected = pyqtSignal()
    mtp_detected = pyqtSignal()
    chat_detected = pyqtSignal()
    vram_weights = pyqtSignal(list)   # A5: nvidia-smi 显存查询完成（整数权重列表）
    launcher_update_found = pyqtSignal(str)

    def __init__(self, base_dir):
        super().__init__()
        if getattr(sys, "frozen", False):
            # 打包后：可写数据放在 exe 所在目录；只读资源在 _MEIPASS 解压目录
            self.base_dir = os.path.dirname(sys.executable)
            self.resource_dir = getattr(sys, "_MEIPASS", self.base_dir)
        else:
            self.base_dir = base_dir
            self.resource_dir = base_dir
        self.cfg = Config(self.base_dir)
        self.server = ServerManager()
        self.monitor = SystemMonitor(self)
        self.monitor.log_dir = os.path.join(self.cfg.data_dir(), "logs")
        self._loading = False
        self._quitting = False
        # 关窗退出标记：后台线程（版本探测 / 监控 / 模型扫描 / 投机检测）的回调
        # 是排队投递的，窗口销毁后仍可能到达；置位后这些槽函数一律直接返回。
        # 没有它时实测反复开关窗口会概率性 0xC0000005 直接闪退。
        self._closing = False
        self._models = []
        self._aux = []          # 视觉投影 / 投机草稿头 / 标定文件（不进主模型下拉框）
        self._scan_hint = ""    # 扫描后要提示的用户问题，优先于计数文案显示
        self._tools_found = {}
        self._tools_ready = {}
        self._tool_rows = []
        self._last_selected_tool = None
        self._agent_chat_dialog = None
        self._agent_suggest_dialog = None
        self._task_dialog = None
        self._validate_dialog = None
        self._task_running = False
        self._tray = None
        self._tray_act_pill = None
        self._tray_act_start = None
        self._tray_act_stop = None
        self._pill = None
        self._pill_session_hidden = False
        self._pill_cache = {}            # 悬浮窗最近一次数据（未创建时缓存，创建后回填）

        # ---- 数据统计（功能 9）----
        self._stats_store = None
        self._stats_path = None
        self._running_model_name = ""    # 当前服务运行的模型名（统计归属）
        self._usage_pending = 0.0        # 本次运行累计时长（统计已在 tick 中逐笔计入，此值仅用于重置）
        self._mtp_cache = {}             # path -> (bool|None, [names])
        self._chat_cache = {}            # path -> (has_template|None, has_reasoning)
        self._chat_has_template = None   # 当前模型的模板能力（None=未检测/无法检测）
        self._chat_has_reasoning = False
        self._chat_caps = {}
        self._base_info_text = ""
        self._spec_cache = {}
        self._gpu_probe_pid = None       # --list-devices 探测进程 PID（残留检测需排除）

        # 数字框不响应鼠标滚轮：滚动窗口/参数区经过 spinbox 时不再误改数值
        # （上下箭头与直接输入仍然可用；动态创建的 GPU 权重框也一并覆盖）
        _app = QApplication.instance()
        if _app is not None:
            _app.installEventFilter(self)

        self._build_menu()
        self._build_ui()
        # MoE 卸载的状态字段与信号要先就位：_connect / _apply_config 里就会用到
        self.init_moe_flow()
        self.setWindowIcon(self._load_icon())
        self._connect()
        self._apply_config()
        self._apply_theme()
        # 上次记住的界面字号缩放（Ctrl+滚轮调的倍数）；出厂默认字号本身不变
        self._init_font_scale()
        self._restore_geometry()
        self._setup_tray()
        self.monitor.start()
        self.stats_panel.start()

        # 后台检测本地 llama-server 版本，完成后更新标题栏
        self._llama_ver_worker = _LlamaVersionWorker(self._launcher_exe(), self)
        self._llama_ver_worker.done.connect(self._on_llama_version)
        # 残留检测等版本探测结束后再做（探测进程本身也是 llama-server.exe，
        # 冷启动加载大 DLL 时可能 >1.5s，否则每次启动都会误报「残留进程」）。
        # 必须是挂在窗口下的 QTimer，不能用 QTimer.singleShot(600, ...)：后者没有父对象，
        # 窗口销毁后照样会触发，回调里又要建 QMessageBox / 读控件 → 概率性访问违例。
        self._residual_timer = QTimer(self)
        self._residual_timer.setSingleShot(True)
        self._residual_timer.timeout.connect(self._check_residual)
        self._llama_ver_worker.done.connect(self._arm_residual_check)
        self._llama_ver_worker.start()

        # 使用时长累计：服务运行期间每 5 秒记一笔（功能 9）
        self._usage_timer = QTimer(self)
        self._usage_timer.timeout.connect(self._tick_usage)
        self._usage_timer.start(5000)

        self._ensure_valid_llama_dir()
        self.refresh_models(keep_selection=True)
        self._set_running_state(False)
        self.scan_tools()
        self._log_file(t('程序启动'))
        self.statusBar().showMessage(t('就绪'))
        if not os.environ.get("LLAMA_LAUNCHER_NO_GPU_DETECT"):
            QTimer.singleShot(2000, self.detect_gpus)   # 启动时自动检测多显卡（功能 3）
            # 预热本机 llama.cpp 参数表：生成命令行时要靠它判断该写 --mlock 还是 -lm
            QTimer.singleShot(3000, self.prefetch_engine_flags)
        if not os.environ.get("LLAMA_LAUNCHER_NO_UPDATE_CHECK"):
            QTimer.singleShot(6000, self.check_launcher_update_silent)
        # 上一次自升级的结局（成功 / 失败并已回滚）：替换脚本自己没法弹框，这里补上
        QTimer.singleShot(1500, self.report_last_self_update)


    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(8, 8, 8, 8)

        # ---- 顶部标题卡（版本 / llama 版本 / 一句话定位）----
        hero = Card(padding=10, spacing=2)
        hero_row = QHBoxLayout()
        hero_row.setSpacing(10)
        _title = QLabel(t('LLama 启动器'))
        _title.setObjectName("SectionTitle")
        hero_row.addWidget(_title)
        _ver = Badge(f"v{__version__}", "info")
        hero_row.addWidget(_ver)
        _sub = QLabel(t('本地大模型控制台 · 模型 / 投机解码 / 下载 / 更新，一处搞定'))
        _sub.setObjectName("Muted")
        hero_row.addWidget(_sub)
        hero_row.addStretch(1)
        self.badge_service = Badge(t('服务未运行'), "neutral")
        hero_row.addWidget(self.badge_service)
        self.label_llama_ver = QLabel(t('llama: 检测中…'))
        self.label_llama_ver.setObjectName("Muted")
        hero_row.addWidget(self.label_llama_ver)
        # v0.8.0：右上角小工具按键 —— 点击打开 / 再点隐藏 AI 对话小窗
        self.btn_agent_mini = QPushButton(t('AI 对话'))
        self.btn_agent_mini.setCheckable(True)
        self.btn_agent_mini.setProperty("variant", "ghost")
        self.btn_agent_mini.setFixedHeight(26)
        self.btn_agent_mini.setMinimumWidth(76)
        self.btn_agent_mini.setToolTip(t('打开/隐藏 AI 对话小窗（先启动服务后可用）'))
        self.btn_agent_mini.clicked.connect(self._toggle_agent_mini)
        hero_row.addWidget(self.btn_agent_mini)
        hero.add_layout(hero_row)
        root.addWidget(hero)

        splitter_widget = QWidget()
        splitter_layout = QVBoxLayout(splitter_widget)
        splitter_layout.setContentsMargins(0, 0, 0, 0)
        splitter_layout.setSpacing(2)

        # ---- 顶部参数区（自然高度，折叠/展开随内容伸缩）----
        self.params_panel = QWidget()
        pw = QVBoxLayout(self.params_panel)
        pw.setContentsMargins(0, 0, 0, 0)

        self.box_basic = CollapsibleBox(t('基本参数'))
        self._build_basic(self.box_basic.layout())
        self.box_advanced = CollapsibleBox(t('高级参数'))
        self.box_advanced.set_collapsed(True)
        self._build_advanced(self.box_advanced.layout())
        self.box_gpu = CollapsibleBox(t('多显卡 (Multi-GPU)'))
        self.box_gpu.set_collapsed(True)
        self._build_gpu(self.box_gpu.layout())
        pw.addWidget(self.box_basic)
        pw.addWidget(self.box_advanced)
        pw.addWidget(self.box_gpu)
        pw.addStretch(1)

        self.box_basic.toggled.connect(self._reflow_window)
        self.box_gpu.toggled.connect(self._reflow_window)
        self.box_advanced.toggled.connect(self._reflow_window)

        splitter_layout.addWidget(self.params_panel, 0)

        # ---- 底部 Tab 区 ----
        tabs = QTabWidget()
        tabs.setMovable(True)   # 标签可拖动调整顺序
        self.tabs = tabs
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        # 界面里只留最近 5000 行：服务长时间跑下去日志能刷到几十万行，
        # 全塞进控件会把内存吃掉一大块（磁盘上的按天日志文件不受影响）。
        self.log_view.setMaximumBlockCount(5000)
        self.preview_view = QPlainTextEdit()
        self.preview_view.setReadOnly(True)
        # 命令预览拆成上下两栏：上半「逐条拆解」（左参数 / 右作用），下半完整命令行。
        # preview_view 保持原对象不变：导出 .bat 等功能仍直接读它。
        self.preview_tree = QTreeWidget()
        self.preview_tree.setColumnCount(2)
        self.preview_tree.setHeaderLabels([t('参数拆解'), t('目的与意义')])
        self.preview_tree.setRootIsDecorated(False)
        self.preview_tree.setAlternatingRowColors(True)
        self._preview_resizer = ColumnResizer(
            self.preview_tree, [430, 560], fill_col=1, min_width=200)
        self.preview_tree.setToolTip(t('左边是实际下发的每个参数，右边是它的作用；'
                                       '改任意设置这里都会跟着变'))
        self._preview_mono = QFont("Consolas")
        self._preview_mono.setStyleHint(QFont.StyleHint.Monospace)
        preview_caption = QLabel(t('完整命令行（可复制，也可从菜单导出为 .bat）'))
        preview_caption.setObjectName("Muted")
        self.preview_box = QWidget()
        pv = QVBoxLayout(self.preview_box)
        pv.setContentsMargins(6, 6, 6, 6)
        pv.setSpacing(4)
        # 上下两块之间可拖动：拆解表看长命令时要高一点，只看完整命令时压矮一点。
        self.preview_split = QSplitter(Qt.Orientation.Vertical, self.preview_box)
        self.preview_split.setChildrenCollapsible(False)
        self.preview_split.setHandleWidth(6)
        self.preview_split.addWidget(self.preview_tree)
        lower = QWidget()
        lv = QVBoxLayout(lower)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(4)
        lv.addWidget(preview_caption)
        lv.addWidget(self.preview_view, 1)
        self.preview_split.addWidget(lower)
        self.preview_split.setStretchFactor(0, 3)
        self.preview_split.setStretchFactor(1, 2)
        self.preview_split.setSizes([420, 260])
        pv.addWidget(self.preview_split)
        self.info_view = QTextBrowser()
        self.info_view.setReadOnly(True)
        self.info_view.setOpenExternalLinks(True)

        tool_tab = QWidget()
        tmain = QHBoxLayout(tool_tab)
        tmain.setContentsMargins(0, 0, 0, 0)
        tmain.setSpacing(10)

        # v0.8.0：左侧 Agent 操作区（启动文件只读修改建议；AI 分析；AI 调优；默认工具）
        left_panel = QWidget()
        left_panel.setFixedWidth(292)
        lp = QVBoxLayout(left_panel)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.setSpacing(8)
        _agent_title = QLabel(t('Agent 启动文件建议'))
        _agent_title.setObjectName("SectionTitle")
        lp.addWidget(_agent_title)
        _agent_tip = QLabel(t('只对启动脚本给出修改建议，不直接改写文件；AI 对话只给建议，AI 分析只出报告。启动服务后可用。'))
        _agent_tip.setObjectName("Muted")
        _agent_tip.setWordWrap(True)
        lp.addWidget(_agent_tip)

        self.btn_agent_suggest = QPushButton(t('启动文件修改建议'))
        self.btn_agent_suggest.setProperty("variant", "primary")
        self.btn_agent_suggest.setToolTip(
            t('打开启动文件修改建议窗口：选择 .bat/.cmd/.ps1/.sh 启动脚本，由本机模型给出修改建议；'
              '只读展示，不会改写或备份任何文件。'))
        self.btn_agent_suggest.clicked.connect(self._open_startup_suggestions)
        lp.addWidget(self.btn_agent_suggest)

        self.btn_agent_upgrade = QPushButton(t('系统自定义升级'))
        self.btn_agent_upgrade.setProperty("variant", "primary")
        self.btn_agent_upgrade.setToolTip(
            t('调用本机大模型分析当前模型与硬件，提出更合理的配置并在校验后应用；'
              '只改本机支持且安全的参数。'))
        self.btn_agent_upgrade.clicked.connect(self._system_custom_upgrade)
        lp.addWidget(self.btn_agent_upgrade)

        self.btn_agent_validate = QPushButton(t('AI 分析启动文件'))
        self.btn_agent_validate.setProperty("variant", "ghost")
        self.btn_agent_validate.setToolTip(
            t('隐藏主窗体运行：先自主分析启动脚本，再由本机模型做 AI 分析，'
              '结果汇总到启动文件校验报告。'))
        self.btn_agent_validate.clicked.connect(self.open_bat_validator)
        lp.addWidget(self.btn_agent_validate)

        self.label_agent_ready = QLabel(t('正在检测工具…'))
        self.label_agent_ready.setObjectName("Muted")
        self.label_agent_ready.setWordWrap(True)
        lp.addWidget(self.label_agent_ready)

        self.btn_agent_open_ready = QPushButton(t('立即打开'))
        self.btn_agent_open_ready.setProperty("variant", "primary")
        self.btn_agent_open_ready.setEnabled(False)
        self.btn_agent_open_ready.setToolTip(t('启动服务后，打开已通过检测的 Agent 工具'))
        self.btn_agent_open_ready.clicked.connect(self._open_ready_agent_tool)
        lp.addWidget(self.btn_agent_open_ready)

        _default_lab = QLabel(t('底部「打开 Agent 工具」默认打开：'))
        _default_lab.setObjectName("Muted")
        _default_lab.setWordWrap(True)
        lp.addWidget(_default_lab)
        self.combo_default_agent_tool = QComboBox()
        self.combo_default_agent_tool.setToolTip(t('选择底部按钮默认启动的 Agent 工具（无需每次手动选中）'))
        self.combo_default_agent_tool.currentIndexChanged.connect(self._on_default_agent_tool_changed)
        lp.addWidget(self.combo_default_agent_tool)
        _ready_hint = QLabel(t('检测通过的工具会自动高亮，并启用「立即打开」；服务未启动时相关操作不可用。'))
        _ready_hint.setObjectName("Muted")
        _ready_hint.setWordWrap(True)
        lp.addWidget(_ready_hint)
        lp.addStretch(1)
        tmain.addWidget(left_panel)

        right_tools = QWidget()
        tt = QVBoxLayout(right_tools)
        tt.setContentsMargins(0, 0, 0, 0)
        tool_bar = QHBoxLayout()
        tip = QLabel(t('双击行 = 打开；选中行后可编辑/删除；路径在描述左侧，描述列会自动拉伸'))
        tip.setObjectName("Muted")
        tool_bar.addWidget(tip)
        tool_bar.addStretch(1)
        self.btn_tool_add = QPushButton(t('＋ 添加'))
        self.btn_tool_add.setProperty("variant", "primary")
        self.btn_tool_add.clicked.connect(self._add_agent_tool)
        self.btn_tool_edit = QPushButton(t('编辑'))
        self.btn_tool_edit.setProperty("variant", "ghost")
        self.btn_tool_edit.clicked.connect(self._edit_agent_tool)
        self.btn_tool_del = QPushButton(t('删除'))
        self.btn_tool_del.setProperty("variant", "danger")
        self.btn_tool_del.clicked.connect(self._delete_agent_tool)
        self.btn_tool_desc = QPushButton(t('自动更新描述'))
        self.btn_tool_desc.setProperty("variant", "ghost")
        self.btn_tool_desc.clicked.connect(self._auto_describe_tools)
        self.btn_tool_refresh = QPushButton(t('重新检测'))
        self.btn_tool_refresh.setProperty("variant", "ghost")
        self.btn_tool_refresh.clicked.connect(self.scan_tools)
        for b in (self.btn_tool_add, self.btn_tool_edit, self.btn_tool_del,
                  self.btn_tool_desc, self.btn_tool_refresh):
            tool_bar.addWidget(b)
        tt.addLayout(tool_bar)
        self.tool_table = QTableWidget(0, 5)
        self.tool_table.setHorizontalHeaderLabels([t('工具'), t('类型'), t('路径'), t('描述'), t('打开')])
        # 路径太长时从**中间**省略：显示成 C:\Users\…\opencode.exe
        # 原来是末尾省略 + 列只有 320px 且不可拖，长路径被压得只剩「C....」，等于没显示。
        # 完整路径本来就有悬停提示（_fill_tool_table 里给 path_item 设了 tooltip）。
        self.tool_table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self._tool_resizer = ColumnResizer(
            self.tool_table, [170, 70, 380, 300, 80], fill_col=3, min_width=60)
        self.tool_table.setAlternatingRowColors(True)
        self.tool_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tool_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tool_table.doubleClicked.connect(self._tool_table_double)
        self.tool_table.currentCellChanged.connect(self._on_tool_cell_changed)
        tt.addWidget(self.tool_table)
        tmain.addWidget(right_tools, 1)

        # ---- 运行日志 Tab（v0.6.5：页内直接给「清屏」，以前只能去菜单深处找）----
        log_tab = QWidget()
        lt = QVBoxLayout(log_tab)
        lt.setContentsMargins(0, 4, 0, 0)
        log_bar = QHBoxLayout()
        self.btn_log_clear = QPushButton(t('清屏'))
        self.btn_log_clear.setToolTip(
            t('清掉界面上显示的日志。磁盘上按天存放的日志文件不动，'
              '要翻历史用旁边的「打开日志目录」。'))
        log_bar.addWidget(self.btn_log_clear)
        self.btn_log_open = QPushButton(t('打开日志目录'))
        self.btn_log_open.setToolTip(t('打开 数据目录\\logs\\，里面是按天存放的完整运行日志。'))
        log_bar.addWidget(self.btn_log_open)
        log_bar.addStretch(1)
        lt.addLayout(log_bar)
        lt.addWidget(self.log_view)

        # ---- 模型信息 Tab（带联网查询按钮）----
        info_tab = QWidget()
        it = QVBoxLayout(info_tab)
        it.setContentsMargins(0, 0, 0, 0)
        info_bar = QHBoxLayout()
        self.check_hf_query = QCheckBox(t('联网查询'))
        self.check_hf_query.setToolTip(
            t('勾选后，每次选择模型都会自动联网查询 HuggingFace 补充信息（简介 / 下载量 / 点赞 / 标签等，结果本地缓存 7 天）。\n不勾选则只显示从本地 GGUF 头部解析的信息。'))
        info_bar.addWidget(self.check_hf_query)
        self.btn_hf = QPushButton(t('联网查询该模型'))
        self.btn_hf.setToolTip(t('用模型名联网搜索 HuggingFace，拉取简介/下载量/点赞等公开信息（本地缓存 7 天）'))
        info_bar.addWidget(self.btn_hf)
        info_bar.addStretch(1)
        it.addLayout(info_bar)
        it.addWidget(self.info_view)

        # ---- 模型下载 Tab（功能 5：HF unsloth 检索 + 断点续传下载）----
        self.download_tab = HFDownloadTab(self)

        # ---- 更新 llama.cpp Tab（功能 10）----
        self.updater_tab = UpdaterTab(self)

        self._tab_widgets = {}

        def _add_tab(widget, title, key):
            tabs.addTab(widget, title)
            self._tab_widgets[key] = widget

        _add_tab(log_tab, t('运行日志'), "log")
        _add_tab(self.preview_box, t('命令预览'), "preview")
        _add_tab(tool_tab, t('Agent 工具'), "tools")
        _add_tab(info_tab, t('模型信息'), "info")
        _add_tab(self.download_tab, t('模型下载'), "download")
        _add_tab(self.updater_tab, t('更新 llama.cpp'), "updater")
        self.tabs = tabs
        self.tabs.setMinimumHeight(ui_min(MIN_TABS_H))   # 功能区保底：参数区再挤也不许把它压没
        # 恢复上次的标签顺序，并在拖动后持久化
        self._restore_tab_order()
        tabs.tabBar().tabMoved.connect(self._on_tab_moved)
        splitter_layout.addWidget(self.tabs, 1)
        root.addWidget(splitter_widget)

        # ---- 主按钮区（C1: 双排 × 5 列共 10 个；广告位在网格右侧）----
        self.btn_start = QPushButton(t('启动服务'))
        self.btn_start.setToolTip(t('启动 llama-server（隐藏窗口后台运行），就绪后自动打开浏览器'))
        self.btn_stop = QPushButton(t('停止服务'))
        self.btn_stop.setToolTip(t('停止服务并清理进程树（模型跑飞/幻觉时一键终止）'))
        self.btn_web = QPushButton(t('打开网页'))
        self.btn_web.setToolTip(t('在浏览器中打开 llama.cpp Web 聊天界面'))
        self.btn_agent = QPushButton(t('打开 Agent 工具'))
        self.btn_agent.setToolTip(t('打开「Agent 工具」列表中当前选中（高亮）的工具'))
        self.btn_save = QPushButton(t('保存配置'))
        self.btn_save.setToolTip(t('将当前所有设置保存到 config.json（服务器参数、所选模型、视觉模型、工具路径、主题等），下次启动自动恢复'))
        self.btn_start.setProperty("variant", "primary")
        self.btn_stop.setProperty("variant", "danger")
        for _b in (self.btn_web, self.btn_agent, self.btn_save):
            _b.setProperty("variant", "ghost")
        # C1: 第 2 排 —— 校验启动文件 + 导入启动文件（7 号位）+ 导出启动文件 + 2 个占位按钮
        self.btn_validate_bat = QPushButton(t('AI 分析启动文件'))
        self.btn_validate_bat.setToolTip(
            t('选择启动脚本：先做静态校验与合理性体检，再由本机模型直接做 AI 分析，'
              '报告给出可行性结论、参数详解与修改建议。'))
        self.btn_import_file = QPushButton(t('导入启动文件'))
        self.btn_import_file.setToolTip(
            t('选择一个已有的 .bat/.cmd/.ps1/.sh/文本启动文件，解析其中的 llama-server 参数并应用到当前界面\n（模型、视觉模型、上下文、采样参数、对话模板等），等同「工具 → 导入启动文件 (.bat)…」。'))
        self.btn_export_file = QPushButton(t('导出启动文件'))
        self.btn_export_file.setToolTip(
            t('把当前模型与全部参数导出为可双击直接启动 llama-server 的 .bat 一键启动脚本，并在桌面创建带软件图标的快捷方式（等同「工具 → 导出一键启动 (.bat)」）'))
        # C1: 第 2 排 —— 校验启动文件 + 导入启动文件 + 导出启动文件 + 数据统计 + 1 个预留
        self.btn_stats = QPushButton(t('数据统计'))
        self.btn_stats.setToolTip(
            t('打开数据统计窗口：打开次数、使用时长、输入/输出 token，支持按小时 / 日 / 月查看（等同「工具 → 数据统计…」）'))
        _b = QPushButton(t('预留功能'))
        _b.setEnabled(False)
        _b.setToolTip(t('预留功能（暂未开放）'))
        self.btn_ph_3 = _b

        btn_grid = QGridLayout()
        btn_grid.setHorizontalSpacing(8)
        btn_grid.setVerticalSpacing(8)
        _row0 = [self.btn_start, self.btn_stop, self.btn_web, self.btn_agent, self.btn_save]
        _row1 = [self.btn_validate_bat, self.btn_import_file, self.btn_export_file,
                 self.btn_stats, self.btn_ph_3]
        for _r, _row in enumerate((_row0, _row1)):
            for _c, _b in enumerate(_row):
                # 中文 120px 够用；其他语言按内容自动加宽，避免裁字
                _b.setMinimumWidth(120)
                _b.setFixedHeight(36)
                btn_grid.addWidget(_b, _r, _c)

        # ---- 状态统计面板（广告位改造）：横排豆腐块 + 迷你曲线 + 广告⇄统计切换 ----
        # 广告图、切换按钮、最小宽度兜底都收进面板；顶栏高度固定（见下面 strip）
        self.stats_panel = StatsPanel(
            self.cfg,
            log_dir_getter=lambda: self.monitor.log_dir,
            ad_path=os.path.join(self.resource_dir, "assets", "ad.png"),
            on_mode_change=self.save_config,
            monitor=self.monitor)
        btns = QHBoxLayout()
        # 按钮网格垂直居中于固定高度顶栏（PyQt6 addLayout 不收对齐参数，用容器夹 stretch）
        grid_host = QWidget()
        gh = QVBoxLayout(grid_host)
        gh.setContentsMargins(0, 0, 0, 0)
        gh.addStretch(1)
        gh.addLayout(btn_grid)
        gh.addStretch(1)
        btns.addWidget(grid_host)
        btns.addSpacing(8)
        btns.addWidget(self.stats_panel, 1)
        # 顶栏（10 按钮 + 统计面板/广告）高度固定：纵向拉伸只由 splitter 吸收
        self.strip = QWidget()
        self.strip.setLayout(btns)
        self.strip.setFixedHeight(self.stats_panel.strip_height())
        root.addWidget(self.strip)

        # ---- 状态栏（左侧：当前模型路径；右侧：监控指标 + 主题切换灯泡）----
        sb = self.statusBar()

        # ---- 功能 1：当前选中模型的完整绝对路径 → 状态栏左侧（_on_model_changed 中更新）----
        self.label_model_path = QLabel(t('未选择模型'))
        self.label_model_path.setMaximumWidth(460)
        self.label_model_path.setToolTip(t('当前选中主模型的完整路径'))
        sb.addWidget(self.label_model_path)

        def _mk_label():
            lab = QLabel("")
            lab.setStyleSheet("color: #777; padding: 0 6px;")
            return lab

        self.btn_theme = QPushButton(t('🎨 主题'))
        self.btn_theme.setMinimumWidth(96)
        self.btn_theme.setProperty("variant", "ghost")
        self.btn_theme.setToolTip(t('选择配色方案：深色 / 浅色 / 橙色 / 绿色 / 灰色 / 棕色'))
        theme_menu = QMenu(self)
        for _key, _th in THEMES.items():
            _act = theme_menu.addAction(f"{_th['icon']} {_th['name']}")
            _act.triggered.connect(lambda _=False, k=_key: self.set_theme(k))
        self.btn_theme.setMenu(theme_menu)
        sb.addPermanentWidget(self.btn_theme)          # 最右

        self.label_api = _mk_label()
        self.label_api.setText(t('API 未运行'))
        self.label_api.setToolTip(t('外部工具（opencode 等）是否正在通过 API 请求模型'))
        sb.addPermanentWidget(self.label_api)

        self.label_model = _mk_label()
        self.label_model.setText(t('模型 未运行'))
        self.label_model.setToolTip(t('当前加载运行的模型'))
        sb.addPermanentWidget(self.label_model)

        self.label_vram = _mk_label()
        self.label_vram.setToolTip(t('显卡显存占用（已用/总，nvidia-smi）'))
        sb.addPermanentWidget(self.label_vram)

        self.label_mem = _mk_label()
        self.label_mem.setToolTip(t('系统内存占用'))
        sb.addPermanentWidget(self.label_mem)

        self.label_cpu = _mk_label()
        self.label_cpu.setToolTip(t('服务运行时显示 llama-server 进程 CPU 占用；未运行时显示系统 CPU'))
        sb.addPermanentWidget(self.label_cpu)          # 最左（靠近普通消息）

        self.setWindowTitle(t('LLama 启动器 v{0}').format(__version__))
        # 双排按钮网格 + 广告位需要较宽窗口，直接以目标尺寸初始化
        self.resize(1280, 1280)
        # 整窗最小高度：折叠/展开三个弹性区时，窗口只会「不够才长大」，永远不会被缩到这条线以下
        self.setMinimumHeight(ui_min(MIN_WINDOW_H))


    # ---------------------------------------------------- 监控槽（关窗后仍可能被投递）
    def _on_cpu_text(self, v):
        """状态栏 CPU：CPU 信号来自 1 秒节拍，关窗瞬间可能投递最后一次。"""
        if self._closing:
            return
        self.label_cpu.setText(f"CPU {v:.0f}%")

    def _on_api_text(self, text):
        """状态栏 API 状态：该信号由后台探测线程 emit，必须挡住退出后的迟到调用。"""
        if self._closing:
            return
        self.label_api.setText(text)

    def _on_monitor_model(self, name):
        """状态栏模型名 + 转发悬浮窗（model_changed 同样来自后台线程）。"""
        if self._closing:
            return
        self.label_model.setText(t('模型 {0}').format(name))
        self._update_pill("model", name)

    # ------------------------------------------------------------ helpers
    def _connect(self):
        self.server.log.connect(self._on_server_log)
        self.server.state.connect(self._on_server_state)
        self.server.healthy.connect(self._on_healthy)
        self.server.exited.connect(self._on_exited)
        self.model_scan_done.connect(self._on_model_scan_done)
        self.tool_scan_done.connect(self._on_tool_scan_done)
        self.model_info.connect(self._on_model_info)
        self.hf_info_done.connect(self._on_hf_info)

        # 状态栏 / 悬浮窗的监控槽一律走带 _closing 判断的方法：SystemMonitor 的
        # vram / api / model / speed 等信号是从后台探测线程 emit 的，关窗后还会投递一次。
        self.monitor.cpu_changed.connect(self._on_cpu_text)
        # 悬浮窗 CPU：系统整体负载（所有核心平均占用率）
        self.monitor.cpu_load_changed.connect(
            lambda v: self._update_pill("cpu", v))
        self.monitor.mem_changed.connect(self._on_mem)
        self.monitor.vram_changed.connect(self._on_vram)
        self.monitor.model_changed.connect(self._on_monitor_model)
        self.monitor.api_changed.connect(self._on_api_text)

        # 悬浮小窗：把监控信号缓存并转发到小窗（小窗尚未创建时先缓存，创建后回填）
        self.monitor.mem_raw_changed.connect(
            lambda u, t: self._update_pill("mem", u, t))
        self.monitor.vram_raw_changed.connect(
            lambda u, t: self._update_pill("vram", u, t))
        # MoE 预设要显存总量：监控每次采样都记一笔，点预设时零延迟（不用现调 nvidia-smi）
        self.monitor.vram_raw_changed.connect(self.on_vram_sample)
        self.monitor.gpu_util_changed.connect(
            lambda v: self._update_pill("gpu", v))
        self.monitor.speed_changed.connect(
            lambda v: self._update_pill("speed", v))
        self.monitor.api_busy_changed.connect(
            lambda n: self._update_pill("api_busy", n))

        self.btn_start.clicked.connect(self.start_server)
        self.btn_stop.clicked.connect(self.stop_server)
        self.btn_web.clicked.connect(self.open_web)
        self.btn_agent.clicked.connect(self.open_selected_agent_tool)
        self.btn_save.clicked.connect(self.save_config)
        self.btn_validate_bat.clicked.connect(self.open_bat_validator)   # C3
        self.btn_import_file.clicked.connect(self.import_bat)            # 7 号位：导入启动文件
        self.btn_export_file.clicked.connect(self.export_bat)            # 8 号位：导出启动文件
        self.btn_stats.clicked.connect(self.show_stats)                  # 9 号位：数据统计
        # 主题按钮改为弹出菜单（见 _build_ui 的 setMenu），无需 clicked 连接
        self.btn_hf.clicked.connect(self._query_hf_info)
        self.check_hf_query.toggled.connect(self._on_hf_query_toggled)

        self.act_start.triggered.connect(self.start_server)
        self.act_stop.triggered.connect(self.stop_server)
        self.act_quit.triggered.connect(self.quit_app)
        self.act_refresh.triggered.connect(lambda: self.refresh_models())
        self.act_validate_bat.triggered.connect(self.open_bat_validator)
        self.act_font_in.triggered.connect(lambda: self._zoom_font(1))
        self.act_font_out.triggered.connect(lambda: self._zoom_font(-1))
        self.act_font_reset.triggered.connect(self._reset_font_scale)
        self.act_open_dir.triggered.connect(self.open_model_dir)
        self.act_web.triggered.connect(self.open_web)
        self.act_api.triggered.connect(self.open_api)
        self.act_open_agent.triggered.connect(self.open_selected_agent_tool)
        self.act_clear_log.triggered.connect(self.clear_run_log)
        # 日志页顶部按钮（v0.6.5）：清屏 + 打开日志目录
        self.btn_log_clear.clicked.connect(self.clear_run_log)
        self.btn_log_open.clicked.connect(self.open_log_dir)
        self.act_open_log.triggered.connect(self.open_log_dir)
        self.act_export.triggered.connect(self.export_config)
        self.act_import.triggered.connect(self.import_config)
        self.act_export_bat.triggered.connect(self.export_bat)
        self.act_import_bat.triggered.connect(self.import_bat)
        self.act_export_preview_bat.triggered.connect(self.export_preview_bat)
        self.act_stats.triggered.connect(self.show_stats)
        self.act_about.triggered.connect(self.show_about)
        self.act_docs.triggered.connect(self.open_docs)
        self.act_update_now.triggered.connect(self._goto_updater)
        self.act_launcher_update.triggered.connect(self.show_launcher_update)
        self.launcher_update_found.connect(self._apply_launcher_update_hint)

        # 多显卡 / MTP / 排序（功能 1/3/4）+ A5 显存权重
        self.gpu_detected.connect(self._on_gpus_detected)
        self.mtp_detected.connect(self._on_mtp_detected)
        self.chat_detected.connect(self._on_chat_detected)
        self.check_jinja.toggled.connect(self._update_chat_controls)
        self.combo_moe.currentIndexChanged.connect(self._on_moe_changed)
        # v0.7.5：MoE 缓存自动适配开关联动 host 缓存输入框可用状态
        self.check_moe_cache_fit.toggled.connect(self._on_moe_changed)
        # MoE 卸载预设（v0.6.5）：选档位就按本机资源算 N / 缓存；手动改任何一项退回「不套用」
        self.combo_moe_preset.currentIndexChanged.connect(self.on_moe_preset_changed)
        self.combo_moe.currentIndexChanged.connect(self.on_moe_manual)
        self.spin_moe_layers.valueChanged.connect(self.on_moe_manual)
        self.spin_moe_cache.valueChanged.connect(self.on_moe_manual)
        self.check_residual.toggled.connect(self._save_startup_prefs)
        self.check_port_hint.toggled.connect(self._save_startup_prefs)
        self.check_launcher_update.toggled.connect(self._save_startup_prefs)
        self.check_hover_pill.toggled.connect(self._on_pill_hover_toggled)
        # 局域网共享 / HTTPS / 本机 IP 提示
        self.check_lan.toggled.connect(self._on_lan_toggled)
        self.check_ssl.toggled.connect(self._on_ssl_toggled)
        self.edit_host.textChanged.connect(self._on_host_edited)
        self.spin_port.valueChanged.connect(self._update_local_ip_label)
        self.btn_detect_gpus.clicked.connect(self.detect_gpus)
        self.vram_weights.connect(self._on_vram_weights)
        self.combo_sort.currentIndexChanged.connect(self._on_sort_changed)
        self.download_tab.models_changed.connect(
            lambda: self.refresh_models(keep_selection=True))

        self.combo_model.currentIndexChanged.connect(self._on_model_changed)
        self.combo_mmproj.currentIndexChanged.connect(self._on_mmproj_changed)
        # 投机解码：方式下拉、草稿选择、优先级排序、下载入口、辅助文件清单
        self.combo_spec.currentIndexChanged.connect(self._on_spec_changed)
        self.combo_draft.currentIndexChanged.connect(self._on_draft_changed)
        self.spin_spec_n.valueChanged.connect(self.update_preview)
        self.btn_spec_order.clicked.connect(self._edit_spec_order)
        self.btn_spec_download.clicked.connect(self._open_draft_downloader)
        self.btn_aux.clicked.connect(self._show_aux_files)
        self.combo_preset.currentIndexChanged.connect(self._on_preset_changed)
        self.spin_ctx.valueChanged.connect(self._on_ctx_manual)
        self.combo_sampling.currentIndexChanged.connect(self._on_sampling_preset)
        for w in (self.spin_temp, self.spin_topp, self.spin_topk, self.spin_rp):
            w.valueChanged.connect(self._on_sampling_manual)

        for w in self._param_widgets():
            for sig in ("currentIndexChanged", "valueChanged", "textChanged", "toggled"):
                if hasattr(w, sig):
                    try:
                        getattr(w, sig).connect(self.update_preview)
                    except Exception:
                        pass


    def showEvent(self, event):
        # 主窗口任何时候重新可见：清除悬浮窗「本次隐藏」状态
        self._pill_session_hidden = False
        super().showEvent(event)


    def quit_app(self):
        self._quitting = True
        if self._pill is not None:
            self._pill.hide()
        closed = self.close()
        if closed:
            # 隐藏到托盘后 close() 不会触发 lastWindowClosed，需显式退出事件循环
            QApplication.instance().quit()

    def closeEvent(self, event: QCloseEvent):
        if (not self._quitting and self._tray is not None
                and self.cfg.data.get("minimize_to_tray", True)):
            self.hide()
            self._update_tray_hover()
            self._tray.showMessage(
                t('LLama 启动器'), t('已最小化到托盘，双击图标或小窗返回主界面。服务仍在后台运行。'),
                QSystemTrayIcon.MessageIcon.Information, 2000)
            event.ignore()
            return
        self._flush_usage()
        self.save_config()
        self._log_file(t('程序退出'))
        if self.server.running:
            ret = QMessageBox.question(
                self, t('退出'), t('服务正在运行，退出时是否同时停止服务？'),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No |
                QMessageBox.StandardButton.Cancel)
            if ret == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if ret == QMessageBox.StandardButton.Yes:
                self.server.stop()
                self.monitor.set_server(None)
        # 走到这里已经确定要退出（隐藏到托盘、以及对话框点「取消」都在上面 return 了）。
        # 关掉所有周期性后台活动：监控 1 秒节拍会派生探测线程、用量统计每 5 秒写一次盘，
        # 窗口销毁后它们若再跑一次，回调就打在正在析构的界面上（实测反复开关窗口会
        # 概率性 0xC0000005 闪退）。_closing 同时挡住已在路上的排队信号。
        self._closing = True
        self.monitor.stop()
        self._residual_timer.stop()
        self._usage_timer.stop()
        super().closeEvent(event)
