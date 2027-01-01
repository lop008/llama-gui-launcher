# -*- coding: utf-8 -*-
"""v0.8.2 / llama.cpp v1.3.0 参数适配专项测试（纯逻辑 + 离屏 GUI）。"""
import os
import re
import shutil
import sys
import tempfile
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ.setdefault("LLAMA_LAUNCHER_NO_UPDATE_CHECK", "1")
os.environ.setdefault("LLAMA_LAUNCHER_NO_VRAM_CHECK", "1")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), str(detail)[:240]))
    print(("PASS " if ok else "FAIL ") + name + ((" | " + str(detail)[:240]) if not ok and detail else ""))


def _real_server_exe():
    """优先读环境变量，其次仓库根目录或上一级目录；不写死本机绝对路径。"""
    for p in (os.environ.get("LLAMA_SERVER_EXE", ""),
              os.path.join(ROOT, "llama-server.exe"),
              os.path.join(os.path.dirname(ROOT), "llama-server.exe")):
        if p and os.path.isfile(p):
            return p
    return ""


def _help_flags():
    path = os.path.join(os.environ.get("TEMP", tempfile.gettempdir()), "llama_help_local.txt")
    if os.path.isfile(path):
        txt = open(path, encoding="utf-8", errors="ignore").read()
        return {m.lower().rstrip(".,:;)][=") for m in re.findall(r"-{1,2}[A-Za-z][\w-]*", txt)}
    return {
        "--act-type", "--cache-ram", "-cram", "--cache-disk", "-cdisk",
        "--cache-disk-max-size", "--cache-disk-min-tokens", "--kv-unified-preempt",
        "--no-kv-unified-preempt", "--prompt-hints", "--moe-cache-cpu-share",
        "--ctx-checkpoints", "--swa-checkpoints", "-ctxcp", "--cache-reuse",
        "--kv-unified", "--no-kv-unified", "--moe-cache-mib", "--moe-cache-host-mib",
        "--n-cpu-moe", "--cpu-moe", "--moe-cache-fit", "--slot-prompt-similarity",
        "--n-cpu-ffn", "--override-tensor", "--reasoning-effort", "-lm", "--load-mode",
        "--metrics", "--jinja", "--cont-batching", "--tools", "--no-webui",
        "--no-chat-input-special", "--no-mmproj-offload", "--no-jinja", "--no-cont-batching",
    }


def _base_cfg():
    return {
        "ngl": "all", "ctx": 8192, "n_predict": 128, "threads": -1, "batch": 512,
        "ubatch": 256, "flash_attn": "on", "cont_batching": True,
        "kv_cache_k": "f16", "kv_cache_v": "f16", "temp": 0.8, "top_k": 40,
        "top_p": 0.95, "repeat_penalty": 1.0, "timeout": 3600, "host": "127.0.0.1",
        "port": 8080, "load_mode": "", "jinja": True, "metrics": True,
    }


def _set_engine_cache(exe, flags):
    from src import launch_advisor as la
    if os.path.isfile(exe):
        st = os.stat(exe)
        key = (os.path.abspath(exe), int(st.st_mtime), st.st_size)
    else:
        key = (os.path.abspath(exe), 0, 0)
    la.engine_flags._cache = {key: set(flags)}


def _with_exe(tmpdir):
    exe = os.path.join(tmpdir, "llama-server.exe")
    with open(exe, "wb") as f:
        f.write(b"MZ")
    return exe


def run_unit_tests():
    from src import __version__
    from src.config import DEFAULTS
    from src.cmd_builder import build_args
    from src.cmd_explainer import explain_command, DESC, VALUE_HINT, VALUE_FLAGS
    from src import bat_static, launch_advisor
    from src import agent_support
    from src import cmd_explainer

    check("版本号已升级到 0.8.2", __version__ == "0.8.2", __version__)
    sd = DEFAULTS["server"]
    defaults = {
        "act_type": "", "cache_ram": -2, "cache_disk": "", "cache_disk_max_size": -1,
        "cache_disk_min_tokens": 0, "kv_unified_preempt": "", "prompt_hints": "",
        "moe_cache_cpu_share": 0.0,
    }
    check("配置默认值包含 v1.3.0 新参数且保持原行为",
          all(k in sd and sd[k] == v for k, v in defaults.items()),
          {k: sd.get(k) for k in defaults})

    flags = _help_flags()
    tmpdir = tempfile.mkdtemp(prefix="llama_v082_unit_")
    exe = _with_exe(tmpdir)
    try:
        _set_engine_cache(exe, flags)
        s = _base_cfg()
        s.update({
            "act_type": "bf16", "cache_ram": 2048, "cache_disk": r"D:\llama-cache-disk",
            "cache_disk_max_size": 1024, "cache_disk_min_tokens": 512,
            "kv_unified_preempt": "off", "prompt_hints": "off",
            "moe_mode": "n", "moe_layers": 4, "moe_cache_mib": 512,
            "moe_cache_host_mib": 1024, "moe_cache_cpu_share": 0.25,
        })
        args = build_args(os.path.join(tmpdir, "demo.gguf"), "", s, tmpdir, launcher_exe=exe)
        expected = [
            ("--act-type", "bf16"), ("--cache-ram", "2048"),
            ("--cache-disk", r"D:\llama-cache-disk"),
            ("--cache-disk-max-size", "1024"), ("--cache-disk-min-tokens", "512"),
            ("--moe-cache-cpu-share", "0.25"),
        ]
        for flag, val in expected:
            i = args.index(flag) if flag in args else -1
            check("命令拼装：%s %s" % (flag, val), i >= 0 and i + 1 < len(args) and args[i + 1] == val, args)
        check("命令拼装：--no-kv-unified-preempt", "--no-kv-unified-preempt" in args, args)
        i = args.index("--prompt-hints") if "--prompt-hints" in args else -1
        check("命令拼装：--prompt-hints off",
              i >= 0 and i + 1 < len(args) and args[i + 1] == "off", args)

        s_on = _base_cfg()
        s_on.update({"kv_unified_preempt": "on", "prompt_hints": "on", "act_type": "f32",
                     "cache_ram": -1, "cache_disk": "", "cache_disk_max_size": 0,
                     "cache_disk_min_tokens": 0})
        args = build_args(os.path.join(tmpdir, "demo.gguf"), "", s_on, tmpdir, launcher_exe=exe)
        check("开关取值：--kv-unified-preempt / --prompt-hints on / --act-type f32",
              "--kv-unified-preempt" in args and "--prompt-hints" in args
              and args[args.index("--prompt-hints") + 1] == "on"
              and args[args.index("--act-type") + 1] == "f32", args)
        check("cache_ram=-1 下发", args[args.index("--cache-ram") + 1] == "-1" if "--cache-ram" in args else False, args)
        check("磁盘目录为空时不发磁盘缓存子参数",
              "--cache-disk" not in args and "--cache-disk-max-size" not in args
              and "--cache-disk-min-tokens" not in args, args)

        s_zero = _base_cfg()
        s_zero.update({"cache_ram": 0, "cache_disk": r"D:\cache", "cache_disk_max_size": 100})
        args = build_args(os.path.join(tmpdir, "demo.gguf"), "", s_zero, tmpdir, launcher_exe=exe)
        check("cache_ram=0 明确下发关闭提示词缓存", args[args.index("--cache-ram") + 1] == "0"
              if "--cache-ram" in args else False, args)
        check("cache_ram=0 时不下发磁盘缓存，避免引擎冲突",
              "--cache-disk" not in args and "--cache-disk-max-size" not in args, args)

        s_max0 = _base_cfg()
        s_max0.update({"cache_disk": r"D:\cache", "cache_disk_max_size": 0, "cache_disk_min_tokens": 0})
        args = build_args(os.path.join(tmpdir, "demo.gguf"), "", s_max0, tmpdir, launcher_exe=exe)
        check("磁盘缓存上限 0 会下发，最小 token 0 不下发",
              "--cache-disk-max-size" in args and args[args.index("--cache-disk-max-size") + 1] == "0"
              and "--cache-disk-min-tokens" not in args, args)

        s_share = _base_cfg()
        s_share.update({"moe_mode": "n", "moe_layers": 2})
        args = build_args(os.path.join(tmpdir, "demo.gguf"), "", s_share, tmpdir, launcher_exe=exe)
        check("MoE CPU 占比为 0 时不下发", "--moe-cache-cpu-share" not in args, args)
        s_share["moe_cache_cpu_share"] = 1.5
        args = build_args(os.path.join(tmpdir, "demo.gguf"), "", s_share, tmpdir, launcher_exe=exe)
        check("MoE CPU 占比越界时不下发", "--moe-cache-cpu-share" not in args, args)

        s_def = _base_cfg()
        args = build_args(os.path.join(tmpdir, "demo.gguf"), "", s_def, tmpdir, launcher_exe=exe)
        check("默认配置不产生任何 v1.3.0 新参数",
              not any(f in args for f in ("--act-type", "--cache-ram", "--cache-disk",
                                          "--kv-unified-preempt", "--no-kv-unified-preempt",
                                          "--prompt-hints", "--moe-cache-cpu-share")), args)

        # 旧引擎保护：引擎参数表里没有新参数时不发
        old_flags = {"--moe-cache-mib", "--n-cpu-moe", "--jinja", "--metrics", "--cont-batching"}
        _set_engine_cache(exe, old_flags)
        args = build_args(os.path.join(tmpdir, "demo.gguf"), "", s, tmpdir, launcher_exe=exe)
        check("旧引擎自动忽略 v1.3.0 新参数（不会 invalid argument）",
              not any(f in args for f in ("--act-type", "--cache-ram", "--cache-disk",
                                          "--cache-disk-max-size", "--cache-disk-min-tokens",
                                          "--no-kv-unified-preempt", "--prompt-hints",
                                          "--moe-cache-cpu-share")), args)

        # 命令预览解释
        cmd = ("llama-server.exe -m a.gguf --act-type bf16 --cache-ram 2048 -cdisk D:\\cache "
               "--cache-disk-max-size 1024 --cache-disk-min-tokens 512 --kv-unified-preempt "
               "--no-kv-unified-preempt --prompt-hints off --moe-cache-cpu-share 0.25 "
               "--swa-checkpoints 8 -ctxcp 16")
        rows = explain_command(cmd)
        byflag = {}
        for fl, val, mean in rows:
            byflag.setdefault(fl, []).append((val, mean))
        for fl, val in (("--act-type", "bf16"), ("--cache-ram", "2048"), ("-cdisk", r"D:\cache"),
                        ("--cache-disk-max-size", "1024"), ("--cache-disk-min-tokens", "512"),
                        ("--kvr", None), ("--prompt-hints", "off"), ("--moe-cache-cpu-share", "0.25"),
                        ("--swa-checkpoints", "8"), ("-ctxcp", "16")):
            if fl == "--kvr":
                continue
            check("命令预览识别参数 %s" % fl,
                  fl in byflag and byflag[fl][0][0] == val and "未收录" not in byflag[fl][0][1],
                  byflag.get(fl))
        check("命令预览：--kv-unified-preempt 无值且有说明",
              byflag.get("--kv-unified-preempt", [("", "")])[0][0] == "" and
              "KV" in byflag.get("--kv-unified-preempt", [("", "")])[0][1], byflag.get("--kv-unified-preempt"))
        check("命令预览：--no-kv-unified-preempt 无值且有说明",
              byflag.get("--no-kv-unified-preempt", [("", "")])[0][0] == "" and
              "KV" in byflag.get("--no-kv-unified-preempt", [("", "")])[0][1],
              byflag.get("--no-kv-unified-preempt"))

        # 符号表/别名
        check("bat_static 收录 --act-type", bat_static._PARAM_FLAGS.get("--act-type") == "act_type")
        check("bat_static 收录 --cache-ram/-cram", bat_static._PARAM_FLAGS.get("--cache-ram") == "cache_ram"
              and bat_static._PARAM_FLAGS.get("-cram") == "cache_ram")
        check("bat_static 收录 --cache-disk/-cdisk", bat_static._PARAM_FLAGS.get("--cache-disk") == "cache_disk"
              and bat_static._PARAM_FLAGS.get("-cdisk") == "cache_disk")
        check("bat_static 收录 --swa-checkpoints/-ctxcp 别名",
              bat_static._PARAM_FLAGS.get("--swa-checkpoints") == "ctx_checkpoints"
              and bat_static._PARAM_FLAGS.get("-ctxcp") == "ctx_checkpoints")
        check("bat_static 收录 --kv-unified-preempt/--no-kv-unified-preempt",
              bat_static._FLAG_FLAGS.get("--kv-unified-preempt") == "kv_unified_preempt"
              and bat_static._FLAG_FLAGS.get("--no-kv-unified-preempt") == "no_kv_unified_preempt")
        check("bat_static 收录 --prompt-hints", bat_static._PARAM_FLAGS.get("--prompt-hints") == "prompt_hints")
        check("bat_static 收录 --moe-cache-cpu-share",
              bat_static._PARAM_FLAGS.get("--moe-cache-cpu-share") == "moe_cache_cpu_share")

        # 解析外部启动脚本
        script = (
            "@echo off\r\n"
            "llama-server.exe -m model.gguf --act-type bf16 --cache-ram 2048 -cdisk D:\\cache "
            "--cache-disk-max-size 1024 --cache-disk-min-tokens 512 "
            "--kv-unified-preempt --prompt-hints off --moe-cache-cpu-share 0.25 "
            "--swa-checkpoints 8 -ctxcp 16\r\n"
        )
        parsed = bat_static.parse_script(script)
        pdict = {}
        for _raw, name, val in parsed:
            if name:
                pdict.setdefault(name, []).append(val)
        check("脚本解析：--act-type bf16", pdict.get("act_type") == ["bf16"], pdict.get("act_type"))
        check("脚本解析：--cache-ram 2048", pdict.get("cache_ram") == ["2048"], pdict.get("cache_ram"))
        check("脚本解析：-cdisk 目录", pdict.get("cache_disk") == [r"D:\cache"], pdict.get("cache_disk"))
        check("脚本解析：磁盘缓存上限/最小 token",
              pdict.get("cache_disk_max_size") == ["1024"] and pdict.get("cache_disk_min_tokens") == ["512"],
              (pdict.get("cache_disk_max_size"), pdict.get("cache_disk_min_tokens")))
        check("脚本解析：--kv-unified-preempt 开关",
              pdict.get("kv_unified_preempt") == [""] and "kv_unified_preempt" in pdict,
              pdict.get("kv_unified_preempt"))
        check("脚本解析：--prompt-hints off", pdict.get("prompt_hints") == ["off"], pdict.get("prompt_hints"))
        check("脚本解析：--moe-cache-cpu-share 0.25",
              pdict.get("moe_cache_cpu_share") == ["0.25"], pdict.get("moe_cache_cpu_share"))
        check("脚本解析：--swa-checkpoints / -ctxcp 归一到 ctx_checkpoints",
              pdict.get("ctx_checkpoints") == ["8", "16"], pdict.get("ctx_checkpoints"))

        raw_flags = launch_advisor.iter_script_flags(script)
        engine_all = set(flags) | {f["flag"] for f in raw_flags}
        items = launch_advisor.check_param_names(raw_flags, engine_all)
        unknown_item = next((it for it in items if it[0] == "废弃/未知参数"), None)
        check("启动脚本参数名检查不把新参数判成未知",
              unknown_item is not None and unknown_item[1] == "ok", unknown_item)
        check("参数归一：-cram 与 --cache-ram 视为同一参数",
              launch_advisor.canon("-cram") == launch_advisor.canon("--cache-ram") == "cache_ram")
        check("参数归一：--swa-checkpoints 与 --ctx-checkpoints 视为同一参数",
              launch_advisor.canon("--swa-checkpoints") == launch_advisor.canon("--ctx-checkpoints") == "ctx_checkpoints")

        # 语言表覆盖动态 DESC / VALUE_HINT 文案
        dynamic_keys = list(DESC.values()) + list(VALUE_HINT.values())
        miss_all = {}
        for name in ["zh_tw", "en", "ja", "ko", "ru", "es", "fr"]:
            mod = __import__("src.locales." + name, fromlist=["STRINGS"])
            miss = [k for k in dynamic_keys if k not in mod.STRINGS]
            if miss:
                miss_all[name] = len(miss)
        check("7 张语言表覆盖全部参数说明与取值提示", not miss_all, miss_all)

        # Agent 系统初定义白名单
        cur = _base_cfg()
        patch = {"act_type": "bf16", "cache_ram": 1024, "cache_disk_max_size": 256,
                 "cache_disk_min_tokens": 512, "kv_unified_preempt": "off",
                 "prompt_hints": "off", "moe_cache_cpu_share": 0.5}
        res = agent_support.validate_upgrade_patch(patch, cur)
        check("Agent 配置补丁白名单接受 v1.3.0 新参数",
              len(res.get("applied", {})) == len(patch) and not res.get("rejected"), res)
        res_cd = agent_support.validate_upgrade_patch({"cache_disk": r"D:\x"}, cur)
        check("Agent 配置补丁不允许改磁盘缓存路径（冻结键）",
              not res_cd.get("applied") and res_cd.get("rejected"), res_cd)

        # 本机 llama-server 实际 --help 核对（不存在时跳过）
        real_exe = _real_server_exe()
        if real_exe:
            real_flags = launch_advisor.engine_flags(real_exe, refresh=True) or set()
            need = ["--act-type", "--cache-ram", "--cache-disk", "--cache-disk-max-size",
                    "--cache-disk-min-tokens", "--kv-unified-preempt", "--no-kv-unified-preempt",
                    "--prompt-hints", "--moe-cache-cpu-share", "--swa-checkpoints", "-ctxcp", "-cram", "-cdisk"]
            miss = [f for f in need if f.lower() not in real_flags]
            check("本机 llama-server --help 实际包含全部 v1.3.0 相关参数", not miss, miss)
        else:
            check("本机 llama-server 不存在，跳过实际 --help 核对（按逻辑通过）", True)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def run_gui_tests():
    from PyQt6.QtWidgets import QApplication
    from src.main_window import MainWindow
    from src.cmd_builder import build_args
    from src import launch_advisor as la

    app = QApplication.instance() or QApplication(sys.argv)
    w = MainWindow(ROOT)
    app.processEvents()
    try:
        check("主窗口标题显示 v0.8.2", "v0.8.2" in w.windowTitle(), w.windowTitle())
        names = ["combo_act_type", "combo_prompt_hints", "combo_kv_preempt",
                 "spin_cache_ram", "edit_cache_disk", "spin_cache_disk_max",
                 "spin_cache_disk_min", "spin_moe_cpu_share"]
        check("高级参数页 v1.3.0 控件齐全", all(hasattr(w, n) for n in names),
              [n for n in names if not hasattr(w, n)])
        check("激活类型下拉包含 默认/f32/bf16",
              [w.combo_act_type.itemData(i) for i in range(w.combo_act_type.count())] == ["", "f32", "bf16"])
        check("工具选择提示下拉包含 默认/on/off",
              [w.combo_prompt_hints.itemData(i) for i in range(w.combo_prompt_hints.count())] == ["", "on", "off"])
        check("统一KV抢占下拉包含 默认/on/off",
              [w.combo_kv_preempt.itemData(i) for i in range(w.combo_kv_preempt.count())] == ["", "on", "off"])
        check("磁盘缓存/缓存RAM 数值框边界正确",
              (w.spin_cache_ram.minimum(), w.spin_cache_ram.maximum()) == (-2, 1048576)
              and (w.spin_cache_disk_max.minimum(), w.spin_cache_disk_max.maximum()) == (-1, 1048576)
              and (w.spin_cache_disk_min.minimum(), w.spin_cache_disk_min.maximum()) == (0, 1048576))

        w.combo_act_type.setCurrentIndex(w.combo_act_type.findData("bf16"))
        w.combo_prompt_hints.setCurrentIndex(w.combo_prompt_hints.findData("off"))
        w.combo_kv_preempt.setCurrentIndex(w.combo_kv_preempt.findData("off"))
        w.spin_cache_ram.setValue(4096)
        w.edit_cache_disk.setText(r"D:\llama-disk-cache")
        w.spin_cache_disk_max.setValue(2048)
        w.spin_cache_disk_min.setValue(256)
        w.spin_moe_cpu_share.setValue(0.35)
        app.processEvents()
        cfg = w._gather_server_cfg()
        check("界面采集：新参数全部写入 server 配置",
              cfg.get("act_type") == "bf16" and cfg.get("prompt_hints") == "off"
              and cfg.get("kv_unified_preempt") == "off" and cfg.get("cache_ram") == 4096
              and cfg.get("cache_disk") == r"D:\llama-disk-cache"
              and cfg.get("cache_disk_max_size") == 2048 and cfg.get("cache_disk_min_tokens") == 256
              and abs(float(cfg.get("moe_cache_cpu_share", 0)) - 0.35) < 1e-6,
              {k: cfg.get(k) for k in ("act_type", "prompt_hints", "kv_unified_preempt", "cache_ram",
                                       "cache_disk", "cache_disk_max_size", "cache_disk_min_tokens",
                                       "moe_cache_cpu_share")})

        # 配置回填往返：把采集值写进 cfg.data["server"] 再 _apply_config
        saved = dict(w.cfg.data.get("server") or {})
        # 不落盘：仅在内存中模拟重新加载
        w.cfg.data["server"] = dict(saved)
        w.cfg.data["server"].update(cfg)
        # 清空控件后再回填
        w.combo_act_type.setCurrentIndex(0)
        w.combo_prompt_hints.setCurrentIndex(0)
        w.combo_kv_preempt.setCurrentIndex(0)
        w.spin_cache_ram.setValue(-2)
        w.edit_cache_disk.setText("")
        w.spin_cache_disk_max.setValue(-1)
        w.spin_cache_disk_min.setValue(0)
        w.spin_moe_cpu_share.setValue(0.0)
        w._apply_config()
        app.processEvents()
        check("配置回填：新参数恢复为保存值",
              w.combo_act_type.currentData() == "bf16" and w.combo_prompt_hints.currentData() == "off"
              and w.combo_kv_preempt.currentData() == "off" and w.spin_cache_ram.value() == 4096
              and w.edit_cache_disk.text() == r"D:\llama-disk-cache"
              and w.spin_cache_disk_max.value() == 2048 and w.spin_cache_disk_min.value() == 256
              and abs(w.spin_moe_cpu_share.value() - 0.35) < 1e-6,
              (w.combo_act_type.currentData(), w.combo_prompt_hints.currentData(),
               w.combo_kv_preempt.currentData(), w.spin_cache_ram.value(), w.edit_cache_disk.text(),
               w.spin_cache_disk_max.value(), w.spin_cache_disk_min.value(), w.spin_moe_cpu_share.value()))
        # 恢复旧配置，避免影响后续测试或残留
        w.cfg.data["server"] = saved
        w._apply_config()
        app.processEvents()
        check("恢复原配置后控件回到原状态",
              w.edit_cache_disk.text() == str(saved.get("cache_disk") or "")
              and w.spin_cache_ram.value() == int(saved.get("cache_ram", -2)))

        # 预览链路：把新控件值拼成实际参数
        flags = _help_flags()
        real_exe = _real_server_exe()
        exe = real_exe if real_exe else os.path.join(ROOT, "llama-server.exe")
        if os.path.isfile(exe):
            _set_engine_cache(exe, flags)
        w.combo_act_type.setCurrentIndex(w.combo_act_type.findData("bf16"))
        w.combo_prompt_hints.setCurrentIndex(w.combo_prompt_hints.findData("on"))
        w.combo_kv_preempt.setCurrentIndex(w.combo_kv_preempt.findData("on"))
        w.spin_cache_ram.setValue(1024)
        w.edit_cache_disk.setText(r"D:\llama-disk-cache")
        w.spin_cache_disk_max.setValue(512)
        w.spin_cache_disk_min.setValue(128)
        scfg = w._gather_server_cfg()
        args = build_args(r"H:\models\demo.gguf", "", scfg, ROOT, launcher_exe=exe)
        need = ["--act-type", "--cache-ram", "--cache-disk", "--cache-disk-max-size",
                "--cache-disk-min-tokens", "--kv-unified-preempt", "--prompt-hints"]
        check("界面到命令预览：新参数实际出现在命令行",
              all(f in args for f in need), [f for f in need if f not in args])
        # 恢复默认控件值（不落盘）
        w.cfg.data["server"] = saved
        w._apply_config()
        app.processEvents()
    finally:
        w.hide()
        w.deleteLater()
        app.processEvents()


def main():
    cfg_path = os.path.join(ROOT, "config.json")
    backup = ""
    if os.path.isfile(cfg_path):
        backup = cfg_path + ".test_v082.bak"
        shutil.copy2(cfg_path, backup)
    try:
        run_unit_tests()
        run_gui_tests()
    except Exception:
        traceback.print_exc()
        RESULTS.append(("未捕获异常", False, traceback.format_exc()[-200:]))
    finally:
        if backup and os.path.isfile(backup):
            shutil.copy2(backup, cfg_path)
            try:
                os.remove(backup)
            except OSError:
                pass
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print("\n=== v0.8.2 参数适配专项测试：%d/%d 通过 ===" % (passed, len(RESULTS)))
    sys.stdout.flush()
    os._exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
