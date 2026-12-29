# -*- coding: utf-8 -*-
"""投机解码探测 Mixin（从 model_probe.py 拆出）。"""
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


class SpecProbeMixin:
    # ---------------------------------------------------------- 投机解码（v0.5.15）

    def _spec_status(self, text, color="#8fd0ff"):
        """投机解码状态提示：颜色 + 下划线（富文本），与对话模板那行同一套视觉。"""
        note = getattr(self, "_spec_note", "")
        if note:
            self._spec_note = ""          # 一次性附注：说一次就够，不长期挂在界面上
            text = text + "<br>" + note
        if hasattr(self, "label_spec_status"):
            self.label_spec_status.setText(
                f'<span style="color:{color};"><u>{text}</u></span>')

    def _spec_cache_map(self):
        if getattr(self, "_spec_cache", None) is None:
            self._spec_cache = {}
        return self._spec_cache

    def _spec_order(self):
        """「自动」的优先级顺序 = 用户在下拉里拖出来的顺序；没列出的补在后面。"""
        out = []
        for sid in (self.cfg.data.get("spec_order") or []):
            sid = str(sid)
            if sid in SPEC_CLI and sid not in out:
                out.append(sid)
        return out + [s for s in SPEC_IDS if s not in out]

    def _drafts_for_path(self, path):
        """同目录、与该主模型命名配套的草稿头（按配套度+类型优先级排好序）。"""
        if not path:
            return []
        info = next((m for m in (getattr(self, "_models", []) or [])
                     if getattr(m, "path", None) == path), None)
        return drafts_for(info, getattr(self, "_aux", []) or []) if info else []

    def _rebuild_spec_combo(self):
        """填「投机解码」下拉：不启用 / 自动 + 各方式（顺序 = 自动优先级）。"""
        if not hasattr(self, "combo_spec"):
            return
        want = self.combo_spec.currentData() or self._spec_mode()
        # 配置里存着的方式对当前模型可能已经不可用（本机 llama-server 不认 / 模型没那结构）：
        # 直接落到「自动」，别让下拉停在一个灰掉的取值上。
        if not spec_selectable({r["id"]: r for r in self._spec_rows()}.get(want)):
            want = "auto"
        self.combo_spec.blockSignals(True)
        self.combo_spec.clear()
        self.combo_spec.addItem(t('不启用'), "off")
        self.combo_spec.addItem(t('自动（推荐）'), "auto")
        for sid in self._spec_order():
            self.combo_spec.addItem(spec_label(sid) or sid, sid)
        idx = self.combo_spec.findData(want)
        self.combo_spec.setCurrentIndex(idx if idx >= 0 else 1)
        self.combo_spec.blockSignals(False)

    def _spec_mode(self):
        """配置里的模式；老配置已由 config._migrate 把 mtp 勾选迁成 spec_mode。"""
        mode = str(self.cfg.data.get("server", {}).get("spec_mode") or "off")
        return mode if mode in ("off", "auto") or mode in SPEC_CLI else "off"

    def _save_spec_order(self, ids):
        """保存「自动」的优先级顺序并让界面同步。"""
        self.cfg.data["spec_order"] = list(ids)
        self.cfg.save()
        self._rebuild_spec_combo()
        self._update_spec_ui()
        self._status_tip(t('「自动」的优先级已保存'), 4000)

    def _edit_spec_order(self):
        """「排序」按钮：在弹窗里拖动或用 ▲▼ 调整「自动」的优先级。"""
        order = self._spec_order()
        rows = [(spec_label(sid) or sid, sid) for sid in order]
        dlg = SpecOrderDialog(self, rows, current_order=order, default_order=list(SPEC_IDS))
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new = dlg.ordered_values()
        if new and new != order:
            self._save_spec_order(new)

    def _spec_item_tip(self, sid, r):
        """下拉里每一项的悬停说明（含可用状态与原因）。"""
        if sid == "off":
            return t('不下发 --spec-type，纯自回归生成。')
        if sid == "auto":
            return t('按「排序」里设定的顺序，从上往下挑第一个当前可用的方式。')
        if r is None:
            return ""
        mark = {ST_OK: '✔', ST_NEED_DRAFT: '⚠', ST_NO_ENGINE: '✖', ST_NO: '—'}.get(r["state"], "")
        if r["state"] == ST_OK and not r.get("valid", True):
            mark = '⚠'
        line = " ".join(x for x in (mark, r["label"], r["reason"]) if x)
        if r.get("match_reason"):
            line += "\n" + t('与主模型：{0}').format(r["match_reason"])
        if r.get("draft"):
            line += "\n" + t('草稿文件: {0}').format(r["draft"])
        return line

    def _spec_status_text(self, mode, by_id):
        """状态标签文案与颜色：绿=可用，橙=缺草稿/没检测到，红=本机不支持。"""
        if mode in (None, "off"):
            return t('未启用（选「自动」通常能白捡一段加速）'), "#8a8a8a"
        if mode == "auto":
            sid, _cli, _draft = pick_auto(self._spec_rows(), self._spec_order())
            if not sid:
                return t('当前模型没有可用的投机方式（可下载草稿，或改用 n-gram）'), "#ff9f6a"
            row = {r["id"]: r for r in self._spec_rows()}.get(sid) or {}
            return t('自动 → {0}：{1}').format(spec_label(sid) or sid,
                                               row.get("reason", "")), "#7dffa8"
        r = by_id.get(mode)
        if r is None:
            return t('检测中…'), "#8fd0ff"
        label = r["label"] or spec_label(mode)
        color = {ST_OK: "#7dffa8", ST_NEED_DRAFT: "#ff9f6a",
                 ST_NO_ENGINE: "#ff6a6a", ST_NO: "#ff9f6a"}.get(r["state"], "#8fd0ff")
        mark = {ST_OK: '✔', ST_NEED_DRAFT: '⚠', ST_NO_ENGINE: '✖', ST_NO: '—'}.get(r["state"], "")
        if r["state"] == ST_OK and not r.get("valid", True):
            color, mark = "#ff9f6a", '⚠'
            return t('{0} {1}：{2}').format(mark, label, r.get("match_reason") or t('草稿与主模型不匹配')), color
        return t('{0} {1}：{2}').format(mark, label, r["reason"]), color

    def _rebuild_draft_combo(self, mode):
        """草稿下拉：列出同目录的全部草稿头，并标注配套状态。

        以前只有「需要草稿」的方式才启用下拉，导致刚下载完草稿却选不了。
        现在「自动 / MTP / 具体方式」都可见：自动配对仍是默认项，手动选择优先。
        """
        if not hasattr(self, "combo_draft"):
            return
        sid = mode if mode in SPEC_CLI else None
        needs = bool(sid) and SPEC_CLI[sid][1]
        model_path = self.combo_model.currentData() if hasattr(self, "combo_model") else None
        cur = self.combo_draft.currentData()
        self.combo_draft.blockSignals(True)
        self.combo_draft.clear()

        if sid and str(sid).startswith("ngram"):
            self.combo_draft.addItem(t('（无需草稿文件）'), None)
            self.combo_draft.setEnabled(False)
            self.combo_draft.blockSignals(False)
            return

        drafts = list(self._drafts_for_path(model_path)) if model_path else []
        if sid == "simple":
            # 「小模型草稿」是拿一个正常的小模型当草稿（例如给 27B 配 0.6B），
            # 这种文件本身是真模型、不会被归类成草稿头，所以把更小的模型也列出来。
            main_size = next((m.size for m in (getattr(self, "_models", []) or [])
                              if getattr(m, "path", None) == model_path), 0)
            small = sorted((m for m in (getattr(self, "_models", []) or [])
                            if getattr(m, "path", None) != model_path
                            and main_size and m.size and m.size < main_size / 4),
                           key=lambda m: m.size)
            for m in small[:12]:
                drafts.append(type("_SmallDraft", (), {
                    "path": m.path, "kind": "simple", "name": m.name, "size": m.size})())
        # 当前方式对应的草稿排前面；其余草稿仍保留，方便用户手动换一种方式
        drafts.sort(key=lambda d: (0 if (sid and d.kind == sid) else 1,
                                   0 if d.kind == "mtp" else 1))
        if drafts:
            self.combo_draft.addItem(t('（自动配对）'), None)
            for d in drafts:
                warn, valid, why = "", True, ""
                try:
                    valid, why = draft_matches_model(d.path, model_path)
                    if not valid:
                        warn = "  ⚠ " + (why or t('与主模型不匹配'))
                except Exception:
                    pass
                kind = (d.kind or "").upper() or "?"
                label = f"{d.name}  ({kind}, {human_size(d.size)})"
                if warn:
                    label += warn
                self.combo_draft.addItem(label, d.path)
                idx = self.combo_draft.count() - 1
                tip = d.path
                if not valid:
                    tip += "\n" + (why or t('草稿与主模型不匹配'))
                self.combo_draft.setItemData(idx, tip, Qt.ItemDataRole.ToolTipRole)
            # 手动指定「不使用草稿」：主要用于 MTP（模型已内嵌时强制不用外部头）
            if not needs and mode == "mtp":
                self.combo_draft.insertItem(1, t('（不使用草稿）'), "")
        else:
            if needs:
                self.combo_draft.addItem(t('（未找到配套草稿，可点「下载草稿」）'), None)
            else:
                self.combo_draft.addItem(t('（本机未发现草稿文件）'), None)

        idx = self.combo_draft.findData(cur)
        if idx < 0 and needs and drafts:
            # 刚下载完：如果当前方式正好有配套草稿，自动选中第一个匹配项
            for i in range(self.combo_draft.count()):
                p = self.combo_draft.itemData(i)
                if p and os.path.isfile(str(p)):
                    idx = i
                    break
        self.combo_draft.setCurrentIndex(idx if idx >= 0 else 0)
        self.combo_draft.setEnabled(bool(drafts) or bool(needs))
        self.combo_draft.blockSignals(False)

    def _update_spec_ui(self):
        """按「下拉选择 + 检测结果」刷新：每项置灰与说明、状态标签、草稿下拉、长度框。"""
        if not hasattr(self, "combo_spec"):
            return
        if getattr(self, "_closing", False):
            return
        self._spec_note = ""
        rows = self._spec_rows()
        by_id = {r["id"]: r for r in rows}
        self.combo_spec.blockSignals(True)
        for i in range(self.combo_spec.count()):
            sid = self.combo_spec.itemData(i)
            r = by_id.get(sid)
            self.combo_spec.setItemData(i, self._spec_item_tip(sid, r), Qt.ItemDataRole.ToolTipRole)
            it = self.combo_spec.model().item(i)
            if it is None:
                continue
            flags = it.flags()
            # 置灰 = 选了也必然不生效：本机 llama-server 不认这个取值（✖ 更新后即可用），
            # 或主模型没有对应结构、本机也找不到可用草稿（—）。
            disabled = not spec_selectable(r)
            it.setFlags(flags & ~Qt.ItemFlag.ItemIsEnabled if disabled
                        else flags | Qt.ItemFlag.ItemIsEnabled)
            # 「缺草稿」不置灰（点「下载草稿」补齐就能用，堵死反而挡路），但在名字上标出来。
            # 注意：改文本必须用 model item 的 setText —— QComboBox.setItemText() 在
            # 反复创建窗口（多语言重建）时会稳定 0xC0000005。
            if sid not in ("off", "auto"):
                label = spec_label(sid) or sid
                if r is not None and (r["state"] == ST_NEED_DRAFT
                                      or (r["state"] == ST_OK and not r.get("valid", True))):
                    label += ' ⚠'
                it.setText(label)
        # 老配置遗留 / 切换模型后当前项已不可用 → 自动退回「自动」，
        # 免得用户带着一个必然不生效的方式去启动，还在状态栏里看不懂原因。
        cur = self.combo_spec.currentData()
        rc = by_id.get(cur)
        if not spec_selectable(rc):
            idx = self.combo_spec.findData("auto")
            if idx >= 0:
                self._spec_note = t('原先选中的「{0}」不适用于该模型，已改回「自动」。').format(
                    rc["label"] or spec_label(cur) or str(cur))
                self.combo_spec.setCurrentIndex(idx)
                self.cfg.data.setdefault("server", {})["spec_mode"] = "auto"
        self.combo_spec.blockSignals(False)

        mode = self.combo_spec.currentData() or "off"
        self._rebuild_draft_combo(mode)
        self._spec_status(*self._spec_status_text(mode, by_id))
        sid = mode if mode in SPEC_CLI else None
        needs = bool(sid) and SPEC_CLI[sid][1]
        has_drafts = self.combo_draft.count() > 1
        self.combo_draft.setEnabled(has_drafts or bool(needs))
        model_path = self.combo_model.currentData() if hasattr(self, "combo_model") else None
        self.btn_spec_download.setEnabled(
            bool(model_path) and not (sid and str(sid).startswith("ngram")))
        # --spec-draft-n-max 只对「有草稿」的方式有意义，n-gram 用不上；
        # 「自动」也允许设置，避免用户选了自动却改不了草稿长度。
        self.spin_spec_n.setEnabled(mode not in ("off",) and not (sid and str(sid).startswith("ngram")))
        self._refresh_info_view()

    def _spec_rows(self):
        """当前模型的各方式支持表（检测结果缓存；没检测完返回空表）。"""
        path = self.combo_model.currentData() if hasattr(self, "combo_model") else None
        return self._spec_cache_map().get(path) or [] if path else []

    def _detect_mtp_async(self, path):
        """后台一次算完三件事：本机认哪些 --spec-type、这模型能用哪几种、草稿配没配。

        要读 GGUF 文件头并跑一次 llama-server --help，放线程里做；完成后经
        mtp_detected 信号回主线程刷新（信号名沿用 MTP 时期，现代表「投机解码检测完成」）。
        """
        if not path or not hasattr(self, "combo_spec"):
            return
        cache = self._spec_cache_map()
        if cache.get(path) is not None:
            self._update_spec_ui()
            return
        self._spec_status(t('投机解码检测中…'), "#8fd0ff")
        drafts = self._drafts_for_path(path)        # 主线程取好，避免后台读列表竞态
        exe = self._launcher_exe()

        def work():
            try:
                rows = model_spec_support(path, drafts, engine_spec_types(exe))
            except Exception:
                rows = []
            cache[path] = rows
            try:
                self.mtp_detected.emit()
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _on_mtp_detected(self):
        try:
            if getattr(self, "_closing", False):
                return      # 检测结果从后台线程排队来，可能晚于关窗
            if self.combo_model.currentData() in self._spec_cache_map():
                self._update_spec_ui()
        except Exception:
            pass  # 槽函数内异常不外抛

    def _on_spec_changed(self):
        if getattr(self, "_loading", False):
            return
        self._update_spec_ui()

    def _on_draft_changed(self):
        if getattr(self, "_loading", False):
            return
        self._update_spec_ui()
        self.update_preview()

    def _spec_resolve(self):
        """把界面选择解析成命令行参数：(spec_mode, spec_cli, spec_draft, spec_draft_n)。

        `spec_cli` 为空 = 不下发 --spec-type：包括「不启用」，以及「自动」但当前模型
        一种可用方式都没有、或明确选择的方式当前不可用/草稿不配套的情况。
        宁可不下发（服务照常启动），也不能把 `draft-mtp` 配给没有 MTP 的模型——
        llama-server 会直接 `failed to create MTP context` 拒绝启动。
        """
        mode = (self.combo_spec.currentData() or "off") if hasattr(self, "combo_spec") else "off"
        n = self.spin_spec_n.value() if hasattr(self, "spin_spec_n") else 0
        if mode in (None, "off"):
            return "off", "", "", 0
        rows = self._spec_rows()
        by_id = {r["id"]: r for r in rows}
        if mode == "auto":
            sid, cli, draft = pick_auto(rows, self._spec_order())
            if not sid:
                return "auto", "", "", 0
        else:
            r = by_id.get(mode)
            # 检测还没完成、引擎不支持、缺草稿、草稿与主模型不配套 → 不下发
            if not r or r["state"] != ST_OK or not r.get("valid", True):
                return mode, "", "", 0
            sid, cli, draft = mode, r["cli"], r.get("draft")
        if sid not in SPEC_CLI:
            return mode, "", "", 0
        manual = self.combo_draft.currentData() if hasattr(self, "combo_draft") else None
        if manual == "":
            # 用户显式选择「不使用草稿」
            manual = None
        draft = manual or draft or ""
        if manual:
            try:
                ok_match, _why = draft_matches_model(manual, self.combo_model.currentData())
            except Exception:
                ok_match = True
            if not ok_match:
                return mode, "", "", 0
        if SPEC_CLI[sid][1] and not (draft and os.path.isfile(draft)):
            return mode, "", "", 0        # 缺草稿：宁可不加速，也不让服务起不来
        return mode, cli, draft, int(n or 0)
