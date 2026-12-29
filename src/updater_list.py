# -*- coding: utf-8 -*-
"""llama.cpp 更新页：列表加载、筛选与状态 Mixin（从 updater_tab.py 拆出）。"""
"""更新 llama.cpp（v0.6）：卡片式版本浏览 + 可见筛选 + 批量下载 + 已下载扫描。

- 从 GitHub Release 拉取 Windows 预编译包；没有 Windows 资产的版本（如 v1.1.0）
  也会保留一行，明确标注原因并给 Release 链接，不再整条消失；
- 「全部 / 仅稳定 / 仅预发布」用分段控件，选中态清晰可见；
- 每行复选框 + 全选 + 下载选中；表格状态列直接显示「当前版本 / 已下载 / 可下载 / 无包」；
- 递归扫描下载目录，统计已下载版本数与包数；
- 断点续传下载、安全安装、占用文件延迟替换沿用原逻辑。
"""
import html
import os
import tempfile

from PyQt6.QtCore import Qt, QThread, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QDesktopServices, QTextCursor
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QGridLayout, QHBoxLayout, QLabel,
    QMessageBox, QProgressBar, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
    QTextBrowser, QVBoxLayout, QWidget,
)

from .llama_updater import (BACKENDS, MODE_ALL, MODE_SERVER, UpdaterError, all_assets,
                            asset_backend, asset_platform, backup_launcher_dir, backends_in,
                            fetch_nightly_tag, get_local_version_info, install_from_zip,
                            is_platform_asset, latest_stable_release,
                            list_releases, release_web_url, runtime_assets, schedule_self_update)
from .model_downloader import ModelDownloader
from .model_scanner import human_size
from .i18n import t
from .ui.kit import (Badge, Card, CheckComboBox, ColumnResizer, SectionHeader,
                     SegmentedControl, StatCard)

PER_PAGE = 30
#: 官方发布页（⑫：说明文字旁给一个一键打开的入口）
RELEASES_URL = "https://github.com/ggml-org/llama.cpp/releases"


from .updater_workers import PER_PAGE, RELEASES_URL, _show_result


class UpdaterListMixin:
    # ------------------------------------------------------------- 列表加载
    def _set_loading(self, loading, text=""):
        self.btn_refresh.setEnabled(not loading)
        self.btn_more.setEnabled(not loading)
        if text:
            self.label_status.setText(text)
            self.badge_local.set_status(text, "info")

    def refresh(self):
        if self._list_worker and self._list_worker.isRunning():
            return
        try:
            self.btn_open_dl.setToolTip(self._dl_root())
        except Exception:
            pass
        self.table.setRowCount(0)
        self._releases = []
        self._row_meta.clear()
        self._state.clear()
        self._page = 1
        self._set_loading(True, t('正在加载版本列表…'))
        self._list_worker = _ListWorker(self._page, self._launcher_exe())
        self._list_worker.ok.connect(self._on_list_ok)
        self._list_worker.err.connect(self._on_list_err)
        self._list_worker.start()

    def load_more(self):
        if self._list_worker and self._list_worker.isRunning():
            return
        if not self._releases:
            self.refresh()
            return
        self._page += 1
        self._set_loading(True, t('正在加载第 {0} 页…').format(self._page))
        self._list_worker = _ListWorker(self._page, self._launcher_exe())
        self._list_worker.ok.connect(self._on_list_ok)
        self._list_worker.err.connect(self._on_list_err)
        self._list_worker.start()

    def _on_list_ok(self, rels, local):
        self._current_version = local or {}
        self._download_index = self._scan_downloaded()
        seen = {x["release"].get("tag") for x in self._releases}
        for rel in rels:
            tag = rel.get("tag") or rel.get("tag_name")
            if tag and tag in seen:
                continue
            seen.add(tag)
            assets = all_assets(rel)
            rt = runtime_assets(rel)
            self._releases.append({"release": rel, "assets": assets})
            self._append_release_rows(rel, assets, rt)
        self._refresh_backend_options()
        self._apply_filter()
        self._fit_op_column()
        self._refresh_version_cards()
        self._update_stats()
        self._set_loading(False)

    def _on_list_err(self, msg):
        self._set_loading(False)
        if self._page == 1:
            self.label_status.setText(t('加载失败'))
        QMessageBox.critical(self, t('加载失败'), t('获取版本列表失败：\n{0}').format(msg))

    def _append_release_rows(self, rel, assets, runtime=None):
        runtime = runtime or []
        if not assets and not runtime:
            self._append_placeholder_row(rel)
            return
        for a in assets:
            self._append_asset_row(rel, a, "asset")
        # v0.7.5：Windows CUDA 运行库（cudart-*.zip）单独列出，可下载可安装
        for a in runtime:
            self._append_asset_row(rel, a, "runtime")

    def _append_asset_row(self, rel, asset, kind="asset"):
        r = self.table.rowCount()
        self.table.insertRow(r)
        key = f"{rel['tag']}::{asset['name']}"
        self._row_meta[r] = {"release": rel, "asset": asset, "key": key, "kind": kind}

        cb = QCheckBox()
        cb.setStyleSheet("margin-left: 8px;")
        cb.setProperty("row_key", key)
        if kind != "asset":
            cb.setEnabled(False)              # 运行库不进批量勾选，单独点「安装」即可
        self.table.setCellWidget(r, 0, cb)

        it_name = QTableWidgetItem(asset["name"])
        if kind == "runtime":
            plat, backend = "win", "cuda"
            tip = t('Windows CUDA 运行库（可选）：\n平台: {0}    后端: {1}\n大小: {2}\n{3}\n'
                    '装到同一目录即可补齐 cudart DLL，供 CUDA 版 llama-server 使用。').format(
                        plat, backend, human_size(asset['size']), asset['url'])
        else:
            plat, backend = asset_platform(asset["name"]), asset_backend(asset["name"])
            tip = t('平台: {0}    后端: {1}\n大小: {2}\n{3}').format(
                plat, backend, human_size(asset['size']), asset['url'])
        it_name.setToolTip(tip)
        self.table.setItem(r, 1, it_name)
        self.table.setItem(r, 2, QTableWidgetItem(rel["tag"]))
        self.table.setItem(r, 3, QTableWidgetItem(rel["published_at"]))
        channel = t('预发布') if rel["prerelease"] else t('稳定')
        self.table.setItem(r, 4, QTableWidgetItem(channel))

        status, tone = self._row_status(rel, asset, kind)
        st_item = QTableWidgetItem(status)
        if tone == "muted":
            st_item.setForeground(QBrush(QColor("#8a8a8a")))
        self.table.setItem(r, 5, st_item)

        op = self._make_op_widget(key, asset)
        self.table.setCellWidget(r, 6, op[0])
        self._state[key] = {
            "dl_btn": op[1], "install_btn": op[3],
            "progress": op[2], "downloaded": False, "dest": "",
            "name": asset["name"], "url": asset["url"], "tag": rel["tag"],
            "size": asset.get("size", 0), "rel": rel, "kind": kind,
        }
        dest = self._tmp_path(rel["tag"], asset["name"])
        if plat != "win":
            # 非 Windows 的包（Ubuntu / macOS / Android / s390x）：允许下载备用，
            # 但装进本机只会得到一个跑不起来的 llama-server，所以「安装」直接不给点。
            op[3].setEnabled(False)
            op[3].setToolTip(t('非 Windows 包：可以下载备用，不能安装到本机'))
        if self._file_ok(dest):
            st = self._state[key]
            st["downloaded"] = True
            st["dest"] = dest
            st["progress"].setValue(100)
            st["progress"].setFormat(t('已下载'))
            st["install_btn"].setEnabled(plat == "win")

    def _append_placeholder_row(self, rel):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self._row_meta[r] = {"release": rel, "asset": None, "key": "", "kind": "release"}
        cb = QCheckBox()
        cb.setEnabled(False)
        cb.setStyleSheet("margin-left: 8px;")
        self.table.setCellWidget(r, 0, cb)
        nt = str(rel.get("nightly_tag") or "").strip()
        if nt:
            # v0.7.5：stable Release 只放 nightly-tag.txt 指针 → 明确告诉用户对应哪个 nightly 构建
            item = QTableWidgetItem(t('（该版本未提供预编译包，指向 nightly {0}）').format(nt))
            item.setToolTip(
                t('GitHub Release「{0}」只有源码/说明文件，预编译包由对应的 nightly 构建提供\n'
                  '（nightly-tag.txt → {1}）。点击右侧按钮前往该 nightly 下载。').format(rel['tag'], nt))
            btn_txt = t('前往 {0}').format(nt)
            target_tag = nt
            status_txt = t('指向 nightly {0}').format(nt)
        else:
            item = QTableWidgetItem(t('（该版本未提供预编译包）'))
            item.setToolTip(t('GitHub Release「{0}」只有源码/说明文件，没有 llama-*-bin-* 的预编译包。')
                            .format(rel['tag']))
            btn_txt = t('打开 Release')
            target_tag = rel["tag"]
            status_txt = t('无预编译包')
        self.table.setItem(r, 1, item)
        self.table.setItem(r, 2, QTableWidgetItem(rel["tag"]))
        self.table.setItem(r, 3, QTableWidgetItem(rel["published_at"]))
        self.table.setItem(r, 4, QTableWidgetItem(t('稳定') if not rel["prerelease"] else t('预发布')))
        status = QTableWidgetItem(status_txt)
        status.setForeground(QBrush(QColor("#8a8a8a")))
        self.table.setItem(r, 5, status)
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        btn = QPushButton(btn_txt)
        btn.setProperty("variant", "ghost")
        btn.clicked.connect(lambda _=False, tag=target_tag: QDesktopServices.openUrl(QUrl(release_web_url(tag))))
        lay.addWidget(btn)
        lay.addStretch(1)
        self._note_op_width(w)
        self.table.setCellWidget(r, 6, w)

    def _make_op_widget(self, key, asset):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(5)
        dl = QPushButton(t('下载'))
        dl.setProperty("variant", "ghost")
        pb = QProgressBar()
        pb.setRange(0, 100)
        pb.setValue(0)
        pb.setMinimumWidth(84)
        inst = QPushButton(t('安装'))
        inst.setEnabled(False)
        lay.addWidget(dl)
        lay.addWidget(pb, 1)
        lay.addWidget(inst)
        dl.clicked.connect(lambda *_: self._on_download(key))
        inst.clicked.connect(lambda *_: self._on_install(key))
        self._note_op_width(w)
        return w, dl, pb, inst

    def _note_op_width(self, widget):
        """记下操作列实际需要多宽：固定列宽在大字号 / 其他语言下会把按钮文字裁掉。

        余量给到 28px（不是 16px）：进度条挤在「下载」和「安装」中间，
        余量小了会显示成「安…」，看着像按钮坏了。
        """
        need = widget.sizeHint().width() + 28
        self._op_need = max(getattr(self, "_op_need", 0), need)

    def _fit_op_column(self):
        """按实测按钮宽度定操作列（第 6 列），剩余空间仍归名称列。"""
        need = getattr(self, "_op_need", 0)
        if need:
            self._col_resizer.set_column_width(6, max(need, 330))

    # ------------------------------------------------------------- 筛选
    def _pref(self, key, default=None):
        """读界面偏好（没有主窗口时给默认值，独立测试也能构造这一页）。"""
        try:
            cfg = self.mw.cfg.data
        except AttributeError:
            return default
        return cfg.get(key, default)

    def _set_pref(self, key, value):
        try:
            self.mw.cfg.data[key] = value
        except AttributeError:
            pass

    def _save_install_pref(self):
        """v0.7.5：「安装 zip 内全部文件」范围偏好落盘。"""
        self._set_pref("upd_install_all", bool(self.chk_all_files.isChecked()))
        try:
            self.mw.cfg.save()
        except AttributeError:
            pass

    def _filter_changed(self, save=False):
        """筛选控件变了：先记住偏好（列表可能还没加载，构造阶段也不能炸），再应用。"""
        if save:
            self._set_pref("upd_only_win", bool(self.chk_win.isChecked()))
            self._set_pref("upd_backends", list(self.combo_backend.checked_keys()))
        if self._row_meta:
            self._apply_filter()

    def _refresh_backend_options(self):
        """后端下拉只列当前列表里**真实出现过**的后端，不凭空列官方没发过的选项。"""
        opts = [(k, k) for k in backends_in([x["assets"] for x in self._releases])]
        if opts:
            labels = dict(BACKENDS)
            opts = [(k, labels.get(k, k)) for k, _ in opts]
        self.combo_backend.set_options(opts)

    def _is_downloaded(self, row):
        """「已下载」只认硬盘上真实存在的文件。

        以前还把状态「当前版本」也当成已下载，但那只代表本机装的 llama.cpp 正好是这个
        版本，不代表 zip 还留在下载目录里（装完被清理、或从别处装的都算），
        于是勾「仅显示已下载」会冒出一堆其实没下载的包。
        """
        meta = self._row_meta.get(row) or {}
        if meta.get("kind") not in ("asset", "runtime"):
            return False
        st = self._state.get(meta["key"]) or {}
        if st.get("downloaded") and self._file_ok(str(st.get("dest") or "")):
            return True
        return self._file_ok(self._tmp_path(meta["release"]["tag"], meta["asset"]["name"]))

    def _apply_filter(self):
        """显示哪些行：**维度之间是「且」，同一维度内多选是「或」**。

        例：勾「仅显示有 Windows 包」+ 后端选 CUDA、Vulkan → 显示 Windows 的 CUDA 包
        与 Vulkan 包；「仅显示已下载」「发布通道」照常生效。后端一个都不勾 = 不限后端。
        """
        channel = self.seg_channel.value() if hasattr(self, "seg_channel") else "all"
        only_dl = self.chk_downloaded.isChecked() if hasattr(self, "chk_downloaded") else False
        only_win = self.chk_win.isChecked() if hasattr(self, "chk_win") else False
        backends = set(self.combo_backend.checked_keys()) if hasattr(self, "combo_backend") else set()
        for r, meta in self._row_meta.items():
            rel = meta["release"]
            show = True
            if channel == "stable" and rel["prerelease"]:
                show = False
            elif channel == "pre" and not rel["prerelease"]:
                show = False
            if show and only_dl and not self._is_downloaded(r):
                show = False
            if show and meta["kind"] != "asset":
                # 「该版本没发预编译包」的占位行：只看 Windows 时它没有任何意义
                if only_win:
                    show = False
            elif show:
                name = meta["asset"]["name"]
                if meta.get("kind") == "runtime":
                    # 运行库（cudart）：视为 Windows 包，不受后端筛选影响
                    plat_ok, backend_ok = True, True
                else:
                    plat_ok = (not only_win) or asset_platform(name) == "win"
                    backend_ok = (not backends) or asset_backend(name) in backends
                if not (plat_ok and backend_ok):
                    show = False
            self.table.setRowHidden(r, not show)

    def _toggle_all_rows(self, checked):
        for r, meta in self._row_meta.items():
            if self.table.isRowHidden(r) or meta["kind"] != "asset":
                continue
            w = self.table.cellWidget(r, 0)
            if isinstance(w, QCheckBox):
                w.setChecked(bool(checked))

    def _checked_keys(self):
        keys = []
        for r, meta in self._row_meta.items():
            if self.table.isRowHidden(r) or meta["kind"] != "asset":
                continue
            w = self.table.cellWidget(r, 0)
            if isinstance(w, QCheckBox) and w.isChecked():
                keys.append(meta["key"])
        return keys

    # ------------------------------------------------------------- 状态
    def _row_status(self, rel, asset, kind="asset"):
        tag = rel["tag"]
        cur = self._current_version or {}
        build = cur.get("build") or ""
        version = cur.get("version") or ""
        if kind != "runtime":
            if build and tag == build:
                return t('当前版本'), "ok"
            if version and tag.lstrip("v") == version.lstrip("v"):
                return t('当前版本'), "ok"
        dest = self._tmp_path(tag, asset["name"])
        if self._file_ok(dest):
            return t('已下载'), "ok"
        if kind == "runtime":
            return t('运行库（可选）'), "muted"
        if tag.startswith("v") and not all_assets(rel):
            return t('无预编译包'), "muted"
        return t('可下载'), "muted"

    def _file_ok(self, path):
        try:
            return os.path.isfile(path) and os.path.getsize(path) > 0
        except OSError:
            return False

    def _refresh_version_cards(self):
        cur = self._current_version or {}
        ver = cur.get("build") or t('未检测到')
        if cur.get("version"):
            ver = f"{cur['version']} ({ver})" if cur.get("build") else cur["version"]
        self.card_current.set_value(ver)
        stable = next((r["release"] for r in self._releases if not r["release"]["prerelease"]), None)
        if stable:
            self.card_latest.set_value(stable["tag"])
            self.card_latest.set_hint(stable.get("published_at") or "")
        else:
            self.card_latest.set_value("—")

    def _update_stats(self):
        n_rel = len(self._releases)
        n_assets = sum(len(x["assets"]) for x in self._releases)
        dl_tags = set(self._download_index.keys())
        dl_pkgs = sum(len(v) for v in self._download_index.values())
        self.card_downloaded.set_value(f"{len(dl_tags)} / {dl_pkgs}")
        self.card_downloaded.set_hint(t('已下载 {0} 个版本，共 {1} 个包').format(len(dl_tags), dl_pkgs))
        text = t('共 {0} 个版本 / {1} 个预编译包').format(n_rel, n_assets)
        if dl_pkgs:
            text += t(' · 已下载 {0} 个包').format(dl_pkgs)
        self.label_status.setText(text)
        self.badge_local.set_status(t('数据已就绪'), "ok")
