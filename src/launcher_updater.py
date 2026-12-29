"""启动器自升级：检查 GitHub Release、下载对应架构的包、退出后替换并重启。

只依赖 requests + 标准库；GUI 在 ui/launcher_update_dialog.py。
源码运行（python main.py）不做替换，只提示打开 Release 页面。

三种安装形态要分开处理（v0.6.5）：
  single   单文件 exe（PyInstaller onefile）→ 直接换 exe
  portable 便携目录（exe + `_internal/`）→ 换 exe **并且**换 `_internal`，用户数据不动
  source   源码运行 → 不换自己，只打开 Release 页面

替换脚本（一个临时 .bat）**每一步都判 errorlevel，失败就回滚**，并把结果写进
`update_result.txt`（只写 ASCII 标记码，由界面翻成各语言）：老版本曾出现
「新版本 exe 被杀毒隔离 → 旧 exe 已被改名 .bak → 脚本照样启动不存在的文件」，
用户看到的现象是软件打不开了。现在这种情形会自动把 .bak 改回去。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

import requests

from . import __version__
from .i18n import t

GH_API = "https://api.github.com/repos/lop008/llama-gui-launcher"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "LLamaLauncher-Updater",
}
CREATE_NO_WINDOW = 0x08000000

#: 替换脚本写回的标记码（ASCII，避免 bat 写中文时的编码坑），界面按 key 翻译
RESULT_OK = "ok"
#: v0.6.8：升级后**不再自动重启**（单文件版是双进程，脚本 start 起来的新实例会被
#: PyInstaller bootloader 的「父进程可执行文件校验」拦下，弹
#: "Security validation failure: failed to obtain executable path for parent process"，
#: 时灵时不灵。换完文件只写结论，让用户自己打开，从触发路径上消灭这个问题。）
RESULT_RENAMED = "ok_renamed"
RESULT_CODES = ("ok", "ok_renamed", "fail_locked", "fail_internal_locked", "fail_copy_internal",
                "fail_move_exe", "fail_rollback", "fail_alive", "pending")

#: 落地文件名从此固定：用户建好的快捷方式不会再因为换版本 / 换架构而失效
EXE_NAME = "LLama-Launcher.exe"
#: 旧版本收纳目录（相对程序目录），只保留最近 BACKUP_KEEP 份
BACKUP_DIR_NAME = "backup"
BACKUP_KEEP = 2

from .launcher_update_check import (
    result_text,
    UpdateError,
    parse_version,
    is_newer,
    latest_release,
    host_arch,
    install_kind,
    can_self_update,
    _asset_form,
    pick_asset,
    disk_space_ok,
    verify_download,
    download,
    extract_package,
    result_path,
    read_last_result,
    exit_mark_path,
    mark_exiting,
    clear_exit_mark,
)
from .launcher_replace import (
    _short_ascii,
    _bat_safe,
    _oem_codec,
    _encode_bat,
    _wait_for_exit,
    _bat,
    _bat_move_retry,
    stage_dir_for,
    prune_backups,
    desktop_dir,
    create_desktop_shortcut,
    schedule_replace,
    launch_replace,
)
