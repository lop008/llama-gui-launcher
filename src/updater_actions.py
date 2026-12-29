# -*- coding: utf-8 -*-
"""llama.cpp 更新页：下载、安装与详情 Mixin（从 updater_tab.py 拆出）。"""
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


class UpdaterActionsMixin:
    # ------------------------------------------------------------- 下载
    def _dl_root(self):
        """更新包下载根目录：<llama-server.exe 所在目录>\\temp（无目标时回退系统临时目录）。"""
        d = self._target_dir()
        if d:
            return os.path.join(d, "temp")
        return os.path.join(tempfile.gettempdir(), "llama_upd")

    def _tmp_path(self, tag, name):
        safe_tag = os.path.basename(str(tag).strip()) or "release"
        return os.path.join(self._dl_root(), safe_tag, name)

    def _scan_downloaded(self):
        idx = {}
        root = self._dl_root()
        if not os.path.isdir(root):
            return idx
        try:
            for tag in os.listdir(root):
                d = os.path.join(root, tag)
                if not os.path.isdir(d):
                    continue
                for fn in os.listdir(d):
                    p = os.path.join(d, fn)
                    if os.path.isfile(p) and fn.lower().endswith(".zip"):
                        idx.setdefault(tag, []).append(p)
        except OSError:
            pass
        return idx

    def _open_dl_dir(self):
        d = self._dl_root()
        try:
            os.makedirs(d, exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(d))
        except OSError as e:
            QMessageBox.critical(self, t('错误'), str(e))

    def download_selected(self):
        keys = self._checked_keys()
        if not keys:
            QMessageBox.information(self, t('提示'), t('请先勾选要下载的包。'))
            return
        for key in keys:
            self._on_download(key)

    def _on_download(self, key):
        st = self._state.get(key)
        if not st:
            return
        dest = self._tmp_path(st["tag"], st["name"])
        if self._file_ok(dest):
            st["downloaded"] = True
            st["dest"] = dest
            st["progress"].setValue(100)
            st["progress"].setFormat(t('已下载'))
            st["install_btn"].setEnabled(True)
            self.log(t('{0} 已存在，可直接安装').format(st['name']))
            return
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
        except OSError as e:
            QMessageBox.critical(self, t('错误'), t('无法创建临时目录：\n{0}').format(e))
            return
        st["dest"] = dest
        st["dl_btn"].setEnabled(False)
        st["progress"].setValue(0)
        st["progress"].setFormat(t('排队中…'))
        self.log(t('开始下载 {0}（{1}）→ {2}').format(st['name'], human_size(st['size']), dest))
        self._downloader.enqueue(st["url"], dest, label=key)

    def _on_task_started(self, key):
        st = self._state.get(key)
        if st:
            st["progress"].setFormat("0%")

    def _on_progress(self, key, done, total, speed):
        st = self._state.get(key)
        if not st:
            return
        if total > 0:
            pct = int(done * 100 // total)
            st["progress"].setValue(pct)
            st["progress"].setFormat(
                f"{human_size(done)} / {human_size(total)}  ({pct}%)")
        else:
            st["progress"].setFormat(human_size(done))

    def _on_task_done(self, key, final):
        st = self._state.get(key)
        if not st:
            return
        st["downloaded"] = True
        st["dest"] = final
        st["progress"].setValue(100)
        st["progress"].setFormat(t('已下载'))
        st["install_btn"].setEnabled(True)
        st["dl_btn"].setEnabled(True)
        self.log(t('下载完成 {0}').format(st['name']))
        self._download_index = self._scan_downloaded()
        self._update_stats()
        self._apply_filter()

    def _on_task_failed(self, key, err):
        st = self._state.get(key)
        if not st:
            return
        st["progress"].setFormat(t('失败'))
        st["dl_btn"].setEnabled(True)
        self.log(t('下载失败 {0}: {1}').format(st['name'], err))
        QMessageBox.critical(self, t('下载失败'), t('{0}：\n{1}\n\n可点击「下载」重试（支持断点续传）。').format(st['name'], err))

    # ------------------------------------------------------------- 安装
    def _target_dir(self):
        if self.mw:
            tgt = str(self.mw.cfg.data.get("updater_target") or "").strip()
            if tgt and os.path.isdir(tgt):
                return tgt
        exe = self.mw._launcher_exe() if self.mw else ""
        d = os.path.dirname(exe) if exe else ""
        return d or (self.mw.base_dir if self.mw else "")

    def _launcher_exe(self):
        try:
            return self.mw._launcher_exe() if self.mw else ""
        except Exception:
            return ""

    def _on_install(self, key):
        st = self._state.get(key)
        if not st:
            return
        if st.get("kind", "asset") != "runtime" and asset_platform(st["name"]) != "win":
            QMessageBox.information(
                self, t('提示'),
                t('「{0}」不是 Windows 包，不能安装到本机（下载备用可以）。').format(st["name"]))
            return
        if not st["downloaded"] or not os.path.isfile(st["dest"]):
            QMessageBox.information(self, t('提示'), t('请先下载该文件再安装。'))
            return
        if self._install_worker and self._install_worker.isRunning():
            QMessageBox.information(self, t('提示'), t('已有安装任务进行中，请稍候。'))
            return
        target_dir = self._target_dir()
        if not target_dir or not os.path.isdir(target_dir):
            QMessageBox.critical(self, t('错误'), t('目标目录无效：\n{0}').format(target_dir))
            return
        mode = MODE_ALL if self.chk_all_files.isChecked() else MODE_SERVER

        ret = QMessageBox.question(
            self, t('确认安装'),
            t('将把 {0} 安装到：\n{1}\n\n会先备份该目录顶层文件，删除旧版本二进制/DLL，再解压安装所有选中文件。\n模型与配置不受影响。继续？').format(st['name'], target_dir))
        if ret != QMessageBox.StandardButton.Yes:
            return

        st["dl_btn"].setEnabled(False)
        st["install_btn"].setEnabled(False)
        self.log(t('开始安装 {0} → {1}').format(st['name'], target_dir))
        self._install_worker = _InstallWorker(st["dest"], target_dir, mode)
        self._install_worker.log.connect(self.log)
        self._install_worker.backup_progress.connect(
            lambda p: (self.log(t('备份进度 {0}%').format(p)), st["progress"].setValue(p)))
        self._install_worker.install_progress.connect(
            lambda p: (self.log(t('安装进度 {0}%').format(p)),
                       st["progress"].setFormat(t('安装 {0}%').format(p))))
        self._install_worker.done.connect(lambda res, k=key: self._on_install_done(k, res))
        self._install_worker.error.connect(self._on_install_err)
        self._install_worker.start()

    def _on_install_done(self, key, res):
        st = self._state.get(key)
        actions = res["actions"]
        pending = res["pending"]

        target_dir = self._target_dir()
        if pending:
            schedule_self_update(pending, target_dir, pid=os.getpid())

        lines = [t('安装完成：')]
        counts = {}
        for _name, status in actions:
            counts[status] = counts.get(status, 0) + 1
        if counts.get("installed"):
            lines.append(t('  新装 {0} 个').format(counts['installed']))
        if counts.get("replaced"):
            lines.append(t('  替换 {0} 个').format(counts['replaced']))
        if counts.get("removed"):
            lines.append(t('  删除旧文件 {0} 个').format(counts['removed']))
        if res["skipped"]:
            lines.append(t('  未选中 {0} 个').format(res['skipped']))
        if pending:
            lines.append("")
            lines.append(t('⚠ {0} 个文件正被占用，已写成 .new：').format(len(pending)))
            lines.extend("    " + p for p in pending)
            lines.append(t('已安排延迟替换——请关闭本程序后自动完成。'))

        self.log("\n".join(lines))
        if st:
            st["progress"].setValue(100)
            st["progress"].setFormat(t('已安装'))
            st["dl_btn"].setEnabled(True)
            st["install_btn"].setEnabled(True)

        _show_result(self, res, target_dir, exe_path=os.path.join(target_dir, "llama-server.exe"))

        if self.mw and hasattr(self.mw, "recheck_llama_version"):
            self.mw.recheck_llama_version()
        self._version_worker = _VersionWorker(self._launcher_exe())
        self._version_worker.done.connect(self._on_version_refreshed)
        self._version_worker.start()

    def _on_version_refreshed(self, info):
        self._current_version = info or {}
        self._refresh_version_cards()
        self._apply_filter()

    def _on_install_err(self, msg):
        self.log(t('安装失败：{0}').format(msg))
        QMessageBox.critical(self, t('安装失败'), f"{msg}")

    # ------------------------------------------------------------- 详情
    def _on_row_clicked(self, item):
        meta = self._row_meta.get(item.row())
        if not meta:
            return
        rel = meta["release"]
        a = meta.get("asset")
        channel = t('预发布') if rel["prerelease"] else t('稳定')
        link = release_web_url(rel["tag"])
        if a:
            head = t('<b>{0}</b>　{1}<br>发布日期: {2}　|　通道: {3}<br>文件: {4}（{5}）').format(
                rel['tag'], rel.get('name', ''), rel['published_at'], channel,
                a['name'], human_size(a.get('size', 0)))
        else:
            head = t('<b>{0}</b>　{1}<br>发布日期: {2}　|　通道: {3}<br>此版本没有 Windows 预编译包。').format(
                rel['tag'], rel.get('name', ''), rel['published_at'], channel)
        body = html.escape((rel.get("body") or "")[:1800])
        text = (head + "<hr><pre style='white-space:pre-wrap;font-family:Consolas,monospace;'>"
                + body + "</pre><p><a href='{0}'>打开 Release 页面</a></p>".format(html.escape(link, quote=True)))
        self.detail_view.setHtml(text)

    def log(self, text):
        self.log_view.append(str(text))
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)
