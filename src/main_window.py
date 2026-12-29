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
from .ui.main_ui_build import MainUiBuildMixin

try:
    from . import tools as tools_mod
    from . import opencode_launcher
except Exception:
    tools_mod = None
    opencode_launcher = None


# 主题/配色方案已抽离到 src/themes.py，切换主题不改变布局尺寸。


CREATE_NO_WINDOW = 0x08000000


class MainWindow(MenuAboutMixin, ConfigIOMixin, AppPrefsMixin, TrayPillMixin, AgentToolsMixin, BatIOMixin, LaunchFlowMixin,
                 ModelProbeMixin, MoeFlowMixin, LayoutBasicMixin, MainUiBuildMixin, GpuMixin, QMainWindow):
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
