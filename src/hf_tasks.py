# -*- coding: utf-8 -*-
"""HuggingFace 下载页：下载队列、进度与日志。"""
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




class HfTasksMixin:
    # ------------------------------------------------------------- 下载队列
    def _repo_dir(self, repo_id=None):
        rid = repo_id or self._cur_repo_id
        name = (rid.split("/")[-1] if rid else "hf").strip() or "hf"
        return os.path.join(self._save_dir(), name)

    def _dest_for(self, repo_id, path):
        rel = str(path).replace("\\", "/").split("/")
        return os.path.join(self._repo_dir(repo_id), *rel)

    def _enqueue_path(self, rid, path, item=None):
        if not path:
            return
        dest = self._dest_for(rid, path)
        try:
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
        except OSError as e:
            QMessageBox.warning(self.mw, t('提示'), t('无法创建目录：\n{0}').format(e))
            return
        key = f"{rid}::{path}"
        st = self._file_state.get(key)
        if st and item is not None:
            st["item"] = item
        if st:
            st["item"].setText(3, t('排队中…'))
        url = hf_browse.file_url(rid, path)
        self._log(t('加入下载: {0} → {1}').format(path, dest))
        self.downloader.enqueue(url, dest, label=key)

    # ------------------------------------------------------------- 进度回调
    def _on_task_started(self, label):
        st = self._file_state.get(label)
        if st:
            try:
                st["item"].setText(3, "0%")
            except RuntimeError:
                pass
        self._log(t('开始下载: ') + label)

    def _on_progress(self, label, done, total, speed):
        st = self._file_state.get(label)
        if not st:
            return
        if total > 0:
            pct = int(done * 100 // max(1, total))
            txt = f"{human_size(done)} / {human_size(total)}  ({pct}%)"
        else:
            txt = human_size(done)
        if speed > 0:
            txt += f"  {human_size(speed)}/s"
        try:
            st["item"].setText(3, txt)
        except RuntimeError:
            pass

    def _on_task_done(self, label, path):
        st = self._file_state.get(label)
        if st:
            st["installed"] = True
            try:
                st["item"].setText(2, t('已安装'))
                st["item"].setForeground(2, QBrush(QColor("#43d17a")))
                st["item"].setText(3, t('已安装'))
                st["item"].setCheckState(0, Qt.CheckState.Unchecked)
            except RuntimeError:
                pass
        self._log(t('✔ 下载完成: {0}').format(path))
        self.models_changed.emit()

    def _on_task_failed(self, label, err):
        st = self._file_state.get(label)
        if st:
            try:
                st["item"].setText(3, t('失败'))
            except RuntimeError:
                pass
        self._log(t('✘ 下载失败: {0} — {1}').format(label, err))

    def _on_queue_empty(self):
        self.btn_search.setEnabled(True)
        self._log(t('队列已全部完成'))

    # ------------------------------------------------------------- 其他
    def _open_download_dir(self):
        d = self._repo_dir() if self._cur_repo_id else self._save_dir()
        try:
            os.makedirs(d, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))
        except OSError as e:
            QMessageBox.critical(self.mw, t('错误'), t('无法打开下载目录：\n{0}').format(e))

    def _browse_dir(self):
        d = QFileDialog.getExistingDirectory(
            self.mw, t('选择模型保存目录'), self._save_dir() or os.path.expanduser("~"))
        if d:
            self._auto_save_dir = False
            self.edit_save_dir.setText(d)
            self.mw.cfg.data["hf_download_dir"] = d

    def _log(self, text):
        try:
            from datetime import datetime
            self.log_view.appendPlainText(f"[{datetime.now():%H:%M:%S}] {text}")
        except RuntimeError:
            pass
