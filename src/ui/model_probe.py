# -*- coding: utf-8 -*-
"""模型目录列表与基础选择 Mixin（投机解码/对话/辅助信息拆到独立 Mixin）。"""
"""模型目录列表与能力检测：投机解码（MTP/DFlash/n-gram）/ 对话模板 / 视觉投影配对 / 模型信息 / HF 查询。"""

import html
import os
import re
import threading

from collections import Counter
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)
from .. import hf_info
from ..gguf_reader import (classify_gguf, detect_chat_capabilities, detect_chat_features,
                           format_gguf_info, read_gguf_info)
from ..i18n import t
from ..model_scanner import (
    ROLE_DRAFT, ROLE_IMATRIX, ROLE_MMPROJ, ROLE_MODEL, drafts_for, find_mmproj_for, human_size,
    role_label, scan_models, sort_models,
)
from ..spec_decode import (
    SPEC_CLI, SPEC_IDS, ST_NEED_DRAFT, ST_NO, ST_NO_ENGINE, ST_OK, draft_matches_model,
    engine_spec_types, model_spec_support, pick_auto, spec_label, spec_selectable,
)
from .draft_download import DraftDownloadDialog
from .widgets import SpecOrderDialog


CREATE_NO_WINDOW = 0x08000000
from .spec_probe import SpecProbeMixin
from .chat_probe import ChatProbeMixin
from .model_aux import ModelAuxMixin


class ModelProbeMixin(ModelAuxMixin, ChatProbeMixin, SpecProbeMixin):
    def _on_sort_changed(self, _idx):
        """切换排序方式（功能 1）：保存设置并对当前列表重新排序。"""
        if self._loading or not hasattr(self, "combo_model"):
            return
        mode = ("dir_name", "size_desc", "name")[self.combo_sort.currentIndex()]
        self.cfg.data["model_sort"] = mode
        keep = self.combo_model.currentData()
        self._rebuild_model_combos(keep)

    def refresh_models(self, keep_selection=False):
        llama_dir = self.edit_dir.text().strip()
        if not llama_dir or not os.path.isdir(llama_dir):
            self._models, self._aux = [], []
            self._scan_error = t('模型目录无效')
            self._rebuild_model_combos(None)
            return

        self._scan_gen = getattr(self, "_scan_gen", 0) + 1
        gen = self._scan_gen
        self._pending_keep = keep_selection
        self._scan_error = None

        def work():
            ms, aux = [], []
            err = None
            try:
                ms, aux = scan_models(llama_dir)
            except Exception as e:
                err = str(e)
            if gen != getattr(self, "_scan_gen", 0):
                return  # 过期扫描，丢弃
            if err is not None:
                self._scan_error = err
            else:
                self._models, self._aux = ms, aux
            self.model_scan_done.emit()

        threading.Thread(target=work, daemon=True).start()
        self.statusBar().showMessage(t('正在扫描模型目录…'), 2000)

    def _aux_summary(self):
        """辅助文件计数摘要（视觉投影 / 投机草稿头 / 标定文件），用于状态栏与按钮提示。"""
        mm = sum(1 for a in self._aux if a.role == ROLE_MMPROJ)
        dr = sum(1 for a in self._aux if a.role == ROLE_DRAFT)
        im = sum(1 for a in self._aux if a.role == ROLE_IMATRIX)
        return mm, dr, im

    def _on_model_scan_done(self):
        if getattr(self, "_closing", False):
            return          # 扫描线程结束时窗口可能已经关掉了
        keep_path = self.cfg.data.get("model", "") if self._pending_keep else None
        self._pending_keep = False
        err = getattr(self, "_scan_error", None)
        self._scan_error = None
        self._rebuild_model_combos(keep_path)
        if err:
            self.statusBar().showMessage(t('扫描出错: {0}').format(err), 5000)
            self._log_file(t('[扫描] 出错: {0}').format(err))
        else:
            hint = getattr(self, "_scan_hint", "")
            self._scan_hint = ""
            if hint:      # 主模型指向辅助文件之类的提醒优先显示，不被计数文案盖掉
                self._status_tip(hint, 10000, hold=True)
            else:
                mm, dr, im = self._aux_summary()
                if dr or im:
                    self._status_tip(
                        t('发现 {0} 个模型, {1} 个视觉模型, {2} 个草稿头, {3} 个标定文件').format(
                            len(self._models), mm, dr, im), 4000)
                else:
                    self._status_tip(
                        t('发现 {0} 个模型, {1} 个视觉模型').format(len(self._models), mm), 4000)
        self.update_preview()

    def _rebuild_model_combos(self, keep_path):
        self._loading = True
        # 排序（功能 1）：目录+文件名 / 大小降序 / 名称
        sort_models(self._models, self.cfg.data.get("model_sort", "dir_name"))
        self.combo_model.blockSignals(True)
        self.combo_model.clear()
        for m in self._models:
            # 多文件分片模型（功能 8）：只显示第一个启动文件，大小显示整组总和
            size = getattr(m, "group_size", None) or m.size
            label = f"{m.name}  ({human_size(size)})"
            if getattr(m, "shard_idx", None):
                label += t('\u3000[多文件 {0} 片]').format(m.shard_total)
            self.combo_model.addItem(label, m.path)
        self.combo_model.blockSignals(False)
        # 规范化路径匹配（兼容配置里 / 与 \ 混用），并保留下载页加入的外部模型
        norm = {os.path.normcase(os.path.abspath(m.path)): i
                for i, m in enumerate(self._models)}
        target = None
        if keep_path:
            target = norm.get(os.path.normcase(os.path.abspath(keep_path)))
        if target is None and keep_path and os.path.isfile(keep_path):
            role, kind, _why = classify_gguf(keep_path)
            if role != ROLE_MODEL:
                # 老配置可能把视觉投影 / MTP 头存成了主模型：不再放回下拉框，提示重选。
                # 提示先存着，由 _on_model_scan_done 决定何时显示（否则会被计数文案盖掉）
                self._scan_hint = t('{0} 是{1}，已自动从主模型列表隐藏，请重新选择主模型').format(
                    os.path.basename(keep_path), role_label(role, kind))
                self._log_file(t('[扫描] 主模型指向辅助文件: {0}').format(keep_path))
                self._loading = False
                self._on_model_changed()
                return
        if target is not None:
            self.combo_model.setCurrentIndex(target)
        elif keep_path and os.path.isfile(keep_path):
            try:
                size = os.path.getsize(keep_path)
            except OSError:
                size = 0
            self.combo_model.addItem(
                t('{0}  ({1})\u3000[已下载]').format(os.path.basename(keep_path), human_size(size)),
                keep_path)
            self.combo_model.setCurrentIndex(self.combo_model.count() - 1)
        elif self._models:
            self.combo_model.setCurrentIndex(0)
        self._loading = False
        self._on_model_changed()

    def select_model_path(self, path):
        """供下载页调用：把已下载的模型设为主模型（不在扫描列表时临时加入下拉框）。"""
        if not path:
            return
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            QMessageBox.information(self, t('提示'), t('模型文件不存在：\n{0}').format(path))
            return
        for i in range(self.combo_model.count()):
            data = self.combo_model.itemData(i)
            if data and os.path.abspath(data) == path:
                self.combo_model.setCurrentIndex(i)
                self.statusBar().showMessage(t('已切换主模型：{0}').format(os.path.basename(path)), 5000)
                return
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        label = t('{0}  ({1})\u3000[已下载]').format(os.path.basename(path), human_size(size))
        self._loading = True
        self.combo_model.addItem(label, path)
        self._loading = False
        self.combo_model.setCurrentIndex(self.combo_model.count() - 1)
        self.statusBar().showMessage(t('已切换主模型：{0}').format(os.path.basename(path)), 5000)

    def _on_model_changed(self):
        path = self.combo_model.currentData()
        # A6: 显示当前选中模型的完整绝对路径（未选时显示「未选择模型」）
        if hasattr(self, "label_model_path"):
            self.label_model_path.setText(os.path.abspath(path) if path else t('未选择模型'))
        if not path:
            self._clear_info()
            self._update_mmproj_warn()
            self.refresh_moe_for_model("")
            return
        # 切换模型先清掉上一张能力卡，检测结果回来后再补
        self._chat_caps = {}
        self._base_info_text = ""
        if not self._loading:
            self.cfg.data["model"] = path
        model = next((m for m in self._models if m.path == path), None)
        # 功能 7：只显示与主模型同一目录下的视觉模型，保证配套一致
        # （扫描已按 GGUF 内容分流，这里再按 role 兜一层，避免不叫 mmproj 的投影文件混入）
        same_dir = [m for m in self._aux
                    if model is not None and m.dir == model.dir and m.role == ROLE_MMPROJ]
        auto = find_mmproj_for(model, same_dir)
        dup = {n for n, c in Counter(m.name for m in same_dir).items() if c > 1}
        self._loading = True
        self.combo_mmproj.blockSignals(True)
        self.combo_mmproj.clear()
        self.combo_mmproj.addItem(t('（不使用）'), None)
        sel = 0
        for m in same_dir:
            label = m.name
            if m.name in dup:
                label = f"{m.name} ({os.path.basename(m.dir)})"
            idx = self.combo_mmproj.count()
            self.combo_mmproj.addItem(f"{label}  ({human_size(m.size)})", m.path)
            self.combo_mmproj.setItemData(idx, m.path, Qt.ItemDataRole.ToolTipRole)
            if auto and m.path == auto.path:
                sel = idx
        self.combo_mmproj.setCurrentIndex(sel)
        self.cfg.data["mmproj"] = auto.path if auto else None
        self.combo_mmproj.blockSignals(False)
        self._loading = False
        self._update_mmproj_warn()
        self.update_preview()
        self._load_model_info(path)
        # MoE 卸载是否适用（稠密模型要整套置灰）+ 按当前预设重算，放后台判
        self.refresh_moe_for_model(path)
        # 功能 4：后台检测该模型是否含 MTP 张量
        self._detect_mtp_async(path)
        # 功能 8：后台检测该模型的对话模板能力（Jinja / 思考强度）
        self._detect_chat_async(path)
