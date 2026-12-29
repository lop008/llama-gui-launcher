# -*- coding: utf-8 -*-
"""状态统计面板（广告位改造）：横排豆腐块 + 迷你曲线 + 广告⇄统计切换。

布局约束（2026-12-08 与用户确认）：
- 横排豆腐块：每块 = 标题 + 主数字 + 副数字 + 状态圆点 + 迷你曲线；当前 4 块
  （速度 / GPU / 内存 / 温度），块列表数据驱动，未来扩到 6 块加条目即可；
- 顶栏（10 按钮 + 本面板）高度为固定值（main_window 的 strip 容器），
  纵向拉伸只由 splitter 吸收，这条带一个像素不动；
- 窗口最小宽度与本面板度量走 ui_min 字号缩放：文字放大时块宽 / 曲线高 /
  最小宽度一起放大，窗口经 setMinimumWidth 跟随变化；
- 切换按钮切「广告 ⇄ 状态统计」，选择写进 config 的 side_panel_mode。
颜色语义见 stats_state：绿=有效 蓝=运行 橙=紧张 红=危机 紫=报错。
"""
import os
import subprocess
import threading
import time

from PyQt6.QtCore import QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from ..i18n import t
from ..stats_state import Ring, classify, worst
from ..system_monitor import (RE_EVAL_LINE, RE_PROMPT_EVAL,
                              parse_log_prefill_current, parse_log_request_stats)
from .widgets import _AspectImageLabel, ui_min

CREATE_NO_WINDOW = 0x08000000

COLORS = {"green": "#3ddc84", "blue": "#4da3ff", "orange": "#f5a623",
          "red": "#ff5252", "purple": "#b06fff"}

# nvidia-smi 一次查询拿全面板要的 GPU 指标（与 SystemMonitor 的查询错开字段）。
# 只采算力负载 / 显存 / 温度：功率不统计（用户 12-08 定：GPU 负载统计算力负载，不用统计功率）
SMI_FIELDS = ("utilization.gpu,memory.used,memory.total,temperature.gpu")

STRIP_H = 100      # 顶栏固定高度基准（100% 字号）；100 容纳速度块两行紧凑表形态 + 迷你曲线
TILE_MIN_W = 128   # 单块豆腐最小宽度基准
SPEED_TILE_MIN_W = 148  # 速度块文字更小且分两行，略加宽避免「输出/总量 + 数值」挤在一起
TABLE_FONT_PX = 11      # 速度块紧凑字号（全局 13px；两行后给底部迷你曲线留足高度）
SPARK_MIN_H = 22   # 迷你曲线高度底线基准（实际高度由布局拉伸吃剩余空间）
STRIP_BTN_W = 26   # 切换小图标按钮边长基准
AUTO_FLIP_MS = 30000  # 数据面板 ⇄ 广告 自动轮换间隔（用户 12-08 定：30 秒）
TILE_KEYS = ("speed", "gpu", "mem", "temp")
TITLES = {"speed": t('速度'), "gpu": t('GPU'), "mem": t('内存'), "temp": t('温度')}
# 速度块表式形态：两行，每行「方向 + 当前速度 + 总量」；t('总') 作总量前缀
TABLE_LABELS = {"speed": ((t('输出'), t('总')), (t('输入'), t('总')))}
TIPS = {
    "speed": t('第一行：输出实时速度与本次会话输出总量；第二行：输入实时速度（无则上次请求均速）'
               '与本次会话输入总量。总量在模型打开后起算，模型停止后清零。'),
    "gpu": t('GPU 核心利用率与显存占用（nvidia-smi，每 2 秒）；紫色 = nvidia-smi 读取失败。'),
    "mem": t('系统内存占用量与比率（psutil）。'),
    "temp": t('GPU 温度（nvidia-smi）与 CPU 温度（ACPI 热区参考值，非封装温度：'
              'Windows 无驱动拿不到更准的）；每 2 秒。'),
}


class SparkLine(QWidget):
    """迷你曲线：多条折线共用同一纵向刻度（互相可比），颜色逐线指定。

    单线豆腐块传一条（取值, 状态色）；温度块传两条：绿=CPU、蓝=GPU
    （用户 12-08 定）。空序列不画；缺源的线自然缺席。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._series = []
        sp = self.sizePolicy()
        sp.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
        sp.setVerticalPolicy(QSizePolicy.Policy.Expanding)
        self.setSizePolicy(sp)
        self.setMinimumHeight(ui_min(SPARK_MIN_H))

    def set_data(self, vals, color):
        self.set_series([(vals, color)])

    def set_series(self, series):
        self._series = [(list(v), c) for v, c in series]
        self.update()

    def series_count(self):
        return len(self._series)

    def paintEvent(self, ev):
        super().paintEvent(ev)
        w, h = self.width(), self.height()
        drawn = [s for s in self._series if len(s[0]) >= 2]
        if w <= 4 or h <= 2 or not drawn:
            return
        allv = [v for vals, _ in drawn for v in vals]
        lo, hi = min(allv), max(allv)
        span = (hi - lo) or 1.0
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for vals, color in drawn:
            n = len(vals)
            poly = QPolygonF()
            for i, v in enumerate(vals):
                x = 1.0 + (w - 2.0) * i / (n - 1)
                y = h - 1.0 - (h - 2.0) * (v - lo) / span
                poly.append(QPointF(x, y))
            p.setPen(QPen(QColor(color), 1.4))
            p.drawPolyline(poly)


class ToggleIconButton(QPushButton):
    """小图标切换按钮：两条反向横箭头（切换/轮换语义），矢量绘制。

    替换早期的竖排文字条（用户 12-08：换成一个小图标）。不依赖字体或图标
    文件；悬停 / 按下态借 QPushButton 的样式表；尺寸在 relayout 里锁正方形。
    """

    def paintEvent(self, ev):
        super().paintEvent(ev)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        pen = QPen(QColor("#9fb3c8"), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        x0, x1 = w * 0.28, w * 0.72
        y1, y2 = h * 0.36, h * 0.64
        ah = w * 0.14                       # 箭头翼长
        p.drawLine(QPointF(x0, y1), QPointF(x1, y1))          # 上箭头：向右
        p.drawLine(QPointF(x1 - ah, y1 - ah), QPointF(x1, y1))
        p.drawLine(QPointF(x1 - ah, y1 + ah), QPointF(x1, y1))
        p.drawLine(QPointF(x1, y2), QPointF(x0, y2))          # 下箭头：向左
        p.drawLine(QPointF(x0 + ah, y2 - ah), QPointF(x0, y2))
        p.drawLine(QPointF(x0 + ah, y2 + ah), QPointF(x0, y2))


class Tile(QFrame):
    """一块豆腐：标题与主数字同行、副数字一行、迷你曲线吃剩全部高度。

    table=True 时为速度块（紧凑两行：输出行 / 输入行，每行「方向 + 当前速度 +
    总量」），文字字号小于全局字号，把纵向空间让给底部迷你曲线；
    其余块保持大数字形态。
    """

    def __init__(self, key, parent=None, table=False):
        super().__init__(parent)
        self.key = key
        self.table = table
        self._state = "green"
        lay = QVBoxLayout(self)
        if table:
            lay.setContentsMargins(4, 4, 4, 4)
            lay.setSpacing(2)
        else:
            lay.setContentsMargins(6, 6, 6, 6)
            lay.setSpacing(3)
        self._compact_labels = []
        if table:
            self.row_vals = []
            # apply_table(vals) 顺序：当前输出、输出总量、当前输入、输入总量；
            # 排成两行后仍按该顺序放入 row_vals，外部调用无需改动。
            for row_i, (lab_cur, lab_tot) in enumerate(TABLE_LABELS[key]):
                row = QHBoxLayout()
                row.setSpacing(2)
                lab_a = self._table_label(lab_cur, muted=True)
                row.addWidget(lab_a)
                val_a = self._table_label("—")
                row.addWidget(val_a)
                row.addStretch(1)
                lab_b = self._table_label(lab_tot, muted=True)
                row.addWidget(lab_b)
                val_b = self._table_label("—")
                row.addWidget(val_b)
                self.row_vals.extend([val_a, val_b])
                if row_i == 0:
                    self.dot = QLabel()
                    self.dot.setFixedSize(8, 8)
                    row.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)
                lay.addLayout(row)
        else:
            row1 = QHBoxLayout()
            row1.setSpacing(4)
            self.title_lab = QLabel(TITLES[key])
            self.title_lab.setObjectName("Muted")
            row1.addWidget(self.title_lab)
            row1.addStretch(1)
            self.main_lab = QLabel("—")
            f = self.main_lab.font()
            f.setBold(True)
            # 12-09：主数字小一号——块宽约 138px，原字号下「21.5/24.0 GB」右缘裁切
            f.setPointSizeF(max(8.0, f.pointSizeF() - 1))
            self.main_lab.setFont(f)
            row1.addWidget(self.main_lab)
            self.dot = QLabel()
            self.dot.setFixedSize(8, 8)
            row1.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)
            lay.addLayout(row1)
            self.sub_lab = QLabel("—")
            self.sub_lab.setObjectName("Muted")
            lay.addWidget(self.sub_lab)
        self.spark = SparkLine()
        lay.addWidget(self.spark, 1)          # 曲线吃掉剩余高度（设计升级：给图形让位）
        if table:
            # 启动时 StatsPanel.relayout 未必立即调用，先把速度块最小宽度立住
            self.setMinimumWidth(ui_min(SPEED_TILE_MIN_W))
        self._apply_state()

    def _table_label(self, text, muted=False):
        lab = QLabel(text)
        if muted:
            lab.setObjectName("Muted")
        # 全局 QSS 的 QWidget{font-size:13px} 会覆盖 QFont，这里用内联字号确保
        # 紧凑字号生效；只设 font-size 时会保留 Muted 的前景色。数字用 Segoe UI
        # 比默认中文字体的拉丁字形窄，避免两行文字在窄块里横向裁切。
        lab.setStyleSheet(self._table_css())
        self._compact_labels.append(lab)
        return lab

    @staticmethod
    def _table_css():
        return ("font-family:'Segoe UI','Microsoft YaHei UI'; font-size:%dpx;"
                % ui_min(TABLE_FONT_PX))

    def _apply_state(self):
        self.dot.setStyleSheet(
            "background:%s; border-radius:4px;" % COLORS[self._state])

    def apply(self, main, sub, state, series):
        """series: [(取值列表, 颜色), ...]；单线块传一条状态色线。"""
        self.main_lab.setText(main)
        self.sub_lab.setText(sub)
        self._state = state
        self._apply_state()
        self.spark.set_series(series)

    def apply_table(self, vals, state, series):
        """表式块：vals 顺序同前（当前输出、输出总量、当前输入、输入总量），
        界面上合并为输出/输入两行显示。"""
        for lab, txt in zip(self.row_vals, vals):
            lab.setText(txt)
        self._state = state
        self._apply_state()
        self.spark.set_series(series)

    def relayout(self):
        self.setMinimumWidth(ui_min(SPEED_TILE_MIN_W if self.table else TILE_MIN_W))
        if self._compact_labels:
            css = self._table_css()
            for lab in self._compact_labels:
                lab.setStyleSheet(css)
        self.spark.setMinimumHeight(ui_min(SPARK_MIN_H))


class StatsPanel(QWidget):
    """广告位改造后的状态统计面板：统计模式（豆腐块）与广告模式（原图）可切换。"""

    _sampled = pyqtSignal(dict)

    def __init__(self, cfg, log_dir_getter=None, ad_path=None,
                 on_mode_change=None, monitor=None, parent=None):
        super().__init__(parent)
        self._cfg = cfg
        self._log_dir_getter = log_dir_getter
        self._on_mode_change = on_mode_change
        self._sampled.connect(self._on_sample)
        self._busy = False
        self._tick_n = 0
        self._rings = {k: Ring() for k in TILE_KEYS + ("temp_cpu",)}
        self._prev_io = None
        self._cpu_temp = None            # ACPI 热区缓存（10 秒刷一次）
        self._cpu_temp_busy = False
        # 速度块四行数据源：实时输出速度接悬浮窗同款信号；总量=本次会话临时统计
        self._live_dec = 0.0
        self._server_up = None            # None=未知；True/False=服务运行态（转换时清/起总量）
        self._log_path = None
        self._log_pos = 0
        self._log_dec_tot = 0
        self._log_pre_tot = 0
        self._monitor = monitor          # 运行态读取（会话总量起算/清零）；八轮教训：漏存会炸采样线程
        if monitor is not None:
            monitor.speed_changed.connect(self._on_live_speed)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        # 标题不写（用户 12-08 定：状态统计不用写）；色标语义挂面板 tooltip
        self.setToolTip(t('颜色语义：绿=有效 蓝=运行 橙=紧张 红=危机 紫=报错'))
        # 切换小图标按钮放左缘、垂直居中（用户 12-08：竖条换小图标）；
        # 30 秒自动轮换，手动切换记住选择
        self.btn_toggle = ToggleIconButton()
        self.btn_toggle.setToolTip(
            t('每 30 秒自动轮换：数据面板 ⇄ 广告；手动切换立即生效并记住选择'))
        self.btn_toggle.setFixedSize(ui_min(STRIP_BTN_W), ui_min(STRIP_BTN_W))
        self.btn_toggle.clicked.connect(self._toggle_mode)
        lay.addWidget(self.btn_toggle, 0, Qt.AlignmentFlag.AlignVCenter)

        self.tiles_box = QWidget()
        tl = QHBoxLayout(self.tiles_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(5)
        self.tiles = {}
        for key in TILE_KEYS:
            tile = Tile(key, table=(key == "speed"))
            if key == "temp":
                # 温度块（用户 12-09 九轮）：无主数字；第二行一行写
                # 「GPU: x°, CPU: y°」——主数字隐藏、副行升为值行
                tile.main_lab.setVisible(False)
                tile.sub_lab.setObjectName("")
            tile.setToolTip(TIPS[key])
            self.tiles[key] = tile
            tl.addWidget(tile, 1)
        lay.addWidget(self.tiles_box, 1)

        # 广告内容（原广告位）：切到广告模式时显示这一块
        self.label_ad = _AspectImageLabel()
        self.label_ad.setMinimumWidth(160)
        self.label_ad.setToolTip(
            t('广告位。放入 assets/ad.png 即可替换为你的图片（按宽度等比缩放，不会纵向拉伸）。'))
        pm = None
        if ad_path and os.path.isfile(ad_path):
            from PyQt6.QtGui import QPixmap
            pm = QPixmap(ad_path)
        if pm is not None and not pm.isNull():
            self.label_ad.set_source_pixmap(pm)
        else:
            self.label_ad.setText(t('广告位'))
            self.label_ad.setStyleSheet(
                "background:#0a1322; color:#2f5a75; border:1px dashed #1d4f7a; font-size:12px;")
        lay.addWidget(self.label_ad, 1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        # 30 秒自动轮换（数据面板 ⇄ 广告）；手动切换不靠它，但会重置它的计时
        self._auto = QTimer(self)
        self._auto.timeout.connect(self._auto_flip)
        self._mode = "stats"
        self._apply_mode(str((cfg.data or {}).get("side_panel_mode") or "stats"))

    # ------------------------------------------------------------ 采样
    def start(self):
        # 采样永不因广告模式暂停：用户 12-08 定「数据面板的数据要一直统计」，
        # 广告显示期间环缓冲照常进点，切回时曲线是连续的。
        self._timer.start(2000)
        self._auto.start(AUTO_FLIP_MS)
        self._refresh_cpu_temp()

    def stop(self):
        self._timer.stop()
        self._auto.stop()

    def _tick(self):
        self._tick_n += 1
        if self._tick_n % 5 == 0:
            self._refresh_cpu_temp()
        if self._busy:
            return
        self._busy = True
        threading.Thread(target=self._compute_safe, daemon=True).start()

    def _compute_safe(self):
        """采样线程不许死：异常也吞掉并复位 busy，下一轮重采。

        八轮教训：_compute 曾在线程里抛 AttributeError 把线程打死、_busy 卡 True，
        面板永远停在初始「—」占位（用户截图「数据都没有了」）。
        """
        try:
            self._compute()
        except Exception:
            pass
        finally:
            self._busy = False

    def _compute(self):
        d = {"gpu_ok": False, "smi": None}
        try:
            r = subprocess.run(
                ["nvidia-smi", "--query-gpu=" + SMI_FIELDS,
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=6,
                errors="replace", creationflags=CREATE_NO_WINDOW)
            if r.returncode == 0 and r.stdout.strip():
                util = mem_u = mem_t = temp = 0
                got = False
                for line in r.stdout.strip().splitlines():
                    p = [x.strip() for x in line.split(",")]
                    if len(p) < 4:
                        continue
                    try:
                        util = max(util, int(float(p[0])))
                        mem_u += int(float(p[1]))
                        mem_t += int(float(p[2]))
                        temp = max(temp, float(p[3]))
                        got = True
                    except ValueError:
                        continue
                if got:
                    d["gpu_ok"] = True
                    d["smi"] = {"util": util, "mem_u": mem_u, "mem_t": mem_t,
                                "temp": temp}
        except Exception:
            pass
        d["ram_pct"] = None
        try:
            import psutil
            d["cpu_load"] = psutil.cpu_percent(None)
            vm = psutil.virtual_memory()
            d["ram_used_gb"] = vm.used / 2 ** 30
            d["ram_total_gb"] = vm.total / 2 ** 30
            d["ram_pct"] = vm.percent
            io = psutil.disk_io_counters()
            if self._prev_io is not None:
                d["disk_r"] = max(0, io.read_bytes - self._prev_io[0]) / 2 ** 20
                d["disk_w"] = max(0, io.write_bytes - self._prev_io[1]) / 2 ** 20
            self._prev_io = (io.read_bytes, io.write_bytes)
        except Exception:
            pass
        d["speed_dec"] = d["speed_pre"] = None
        log_dir = self._log_dir_getter() if self._log_dir_getter else None
        path = None
        if log_dir:
            path = os.path.join(
                log_dir, t('运行日志-{0}.log').format(time.strftime('%Y%m%d')))
        # 本次会话口径（用户 12-08 八轮定）：模型打开→从现在起算；模型停止→清零。
        # 运行态转换在这里检测（monitor.running），不需要启动/停止流程额外接线。
        up = bool(self._monitor.running) if self._monitor is not None else True
        if up != self._server_up:
            self._server_up = up
            self._log_dec_tot = self._log_pre_tot = 0
            if up and path and os.path.isfile(path):
                self._log_path = path
                self._log_pos = os.path.getsize(path)   # 起算前的历史行不算
        tail = None
        if path:
            try:
                tail = self._sync_log(path)
            except Exception:
                tail = None
        if up:
            d["speed_dec"], d["speed_pre"] = parse_log_request_stats(tail or b"")
            live_pre = parse_log_prefill_current(tail) if tail else None
            d["cur_in"] = live_pre if live_pre is not None else (d["speed_pre"] or 0.0)
            d["cur_out"] = self._live_dec
        else:
            # 模型已停：临时统计清零（当前速度也归零，不显陈旧值）
            d["cur_in"] = 0.0
            d["cur_out"] = 0.0
        d["tot_out"] = self._log_dec_tot
        d["tot_in"] = self._log_pre_tot
        d["cpu_temp"] = self._cpu_temp
        self._sampled.emit(d)

    def _sync_log(self, path):
        """增量累计日志里的每请求 token 数（速度块的两个总量），返回尾部字节。

        只读上次偏移之后的新行累加，不重解析全文件。总量是「本次会话」口径
        （用户 12-08 八轮定）：起算/清零由 _compute 的运行态转换负责，这里换文件
        （跨天滚动）只把偏移归零、总量继续累加。
        """
        if not os.path.isfile(path):
            return None
        if path != self._log_path:
            self._log_path, self._log_pos = path, 0
        with open(path, "rb") as f:
            f.seek(self._log_pos)
            chunk = f.read()
            self._log_pos = f.tell()
        if chunk:
            for line in chunk.decode("utf-8", "ignore").splitlines():
                m = RE_PROMPT_EVAL.search(line)
                if m:
                    try:
                        self._log_pre_tot += int(m.group(2))
                    except ValueError:
                        pass
                    continue
                m = RE_EVAL_LINE.search(line)
                if m:
                    try:
                        self._log_dec_tot += int(m.group(2))
                    except ValueError:
                        pass
        return chunk[-65536:]

    def _on_live_speed(self, v):
        """悬浮窗同款实时解码速度信号 → 速度块第一行。"""
        self._live_dec = float(v or 0.0)

    def _refresh_cpu_temp(self):
        """ACPI 热区温度（root/wmi）：Windows 无驱动时唯一来源，取最热的一个热区。

        失败保留旧值（不闪紫）；从未成功过则保持 None → 副行显示「—」。
        """
        if self._cpu_temp_busy:
            return
        self._cpu_temp_busy = True

        def work():
            try:
                r = subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     "Get-CimInstance -Namespace root/wmi -ClassName "
                     "MSAcpi_ThermalZoneTemperature | "
                     "ForEach-Object { $_.CurrentTemperature }"],
                    capture_output=True, text=True, timeout=10,
                    errors="replace", creationflags=CREATE_NO_WINDOW)
                temps = []
                for tok in (r.stdout or "").split():
                    try:
                        c = int(tok) / 10.0 - 273.15
                    except ValueError:
                        continue
                    if 0.0 <= c <= 120.0:
                        temps.append(c)
                if temps:
                    self._cpu_temp = max(temps)
            except Exception:
                pass
            finally:
                self._cpu_temp_busy = False

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ 呈现
    def _on_sample(self, d):
        self._busy = False
        smi = d.get("smi") or {}
        # 1) 速度：四行表——当前输出 / 输出总量 / 当前输入 / 输入总量
        cur_out = d.get("cur_out") or 0.0
        cur_in = d.get("cur_in") or 0.0
        tot_out = d.get("tot_out") or 0
        tot_in = d.get("tot_in") or 0
        self._rings["speed"].push(cur_out)
        st = worst([classify("speed_dec", cur_out), classify("speed_pre", cur_in)])
        self.tiles["speed"].apply_table(
            ["%.1f tok/s" % cur_out, "{:,.0f}".format(tot_out),
             "%.1f tok/s" % cur_in, "{:,.0f}".format(tot_in)],
            st, [(self._rings["speed"].values(), COLORS[st])])
        # 2) GPU：主行显存当前/总量，第二行 显存% · 算力%
        if smi:
            util = smi["util"]
            pct = (smi["mem_u"] / smi["mem_t"] * 100.0) if smi["mem_t"] else 0.0
            self._rings["gpu"].push(util)
            st = worst([classify("gpu_load", util, True),
                        classify("vram_pct", pct, True)])
            self.tiles["gpu"].apply(
                "%.1f/%.0f GB" % (smi["mem_u"] / 1024.0, smi["mem_t"] / 1024.0),
                t('{0:.0f} % · 算力 {1:.0f} %').format(pct, util),
                st, [(self._rings["gpu"].values(), COLORS[st])])
        else:
            self.tiles["gpu"].apply("—", "—", "purple", [])
        # 3) 内存：主行当前/总量，第二行占比
        rp = d.get("ram_pct")
        self._rings["mem"].push(rp)
        if rp is None:
            self.tiles["mem"].apply("—", "—", "purple", [])
        else:
            st = classify("ram_pct", rp)
            self.tiles["mem"].apply(
                "%.1f/%.0f GB" % (d.get("ram_used_gb", 0.0),
                                  d.get("ram_total_gb", 0.0)),
                t('占比 {0:.0f} %').format(rp),
                st, [(self._rings["mem"].values(), COLORS[st])])
        # 4) 温度：无主数字；第二行一行写「GPU: x°, CPU: y°」（用户 12-09 九轮纠正：
        #    此前主行放大 CPU、副行只放 GPU 是改错了）；双曲线绿=CPU 蓝=GPU 共用刻度；
        #    CPU 缺失不连坐变紫，缺哪个就少写哪段
        gt = smi.get("temp") if smi else None
        ct = d.get("cpu_temp")
        self._rings["temp_cpu"].push(ct)
        self._rings["temp"].push(gt)
        states = [classify("gpu_temp", gt, gt is not None)]
        if ct is not None:
            states.append(classify("cpu_temp", ct, True))
        parts = []
        if gt is not None:
            parts.append('<span style="color:%s">GPU: %.0f°</span>'
                         % (COLORS["blue"], gt))
        if ct is not None:
            parts.append('<span style="color:%s">CPU: %.0f°</span>'
                         % (COLORS["green"], ct))
        self.tiles["temp"].apply(
            "", ", ".join(parts) if parts else "—",
            worst(states),
            [(self._rings["temp_cpu"].values(), COLORS["green"]),
             (self._rings["temp"].values(), COLORS["blue"])])

    # ------------------------------------------------------------ 模式 / 布局
    def _apply_mode(self, mode):
        self._mode = "ad" if mode == "ad" else "stats"
        self.tiles_box.setVisible(self._mode == "stats")
        self.label_ad.setVisible(self._mode == "ad")

    def _auto_flip(self):
        """30 秒自动轮换。不写 config：只有手动切换才记住选择。"""
        self._apply_mode("ad" if self._mode == "stats" else "stats")

    def _toggle_mode(self):
        self._apply_mode("ad" if self._mode == "stats" else "stats")
        if self._cfg is not None:
            self._cfg.data["side_panel_mode"] = self._mode
        if self._on_mode_change:
            self._on_mode_change()
        self._auto.start(AUTO_FLIP_MS)   # 手动切换后重新计 30 秒

    def mode(self):
        return self._mode

    def relayout(self):
        for tile in self.tiles.values():
            tile.relayout()
        self.btn_toggle.setFixedSize(ui_min(STRIP_BTN_W), ui_min(STRIP_BTN_W))

    def strip_height(self):
        """顶栏固定高度（随字号缩放）。"""
        return ui_min(STRIP_H)

    def min_width_floor(self):
        """窗口最小宽度兜底：边距 + 按钮网格 + 间距 + 4 块豆腐 + 竖条（保证数据展现完整）。"""
        tiles_w = sum(ui_min(SPEED_TILE_MIN_W if k == "speed" else TILE_MIN_W)
                      for k in TILE_KEYS)
        return (16 + 632 + 8 + tiles_w + 3 * 8
                + ui_min(STRIP_BTN_W) + 8)
