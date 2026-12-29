# -*- coding: utf-8 -*-
"""系统监控底层探测与速度解析（从 system_monitor.py 拆出）。"""
"""系统状态监控：CPU / 内存 / 显存 / GPU 负载 / 输出速度 / 运行模型 / API 活动。

优先使用 psutil；若未安装则用 Windows API（ctypes）兜底，保证任何环境可运行。

输出速度（tok/s）：llama-server 没有现成实时接口，按以下策略推算——
1. 新版服务端 /slots 提供 n_decoded 时，按计数增量实时计算（每秒，不依赖
   is_processing 字段）；
2. 否则轮询 /metrics（需服务端以 --metrics 启动，计数器 tokens_predicted_total
   等两次采样差分；连续失败 30 秒后自动重试）；
3. /metrics 不可用时退回解析运行日志：解码取 eval time 行均速，预填充取
   prompt processing 行的实时速度。
"""
import ctypes
import os
import re
import subprocess
import threading
import time
from ctypes import wintypes

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from .i18n import t

CREATE_NO_WINDOW = 0x08000000

try:
    import psutil
    HAS_PSUTIL = True
except Exception:
    HAS_PSUTIL = False


# ---------------------------------------------------------------- ctypes 兜底
_kernel32 = ctypes.windll.kernel32
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    def as_int(self):
        return (self.dwHighDateTime << 32) | self.dwLowDateTime


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _mem_status():
    m = MEMORYSTATUSEX()
    m.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    if _kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return m.dwMemoryLoad, m.ullTotalPhys, m.ullTotalPhys - m.ullAvailPhys
    return 0.0, 0, 0


def _proc_working_set(pid):
    h = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return 0
    try:
        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
        if _kernel32.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            return int(pmc.WorkingSetSize)
        return 0
    finally:
        _kernel32.CloseHandle(h)


def _proc_cpu_ticks(pid):
    h = _kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return None
    try:
        c, e, k, u = FILETIME(), FILETIME(), FILETIME(), FILETIME()
        if _kernel32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
            return k.as_int() + u.as_int()
        return None
    finally:
        _kernel32.CloseHandle(h)


def _system_cpu_ticks():
    idle, k, u = FILETIME(), FILETIME(), FILETIME()
    if _kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(k), ctypes.byref(u)):
        return idle.as_int(), k.as_int(), u.as_int()
    return None


# ---------------------------------------------------------------- 输出速度推算
# 日志回退：eval time = 407.32 ms / 24 tokens（排除 prompt eval time 行）
RE_EVAL_LINE = re.compile(
    r'(?<!prompt )eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*(?:runs?|tokens?)',
    re.IGNORECASE)
# 预填充进度行：prompt processing, n_tokens = 322, ... / 55.86 tokens per second
RE_PROMPT_PROG = re.compile(
    r'prompt processing.*?([\d.]+)\s*tokens per second', re.IGNORECASE)
# 每请求预填充均速行：prompt eval time = 123.45 ms / 555 tokens ( 4501.23 tokens per second)
# （与 RE_EVAL_LINE 的 (?<!prompt ) 回看互补：那条排掉 prompt eval，这条只认 prompt eval）
RE_PROMPT_EVAL = re.compile(
    r'prompt eval time\s*=\s*([\d.]+)\s*ms\s*/\s*(\d+)\s*(?:runs?|tokens?)',
    re.IGNORECASE)
RE_LOG_TS = re.compile(r'\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]')


def parse_log_request_stats(data):
    """从运行日志字节推算最近一次请求的「解码 / 预填充」均速（状态统计面板口径）。

    倒序扫最近 200 行，两种行各取第一条命中；返回 (解码, 预填充)，未命中为 None。
    口径与 parse_log_tail_speed 的 eval 行一致：tokens / (ms / 1000)。
    """
    try:
        text = data.decode("utf-8", "ignore")
    except Exception:
        return None, None
    dec = pre = None
    for line in reversed(text.splitlines()[-200:]):
        if dec is None:
            m = RE_EVAL_LINE.search(line)
            if m:
                try:
                    ms, n = float(m.group(1)), int(m.group(2))
                    if ms > 0 and n > 0:
                        dec = n / (ms / 1000.0)
                except ValueError:
                    pass
        if pre is None:
            m = RE_PROMPT_EVAL.search(line)
            if m:
                try:
                    ms, n = float(m.group(1)), int(m.group(2))
                    if ms > 0 and n > 0:
                        pre = n / (ms / 1000.0)
                except ValueError:
                    pass
        if dec is not None and pre is not None:
            break
    return dec, pre


def parse_metrics_generated(text):
    """从 /metrics 文本提取「已生成 token」计数器总和（含多标签系列）。

    兼容不同版本命名：llama:generated_tokens_total / llama:ngenerated_tokens_total /
    llama:predicted_total 等；按名称含 generated 或 predicted 且不含秒/毫秒类单位筛选。
    无匹配返回 None。"""
    total = None
    for line in text.splitlines():
        if not line or line[0] == "#" or " " not in line:
            continue
        name, _, val = line.rpartition(" ")
        low = name.lower()
        hit_gen = "generated" in low and "second" not in low and "_ms" not in low
        hit_pred = "predicted" in low and "second" not in low and "_ms" not in low
        if not (hit_gen or hit_pred):
            continue
        try:
            v = float(val)
        except ValueError:
            continue
        total = v if total is None else total + v
    return total


def parse_log_tail_speed(data):
    """从运行日志尾部字节推算当前输出速度（tok/s）。

    倒序扫描最近日志行，取第一条有效速度行：
    - eval time 行：整段生成的均速 = tokens / (ms/1000)；
    - prompt processing 行：预填充实时速度（该构建只在解码结束时打印 eval 行，
      生成过程中只能靠这类行显示速度）。
    命中行时间戳距今超过 8 秒视为生成已结束，返回 0。无有效行返回 None。"""
    try:
        text = data.decode("utf-8", "ignore")
    except Exception:
        return None
    lines = text.splitlines()
    for line in reversed(lines[-200:]):
        m = RE_EVAL_LINE.search(line)
        speed = None
        if m:
            try:
                ms, n = float(m.group(1)), int(m.group(2))
            except ValueError:
                continue
            if ms > 0 and n > 0:
                speed = n / (ms / 1000.0)
        else:
            m = RE_PROMPT_PROG.search(line)
            if m:
                try:
                    speed = float(m.group(1))
                except ValueError:
                    continue
        if speed is None:
            continue
        ts = RE_LOG_TS.search(line)
        if ts:
            try:
                t = time.mktime(time.strptime(ts.group(1), "%Y-%m-%d %H:%M:%S"))
                if time.time() - t > 8:
                    return 0.0
            except (ValueError, OverflowError):
                pass
        return speed
    return None


def parse_log_prefill_current(data):
    """当前输入（预填充）速度：尾部新鲜的 prompt processing 进度行（≤8 秒）取实时
    速率；否则退到最近一条 prompt eval 行的均速；都没有返回 None。
    """
    try:
        text = data.decode("utf-8", "ignore")
    except Exception:
        return None
    lines = text.splitlines()[-200:]
    for line in reversed(lines):
        m = RE_PROMPT_PROG.search(line)
        if not m:
            continue
        ts = RE_LOG_TS.search(line)
        if not ts:
            continue
        try:
            t = time.mktime(time.strptime(ts.group(1), "%Y-%m-%d %H:%M:%S"))
        except (ValueError, OverflowError):
            continue
        if time.time() - t > 8:
            continue
        try:
            return float(m.group(1))
        except ValueError:
            continue
    return parse_log_request_stats(data)[1]


# ---------------------------------------------------------------- 监控器
