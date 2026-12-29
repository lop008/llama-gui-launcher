# -*- coding: utf-8 -*-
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
from .llama_release_api import (GH_API, HEADERS, MODE_ALL, MODE_SERVER, UpdaterError, all_assets, asset_backend, asset_platform, backends_in, host_arch, is_platform_asset, is_runtime_asset, runtime_assets)


def list_zip_entries(zip_path):

    """列出 zip 内文件 [{name, size}]（仅根目录层，llama.cpp win 包为扁平结构）。"""
    with zipfile.ZipFile(zip_path) as z:
        return [{"name": i.filename, "size": i.file_size} for i in z.infolist() if not i.is_dir()]


def _wanted_files(entries, mode):
    """按模式挑选要安装的文件名。"""
    names = [e["name"] for e in entries]
    if mode == MODE_ALL:
        return set(names)
    # server 模式：llama-server.exe + 所有 DLL + LICENSE/说明文本
    want = set()
    for n in names:
        low = n.lower()
        if low.endswith(".dll") or low == "llama-server.exe" \
                or low.startswith("license") or low.endswith(".txt"):
            want.add(n)
    return want


def _progress(cb, done, total):
    if cb is None:
        return
    try:
        cb(done, total)
    except Exception:
        pass


def _is_custom_file(name):
    """启动器自定义文件（非 llama.cpp 官方产物），安装时永不删除。"""
    low = os.path.basename(str(name)).lower()
    return low.endswith("-impl.dll") or low.endswith("-impl.exe")


def _is_llama_artifact(name):
    """是否为 llama.cpp 官方二进制/DLL（用于清理旧版本；自定义/第三方文件返回 False）。"""
    if _is_custom_file(name):
        return False
    low = os.path.basename(str(name)).lower()
    if low.endswith(".exe"):
        return low.startswith("llama-") or low.startswith("ggml-")
    if low.endswith(".dll"):
        return (low.startswith(("llama", "ggml", "mtmd", "cublas", "cudart"))
                or low == "libomp.dll")
    return False


def install_from_zip(zip_path, target_dir, mode=MODE_SERVER, progress_cb=None):
    """把 zip 中的文件安装到 target_dir（先删旧、再装新，不做任何跳过）。

    - 先清理目标目录顶层的旧版本二进制：仅在安装「完整构建」（含 llama-server.exe /
      llama.dll）时，删除不在本次安装包内的 llama.cpp 官方产物；*-impl.dll 等自定义
      文件与第三方文件一律不删（调用方应先用 backup_launcher_dir 备份整个顶层）；
    - 对每个待安装文件：若同名旧文件存在则先删除，再无条件从 zip 复制新内容，
      绝不按大小/时间判断「相同」而跳过，保证装完一定是新版本；
    - 若某文件正被占用无法删除或写入（如运行中的 llama-server.exe），改写为
      <name>.new，记入 pending，交由 schedule_self_update 在进程退出后替换；
    - progress_cb(done, total)：每处理完一个文件回调一次（可为 None）；
    - 返回 (actions, skipped, pending)：
        actions=[(文件名, 'installed'|'replaced'|'removed'|'pending')],
        skipped=未选中的数量, pending=[被占用而写成 .new 的文件名]。
    """
    if not os.path.isdir(target_dir):
        raise UpdaterError(t('目标目录不存在: {0}').format(target_dir))
    entries = list_zip_entries(zip_path)
    want = _wanted_files(entries, mode)

    todo = [e for e in entries if e["name"] in want and os.path.basename(e["name"])]
    names_in_pkg = {os.path.basename(e["name"]) for e in todo}
    total = len(todo) + 1  # +1：清理旧文件阶段

    tmpdir = tempfile.mkdtemp(prefix="llama_upd_")
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmpdir)
        actions = []
        pending = []
        done = 0

        # 0) 清理上一轮遗留的 .new（本次会按需重新生成；旧的无用残留直接丢弃）
        for fn in os.listdir(target_dir):
            if fn.lower().endswith(".new"):
                try:
                    os.remove(os.path.join(target_dir, fn))
                except OSError:
                    pass

        # 1) 清理旧版本二进制——仅在安装「完整构建」时执行，且只删 llama.cpp 官方产物，
        #    绝不触碰 *-impl.dll 等自定义文件（9KB 存根依赖它，删了启动器就废了）。
        is_full_build = any(
            os.path.basename(e["name"]).lower() in ("llama-server.exe", "llama.dll")
            for e in todo)
        if is_full_build:
            for fn in os.listdir(target_dir):
                p = os.path.join(target_dir, fn)
                if not os.path.isfile(p):
                    continue
                if _is_llama_artifact(fn) and fn not in names_in_pkg:
                    try:
                        os.remove(p)
                        actions.append((fn, "removed"))
                    except OSError:
                        pass  # 被占用则保留，稍后复制阶段会走 .new 兜底
        done += 1
        _progress(progress_cb, done, total)

        # 2) 删除同名旧文件 → 无条件写入新内容
        for e in todo:
            name = os.path.basename(e["name"])  # win 包为扁平结构，取基名即可
            src = os.path.join(tmpdir, name)
            if not os.path.isfile(src):
                done += 1
                _progress(progress_cb, done, total)
                continue
            dst = os.path.join(target_dir, name)
            existed = os.path.isfile(dst)
            if existed:
                try:
                    os.remove(dst)
                except OSError:
                    pass  # 被占用：删除失败，复制阶段会走 .new 兜底
            try:
                shutil.copyfile(src, dst)
                actions.append((name, "replaced" if existed else "installed"))
            except OSError:
                alt = dst + ".new"
                shutil.copyfile(src, alt)
                pending.append(name)
                actions.append((name, "pending"))
            done += 1
            _progress(progress_cb, done, total)
        skipped = len(entries) - sum(1 for e in entries if e["name"] in want)
        return actions, skipped, pending
    finally:
        try:
            shutil.rmtree(tmpdir, ignore_errors=True)
        except Exception:
            pass


def backup_launcher_dir(dir_path, tag, progress_cb=None):
    """把 dir_path 顶层的常规文件打包备份到 <dir_path>\\bak\\<tag>.zip。

    - 只备份顶层文件（不递归子目录），跳过 bak 目录本身与 .new/.bak 临时产物；
    - 被占用无法读取的文件自动跳过，不阻塞流程；
    - progress_cb(done, total)：每写入一个条目回调一次（可为 None）；
    - 返回备份 zip 的路径（若无任何可备份文件则返回 None）。
    """
    if not os.path.isdir(dir_path):
        raise UpdaterError(t('目录不存在: {0}').format(dir_path))
    tag = re.sub(r'[\\/:*?"<>|\r\n]+', "_", str(tag).strip()) or "backup"
    bak_dir = os.path.join(dir_path, "bak")
    os.makedirs(bak_dir, exist_ok=True)
    dest_zip = os.path.join(bak_dir, f"{tag}.zip")

    files = []
    for fn in os.listdir(dir_path):
        full = os.path.join(dir_path, fn)
        if not os.path.isfile(full):
            continue
        low = fn.lower()
        if low.endswith(".new") or low.endswith(".bak"):
            continue
        files.append(fn)

    if not files:
        return None

    total = len(files)
    done = 0
    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for fn in files:
            full = os.path.join(dir_path, fn)
            try:
                z.write(full, arcname=fn)
            except OSError:
                pass  # 被占用/只读文件跳过，不阻塞备份
            done += 1
            _progress(progress_cb, done, total)
    return dest_zip


def schedule_self_update(pending, target_dir, pid=None, tries=45, sleep_s=2, per_file=6):
    """为 pending 中写成 .new 的文件安排「延迟替换」。

    生成一个独立 .bat：等主程序真的退出（看它留下的记号），再把每个 `<name>.new`
    覆盖回 `<name>`；以分离方式启动，pending 为空时返回 None。

    v0.6.6 一起修掉的同类卡死：老脚本用 `tasklist … | find …` 等退出，而 **find.exe
    在没有控制台的 cmd 里会永久阻塞**（与启动器自升级是同一个根因，实测），结果是
    `.new` 文件永远躺在目录里、还留一个看不见的 cmd 一直挂着——用户看到的就是
    「llama.cpp 更新点了没反应」。现在只用 cmd 内置命令，并且：

    - 等不到记号也有上限（默认 45 次 × 2 秒），到点照样往下试，不会无限挂着；
    - 每个文件改名重试几次，换不动就**原样留着 `.new`**（绝不出现半替换）；
    - 脚本自己删自己；路径与编码规则与启动器自升级共用一套（中文目录也不会读歪）。
    """
    if not pending:
        return None
    from .launcher_updater import _bat_safe, _encode_bat, exit_mark_path

    # 同样按 pid 命名：别把上一次还在跑的延迟替换脚本覆盖掉
    bat_path = os.path.join(tempfile.gettempdir(), "llama_selfupdate_%d.bat" % os.getpid())
    tdir = _bat_safe(target_dir)
    lines = ["@echo off", "setlocal enableextensions", "set UP_TRIES=0"]
    p = 0
    try:
        p = int(pid) if pid else 0
    except (TypeError, ValueError):
        p = 0
    if p > 0:
        mark = _bat_safe(exit_mark_path())
        lines += [
            ":wait",
            f'if exist "{mark}" goto go',
            "set /a UP_TRIES+=1",
            f"if %UP_TRIES% GEQ {int(tries)} goto go",
            f"ping -n {int(sleep_s) + 1} 127.0.0.1 >nul",
            "goto wait",
            ":go",
        ]
    for i, name in enumerate(pending):
        safe = str(name).replace('"', "").replace("&", "").replace("|", "").replace("^", "")
        if not safe:
            continue
        new_q = f'"{os.path.join(tdir, safe + ".new")}"'
        dst_q = f'"{os.path.join(tdir, safe)}"'
        tag = f"f{i}"
        lines += [
            f"set /a UP_N_{tag}=0",
            f":rp_{tag}",
            f"if not exist {new_q} goto nx_{tag}",
            f"move /y {new_q} {dst_q} >nul",
            f"if not errorlevel 1 goto nx_{tag}",
            f"set /a UP_N_{tag}+=1",
            f"if %UP_N_{tag}% GEQ {int(per_file)} goto nx_{tag}",
            "ping -n 2 127.0.0.1 >nul",
            f"goto rp_{tag}",
            f":nx_{tag}",
        ]
    lines += ['del /f /q "%~f0" >nul 2>nul', "endlocal"]
    raw, _codec = _encode_bat("\r\n".join(lines) + "\r\n", target_dir)
    with open(bat_path, "wb") as f:
        f.write(raw)
    try:
        import subprocess
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        DETACHED_PROCESS = 0x00000008
        CREATE_NO_WINDOW = 0x08000000
        subprocess.Popen(
            ["cmd", "/c", bat_path],
            creationflags=CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS | CREATE_NO_WINDOW,
            close_fds=True,
        )
    except Exception:
        pass
    return bat_path
