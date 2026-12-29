# -*- coding: utf-8 -*-
"""HuggingFace 下载页：检索、排序、仓库/文件展示与仓库信息。"""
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





def html_escape(text, quote=False):
    import html
    return html.escape(str(text), quote=quote)


class HfSearchMixin:
    # ------------------------------------------------------------- 保存目录
    def sync_default_dir(self):
        """保存目录留空时，默认显示主页的模型目录路径。"""
        if not getattr(self, "_auto_save_dir", True):
            return
        d = (self.mw.edit_dir.text().strip() if hasattr(self.mw, "edit_dir") else "")
        self.edit_save_dir.setText(d)

    def _on_save_dir_edited(self, _text):
        self._auto_save_dir = False
        self.mw.cfg.data["hf_download_dir"] = self.edit_save_dir.text().strip()

    def _save_dir(self):
        d = self.edit_save_dir.text().strip()
        if not d:
            d = (self.mw.cfg.data.get("hf_download_dir", "") or "").strip()
        if not d and hasattr(self.mw, "edit_dir"):
            d = self.mw.edit_dir.text().strip()
        if not d:
            d = getattr(self.mw, "base_dir", "") or os.getcwd()
        return d

    # ------------------------------------------------------------- 检索
    def _org_text(self):
        return (self.edit_org.currentText() or "").strip()

    def _match_repo(self, repo, org, name, kw, mode):
        rid = (repo.get("id") or "").lower()
        author = rid.split("/", 1)[0] if "/" in rid else rid
        checks = []
        if org:
            checks.append(org.lower() in author or org.lower() in rid)
        if name:
            checks.append(name.lower() in rid)
        if kw:
            checks.append(kw.lower() in rid)
        if not checks:
            return True
        return all(checks) if mode == 0 else any(checks)

    def do_search(self):
        org = self._org_text()
        name = self.edit_name.text().strip()
        kw = self.edit_kw.text().strip()
        if not org and not name and not kw:
            org = "unsloth"   # 保持原有默认检索组织
        mode = self.combo_match.currentIndex()   # 0=并, 1=或
        self._limit = int(self.combo_page.currentData() or 50)
        self.btn_search.setEnabled(False)
        self.label_status.set_status(t('检索中…'), "info")
        self._log(t("正在检索 组织='{0}' 名称='{1}' 关键词='{2}'（{3}）…").format(
            org, name, kw, t('并') if mode == 0 else t('或')))

        def work():
            author = org
            search = ""
            if mode == 0:
                search = name or kw
            else:
                if not author:
                    search = name or kw
            try:
                repos = hf_browse.list_repos(author=author, search=search,
                                             limit=self._limit)
            except Exception as e:
                self._repos_error = str(e)
                try:
                    self._search_done.emit()
                except RuntimeError:
                    pass
                return
            repos = [r for r in repos if self._match_repo(r, org, name, kw, mode)]
            self._repos_result = repos
            self._repos_error = None
            try:
                self._search_done.emit()
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def load_more(self):
        if self._limit >= 1000:
            self._log(t('已到加载上限（1000 条）'))
            return
        step = int(self.combo_page.currentData() or 50)
        self._limit = min(1000, self._limit + step)
        self.do_search()

    def _on_page_size_changed(self, _idx):
        self._limit = int(self.combo_page.currentData() or 50)
        if getattr(self, "_repos_all", None):
            self.do_search()

    def _on_search_done(self):
        self.btn_search.setEnabled(True)
        err = getattr(self, "_repos_error", None)
        if err:
            self.label_status.set_status(t('检索失败'), "err")
            self._log(t('检索失败: {0}').format(err))
            return
        repos = getattr(self, "_repos_result", None) or []
        self._repos_all = list(repos)
        self._fill_repo_table()
        self.label_status.set_status(t('共 {0} 个仓库（每页 {1}）').format(len(repos), self._limit), "ok")
        self._log(t('找到 {0} 个仓库').format(len(repos)))

    # ------------------------------------------------------------- 仓库排序
    def _on_sort_combo(self, idx):
        self._sort_key = {0: "downloads", 1: "likes", 2: "id", 3: "last_modified"}.get(idx, "downloads")
        self._sort_desc = idx != 2
        self._fill_repo_table()

    def _sync_sort_combo(self):
        idx = {"downloads": 0, "likes": 1, "id": 2, "last_modified": 3}.get(self._sort_key, 0)
        self.combo_sort.blockSignals(True)
        self.combo_sort.setCurrentIndex(idx)
        self.combo_sort.blockSignals(False)
        self._save_search_prefs()   # 表头点排序也同步落盘（v0.7.5）

    def _save_search_prefs(self):
        """v0.7.5：检索偏好落盘（匹配方式 / 每页数量 / 排序）。

        搜索关键词（组织/名称/关键词）与「全选」勾选保持瞬态：前者是临时输入、
        后者是当次选择状态，落盘反而会在下次启动时误操作。
        """
        try:
            d = self.mw.cfg.data
            d["hf_match"] = int(self.combo_match.currentIndex())
            d["hf_page_size"] = int(self.combo_page.currentData() or 50)
            d["hf_sort"] = int(self.combo_sort.currentIndex())
            self.mw.cfg.save()
        except AttributeError:
            pass

    def _on_repo_header_clicked(self, col):
        key = self._REPO_COLS.get(col)
        if not key:
            return
        if key == self._sort_key:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_key = key
            self._sort_desc = key != "id"
        self._sync_sort_combo()
        self._fill_repo_table()

    def _sort_repos(self, repos):
        key, rev = self._sort_key, self._sort_desc
        if key == "id":
            repos.sort(key=lambda r: r["id"].lower(), reverse=rev)
        elif key == "likes":
            repos.sort(key=lambda r: (r["likes"], r["downloads"]), reverse=rev)
        elif key == "last_modified":
            repos.sort(key=lambda r: (r.get("last_modified") or ""), reverse=rev)
        else:
            repos.sort(key=lambda r: r["downloads"], reverse=rev)

    def _fill_repo_table(self):
        repos = list(getattr(self, "_repos_all", None) or [])
        self._sort_repos(repos)
        self.table_repo.setRowCount(len(repos))
        for r, repo in enumerate(repos):
            it = QTableWidgetItem(repo["id"])
            it.setData(Qt.ItemDataRole.UserRole, repo)
            it.setToolTip(repo["id"])
            self.table_repo.setItem(r, 0, it)
            self.table_repo.setItem(r, 1, QTableWidgetItem(f"{repo['downloads']:,}"))
            self.table_repo.setItem(r, 2, QTableWidgetItem(str(repo["likes"])))
            self.table_repo.setItem(r, 3, QTableWidgetItem(repo.get("last_modified", "")))

    # ------------------------------------------------------------- 仓库文件
    def _on_repo_selected(self, cur, _prev):
        if self._building or cur is None:
            return
        repo = cur.data(Qt.ItemDataRole.UserRole)
        if not repo:
            return
        rid = repo["id"]
        self._cur_repo_id = rid
        cached = self._repo_files_cache.get(rid)
        if cached is not None:
            self._show_files(rid, cached)
            return
        self.label_repo_files.setText(t('仓库 {0} 的文件（加载中…）').format(rid))

        def work():
            try:
                info = hf_browse.repo_files(rid)
            except Exception as e:
                self._files_error = (rid, str(e))
                try:
                    self._files_done.emit()
                except RuntimeError:
                    pass
                return
            self._repo_files_cache[rid] = info
            self._files_result = (rid, info)
            self._files_error = None
            try:
                self._files_done.emit()
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def _on_files_done(self):
        err = getattr(self, "_files_error", None)
        if err:
            rid, msg = err
            self.label_repo_files.setText(t('仓库 {0} 加载失败').format(rid))
            self._log(t('获取文件列表失败: {0}').format(msg))
            return
        rid, info = getattr(self, "_files_result", (None, None))
        if info is not None:
            self._show_files(rid, info)

    def _show_files(self, rid, info):
        self._building = True
        self._cur_repo_id = rid
        try:
            self._cur_files = list(info["files"])
            self._render_files()
            if self._cur_files:
                folders = {self._folder_of(f["path"]) for f in self._cur_files}
                self.label_repo_files.setText(
                    t('仓库 {0}：{1} 个文件 / {2} 个目录（下载量 {3:,}）').format(
                        rid, len(self._cur_files), len(folders), info['downloads']))
            else:
                self.label_repo_files.setText(
                    t('仓库 {0}：未找到 .gguf 文件（该仓库可能不是 GGUF 仓库）').format(rid))
                self._log(t('{0} 内没有 .gguf 文件').format(rid))
            self._show_repo_info(rid, info)
        finally:
            self._building = False

    @staticmethod
    def _folder_of(path):
        d = os.path.dirname(str(path).replace("\\", "/"))
        return d or "."

    def _render_files(self):
        files = list(self._cur_files)
        key, rev = self._file_sort_key, self._file_sort_desc
        if key == "size":
            files.sort(key=lambda f: f["size"], reverse=rev)
        else:
            files.sort(key=lambda f: natural_key(f["path"]), reverse=rev)
        self._building = True
        self.tree_files.clear()
        self._file_state.clear()
        groups = {}
        for f in files:
            groups.setdefault(self._folder_of(f["path"]), []).append(f)
        for folder in sorted(groups, key=natural_key):
            items = groups[folder]
            total = sum(int(f.get("size") or 0) for f in items)
            top = QTreeWidgetItem(self.tree_files)
            top.setText(0, ("📁 " + folder) if folder != "." else t('📁 根目录'))
            top.setText(1, human_size(total))
            top.setText(2, t('{0} 个文件').format(len(items)))
            top.setData(0, Qt.ItemDataRole.UserRole, {"kind": "folder", "folder": folder})
            top.setFlags(top.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
            top.setCheckState(0, Qt.CheckState.Unchecked)
            for f in items:
                self._append_file_item(top, self._cur_repo_id, f)
            top.setExpanded(True)
        self._building = False

    def _append_file_item(self, parent, rid, f):
        it = QTreeWidgetItem(parent)
        it.setText(0, f["path"])
        it.setText(1, human_size(f["size"]))
        key = f"{rid}::{f['path']}"
        dest = self._dest_for(rid, f["path"])
        installed = os.path.isfile(dest) and os.path.getsize(dest) > 0
        it.setText(2, t('已安装') if installed else t('未安装'))
        it.setForeground(2, QBrush(QColor("#43d17a" if installed else "#8a8a8a")))
        it.setText(3, "")
        it.setData(0, Qt.ItemDataRole.UserRole, {"kind": "file", "path": f["path"], "size": f["size"]})
        it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        it.setCheckState(0, Qt.CheckState.Unchecked)
        it.setToolTip(0, f["path"])
        self._file_state[key] = {
            "item": it, "dest": dest, "path": f["path"], "installed": installed,
        }

    def _on_tree_item_changed(self, item, column):
        if self._building or column != 0:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole) or {}
        if data.get("kind") == "folder":
            state = item.checkState(0)
            if state != Qt.CheckState.PartiallyChecked:
                self._building = True
                for i in range(item.childCount()):
                    item.child(i).setCheckState(0, state)
                self._building = False

    def _toggle_all_files(self, checked):
        self._building = True
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for i in range(self.tree_files.topLevelItemCount()):
            top = self.tree_files.topLevelItem(i)
            top.setCheckState(0, state)
            for j in range(top.childCount()):
                top.child(j).setCheckState(0, state)
        self._building = False

    def _toggle_expand(self):
        expanded = any(self.tree_files.topLevelItem(i).isExpanded()
                       for i in range(self.tree_files.topLevelItemCount()))
        for i in range(self.tree_files.topLevelItemCount()):
            self.tree_files.topLevelItem(i).setExpanded(not expanded)

    def _checked_files(self):
        out = []
        for i in range(self.tree_files.topLevelItemCount()):
            top = self.tree_files.topLevelItem(i)
            for j in range(top.childCount()):
                child = top.child(j)
                if child.checkState(0) == Qt.CheckState.Checked:
                    out.append(child)
        return out

    def _download_checked(self):
        items = self._checked_files()
        if not items:
            QMessageBox.information(self, t('提示'), t('请先勾选要下载的文件或文件夹。'))
            return
        for it in items:
            data = it.data(0, Qt.ItemDataRole.UserRole) or {}
            self._enqueue_path(self._cur_repo_id, data.get("path", ""), it)

    def _on_file_double(self, item, _col):
        data = item.data(0, Qt.ItemDataRole.UserRole) or {}
        if data.get("kind") != "file":
            return
        rid = self._cur_repo_id
        dest = self._dest_for(rid, data["path"])
        if os.path.isfile(dest) and os.path.getsize(dest) > 0:
            self.mw.select_model_path(dest)
        else:
            self._enqueue_path(rid, data["path"], item)

    def _show_repo_info(self, rid, info):
        tags = info.get("tags") or []
        tag_txt = "、".join(tags[:12]) if tags else "—"
        files = info.get("files") or []
        tree_lines = []
        groups = {}
        for f in files:
            groups.setdefault(self._folder_of(f["path"]), []).append(f)
        for folder in sorted(groups, key=natural_key):
            tree_lines.append(("📁 " + folder) if folder != "." else t("📁 根目录"))
            for f in groups[folder]:
                tree_lines.append("    {0}    {1}".format(f["path"], human_size(f.get("size") or 0)))
        tree_txt = html_escape("\n".join(tree_lines)) if tree_lines else t('（没有 .gguf 文件）')
        url = f"https://huggingface.co/{rid}"
        body = (
            t('<b>{0}</b><br>下载量: {1:,}　|　点赞: {2}　|　最近更新: {3}<br>流水线: {4}<br>标签: {5}')
            .format(rid, info.get('downloads', 0), info.get('likes', 0),
                    info.get('last_modified') or '—', info.get('pipeline_tag') or '—', tag_txt)
        )
        body += ("<hr><b>" + t('目录结构') + "</b>"
                 "<pre style='white-space:pre-wrap;font-family:Consolas,monospace;'>" + tree_txt + "</pre>"
                 "<p><a href='{0}'>".format(html_escape(url, quote=True)) + t('打开 HuggingFace 仓库页面') + "</a></p>")
        self.repo_info_view.setHtml(body)
