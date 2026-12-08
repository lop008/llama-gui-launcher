# -*- coding: utf-8 -*-
"""状态统计面板的纯逻辑层：指标状态分色 + 历史环形缓冲（不依赖 Qt，可单测）。

颜色语义（2026-12-08 用户定）：
    green  有效 —— 健康 / 空闲但正常
    blue   运行 —— 正在生成 / 传输 / 有负载活动
    orange 紧张 —— 逼近阈值
    red    危机 —— 超过阈值
    purple 报错 —— 数据源缺失或读取失败
"""

STATES = ("green", "blue", "orange", "red", "purple")
_RANK = {s: i for i, s in enumerate(STATES)}

# 阈值表：指标 → (橙线, 红线)。不在表里的指标只分「有效(绿) / 运行(蓝)」。
THRESHOLDS = {
    "gpu_temp": (70.0, 85.0),
    "cpu_temp": (75.0, 90.0),
    "vram_pct": (85.0, 95.0),
    "ram_pct": (85.0, 95.0),
    "power_pct": (80.0, 95.0),
    "cpu_load": (85.0, 97.0),
}

# 「运行」判定表：取值大于 0 即视为有活动 → 蓝；等于 0 → 绿。
ACTIVE_ABOVE = ("speed_dec", "speed_pre", "gpu_load", "disk_r", "disk_w", "pcie_mb")


def classify(metric, value, source_ok=True):
    """单个指标的状态色。source_ok=False → purple（报错）。"""
    if not source_ok:
        return "purple"
    th = THRESHOLDS.get(metric)
    if th and value is not None:
        if value >= th[1]:
            return "red"
        if value >= th[0]:
            return "orange"
    if metric in ACTIVE_ABOVE:
        return "blue" if (value or 0) > 0 else "green"
    return "green"


def worst(states):
    """一块豆腐的颜色 = 组内最严重的一个（purple > red > orange > blue > green）。"""
    out = "green"
    for s in states:
        if _RANK.get(s, 0) > _RANK.get(out, 0):
            out = s
    return out


class Ring:
    """迷你曲线用的定长历史环；None 不入点（保持上一段曲线不断线）。"""

    def __init__(self, cap=60):
        self.cap = int(cap)
        self.data = []

    def push(self, value):
        if value is None:
            return
        try:
            self.data.append(float(value))
        except (TypeError, ValueError):
            return
        if len(self.data) > self.cap:
            self.data.pop(0)

    def values(self):
        return list(self.data)
