# -*- coding: utf-8 -*-
"""统计面板基础控件：迷你曲线、切换按钮、豆腐块（从 stats_panel.py 拆出）。"""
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
