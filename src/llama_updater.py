"""llama.cpp 下载与更新（功能 10）。

- 从 https://github.com/ggml-org/llama.cpp 拉取 Release 列表（可选版本）；
- 选择 Windows 预编译包（.zip），断点续传下载；
- 「安全安装」：调用方先把目标目录顶层整体备份到 bak\\<tag>.zip，再无条件写入安装包
  内的新二进制/DLL（不按大小跳过）；仅当安装完整构建时才清理包外的旧 llama 产物，
  且不触碰 *-impl.dll 等自定义文件；模型、配置等其他文件一律不受影响。

仅依赖 requests / zipfile；阻塞式函数请在后台线程调用。
"""
import os
import platform
import re
import shutil
import subprocess
import tempfile
import zipfile

import requests

from .model_downloader import HEADERS as _DL_HEADERS
from .i18n import t

GH_API = "https://api.github.com/repos/ggml-org/llama.cpp"
HEADERS = {**_DL_HEADERS(), "Accept": "application/vnd.github+json"}

CREATE_NO_WINDOW = 0x08000000

# 更新模式：server = llama-server.exe + 全部 DLL；all = zip 内所有文件
MODE_SERVER = "server"
MODE_ALL = "all"

from .llama_release_api import (
    UpdaterError,
    get_local_version,
    get_local_version_info,
    release_web_url,
    list_releases,
    latest_stable_release,
    release_by_tag,
    list_branches,
    branch_zip_url,
    install_branch_source,
    host_arch,
    asset_arch,
    win_assets,
    all_assets,
    is_platform_asset,
    NIGHTLY_POINTER_NAME,
    is_runtime_asset,
    runtime_assets,
    nightly_pointer_asset,
    fetch_nightly_tag,
    asset_platform,
    asset_backend,
    backends_in,
    _ASSET_RE,
    _ARCH_WORDS,
    _VERSION_RE,
    _VARIANT_WORDS,
    BACKENDS,
    _BACKEND_TOKENS,
)
from .llama_install import (
    list_zip_entries,
    _wanted_files,
    _progress,
    _is_custom_file,
    _is_llama_artifact,
    install_from_zip,
    backup_launcher_dir,
    schedule_self_update,
)
