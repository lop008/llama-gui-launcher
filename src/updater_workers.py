# -*- coding: utf-8 -*-
"""llama.cpp 更新页后台线程与结果弹窗（从 updater_tab.py 拆出）。"""
import os

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import QMessageBox

from .llama_updater import (backup_launcher_dir, fetch_nightly_tag, get_local_version_info,
                            install_from_zip, is_platform_asset, latest_stable_release,
                            list_releases)
from .i18n import t

PER_PAGE = 30
#: 官方发布页（⑫：说明文字旁给一个一键打开的入口）
RELEASES_URL = "https://github.com/ggml-org/llama.cpp/releases"


class _ListWorker(QThread):
    ok = pyqtSignal(list, object)
    err = pyqtSignal(str)

    def __init__(self, page, exe_path):
        super().__init__()
        self._page = page
        self._exe = exe_path

    def run(self):
        try:
            rels = list_releases(per_page=PER_PAGE, include_prerelease=True, page=self._page)
            try:
                latest = latest_stable_release()
                if latest and latest.get("tag") and all(r.get("tag") != latest["tag"] for r in rels):
                    rels.insert(0, latest)
            except Exception:
                pass
            # v0.7.5：stable Release 只放 nightly-tag.txt 指针 → 后台线程里解析出对应 nightly 构建号
            for rel in rels:
                try:
                    tag = str(rel.get("tag") or "")
                    has_bin = any(is_platform_asset(a.get("name", "")) for a in rel.get("assets", []))
                    if tag.startswith("v") and not has_bin:
                        nt = fetch_nightly_tag(rel)
                        if nt:
                            rel["nightly_tag"] = nt
                except Exception:
                    pass
            local = get_local_version_info(self._exe) if self._exe else {}
            self.ok.emit(rels, local)
        except Exception as e:
            self.err.emit(str(e))


class _VersionWorker(QThread):
    done = pyqtSignal(object)

    def __init__(self, exe_path):
        super().__init__()
        self._exe = exe_path

    def run(self):
        try:
            self.done.emit(get_local_version_info(self._exe) if self._exe else {})
        except Exception:
            self.done.emit({})


class _InstallWorker(QThread):
    log = pyqtSignal(str)
    backup_progress = pyqtSignal(int)
    install_progress = pyqtSignal(int)
    done = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, zip_path, target_dir, mode):
        super().__init__()
        self._zip = zip_path
        self._dir = target_dir
        self._mode = mode

    def run(self):
        try:
            cur = get_local_version_info(os.path.join(self._dir, "llama-server.exe"))
            cur_ver = cur.get("build") or cur.get("version") or t('未知版本')
            self.log.emit(t('备份 {0} 顶层文件（当前版本 {1}）→ bak\\{2}.zip').format(self._dir, cur_ver, cur_ver))
            backup_cb = lambda d, t2: self.backup_progress.emit(int(d * 100 // max(1, t2)))
            backup_path = backup_launcher_dir(self._dir, cur_ver, progress_cb=backup_cb)
            if backup_path:
                self.log.emit(t('备份完成: ') + os.path.basename(backup_path))
            else:
                self.log.emit(t('跳过备份（无可备份文件）'))

            self.log.emit(t('开始安装…'))
            install_cb = lambda d, t2: self.install_progress.emit(int(d * 100 // max(1, t2)))
            actions, skipped, pending = install_from_zip(
                self._zip, self._dir, mode=self._mode, progress_cb=install_cb)
            self.done.emit({"actions": actions, "skipped": skipped,
                            "pending": pending, "backup_path": backup_path})
        except Exception as e:
            self.error.emit(str(e))


def _show_result(parent, res, target_dir, exe_path=""):
    """简洁的更新结果报告：目标目录 + 版本 + 计数汇总，不逐文件列明细。"""
    counts = {}
    for _n, s in res["actions"]:
        counts[s] = counts.get(s, 0) + 1

    lines = [t('已安装到：{0}').format(target_dir)]
    if exe_path and os.path.isfile(exe_path):
        try:
            info = get_local_version_info(exe_path)
            ver = info.get("build") or info.get("version") or t('未知')
            if info.get("version") and info.get("build"):
                ver = f"{info['version']} ({info['build']})"
        except Exception:
            ver = t('未知')
        lines.append(t('当前 llama 版本：{0}').format(ver))

    parts = []
    if counts.get("installed"):
        parts.append(t('新装 {0}').format(counts['installed']))
    if counts.get("replaced"):
        parts.append(t('替换 {0}').format(counts['replaced']))
    if counts.get("removed"):
        parts.append(t('删除旧文件 {0}').format(counts['removed']))
    if res.get("skipped"):
        parts.append(t('未选中 {0}').format(res['skipped']))
    lines.append("，".join(parts) + "。" if parts else t('无文件变更。'))
    if res.get("backup_path"):
        lines.append(t('备份：{0}').format(os.path.basename(res['backup_path'])))

    pending = res.get("pending", [])
    if pending:
        lines.append("")
        lines.append(t('⚠ {0} 个文件正被占用，已写成 .new，关闭本程序后自动替换。').format(len(pending)))
    QMessageBox.information(parent, t('更新完成'), "\n".join(lines))
