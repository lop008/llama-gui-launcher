# -*- coding: utf-8 -*-
"""对话模板与视觉投影探测 Mixin（从 model_probe.py 拆出）。"""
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


class ChatProbeMixin:
    # ---------------------------------------------------------- 对话模板（功能 8）

    def _chat_status_label(self, text, color="#8fd0ff"):
        if hasattr(self, "label_chat_status"):
            self.label_chat_status.setText(
                f'<span style="color:{color};"><u>{text}</u></span>')

    def _detect_chat_async(self, path):
        """后台读取 GGUF 的 tokenizer.chat_template，检测 Jinja / 思考开关 / 思考强度。"""
        if not path or not hasattr(self, "check_jinja"):
            return
        if self._chat_cache.get(path) is None:
            self._chat_status_label(t('模板检测中…'))

            def work():
                try:
                    caps = detect_chat_capabilities(path)
                except Exception:
                    caps = {"has_template": None, "thinking": False, "effort": False,
                            "efforts": [], "toggle_var": ""}
                self._chat_cache[path] = caps
                try:
                    self.chat_detected.emit()
                except RuntimeError:
                    pass

            threading.Thread(target=work, daemon=True).start()
        else:
            self._apply_chat_result(path)

    def _on_chat_detected(self):
        try:
            path = self.combo_model.currentData()
            if path and path in self._chat_cache:
                self._apply_chat_result(path)
        except Exception:
            pass  # 槽函数内异常不外抛

    def _apply_chat_result(self, path):
        caps = self._chat_cache.get(path) or {}
        if not hasattr(self, "check_jinja"):
            return
        tpl = caps.get("has_template")
        self._chat_has_template = tpl
        self._chat_caps = caps
        self._chat_has_reasoning = bool(caps.get("effort"))
        self._loading = True
        if tpl is None:
            # 无法检测：保持可用，允许用户手动决定
            self._chat_status_label(t('模板无法检测（文件不可读），可手动勾选'), "#ff9f6a")
            self.check_jinja.setEnabled(True)
        elif tpl is False:
            # 模型没有内置对话模板：不支持 --jinja，强制禁用
            self._chat_status_label(t('该模型无对话模板，不支持 --jinja'), "#ff9f6a")
            self.check_jinja.setChecked(False)
            self.check_jinja.setEnabled(False)
        else:
            if caps.get("effort"):
                levels = "/".join(caps.get("efforts") or ("low", "medium", "high"))
                self._chat_status_label(
                    t('✔ Jinja + 思考强度（{0}）').format(levels), "#7dffa8")
            elif caps.get("thinking"):
                self._chat_status_label(
                    t('✔ Jinja + 思考开关（该模板不支持档位）'), "#7dffa8")
            else:
                self._chat_status_label(t('✔ 支持 Jinja 模板（未检测到思考）'), "#7dffa8")
            self.check_jinja.setEnabled(True)
        self._loading = False
        self._update_chat_controls()
        self._refresh_info_view()

    def _rebuild_effort_combo(self, caps):
        """按模板实际支持的档位重建「思考强度」下拉。"""
        if not hasattr(self, "combo_reasoning"):
            return
        cur = self.combo_reasoning.currentData()
        levels = list(caps.get("efforts") or [])
        if not levels:
            levels = ["low", "medium", "high"]
        self.combo_reasoning.blockSignals(True)
        self.combo_reasoning.clear()
        self.combo_reasoning.addItem(t('不设置'), "")
        for lv in levels:
            self.combo_reasoning.addItem(lv, lv)
        idx = self.combo_reasoning.findData(cur)
        self.combo_reasoning.setCurrentIndex(idx if idx >= 0 else 0)
        self.combo_reasoning.blockSignals(False)

    def _update_chat_controls(self):
        """按「模型能力 + 是否启用 Jinja」联动思考开关/强度/预算的可选状态。

        - 模板支持 enable_thinking/thinking → 思考开关（--reasoning on/off/auto）可用；
        - 模板明确支持 reasoning_effort → 思考强度档位可用；
        - 仅支持思考开关的模型不再误开 low/medium/high。
        """
        if not hasattr(self, "combo_reasoning"):
            return
        caps = getattr(self, "_chat_caps", None) or {}
        has_tpl = getattr(self, "_chat_has_template", None)
        jinja_on = self.check_jinja.isChecked()
        tpl_ok = has_tpl is not False
        thinking_ok = tpl_ok and (bool(caps.get("thinking") or caps.get("effort")) or has_tpl is None)
        effort_ok = tpl_ok and bool(caps.get("effort"))
        self._rebuild_effort_combo(caps)
        if hasattr(self, "combo_thinking"):
            self.combo_thinking.setEnabled(thinking_ok)
            if not thinking_ok:
                self.combo_thinking.setToolTip(
                    t('当前模型的对话模板未检测到思考开关，无法设置思考模式。'))
            else:
                self.combo_thinking.setToolTip(
                    t('对应 llama-server 的 --reasoning：on=强制思考，off=关闭思考，auto=按模板/请求决定。'))
        self.combo_reasoning.setEnabled(jinja_on and effort_ok)
        self.spin_reasoning_budget.setEnabled(thinking_ok)
        if not effort_ok and self.combo_reasoning.currentIndex() != 0:
            # 模型不支持档位：界面已禁用，但旧配置可能还留着 medium/high；
            # 清回「不设置」，避免把无效参数静默下发给服务端。
            self.combo_reasoning.blockSignals(True)
            self.combo_reasoning.setCurrentIndex(0)
            self.combo_reasoning.blockSignals(False)
        if not jinja_on:
            self.combo_reasoning.setToolTip(
                t('思考强度需要先勾选「启用 Jinja 模板」才会生效。'))
        elif not effort_ok:
            self.combo_reasoning.setToolTip(
                t('当前模型的对话模板没有 reasoning_effort 变量：只支持思考开/关，不支持 low/medium/high 档位。'))
        else:
            self.combo_reasoning.setToolTip(
                t('传给对话模板的 reasoning_effort 变量（--chat-template-kwargs）。\n'
                  '档位来自模型模板实际支持的取值；不同模型不完全一样。\n'
                  '「不设置」= 不传该参数（使用模板默认）。'))

    def _on_mmproj_changed(self):
        self.cfg.data["mmproj"] = self.combo_mmproj.currentData() or None
        self._update_mmproj_warn()
        self.update_preview()

    def _embedding_length(self, path):
        """读取模型的文本嵌入维度（mmproj 用 projection_dim，主模型用 embedding_length）。"""
        if not path:
            return None
        if not hasattr(self, "_emb_cache"):
            self._emb_cache = {}
        if path not in self._emb_cache:
            try:
                info = read_gguf_info(path) or {}
                self._emb_cache[path] = info.get("projection_dim") or info.get("embedding_length")
            except Exception:
                self._emb_cache[path] = None
        return self._emb_cache[path]

    def _mmproj_mismatch(self, model_path, mmproj_path):
        """返回 (模型维度, 视觉模型维度)；不匹配返回元组，匹配/未知返回 None。"""
        if not mmproj_path:
            return None
        me = self._embedding_length(model_path)
        pe = self._embedding_length(mmproj_path)
        if me is not None and pe is not None and me != pe:
            return (me, pe)
        return None

    def _same_dir_mmprojs(self, model_path):
        """与当前主模型同目录的视觉投影文件（用来判断「这个模型能不能看图」）。"""
        if not model_path:
            return []
        d = os.path.dirname(str(model_path))
        return [m for m in getattr(self, "_aux", [])
                if m.dir == d and m.role == ROLE_MMPROJ]

    def _update_mmproj_warn(self):
        if not hasattr(self, "label_mmproj_warn"):
            return
        model_path = self.combo_model.currentData()
        mmproj_path = self.combo_mmproj.currentData()
        mm = self._mmproj_mismatch(model_path, mmproj_path)
        if mm:
            self.label_mmproj_warn.setText(
                t('⚠ 主模型与视觉模型维度不匹配 ({0} vs {1})，可能无法加载，请更换视觉模型').format(mm[0], mm[1]))
            self.label_mmproj_warn.setToolTip(
                t('llama.cpp 要求主模型与 mmproj 的嵌入维度（embedding_length）一致。'))
        elif mmproj_path is None and self._same_dir_mmprojs(model_path):
            # 例如 Inkling 2：文本主干里不含视觉塔，看图能力全在 mmproj-*.gguf 里，
            # 用户不知道这一点就会一直留空，误以为模型不支持图片。
            self.label_mmproj_warn.setText(
                t('ℹ 该模型带视觉投影文件：选上才能看图（只做纯对话可以留空）'))
            self.label_mmproj_warn.setToolTip(
                t('同目录发现了 mmproj 视觉投影，说明这个模型支持看图。'
                  '不选 = 只当纯文本模型用。'))
        else:
            self.label_mmproj_warn.setText("")
            self.label_mmproj_warn.setToolTip("")
