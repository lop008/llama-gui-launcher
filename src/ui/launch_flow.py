# -*- coding: utf-8 -*-
"""启动/停止服务、健康检查与退出回调、局域网与 HTTPS、端口占用与残留进程检测。"""

import os
import webbrowser

from PyQt6.QtWidgets import QCheckBox, QFileDialog, QMessageBox, QTreeWidgetItem
from ..bat_validator import ValidateBatDialog
from ..cmd_builder import build_args, build_command
from ..cmd_explainer import explain_command
from ..i18n import t
from ..launch_advisor import (memory_budget, model_profile, probe_vram_free_mb,
                              suggest_ubatch)
from ..net_utils import default_cert_paths, ensure_self_signed_cert, local_ipv4
from ..server import find_llama_server_processes, kill_all_llama_server, port_in_use


CREATE_NO_WINDOW = 0x08000000


class LaunchFlowMixin:
    # ------------------------------------------------------------- 预览

    def update_preview(self):
        if self._loading:
            return
        model = self.combo_model.currentData()
        if not model:
            self.preview_view.setPlainText(t('请选择模型'))
            self._fill_preview_tree("")
            return
        llama_dir = self.edit_dir.text().strip()
        s = self._gather_server_cfg()
        try:
            args = build_args(model, self.combo_mmproj.currentData(), s, llama_dir,
                              launcher_exe=self._launcher_exe())
            cmd = build_command(args)
            self.preview_view.setPlainText(cmd)
            self._fill_preview_tree(cmd)
        except Exception as e:
            self.preview_view.setPlainText(t('生成命令失败: {0}').format(e))
            self._fill_preview_tree("")

    def _fill_preview_tree(self, cmd):
        """「命令预览」上半部：左列原样参数、右列中文作用。

        拆解只是解释，绝不影响下方完整命令：真出问题就把这一栏清空，
        用户仍能看到并复制真实命令行。
        """
        tree = getattr(self, "preview_tree", None)
        if tree is None:
            return
        tree.setUpdatesEnabled(False)        # 逐行插入时避免整棵树反复重绘
        try:
            tree.clear()
            for flag, value, meaning in explain_command(cmd):
                it = QTreeWidgetItem()
                it.setText(0, (flag + "  " + value).strip())
                it.setText(1, meaning)
                if flag:
                    it.setFont(0, self._preview_mono)
                if value:
                    it.setToolTip(0, value)  # 长路径在列宽不够时靠悬停看全
                tree.addTopLevelItem(it)
        except Exception:
            tree.clear()
        finally:
            tree.setUpdatesEnabled(True)
    # ------------------------------------------------------------- 服务

    def start_server(self):
        model = self.combo_model.currentData()
        if not model:
            QMessageBox.information(self, t('提示'), t('请先选择模型'))
            return
        llama_dir = self.edit_dir.text().strip()
        launcher_exe = self._launcher_exe()
        if not os.path.isfile(launcher_exe):
            QMessageBox.warning(self, t('提示'),
                                t('未找到启动器可执行文件（llama-server.exe）。\n请检查模型目录，或在「启动器文件」中用文件选择器指定。'))
            return
        host = self.edit_host.text().strip() or "127.0.0.1"
        port = self.spin_port.value()
        if port_in_use(host, port):
            free = self._find_free_port(host, port) if self.check_port_hint.isChecked() else None
            if free:
                ret = QMessageBox.question(
                    self, t('端口占用'),
                    t('端口 {0} 已被占用，可能已有服务在运行。\n是否改用可用端口 {1}？\n\n选择「No」= 不更换端口，仍按原端口尝试启动。').format(port, free),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if ret == QMessageBox.StandardButton.Yes:
                    self.spin_port.setValue(free)
                    port = free
            else:
                ret = QMessageBox.question(
                    self, t('端口占用'), t('端口 {0} 已被占用，可能已有服务在运行。\n仍然尝试启动？').format(port),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if ret != QMessageBox.StandardButton.Yes:
                    return

        self.save_config()
        s = self._gather_server_cfg()
        try:
            use_ssl = self._resolve_ssl(s)
        except Exception as e:
            QMessageBox.critical(self, t('HTTPS 证书生成失败'), str(e))
            return
        mmproj_path = self.combo_mmproj.currentData()
        mm = self._mmproj_mismatch(model, mmproj_path)
        if mm:
            ret = QMessageBox.warning(
                self, t('视觉模型不匹配'),
                t('主模型与视觉模型的嵌入维度不一致：主模型 {0} vs 视觉模型 {1}。\nllama.cpp 会因此加载失败（error: mismatch between text model and mmproj）。\n\n建议：切换一个配套的视觉模型，或选择「（不使用）」以纯文本模式运行。\n\n仍要尝试启动吗？').format(mm[0], mm[1]),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ret != QMessageBox.StandardButton.Yes:
                return
        # 启动前显存预算（v0.6.5）：超了就摆数字 + 给一键下调，绝不静默改设置。
        # 必须排在 build_args 之前：用户选「按建议改微批」时要让新值进命令行。
        if not self._prelaunch_vram_check(model, s):
            return
        s = self._gather_server_cfg()
        try:
            args = build_args(model, mmproj_path, s, llama_dir, launcher_exe=self._launcher_exe())
        except Exception as e:
            QMessageBox.critical(self, t('错误'), t('构建命令失败: {0}').format(e))
            return

        self._log_file(">>> " + build_command(args))
        ok = self.server.start(args, llama_dir, host, port,
                               scheme="https" if use_ssl else "http",
                               verify=not use_ssl)
        if ok:
            self._set_running_state(True)
            self.monitor.set_server(self.server.proc, self.server.url,
                                    os.path.basename(model), verify=not use_ssl)
            # 统计：一次启动计为一次「打开」（功能 9）
            self._running_model_name = os.path.basename(model)
            self._usage_pending = 0.0
            try:
                self._stats().record_open(self._running_model_name)
            except Exception:
                pass
            self.statusBar().showMessage(t('服务启动中…'), 0)

    def _prelaunch_vram_check(self, model, s):
        """启动前显存预算：估算超了就摆数字并给一键下调，**不静默改**用户设置。

        「批处理激活缓冲」这一项按 llama-server 实测公式算（`launch_advisor.attn_scratch_gib`：
        微批 × 上下文 × KV 头，与权重无关），因为这才是「小模型 + 大微批 + 长上下文」
        启动即 `buffer allocation failed` 的原因；驱动、显存碎片、别的程序仍会影响结果，
        所以文案一律写「估算」，并保留「仍然启动」。
        """
        try:
            prof = model_profile(model)
        except Exception:
            return True
        if not prof.get("exists"):
            return True
        if os.environ.get("LLAMA_LAUNCHER_NO_VRAM_CHECK"):
            return True                 # 自动化测试用：测试机显存被别的进程占着，弹窗会卡住
        free_mb = probe_vram_free_mb()
        if free_mb <= 0:
            return True                     # 取不到显存就不吓人，交给体检页
        ctx = int(s.get("ctx") or 0)
        batch = int(s.get("batch") or 0)
        ub = int(s.get("ubatch") or 512)
        slots = max(1, int(s.get("slots") or 1))
        kv_type = str(s.get("kv_cache_k") or "f16")
        fa = str(s.get("flash_attn") or "auto")
        try:
            budget = memory_budget(prof, ctx, batch=batch, ubatch=ub, slots=slots,
                                   kv_type=kv_type, fa=fa)
        except Exception:
            return True
        free_gib = free_mb / 1024.0
        limit = free_gib * 0.97             # 留 3% 给驱动与碎片
        if budget["total"] <= limit:
            return True
        try:
            good_ub, fit = suggest_ubatch(prof, ctx, batch=batch, slots=slots,
                                          kv_type=kv_type, fa=fa, vram_gib=limit)
        except Exception:
            good_ub, fit = None, budget

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(t('显存预算不足'))
        body = t('按当前设置估算需要 {0:.1f} GiB（权重 {1:.1f} + KV {2:.1f} + 批处理 {3:.1f}），'
                 '当前可用显存 {4:.1f} GiB。\n\n'
                 '「批处理」那块由「微批 -ub {5} × 上下文 {6}」决定，与模型大小无关；'
                 '关掉闪存注意力（-fa off）时它要整个物化，几千 token 就够上 GB。').format(
                     budget["total"], budget["weights"], budget["kv"], budget["compute"],
                     free_gib, budget["ubatch"], ctx)
        if good_ub:
            body += t('\n\n建议把微批 -ub 从 {0} 降到 {1}（估算降到 {2:.1f} GiB）。').format(
                ub, good_ub, fit["total"])
        else:
            body += t('\n\n把微批降到 64 仍装不下（估算 {0:.1f} GiB）：'
                      '还要降低上下文 -c、打开 -fa on，或把 -ngl 调小。').format(fit["total"])
        box.setText(body)
        box.setInformativeText(t('这是估算，不是保证：驱动、显存碎片、其它程序都会影响实际结果。'))
        b_fix = None
        if good_ub and int(good_ub) != int(ub):
            b_fix = box.addButton(t('按建议改微批并启动'),
                                  QMessageBox.ButtonRole.AcceptRole)
        b_go = box.addButton(t('仍然启动'), QMessageBox.ButtonRole.DestructiveRole)
        b_cancel = box.addButton(t('取消'), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(b_cancel)
        box.exec()
        clicked = box.clickedButton()
        if b_fix is not None and clicked == b_fix:
            self.spin_ub.setValue(int(good_ub))
            self.save_config()
            self._status_tip(t('已把微批 -ub 调为 {0}').format(good_ub), 5000)
            return True
        if clicked == b_go:
            self._status_tip(t('显存估算超出可用显存，按原设置启动'), 6000)
            return True
        return False

    def stop_server(self):
        self.server.stop()
        self.monitor.set_server(None)
        self._set_running_state(False)
        self._flush_usage()

    def _set_running_state(self, running):
        self.btn_start.setEnabled(not running)
        self.act_start.setEnabled(not running)
        self.btn_stop.setEnabled(running)
        self.act_stop.setEnabled(running)
        self.btn_web.setEnabled(running)
        if hasattr(self, "badge_service"):
            self.badge_service.set_status(
                t('服务运行中') if running else t('服务未运行'),
                "ok" if running else "neutral")
        self._set_tray_menu_state()
        self._sync_pill_running()
        if hasattr(self, "_sync_agent_running"):
            self._sync_agent_running(running)

    def _on_server_state(self, msg):
        self.statusBar().showMessage(msg, 0)
        self._log_file(msg)

    def _on_healthy(self, url):
        self._set_running_state(True)
        self._log_file(t('服务已就绪: {0}').format(url))
        self.monitor.fetch_model_now()
        if self.check_browser.isChecked():
            webbrowser.open(url)
        self.statusBar().showMessage(t('服务已就绪: {0}').format(url), 0)

    def _on_exited(self, code):
        self._set_running_state(False)
        self.monitor.set_server(None)
        self._flush_usage()
        if not self.server.manual_stop and code != 0:
            self.statusBar().showMessage(t('服务已退出（退出码 {0}）').format(code), 0)

    def open_web(self):
        scheme = "https" if self.check_ssl.isChecked() else "http"
        url = f"{scheme}://{self.edit_host.text().strip() or '127.0.0.1'}:{self.spin_port.value()}"
        webbrowser.open(url)

    def open_api(self):
        scheme = "https" if self.check_ssl.isChecked() else "http"
        url = f"{scheme}://{self.edit_host.text().strip() or '127.0.0.1'}:{self.spin_port.value()}/v1/models"
        webbrowser.open(url)

    def open_model_dir(self):
        d = self.edit_dir.text().strip()
        if os.path.isdir(d):
            os.startfile(d)  # noqa: S606
        else:
            QMessageBox.information(self, t('提示'), t('模型目录无效'))

    def open_bat_validator(self):
        """v0.8.0: AI 分析启动文件——先选启动文件，隐藏主窗体运行自主分析 + AI 分析，再打开报告。"""
        if not getattr(self.server, "running", False):
            QMessageBox.information(self, t('提示'), t('请先启动服务，再校验启动文件（AI 分析需要本机模型）。'))
            return
        if getattr(self, "_task_running", False):
            return
        start_dir = self.edit_dir.text().strip() if os.path.isdir(self.edit_dir.text().strip()) else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, t('选择启动文件'), start_dir,
            t('启动脚本 (*.bat *.cmd *.ps1 *.sh);;所有文件 (*.*)'))
        if not path:
            return
        self._run_agent_validation(path)
    # ------------------------------------------------- 局域网共享 / HTTPS

    def _ssl_paths(self):
        """返回自签名证书的 (私钥, 证书) 路径（数据目录 certs/，非英文路径自动回退）。"""
        return default_cert_paths(self.cfg.data_dir())

    def _on_lan_toggled(self, checked):
        """勾选「局域网共享」→ host 填 0.0.0.0；取消 → 回 127.0.0.1。"""
        if not self._loading:
            host = self.edit_host.text().strip().lower()
            if checked and host in ("", "127.0.0.1", "localhost", "::1"):
                self.edit_host.setText("0.0.0.0")
            elif not checked and host in ("0.0.0.0", "::"):
                self.edit_host.setText("127.0.0.1")
        self._update_local_ip_label()

    def _on_ssl_toggled(self, _checked):
        self._update_local_ip_label()

    def _on_host_edited(self, _text):
        """手动改监听地址时反向同步「局域网共享」勾选状态。"""
        if not self._loading:
            is_lan = self.edit_host.text().strip() in ("0.0.0.0", "::")
            if self.check_lan.isChecked() != is_lan:
                self.check_lan.blockSignals(True)
                self.check_lan.setChecked(is_lan)
                self.check_lan.blockSignals(False)
        self._update_local_ip_label()

    def _update_local_ip_label(self):
        if not hasattr(self, "label_local_ip"):
            return
        ip = local_ipv4()
        scheme = "https" if self.check_ssl.isChecked() else "http"
        port = self.spin_port.value()
        if self.check_lan.isChecked():
            self.label_local_ip.setText(t('局域网访问：{0}://{1}:{2}').format(scheme, ip, port))
        else:
            self.label_local_ip.setText(t('本机 IP：{0}').format(ip))

    def _resolve_ssl(self, s):
        """按配置确保 HTTPS 证书存在并写回 ssl_key_file/ssl_cert_file。

        成功返回 True（scheme 用 https）；未启用 HTTPS 返回 False；
        生成失败抛出 RuntimeError 由调用方提示。"""
        if not s.get("ssl_enabled"):
            s["ssl_key_file"] = ""
            s["ssl_cert_file"] = ""
            return False
        key_path, cert_path = self._ssl_paths()
        ensure_self_signed_cert(key_path, cert_path)
        s["ssl_key_file"] = key_path
        s["ssl_cert_file"] = cert_path
        return True
    # ---------------------------------------------------------- 残留检测

    def _find_free_port(self, host, start, limit=50):
        """从 start+1 起找一个可用端口；找不到返回 None。"""
        for p in range(int(start) + 1, int(start) + 1 + int(limit)):
            if p > 65535:
                break
            if not port_in_use(host, p):
                return p
        return None

    def _suggest_free_port(self, host, port):
        """端口被占用时建议一个可用端口，确认后更新主界面端口号。"""
        free = self._find_free_port(host, port)
        if not free:
            self.statusBar().showMessage(t('端口 {0} 被占用，且未找到可用端口').format(port), 6000)
            return
        ret = QMessageBox.question(
            self, t('端口被占用'),
            t('端口 {0} 已被占用，可能已有服务在运行。\n是否改用可用端口 {1}？').format(port, free),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if ret == QMessageBox.StandardButton.Yes:
            self.spin_port.setValue(free)
            self.save_config()
            self._log_file(t('[端口] {0} 被占用，已改用 {1}').format(port, free))
            self.statusBar().showMessage(t('已改用端口 {0}').format(free), 5000)

    def _arm_residual_check(self, _version=""):
        """版本探测结束后延后 600ms 再查残留。

        延后是因为探测进程本身就叫 llama-server.exe；用挂在窗口上的定时器
        而不是 QTimer.singleShot：后者不受窗口生命周期约束，关窗后仍会触发。
        """
        if getattr(self, "_closing", False):
            return
        self._residual_timer.start(600)

    def _check_residual(self):
        if getattr(self, "_closing", False):
            return
        if self.server.running:
            return
        if not self.check_residual.isChecked():
            return
        # 排除本程序自己发起的探测进程（--version / --list-devices）：
        # 否则每次启动都会把版本检测进程误判为「上次残留」。
        exclude = set()
        worker = getattr(self, "_llama_ver_worker", None)
        pid = getattr(worker, "probe_pid", None)
        if pid:
            exclude.add(pid)
        gpu_pid = getattr(self, "_gpu_probe_pid", None)
        if gpu_pid:
            exclude.add(gpu_pid)
        procs = find_llama_server_processes(exclude_pids=exclude)
        host = self.edit_host.text().strip() or "127.0.0.1"
        port = self.spin_port.value()
        if procs:
            box = QMessageBox(self)
            box.setWindowTitle(t('检测到残留进程'))
            box.setIcon(QMessageBox.Icon.Question)
            box.setText(
                t('检测到 {0} 个可能残留的 llama-server 进程\n（上次未正常退出，可能仍在占用显存/内存）。\n是否强制结束它们？').format(len(procs)))
            box.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            cb = QCheckBox(t('不再提示（可在「高级参数」中重新开启）'))
            box.setCheckBox(cb)
            ret = box.exec()
            if cb.isChecked():
                self.cfg.data["check_residual"] = False
                self._loading = True
                self.check_residual.setChecked(False)
                self._loading = False
                self.cfg.save()
            if ret == QMessageBox.StandardButton.Yes:
                kill_all_llama_server()
                self._log_file(t('已强制清理残留的 llama-server 进程'))
                self.statusBar().showMessage(t('已清理残留进程，显存已释放'), 4000)
        # 端口占用 → 建议更换端口（与残留进程分开处理）
        if self.check_port_hint.isChecked() and port_in_use(host, port):
            self._suggest_free_port(host, port)
