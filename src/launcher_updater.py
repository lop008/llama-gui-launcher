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


def result_text(code):
    """把替换脚本写的 ASCII 标记翻成当前语言的说明（惰性，跟着界面语言走）。"""
    return {
        RESULT_OK: t('升级完成，请重新打开程序'),
        RESULT_RENAMED: t('升级完成，程序已改名为 {0}，请重新打开它（并把桌面快捷方式重新指'
                          '向新文件）。旧版本已备份在 backup 目录里。').format(EXE_NAME),
        "pending": t('升级脚本还在等程序退出'),
        "fail_alive": t('程序没能正常退出，已放弃替换（原版本可以正常打开）；'
                        '请先在托盘图标上右键退出，再重新升级'),
        "fail_locked": t('旧程序文件被占用（可能还没退出），已取消替换，原版本可以正常打开'),
        "fail_internal_locked": t('旧程序目录被占用，已取消替换，原版本可以正常打开'),
        "fail_copy_internal": t('新文件复制失败（磁盘空间不足或被安全软件拦截），已恢复原版本'),
        "fail_move_exe": t('新版本文件放不下（磁盘空间不足或被安全软件拦截），已恢复原版本'),
        "fail_rollback": t('替换失败，而且自动恢复也失败了：请到 backup 目录里把旧版本文件'
                           '改回原来的文件名再启动'),
    }.get(str(code or ""), t('未知的升级结果标记：{0}').format(code))


class UpdateError(Exception):
    pass


def parse_version(text):
    """把 v0.6.0 / 0.5.15 / 0.6.0-beta 解析成可比较的元组。

    返回 (major, minor, patch, suffix)；suffix 为空表示正式版，beta/rc 排在
    同版本正式版之前。解析不出返回 (0,0,0,"")。
    """
    s = str(text or "").strip().lstrip("vV")
    m = re.match(r"(\d+)\.(\d+)(?:\.(\d+))?(?:[-+]?([0-9A-Za-z.\-]+))?", s)
    if not m:
        return (0, 0, 0, "")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0), m.group(4) or "")


def is_newer(current, latest):
    a = parse_version(current)
    b = parse_version(latest)
    if b[:3] != a[:3]:
        return b[:3] > a[:3]
    # 同版本：正式版 > 预发布
    return bool(a[3]) and not b[3]


def latest_release():
    try:
        r = requests.get(f"{GH_API}/releases/latest", headers=HEADERS, timeout=30)
    except requests.exceptions.RequestException as e:
        raise UpdateError(t('网络请求失败: {0}').format(e)) from e
    if not (200 <= r.status_code < 300):
        raise UpdateError(t('GitHub API 返回 HTTP {0}').format(r.status_code))
    rel = r.json() or {}
    return {
        "tag": rel.get("tag_name", ""),
        "name": rel.get("name", "") or rel.get("tag_name", ""),
        "published_at": (rel.get("published_at") or "")[:10],
        "body": rel.get("body") or "",
        "html_url": rel.get("html_url") or "",
        "assets": [{
            "name": a.get("name", ""),
            "size": int(a.get("size") or 0),
            "url": a.get("browser_download_url", ""),
        } for a in (rel.get("assets") or [])],
    }


def host_arch():
    for probe in (os.environ.get("PROCESSOR_ARCHITEW6432"),
                  os.environ.get("PROCESSOR_ARCHITECTURE"),
                  os.environ.get("PROCESSOR_IDENTIFIER")):
        if (probe or "").lower().find("arm") >= 0:
            return "arm64"
    return "x64"


# ------------------------------------------------------------------ 安装形态
def install_kind(exe_path=None):
    """当前是哪种安装方式：`portable` / `single` / `source`。

    判据是「exe 旁边有没有 `_internal/`」：PyInstaller onedir（便携包）必然带
    `_internal`，onefile 单文件没有。源码运行时两个条件都不满足。
    """
    if not getattr(sys, "frozen", False):
        return "source"
    exe = exe_path or sys.executable
    try:
        if os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(exe)), "_internal")):
            return "portable"
    except OSError:
        pass
    return "single"


def can_self_update():
    return bool(getattr(sys, "frozen", False))


def _asset_form(asset):
    """按**资产名**判断这个包是便携版还是单文件版。

    v0.6.8 起单文件版也装进 zip（为了让落地文件名固定成 `LLama-Launcher.exe`，
    快捷方式不再随版本换名失效），所以**不能再靠扩展名区分形态**——
    两个包都是 `.zip`，只有名字里的 `portable` 能分辨。
    老 release（≤v0.6.7）的单文件资产是裸 `.exe`，这里一并认。
    """
    name = str((asset or {}).get("name", "")).lower()
    if not (name.endswith(".zip") or name.endswith(".exe")):
        return "other"
    return "portable" if "portable" in name else "single"


def pick_asset(release, arch=None, kind=None):
    """挑适合当前安装形态与架构的资产。

    **便携目录 → 只给 `-portable` 包；单文件 → 只给不带 portable 的包**（v0.6.5 修：
    原来一律优先 exe，便携版用户会被换成单文件包，`_internal/` 变成几十 MB 垃圾，
    启动还慢一截）。目标形态没有对应包时退而求其次，由界面如实说明。
    """
    arch = arch or host_arch()
    kind = kind or install_kind()
    assets = [a for a in (release.get("assets") or []) if _asset_form(a) != "other"]
    want = "portable" if kind == "portable" else "single"

    def match(form, strict_arch=True):
        for a in assets:
            name = a.get("name", "").lower()
            if _asset_form(a) != form:
                continue
            if strict_arch and arch not in name:
                continue
            return a
        return None

    # 严格：形态 + 架构都对；其次：形态对、架构不限；最后：架构对、形态退让
    return match(want) or match(want, strict_arch=False) or \
        match("portable" if want == "single" else "single")


def disk_space_ok(path, need_bytes):
    """目标盘（以及临时目录）够不够放新文件。返回 (够不够, 可用 GiB)。"""
    need = max(0, int(need_bytes or 0))
    avail = float("inf")
    for probe in {os.path.abspath(path or "."), tempfile.gettempdir()}:
        try:
            avail = min(avail, shutil.disk_usage(probe).free)
        except OSError:
            continue
    if avail == float("inf"):
        return True, 0.0        # 查不到就别拦人，交给后续 errorlevel 判定
    return avail >= need * 1.25 + 64 * 1024 * 1024, avail / 1024 ** 3


def verify_download(path, asset=None):
    """下载完整性检查：大小对不对 + 是不是个像样的 exe / zip。

    以前下载完直接改名覆盖，什么都不看。GitHub API 其实给了 asset 的 size，
    用它做第一道闸；再验文件头（`MZ` / zip 签名），能挡住「被安全软件截成
    空壳」「断点续传拼坏」这类文件。
    """
    if not os.path.isfile(path):
        return False, t('文件不存在')
    size = os.path.getsize(path)
    want = int((asset or {}).get("size") or 0)
    if want and size != want:
        return False, t('大小不符：下载到 {0} 字节，应为 {1} 字节').format(size, want)
    if size < 64:
        return False, t('文件太小，不像是可用的程序包')
    try:
        with open(path, "rb") as f:
            head = f.read(4)
    except OSError as e:
        return False, t('读不了文件：{0}').format(e)
    if path.lower().endswith(".zip"):
        if head[:2] != b"PK":
            return False, t('不是有效的 zip 包')
        if not zipfile.is_zipfile(path):
            return False, t('zip 包结构不完整')
    else:
        if head[:2] != b"MZ":
            return False, t('不是有效的 Windows 程序（文件头不对）')
    return True, ""


def download(url, dest, progress_cb=None, cancel=None, expect_size=0):
    """断点续传下载到 dest（先写 .part，完成后替换）。返回最终路径。

    `expect_size` 是 GitHub 报的资产大小：`.part` 只有在「和这次下载是同一个 URL，
    且不超过预期大小」时才复用。否则说明 Release 被重新上传过同名文件，续传会拼出
    一个坏 exe，必须重下（用 `.part.meta.json` 记下 URL）。
    """
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    part = dest + ".part"
    meta = part + ".meta.json"
    pos = os.path.getsize(part) if os.path.isfile(part) else 0
    if pos:
        keep = False
        try:
            import json
            old = json.load(open(meta, encoding="utf-8"))
            keep = old.get("url") == url
        except Exception:
            keep = False
        if keep and expect_size and pos > expect_size:
            keep = False       # 比预期还大：拼不上，重下
        if not keep:
            try:
                os.remove(part)
                if os.path.isfile(meta):
                    os.remove(meta)
            except OSError:
                pass
            pos = 0
    headers = dict(HEADERS)
    if pos:
        headers["Range"] = f"bytes={pos}-"
    try:
        r = requests.get(url, headers=headers, stream=True, timeout=60)
    except requests.exceptions.RequestException as e:
        raise UpdateError(t('网络请求失败: {0}').format(e)) from e
    if r.status_code == 416 and pos and (not expect_size or pos == expect_size):
        os.replace(part, dest)
        return dest
    if not (200 <= r.status_code < 300):
        raise UpdateError(t('下载失败：HTTP {0}').format(r.status_code))
    mode = "ab" if pos and r.status_code == 206 else "wb"
    total = 0
    try:
        total = int(r.headers.get("Content-Length") or 0) + (pos if mode == "ab" else 0)
    except Exception:
        total = 0
    if mode == "wb":
        pos = 0
    done = pos
    with open(part, mode) as f:
        for chunk in r.iter_content(chunk_size=1024 * 256):
            if not chunk:
                continue
            if cancel and cancel():
                raise UpdateError(t('已取消下载'))
            f.write(chunk)
            done += len(chunk)
            if progress_cb:
                try:
                    progress_cb(done, total)
                except Exception:
                    pass
    try:
        import json
        with open(meta, "w", encoding="utf-8") as f:
            json.dump({"url": url, "size": done}, f)
    except OSError:
        pass
    os.replace(part, dest)
    return dest


def extract_package(zip_path, stage_dir, want_internal=True):
    """把下载到的 zip 解到 stage_dir，返回 {"exe": 路径, "internal": 目录或 None}。

    **不照搬 zip 里的顶层目录名**：便携包里那层目录名可能含中文，而 PyInstaller 写 zip 时
    没置 UTF-8 标志位，`zipfile` 按 cp437 解出来是乱码，路径就没法用。这里按
    「以 .exe 结尾 / 在 `_internal/` 之下」两类逐条落盘，既绕开乱码，也让替换脚本能预期目录结构。

    `want_internal=False`：单文件版的 zip 里只有一个 exe，没有 `_internal`，此时不报缺料。
    """
    if not zipfile.is_zipfile(zip_path):
        raise UpdateError(t('下载到的包不是有效 zip：{0}').format(os.path.basename(zip_path)))
    if os.path.isdir(stage_dir):
        shutil.rmtree(stage_dir, ignore_errors=True)
    os.makedirs(stage_dir, exist_ok=True)
    out_exe = ""
    has_internal = False
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = info.filename.replace("\\", "/").split("/")
            leaf = parts[-1]
            if not leaf or leaf.startswith("."):
                continue
            if leaf.lower().endswith(".exe") and "_internal" not in parts:
                if out_exe:
                    continue           # 只认第一个 exe（包里本来就只有一个）
                out_exe = os.path.join(stage_dir, "launcher-new.exe")
                with zf.open(info) as src, open(out_exe, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 512)
            elif "_internal" in parts:
                rel = "/".join(parts[parts.index("_internal") + 1:])
                if not rel:
                    continue
                dst_path = os.path.join(stage_dir, "_internal", *rel.split("/"))
                os.makedirs(os.path.dirname(dst_path), exist_ok=True)
                with zf.open(info) as src, open(dst_path, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 512)
                has_internal = True
    if not out_exe:
        raise UpdateError(t('包里没有找到启动器 exe'))
    if want_internal and not has_internal:
        raise UpdateError(t('包里没有找到 _internal 目录，不像完整的便携包'))
    return {"exe": out_exe, "internal": os.path.join(stage_dir, "_internal") if has_internal else None}


def result_path():
    return os.path.join(tempfile.gettempdir(), "llama_launcher_update_result.txt")


def read_last_result():
    """读上次替换脚本写的结果标记；没有记录返回 None。"""
    path = result_path()
    if not os.path.isfile(path):
        return None
    try:
        code = open(path, encoding="utf-8", errors="replace").read().strip().splitlines()
        code = code[-1].strip() if code else ""
    except OSError:
        return None
    try:
        os.remove(path)
    except OSError:
        pass
    return code or None


def exit_mark_path():
    """「旧进程已经走到退出流程」的记号：替换脚本靠它判断要不要强杀救援。"""
    return os.path.join(tempfile.gettempdir(), "llama_launcher_exited.mark")


def mark_exiting():
    """主程序退出时留记号（在 `app.exec()` 返回之后调，越接近进程结束越准）。"""
    try:
        with open(exit_mark_path(), "w") as f:
            f.write(str(os.getpid()))
        return True
    except OSError:
        return False


def clear_exit_mark():
    try:
        os.remove(exit_mark_path())
    except OSError:
        pass


def _short_ascii(path):
    """非 ASCII 路径 → 8.3 短名（纯 ASCII）。失败返回空串。

    bat 里的路径必须是 ASCII：cmd 解析 .bat 用的是**系统 OEM 代码页**，实测
    UTF-8 存的脚本一进中文路径就废（xcopy rc=4 / robocopy rc=16 / move 直接卡死）。
    短名不受代码页影响，优先用它。
    """
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(int(wintypes.MAX_PATH) + 12)
        n = ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, len(buf))
        short = buf.value if 0 < n <= len(buf) else ""
    except Exception:
        return ""
    if short and short.isascii() and os.path.exists(short):
        return short
    return ""


def _bat_safe(path):
    """脚本里要出现的路径：能 ASCII 就 ASCII，否则原样交给编码层去兜。"""
    p = os.path.abspath(str(path))
    if p.isascii():
        return p
    return _short_ascii(p) or p


def _oem_codec():
    """当前系统的 OEM 代码页对应的 Python 编码名（cmd 解析 bat 用的就是它）。"""
    try:
        import ctypes
        cp = int(ctypes.windll.kernel32.GetOEMCP())
        name = "cp%u" % cp
        "".encode(name)
        return name
    except Exception:
        return ""


def _encode_bat(text, sample=""):
    """把脚本编码成 cmd 读得懂字节。返回 (bytes, 编码名)；表示不了就抛 UpdateError。

    顺序：纯 ASCII → 直接用（任何语言环境的 Windows 都不会读错）；否则试系统 OEM 代码页，
    必须**能原样往返**才算数（编码替换成 ? 会把路径悄悄写坏，宁可报错也不要静默错）；
    再不行就报错——实测那种情况下脚本里的中文路径动不了文件，把用户挡在门外更诚实。
    """
    if text.isascii():
        return text.encode("ascii"), "ascii"
    codec = _oem_codec()
    if codec:
        try:
            raw = text.encode(codec)
            if raw.decode(codec) == text:
                return raw, codec
        except (UnicodeEncodeError, LookupError):
            pass
    raise UpdateError(t('安装路径里有当前系统读不懂的字符，请先把本程序移到纯英文路径'
                        '（例如 D:\\llama.cpp\\launcher）再升级：{0}').format(sample or "-"))


def _wait_for_exit(pid, mark=None, tries=15, sleep_s=2, kill_wait_s=3):
    """bat 里「等旧进程让位」的片段。

    这里踩过的三个坑，全都要避开（每条都有实测）：

    1. `find.exe` / `findstr.exe` 在**没有控制台**的 cmd 里会永久阻塞（管道、
       `< 文件` 两种喂法都一样），所以脚本里**一个管道、一个 find 都不许有**；
    2. `tasklist` 单独用没问题，但重定向到文件时输出是 0 字节 —— 探测不到任何东西；
    3. 正在运行的 exe **允许改名**（Windows 的镜像段语义），所以「move 失败」
       不能当活体探针。

    现在的判据：旧进程在 `app.exec()` 返回后写 `mark` 文件（`mark_exiting()`）；
    脚本只用 cmd **内置**的 `if exist` 看它（0 派生进程）。到点没等到就 `taskkill`
    救援一次（此时界面已存盘、服务已停，强杀可接受）；连救援都压不下去才写
    `fail_alive` 收工。真正「句柄放没放」由后面 `_replace_portable()` 里的目录
    改名重试来判定，那里失败了会原样退回旧文件。
    """
    try:
        p = int(pid)
    except (TypeError, ValueError):
        p = 0
    mark = mark or exit_mark_path()
    if p <= 0:
        # 没 pid 就没人会写这个记号（脚本由别的流程生成、或拿不到自己的 pid）：
        # 再等 15×2 秒就是白等，直接进替换流程。这条是测试 ③ 抓出来的
        return []
    lines = [
        ":wait",
        f'if exist "{mark}" goto go',
        "set /a UP_TRIES+=1",
        f"if %UP_TRIES% GEQ {int(tries)} goto rescue",
        f"ping -n {int(sleep_s) + 1} 127.0.0.1 >nul",
        "goto wait",
        ":rescue",
        "set UP_RESCUED=1",
    ]
    if p > 0:
        lines += [f"taskkill /pid {p} /t /f >nul 2>nul"]
    lines += [
        f"ping -n {int(kill_wait_s) + 1} 127.0.0.1 >nul",
        # 注释保持英文：脚本体越是纯 ASCII，就越不可能被系统 OEM 代码页读歪
        "rem old process either left on its own or was force-killed here;",
        "rem whether files can actually be moved is decided by the rename retries below",
        ":go",
    ]
    return lines


def _bat(lines):
    """拼出完整的 bat 文本（统一 CRLF + 无 BOM，中文只在注释里出现不写）。"""
    return "\r\n".join(lines) + "\r\n"


def _bat_move_retry(src, dst, res, code, tag, tries=15, sleep_s=1, on_fail=None):
    """改名 + 「改不动就等一等再试」，是这套脚本里唯一可靠的活体探测。

    为什么用改名当探针：目录里只要还有文件被进程占用，改名必定失败；而
    `tasklist`/`find` 那类外部命令在无控制台 cmd 里要么卡死要么查不到东西。
    循环体只用内置命令（move / if / set / ping），顺利时一个额外进程都不派生。

    `on_fail` 给了就用它收尾（便携版要先回滚），否则写 `code` 后直接结束。
    """
    v = "UP_N_" + str(tag).upper()
    out = [
        f"set /a {v}=0",
        f":mv_{tag}",
        f'move /y "{src}" "{dst}" >nul',
        f"if not errorlevel 1 goto mv_{tag}_ok",
        f"set /a {v}+=1",
        f"if %{v}% GEQ {int(tries)} goto mv_{tag}_fail",
        f"ping -n {int(sleep_s) + 1} 127.0.0.1 >nul",
        f"goto mv_{tag}",
        f":mv_{tag}_fail",
    ]
    out += list(on_fail or [f'echo {code}> "{res}"', "goto end"])
    out.append(f":mv_{tag}_ok")
    return out


def stage_dir_for(current_exe):
    """便携包解压暂存目录：优先放在程序自己旁边（同盘 → 替换时是目录改名，
    瞬间完成、零拷贝、也不碰 xcopy 的代码页坑）；旁边写不了才退回临时目录。
    """
    cur_dir = os.path.dirname(os.path.abspath(current_exe))
    cand = os.path.join(cur_dir, ".launcher_update_stage")
    try:
        os.makedirs(cand, exist_ok=True)
        probe = os.path.join(cand, ".write")
        with open(probe, "w") as f:
            f.write("w")
        os.remove(probe)
        return cand
    except OSError:
        return os.path.join(tempfile.gettempdir(), "llama_launcher_stage")


def prune_backups(exe_dir=None, keep=BACKUP_KEEP):
    """把 `backup\\` 里最旧的留着，只保留最近 `keep` 份。

    放在 **Python 侧、下次启动时**做，而不是写进替换脚本：脚本里要按时间排序就得
    `for /f 'dir /b /o-d …'`，而 `dir` 的输出解析正是这次改造要避开的东西；
    而且打扫失败绝不应该影响已经成功的安装。返回被删掉的目录名列表。
    """
    root = os.path.join(exe_dir or os.path.dirname(os.path.abspath(sys.executable)),
                        BACKUP_DIR_NAME)
    if not os.path.isdir(root):
        return []
    try:
        entries = [os.path.join(root, n) for n in os.listdir(root)
                   if os.path.isdir(os.path.join(root, n))]
    except OSError:
        return []
    # 目录名是 `%Y%m%d-%H%M%S-vX.Y.Z`，按名字排就等于按时间排（不受区域设置影响）
    entries.sort(key=lambda p: os.path.basename(p).lower(), reverse=True)
    gone = []
    for p in entries[keep:]:
        try:
            shutil.rmtree(p)
            gone.append(os.path.basename(p))
        except OSError:
            pass          # 被占用就留着，下次再清，绝不为打扫报错
    return gone


def desktop_dir():
    """桌面目录（跟随 OneDrive / 中文系统），拿不到返回 None。"""
    cands = []
    for env in ("OneDrive\\Desktop", "OneDrive\\桌面", "USERPROFILE"):
        v = os.environ.get(env.split("\\")[0])
        if v:
            cands.append(os.path.join(v, *env.split("\\")[1:]) if "\\" in env else v)
    for d in cands:
        try:
            if os.path.isdir(d):
                return d
        except OSError:
            continue
    return None


def create_desktop_shortcut(exe_path, name=None):
    """在桌面建一个指向 exe 的快捷方式（仅在「换名迁移」那一次提供）。

    用 PowerShell 的 `WScript.Shell`，不引入 pywin32 依赖。成功返回快捷方式路径。
    """
    desk = desktop_dir()
    if not desk:
        raise UpdateError(t('找不到桌面目录，请手动把 {0} 发送到桌面快捷方式。').format(EXE_NAME))
    lnk = os.path.join(desk, (name or "LLama 万能启动器") + ".lnk")
    ps = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');"
          "$s.TargetPath='%s';$s.WorkingDirectory='%s';$s.IconLocation='%s,0';$s.Save()"
          % (lnk.replace("'", "''"), exe_path.replace("'", "''"),
             os.path.dirname(os.path.abspath(exe_path)).replace("'", "''"),
             exe_path.replace("'", "''")))
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           creationflags=CREATE_NO_WINDOW, capture_output=True, timeout=30)
    except Exception as e:
        raise UpdateError(t('创建快捷方式失败：{0}').format(e))
    if r.returncode or not os.path.isfile(lnk):
        raise UpdateError(t('创建快捷方式失败：{0}').format(
            (r.stderr or r.stdout or b"").decode("utf-8", "replace").strip()[:200]))
    return lnk


def schedule_replace(new_exe, current_exe, pid=None, restart=False, internal_dir=None,
                     res_path=None, launch=True, target_exe=None):
    """生成独立 .bat：等本进程退出 → 旧文件收进 `backup\\` → 新文件改名落地；**每一步失败都回滚**。

    - `internal_dir=None`：单文件版，只换 exe。
    - `internal_dir` 给了值：便携版，连 `_internal` 一起换（新内容先在 stage 目录里
      备齐），用户自己的 `config.json` / `logs` / `stats.json` 一个都不碰。
      stage 放在**同一个盘**时靠目录改名完成替换：不复制 47MB，也不碰 xcopy。
    - `target_exe`：落地文件名，默认固定的 `LLama-Launcher.exe`。与当前文件名不同时走
      「换名迁移」，结果标记写 `ok_renamed`，界面据此提示重建快捷方式。
    - 结果写进 `res_path`（只有 ASCII 标记码），下次启动由界面翻成提示。
    - 脚本没有任何控制台窗口（DETACHED_PROCESS），脚本体尽量保持纯 ASCII。
    - `launch=False`：只生成不启动。界面要走「先备好 → 用户点确定 → 真退出」的节奏，
      脚本得在退出那一刻才起算等待预算，否则用户在提示框上多坐一会儿就被强杀了。
    - `restart`：**v0.6.8 起被忽略，脚本永不自动拉起新版**。自动重启正是 PyInstaller
      bootloader「父进程可执行文件校验」弹窗的触发路径（见 RESULT_RENAMED 上方的说明）。

    返回 bat 路径；准备阶段失败抛 UpdateError。
    """
    if not os.path.isfile(new_exe):
        raise UpdateError(t('新版本文件不存在：{0}').format(new_exe))
    if not os.path.isfile(current_exe):
        raise UpdateError(t('当前程序文件不存在：{0}').format(current_exe))
    tmp = tempfile.gettempdir()
    # 文件名带上自己的 pid：所有脚本都叫 llama_launcher_update.bat 的话，
    # 「上一次脚本还在跑（比如卡住后用户又点了一次升级）」就会把正在被执行到一半的
    # 那份覆盖掉 —— cmd 读着读着文件变了就直接退出，可能刚把 exe 改名成 .bak 就撒手，
    # 用户等于没有程序可用。这个坑是回归测试抓出来的（现象：脚本 0 秒退出、标记停在 pending）
    bat_path = os.path.join(tmp, "llama_launcher_update_%d.bat" % os.getpid())
    # 备份文件想保留原文件名；但中文名一进 bat 就只能写成 8.3 短名（LLAMA~1.EXE），
    # 用户打开 backup\ 只会看到一堆乱码似的短名。所以原文件名是纯 ASCII 才照搬，
    # 否则用稳定的 ASCII 名字——版本信息已经在目录名里了。
    orig_base = os.path.basename(os.path.abspath(current_exe))
    # 脚本里出现的每个路径都先过一遍：能换成纯 ASCII（8.3 短名）就换，
    # 因为 .bat 是按系统 OEM 代码页解析的，UTF-8 存的中文字节会变成另一个路径。
    # 下面所有派生路径都必须从这个「脚本侧写法」算，否则同一个文件会出现两种名字。
    res = _bat_safe(res_path or result_path())
    mark = _bat_safe(exit_mark_path())
    new_exe, current_exe = _bat_safe(new_exe), _bat_safe(current_exe)
    cur_dir = os.path.dirname(current_exe)
    # v0.6.8 起旧文件不再散在程序目录里当 `.bak`，而是收进 `backup\<日期>-<旧版本>\`：
    # 用户看得见、认得出是哪一版，回滚就是反向改名。
    bak_dir = os.path.join(cur_dir, BACKUP_DIR_NAME,
                           "%s-v%s" % (time.strftime("%Y%m%d-%H%M%S"), __version__))
    bak_name = orig_base if orig_base.isascii() else "LLama-Launcher-old.exe"
    bak = os.path.join(bak_dir, bak_name)
    # 落地名固定（快捷方式不再随版本/架构换名）。与当前名不同 → 这一次是「换名迁移」
    target = os.path.join(cur_dir, os.path.basename(target_exe or EXE_NAME))
    renamed = os.path.normcase(target) != os.path.normcase(current_exe)
    if renamed and os.path.exists(target):
        # 目录里已经有同名的东西：不能悄悄覆盖，宁可不动
        raise UpdateError(t('目标文件已存在，无法改名升级：{0}').format(target))
    tgt_exe = _bat_safe(target)
    code_ok = RESULT_RENAMED if renamed else RESULT_OK
    tgt_internal = os.path.join(cur_dir, "_internal")
    # 旧的 _internal 一起收进备份目录（不再散在程序目录里叫 _internal.old）
    old_internal = os.path.join(bak_dir, "_internal")
    stage_internal = _bat_safe(internal_dir) if internal_dir else ""
    stage_root = os.path.dirname(stage_internal) if stage_internal else ""
    if stage_internal and os.path.normcase(stage_internal) == os.path.normcase(tgt_internal):
        # 到这儿说明调用方把「正在用的 _internal」当成了新内容暂存目录，属于内部用法错误，
        # 不是用户能碰到的场景，所以不进语言表，直接原样抛出去
        raise UpdateError("stage dir must not be the live _internal: %s" % internal_dir)
    same_vol = bool(stage_internal) and \
        os.path.splitdrive(stage_root)[0].lower() == os.path.splitdrive(cur_dir)[0].lower()
    # 只有确认暂存目录不是程序目录本身，脚本才允许在收尾时删它
    clean_stage = bool(stage_root) and os.path.normcase(stage_root) != os.path.normcase(cur_dir)

    lines = ["@echo off", "setlocal enableextensions",
             "set UP_TRIES=0", "set UP_RESCUED=0"]
    # 一进脚本就先落 pending：等待退出这段时间用户若又开了一个实例，界面能提示「正在升级」
    lines += [f'echo pending> "{res}"']
    lines += _wait_for_exit(pid, mark=mark)

    lines += [f'mkdir "{bak_dir}" 2>nul',
              f'if not exist "{bak_dir}" (echo fail_locked> "{res}" & goto end)']

    if internal_dir:
        # 便携版：exe + _internal 都要换，先挪旧的，再放新的，全程可回滚
        # 运行中的 exe 允许改名（实测 rc=0），这一步几乎不会挡路；真失败了就是权限问题，
        # 救援过就说明进程压根没让位，报 fail_alive 比「被占用」更贴近真相
        lines += _bat_move_retry(current_exe, bak, res=res, code="fail_locked", tag="b",
                                 tries=3, sleep_s=1,
                                 on_fail=[f'if "%UP_RESCUED%"=="1" (echo fail_alive> "{res}" & goto end)',
                                          f'echo fail_locked> "{res}"',
                                          "goto end"])
        lines += [f'if exist "{old_internal}" rd /s /q "{old_internal}"',
                  f'if not exist "{tgt_internal}" goto mv_i_ok']
        # 「_internal 改不动」= 里面还有文件被进程占用，这才是真正的活体探针；
        # 等它放手的这段时间里 0 个额外派生进程（只用内置 move / if / ping）
        lines += _bat_move_retry(tgt_internal, old_internal, res=res,
                                 code="fail_internal_locked", tag="i", tries=15, sleep_s=1,
                                 on_fail=[f'move /y "{bak}" "{current_exe}" >nul',
                                          f'echo fail_internal_locked> "{res}"',
                                          "goto end"])
        if same_vol:
            # 暂存目录就在同一个盘 → 一次目录改名就换完（不复制 47MB，也彻底不碰 xcopy）。
            # 暂存内容缺失时必须**回滚**而不是跳过：此刻旧的 _internal 已经被挪走了，
            # 跳过就等于把用户留在「既没有旧的也没有新的」的状态
            lines += [f'if not exist "{stage_internal}" '
                      f'(echo fail_copy_internal> "{res}" & goto rollback)']
            lines += _bat_move_retry(stage_internal, tgt_internal, res=res,
                                     code="fail_copy_internal", tag="n", tries=6, sleep_s=1,
                                     on_fail=["goto rollback"])
        else:
            lines += [f'if not exist "{stage_internal}" (echo fail_copy_internal> "{res}" & goto rollback)',
                      f'xcopy /e /i /y /q "{stage_internal}" "{tgt_internal}" >nul',
                      f'if errorlevel 1 (echo fail_copy_internal> "{res}" & goto rollback)']
        lines += [
            f'if not exist "{new_exe}" (echo fail_move_exe> "{res}" & goto rollback)',
            # 落地名固定为 EXE_NAME：与当前名不同就是「换名迁移」，同一次改名顺便完成
            f'move /y "{new_exe}" "{tgt_exe}" >nul',
            f'if errorlevel 1 (echo fail_move_exe> "{res}" & goto rollback)',
            # 到这一步 exe 与 _internal **都已经是新的**，安装已经能用了：先把结论落盘，
            # 再去做「删暂存目录」这些打扫动作。顺序反过来就有风险：实测遇到过
            # 「文件全换好了，脚本却在打扫前被打断」——那时标记还停在 pending，
            # 用户明明升级成功却被告知「正在升级」。现在最坏情况只是留一个待清的暂存目录。
            # 这里**不 start 新实例**：单文件版是双进程，脚本 start 起来的子进程会被
            # PyInstaller 的父进程校验拦下（时灵时不灵的 Security validation failure 弹窗）。
            f'echo {code_ok}> "{res}"',
            "rem no restart: the user opens the new build by hand",
            ("rem keep stage (it is the program folder itself, never touch it)"
             if not clean_stage else f'if exist "{stage_root}" rd /s /q "{stage_root}"'),
            "goto end",
            ":rollback",
            f'if exist "{tgt_internal}" rd /s /q "{tgt_internal}"',
            f'if exist "{old_internal}" move /y "{old_internal}" "{tgt_internal}" >nul',
            f'move /y "{bak}" "{current_exe}" >nul',
            # 回滚成功就**保留原来的失败原因**，界面才知道是哪一步出的问题；
            # 只有回滚也失败才改成 fail_rollback（那时才需要教用户从 backup 目录手动改回）
            f'if errorlevel 1 (echo fail_rollback> "{res}")',
        ]
    else:
        # 单文件版：只有 exe（这里不能复用上面的 :rollback——那条会清 _internal，
        # 而单文件版根本没动过它，误删就是拿用户目录里的东西开刀）
        lines += _bat_move_retry(current_exe, bak, res=res, code="fail_locked", tag="b",
                                tries=3, sleep_s=1,
                                on_fail=[f'if "%UP_RESCUED%"=="1" (echo fail_alive> "{res}" & goto end)',
                                         f'echo fail_locked> "{res}"',
                                         "goto end"]) + [
            f'if not exist "{new_exe}" (echo fail_move_exe> "{res}" & goto rollback_exe)',
            f'move /y "{new_exe}" "{tgt_exe}" >nul',
            f'if errorlevel 1 (echo fail_move_exe> "{res}" & goto rollback_exe)',
            # 结论先落盘，且**不 start**：理由见上面便携版那条注释
            f'echo {code_ok}> "{res}"',
            "rem no restart: the user opens the new build by hand",
            "goto end",
            ":rollback_exe",
            f'move /y "{bak}" "{current_exe}" >nul',
            f'if errorlevel 1 (echo fail_rollback> "{res}")',
        ]
    lines += [":end", 'del /f /q "%~f0" >nul 2>nul', "endlocal"]
    raw, codec = _encode_bat(_bat(lines))
    with open(bat_path, "wb") as f:
        f.write(raw)
    clear_exit_mark()      # 上一次的记号必须先清掉，否则脚本会以为我们已经走了
    if launch:
        launch_replace(bat_path)
    return bat_path


def launch_replace(bat_path):
    """真正把替换脚本放出去。要跟「本进程正在退出」这件事贴得足够近，所以单独拆出来。"""
    DETACHED_PROCESS = 0x00000008
    CREATE_NEW_PROCESS_GROUP = 0x00000200
    try:
        # DETACHED_PROCESS：脚本没有任何控制台 → 升级全程不会闪出黑色终端窗口
        subprocess.Popen(["cmd", "/c", bat_path],
                         creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
                         close_fds=True)
    except Exception as e:
        raise UpdateError(t('无法启动替换脚本：{0}').format(e)) from e
    return bat_path
