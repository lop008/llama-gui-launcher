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


class UpdaterError(Exception):
    pass


def get_local_version(exe_path, pid_cb=None):
    """运行 llama-server --version 解析本地版本号；失败/未安装返回 ""。阻塞式，请在后台线程调用。

    优先返回构建号（如 "b12780"），与 GitHub nightly Release tag 一致。
    """
    info = get_local_version_info(exe_path, pid_cb=pid_cb)
    return info.get("build") or info.get("version") or ""


def get_local_version_info(exe_path, pid_cb=None):
    """返回 {"build": "b12780", "version": "1.1.0-dev", "raw": "..."}。

    llama.cpp 1.1.0 之后 `--version` 同时包含语义版本与构建号：
      version: 1.1.0-dev (build 12780, commit 09c141064)
    只显示 build 会让人误以为不是 1.1.0，所以这里两者都保留。
    """
    empty = {"build": "", "version": "", "raw": ""}
    if not exe_path or not os.path.isfile(exe_path):
        return empty
    proc = None
    try:
        proc = subprocess.Popen(
            [exe_path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW)
        if pid_cb:
            try:
                pid_cb(proc.pid)
            except Exception:
                pass
        try:
            out, _ = proc.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            out = ""
        text = (out or "").strip()
    except Exception:
        return empty
    finally:
        if pid_cb:
            try:
                pid_cb(None)
            except Exception:
                pass
    build = ""
    version = ""
    m = re.search(r"\bbuild\s+(\d{3,7})\b", text)
    if m:
        build = "b" + m.group(1)
    else:
        m = re.search(r"\bb(\d{3,7})\b", text)
        if m:
            build = "b" + m.group(1)
    m = re.search(r"version\s*[:=]\s*([^\s(]+)", text)
    if m:
        version = m.group(1).strip()
    return {"build": build, "version": version, "raw": text}


def release_web_url(tag):
    return f"https://github.com/ggml-org/llama.cpp/releases/tag/{tag}"


def list_releases(per_page=30, include_prerelease=True, page=1):
    """返回最近的 Release：[{tag, name, published_at, prerelease, assets:[{name,size,url}]}]

    page 从 1 开始，用于翻页（每页 per_page 条）。"""
    url = f"{GH_API}/releases"
    params = {"per_page": int(per_page)}
    try:
        p = int(page)
    except (TypeError, ValueError):
        p = 1
    if p > 1:
        params["page"] = p
    if not include_prerelease:
        # GitHub /releases 不支持服务端过滤 prerelease；在本地过滤，避免误用
        # exclude_assets（那会把 assets 整个去掉，更新页就没法下载了）。
        pass
    try:
        r = requests.get(url, params=params, headers=HEADERS, timeout=30)
    except requests.exceptions.RequestException as e:
        raise UpdaterError(t('网络请求失败: {0}').format(e)) from e
    if not (200 <= r.status_code < 300):
        raise UpdaterError(t('GitHub API 返回 HTTP {0}').format(r.status_code)
                           + (t('（未认证时每小时限 60 次，请稍后再试）') if r.status_code == 403 else ""))
    out = []
    for rel in r.json() or []:
        assets = [{
            "name": a.get("name", ""),
            "size": int(a.get("size") or 0),
            "url": a.get("browser_download_url", ""),
        } for a in (rel.get("assets") or [])]
        out.append({
            "tag": rel.get("tag_name", ""),
            "tag_name": rel.get("tag_name", ""),   # 兼容旧测试/旧调用方
            "name": rel.get("name", "") or rel.get("tag_name", ""),
            "published_at": (rel.get("published_at") or "")[:10],
            "prerelease": bool(rel.get("prerelease")),
            "body": rel.get("body") or "",
            "assets": assets,
        })
    if not include_prerelease:
        out = [r for r in out if not r["prerelease"]]
    return out


def latest_stable_release():
    """最新稳定版（非 prerelease）。v1.1.0 这类可能没有 Windows 资产，也要展示。"""
    try:
        r = requests.get(f"{GH_API}/releases/latest", headers=HEADERS, timeout=30)
    except requests.exceptions.RequestException as e:
        raise UpdaterError(t('网络请求失败: {0}').format(e)) from e
    if not (200 <= r.status_code < 300):
        raise UpdaterError(t('GitHub API 返回 HTTP {0}').format(r.status_code))
    rel = r.json() or {}
    return {
        "tag": rel.get("tag_name", ""),
        "tag_name": rel.get("tag_name", ""),
        "name": rel.get("name", "") or rel.get("tag_name", ""),
        "published_at": (rel.get("published_at") or "")[:10],
        "prerelease": bool(rel.get("prerelease")),
        "body": rel.get("body") or "",
        "assets": [{
            "name": a.get("name", ""),
            "size": int(a.get("size") or 0),
            "url": a.get("browser_download_url", ""),
        } for a in (rel.get("assets") or [])],
    }


def release_by_tag(tag):
    """按 tag 查询单个 Release（用于手动输入版本号）。"""
    try:
        r = requests.get(f"{GH_API}/releases/tags/{tag}", headers=HEADERS, timeout=30)
    except requests.exceptions.RequestException as e:
        raise UpdaterError(t('网络请求失败: {0}').format(e)) from e
    if r.status_code == 404:
        raise UpdaterError(
            t('未找到 Release「{0}」。\n注意：官方仅提供 Release（版本号）的预编译包，分支/源码没有可直接运行的 Windows 二进制。').format(tag))
    if not (200 <= r.status_code < 300):
        raise UpdaterError(t('GitHub API 返回 HTTP {0}').format(r.status_code))
    rel = r.json()
    return [{
        "tag": rel.get("tag_name", ""),
        "tag_name": rel.get("tag_name", ""),
        "name": rel.get("name", "") or rel.get("tag_name", ""),
        "published_at": (rel.get("published_at") or "")[:10],
        "prerelease": bool(rel.get("prerelease")),
        "body": rel.get("body") or "",
        "assets": [{
            "name": a.get("name", ""),
            "size": int(a.get("size") or 0),
            "url": a.get("browser_download_url", ""),
        } for a in (rel.get("assets") or [])],
    }][0]


def list_branches(per_page=100):
    """返回仓库分支名列表（功能 10：分支源码下载）。main/master 置顶，其余按名称排序。"""
    url = f"{GH_API}/branches"
    try:
        r = requests.get(url, params={"per_page": int(per_page)}, headers=HEADERS, timeout=30)
    except requests.exceptions.RequestException as e:
        raise UpdaterError(t('网络请求失败: {0}').format(e)) from e
    if not (200 <= r.status_code < 300):
        raise UpdaterError(t('GitHub API 返回 HTTP {0}').format(r.status_code)
                           + (t('（未认证时每小时限 60 次，请稍后再试）') if r.status_code == 403 else ""))

    def _key(n):
        return (0 if n.lower() in ("main", "master") else 1, n.lower())

    names = [b.get("name", "") for b in (r.json() or []) if b.get("name")]
    names.sort(key=_key)
    return names


def branch_zip_url(branch):
    """分支源码 zip 的下载地址（GitHub API，302 跳转到 codeload）。"""
    safe = str(branch).strip().replace("\\", "/")
    # 逐段 URL 编码（保留 /）
    from urllib.parse import quote
    return f"{GH_API}/zipball/{quote(safe, safe='/')}"


def install_branch_source(zip_path, dest_dir):
    """把分支源码 zip「安全安装」到 dest_dir。

    - GitHub zipball 顶层只有一个目录（如 llama.cpp-main-abc123/），取其内容；
    - 只向 dest_dir 内部写入文件，绝不触碰其他路径；
    - 返回写入的文件数。
    """
    if not os.path.isdir(dest_dir):
        raise UpdaterError(t('目标目录不存在: {0}').format(dest_dir))
    tmpdir = tempfile.mkdtemp(prefix="llama_src_")
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(tmpdir)
        top = [e for e in os.listdir(tmpdir) if not e.startswith(".")]
        src_root = tmpdir
        if len(top) == 1 and os.path.isdir(os.path.join(tmpdir, top[0])):
            src_root = os.path.join(tmpdir, top[0])
        count = 0
        for root, _dirs, files in os.walk(src_root):
            for fn in files:
                s = os.path.join(root, fn)
                rel = os.path.relpath(s, src_root)
                d = os.path.join(dest_dir, rel)
                os.makedirs(os.path.dirname(d), exist_ok=True)
                shutil.copyfile(s, d)
                count += 1
        return count
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def host_arch():
    """本机架构（"arm64" / "x64"），只用来把匹配的包排前面；判不准也只是排序不同。"""
    for probe in (platform.machine(), os.environ.get("PROCESSOR_ARCHITEW6432"),
                  os.environ.get("PROCESSOR_ARCHITECTURE")):
        if (probe or "").strip().lower() in ("arm64", "aarch64"):
            return "arm64"
    return "x64"


def asset_arch(name):
    """按官方包名判断目标架构："arm64" / "x64"（llama.cpp 的 win 包用 -arm64 后缀区分）。"""
    return "arm64" if re.search(r"[-_]arm64\b", str(name).lower()) else "x64"


def win_assets(release, arch=None):
    """从 Release 中挑出 Windows 预编译 zip。

    官方每个版本都同时发 x64 与 ARM64（cpu / vulkan / opencl-adreno / cuda），
    所以两种都要列出——以前按 "arm" 关键字整类过滤掉，ARM64 机器在更新页里
    一个包都看不到。arch=None 时按本机架构排序：匹配的排最前，其他架构仍在列表里，
    避免架构判定不准时用户无路可走。
    """
    want = arch or host_arch()
    out = [a for a in release.get("assets", [])
           if re.search(r"^llama-.*-bin-win-.*\.zip$", a["name"], re.IGNORECASE)]
    # 本机架构优先 → avx2 通用包靠前 → 大的靠前
    out.sort(key=lambda a: (0 if asset_arch(a["name"]) == want else 1,
                            0 if "avx2" in a["name"].lower() else 1, -a["size"]))
    return out


def all_assets(release, arch=None):
    """从 Release 中挑出**所有平台**的官方预编译包（Windows / Ubuntu / macOS / Android…）。

    更新页原本只用 `win_assets()`，非 Windows 的包在取数据阶段就被丢掉，
    界面上根本没有筛选余地。改成先取全量、再由界面按平台 / 后端筛，用户才能
    一眼看到「这个版本到底发了哪些包」。排序仍以 Windows 优先（本启动器只服务
    Windows），其次是本机架构、avx2 通用包、体积。
    """
    want = arch or host_arch()
    out = [a for a in release.get("assets", []) if is_platform_asset(a["name"])]
    out.sort(key=lambda a: (0 if asset_platform(a["name"]) == "win" else 1,
                            0 if asset_arch(a["name"]) == want else 1,
                            0 if "avx2" in a["name"].lower() else 1, -a["size"]))
    return out


def is_platform_asset(name):
    """是否为「某平台 + 某后端」的预编译包（排除 cudart 运行库、ui、xcframework 等附属包）。"""
    n = str(name).lower()
    return bool(_ASSET_RE.match(n)) and not n.startswith("cudart-")


#: 官方 stable Release（如 v1.2.0）不附二进制，只放一个指针文件，内容是 nightly 构建号（实测 "b13368\n"）
NIGHTLY_POINTER_NAME = "nightly-tag.txt"


def is_runtime_asset(name):
    """是否为 CUDA 运行库包（cudart-llama-bin-win-cuda-*.zip）：可选安装，非 llama-server 本体。"""
    return bool(re.match(r"^cudart-.*win.*\.zip$", str(name), re.IGNORECASE))


def runtime_assets(release, arch=None):
    """从 Release 中挑出 Windows 的 cudart 运行库包（按本机架构优先、体积大在前）。"""
    want = arch or host_arch()
    out = [a for a in release.get("assets", [])
           if is_runtime_asset(a.get("name", "")) and asset_arch(a.get("name", "")) in (want, "x64", "arm64")]
    out.sort(key=lambda a: (0 if asset_arch(a["name"]) == want else 1, -a.get("size", 0)))
    return out


def nightly_pointer_asset(release):
    """返回 Release 里 nightly-tag.txt 资产的 {name,size,url}；没有返回 None。"""
    for a in release.get("assets", []) or []:
        if str(a.get("name", "")).strip().lower() == NIGHTLY_POINTER_NAME:
            return a
    return None


def fetch_nightly_tag(release, timeout=15):
    """v0.7.5：解析 stable Release 的 nightly-tag.txt 指针，返回 nightly 构建 tag（如 "b13368"）。

    官方从 v1.1.0 起 stable Release 不再附预编译包，只放 nightly-tag.txt 指向对应的
    nightly 构建；失败（无指针/网络错误/内容异常）返回 ""，由界面回退到普通占位行。
    """
    a = nightly_pointer_asset(release)
    url = (a or {}).get("url") or ""
    if not url:
        return ""
    try:
        r = requests.get(url, headers={"Accept": "*/*", "User-Agent": "llama-gui-launcher"},
                         timeout=timeout)
        if not (200 <= r.status_code < 300):
            return ""
        text = (r.text or "").strip()
    except requests.exceptions.RequestException:
        return ""
    if not text:
        return ""
    m = re.search(r"\bb?(\d{3,7})\b", text)
    if m:
        return "b" + m.group(1)
    return text.splitlines()[0].strip()


def asset_platform(name):
    """包名里的平台段："win" / "ubuntu" / "linux" / "macos" / "android"，认不出返回 "other"。"""
    m = _ASSET_RE.match(str(name).lower())
    return m.group("plat") if m else "other"


def asset_backend(name):
    """包名里的推理后端，归一到 `BACKENDS` 里的键；没写后端的官方就是纯 CPU 包。

    只看真实出现过的官方包名（对 200 个 Release 统计）：中间可能夹着架构、
    发行版版本号（`ubuntu-26.04-s390x`）、变体后缀（`arm64-snapdragon`），
    这些都不是后端。不剔掉的话纯 CPU 包会被判成 "other"，用户勾「CPU」就筛不到它们。
    """
    m = _ASSET_RE.match(str(name).lower())
    if not m:
        return "other"
    toks = [p for p in m.group("rest").split("-") if p]
    toks = [p for p in toks if p not in _ARCH_WORDS and p not in _VARIANT_WORDS
            and not _VERSION_RE.match(p)]
    if not toks:
        return "cpu"
    for tok in toks:
        for key, names in _BACKEND_TOKENS:
            if tok in names:
                return key
    return "other"


def backends_in(releases_assets):
    """当前列表里真实出现过的后端（用于填下拉：不凭空列出官方没发过的选项）。"""
    seen = set()
    for assets in releases_assets:
        for a in assets:
            if is_platform_asset(a["name"]):
                seen.add(asset_backend(a["name"]))
    return [k for k, _ in BACKENDS if k in seen] + (["other"] if "other" in seen else [])


# 官方包命名：llama-<版本>-bin-<平台>[-<后端>][-<后端版本号>]-<架构>.zip|.tar.gz
# 以下组合是对 200 个真实 Release 统计出来的（不是我猜的）：
#   win    ：cpu / cuda / vulkan / rocm / sycl / openvino / opencl-adreno（x64 与 arm64）
#   ubuntu ：cpu / cuda / vulkan / rocm / openvino / sycl-fp16 / zdnn（x64 / arm64 / s390x）
#   macos  ：x64、arm64（不写后端＝CPU）    android、linux：arm64 / arm-snapdragon
_ASSET_RE = re.compile(
    r"^llama-(?:b\d+|v[\d.]+)-bin-(?P<plat>[a-z0-9]+)-(?P<rest>[a-z0-9._-]+)\.(?:zip|tar\.gz)$")

#: 官方包名末尾会出现的架构词（用来把「架构」和「后端」分开）。
_ARCH_WORDS = ("x64", "arm64", "aarch64", "s390x", "riscv64", "ppc64le", "arm")

#: 纯版本号段（`ubuntu-26.04-s390x`、`ubuntu-openvino-2026.4.1-x64`），不是后端名。
_VERSION_RE = re.compile(r"^\d+(?:\.\d+)*$")

#: 后端/架构之外的变体后缀（`android-arm64-snapdragon`、`win-opencl-adreno-arm64`）。
_VARIANT_WORDS = ("snapdragon", "adreno")

#: 下拉选项（键 → 显示名）。都是技术专有名词，七种语言里都按原文显示，无需翻译。
BACKENDS = (("cpu", "CPU"), ("cuda", "CUDA"), ("vulkan", "Vulkan"), ("rocm", "ROCm"),
            ("sycl", "SYCL"), ("openvino", "OpenVINO"), ("opencl", "OpenCL"),
            ("zdnn", "zDNN"))

#: 官方在不同时期给同一后端用过的包名片段（cublas 是早期 CUDA 包名，hipblas 是 ROCm 旧名）。
_BACKEND_TOKENS = (("cuda", ("cuda", "cublas", "musa")), ("rocm", ("rocm", "hipblas", "hip")),
                   ("vulkan", ("vulkan",)), ("sycl", ("sycl",)),
                   ("openvino", ("openvino",)), ("opencl", ("opencl",)),
                   ("zdnn", ("zdnn",)), ("cpu", ("cpu",)))
