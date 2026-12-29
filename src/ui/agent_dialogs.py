# -*- coding: utf-8 -*-
"""v0.8.0 AI 对话、启动文件修改建议与一次性任务进度小窗。"""
import html
import os
import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QTextBrowser, QVBoxLayout,
    QWidget,
)

from ..i18n import t
from .. import agent_support


class _Worker(threading.Thread):
    """通用后台请求线程，结果通过回调回到 Qt 线程。"""

    def __init__(self, fn, callback):
        super().__init__(daemon=True)
        self._fn = fn
        self._callback = callback

    def run(self):
        try:
            res = self._fn()
        except Exception as exc:  # 线程内异常不能逃出去
            res = ("", t('后台任务出错：{0}').format(exc))
        if self._callback:
            try:
                self._callback(*res)
            except Exception:
                pass


class AgentChatDialog(QDialog):
    """主界面右上角「AI 对话」按键弹出的小窗：只聊天给建议，不直接改文件。"""

    reply_ready = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t('AI 对话'))
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(460, 560)
        self.setMinimumSize(400, 460)
        self._history = []
        self._display = []          # [(who, text, kind)]
        self._worker = None
        self._available = False
        self._busy = False
        self._pending = False

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        head = QHBoxLayout()
        self.label_status = QLabel(t('服务未运行：请先启动服务再对话'))
        self.label_status.setObjectName("Muted")
        self.label_status.setWordWrap(True)
        head.addWidget(self.label_status, 1)
        self.btn_handoff = QPushButton(t('启动文件修改建议…'))
        self.btn_handoff.setProperty("variant", "ghost")
        self.btn_handoff.setToolTip(t('打开启动文件修改建议窗口（只给建议，不改写文件）'))
        self.btn_handoff.clicked.connect(self._handoff_to_agent)
        head.addWidget(self.btn_handoff)
        self.btn_clear = QPushButton(t('清空'))
        self.btn_clear.setProperty("variant", "ghost")
        self.btn_clear.clicked.connect(self.clear_chat)
        head.addWidget(self.btn_clear)
        root.addLayout(head)

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)
        self.view.setPlaceholderText(t('在这里和本机模型对话；它了解当前启动器里的模型与参数。'))
        root.addWidget(self.view, 1)

        quick = QHBoxLayout()
        for text in (t('当前配置有什么风险？'), t('如何提高速度？')):
            b = QPushButton(text)
            b.setProperty("variant", "ghost")
            b.clicked.connect(lambda _=False, s=text: self._send(s))
            self._quick_buttons = getattr(self, "_quick_buttons", [])
            self._quick_buttons.append(b)
            quick.addWidget(b)
        root.addLayout(quick)

        row = QHBoxLayout()
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(t('输入问题，回车发送…'))
        self.edit.returnPressed.connect(self._on_send)
        row.addWidget(self.edit, 1)
        self.btn_send = QPushButton(t('发送'))
        self.btn_send.setProperty("variant", "primary")
        self.btn_send.clicked.connect(self._on_send)
        row.addWidget(self.btn_send)
        root.addLayout(row)

        self.reply_ready.connect(self._on_reply)
        self._set_available(False)

    def _set_available(self, ok, info=""):
        self._available = bool(ok)
        editable = self._available and not self._busy
        self.edit.setEnabled(editable)
        self.btn_send.setEnabled(editable)
        self.btn_clear.setEnabled(self._available or bool(self._display))
        self.btn_handoff.setEnabled(self._available)
        for b in getattr(self, "_quick_buttons", []):
            b.setEnabled(editable)
        if self._available:
            self.label_status.setText(t('已连接本机服务') + ((" · " + info) if info else ""))
            self.edit.setPlaceholderText(t('输入问题，回车发送…'))
        else:
            self.label_status.setText(t('服务未运行：请先启动服务再对话'))
            self.edit.setPlaceholderText(t('服务未运行，暂不可发送'))

    def set_endpoint(self, endpoint=None):
        """由主窗口在服务状态变化时调用。endpoint=(url, api_key, model_id) 或 None。"""
        if not endpoint:
            self._set_available(False)
            return
        model_id = endpoint[2] if len(endpoint) > 2 else ""
        self._set_available(True, model_id or endpoint[0])

    def _context_note(self):
        """把当前界面参数压缩成一条背景，供模型回答时有据可依。"""
        win = self.parent()
        if win is None:
            return ""
        try:
            s = win._gather_server_cfg()
            model = win.combo_model.currentData() or ""
            return t('当前模型: {0}；上下文: {1}；GPU层数: {2}；KV缓存: {3}/{4}；'
                     '并行槽: {5}；微批: {6}。').format(
                model, s.get("ctx"), s.get("ngl"), s.get("kv_cache_k"),
                s.get("kv_cache_v"), s.get("slots"), s.get("ubatch"))
        except Exception:
            return ""

    def clear_chat(self):
        self._history = []
        self._display = []
        self._pending = False
        self.view.clear()
        self._set_available(self._available)

    # ---------------------------------------------------------- 渲染：按角色分段
    def _render(self):
        if not self._display:
            self.view.clear()
            return
        blocks = []
        colors = {"user": "#79c0ff", "assistant": "#7ee787", "system": "#ff7b72",
                  "pending": "#d29922"}
        for who, text, kind in self._display:
            color = colors.get(kind, "#e6edf3")
            body = html.escape(str(text)).replace("\n", "<br/>")
            blocks.append(
                f"<p style='margin-top:0; margin-bottom:3px; color:{color};'>"
                f"<b>{html.escape(str(who))}</b></p>"
                f"<p style='margin-top:0; margin-bottom:14px; line-height:150%;'>"
                f"{body}</p>")
        self.view.setHtml("<div>" + "".join(blocks) + "</div>")
        self.view.moveCursor(QTextCursor.MoveOperation.End)
        self.view.ensureCursorVisible()

    def _append(self, who, text, kind="normal"):
        self._display.append((who, text, kind))
        self._render()

    def _drop_pending(self):
        if self._pending and self._display and self._display[-1][2] == "pending":
            self._display.pop()
        self._pending = False

    def _on_send(self):
        if not self._available or self._busy:
            return
        text = self.edit.text().strip()
        if not text:
            return
        self.edit.clear()
        self._send(text)

    def _send(self, text):
        text = str(text or "").strip()
        if not text or not self._available or self._busy:
            return
        ep = agent_support_endpoint(self.parent())
        if not ep:
            self._set_available(False)
            return
        self._append(t('你'), text, "user")
        self._history.append(("user", text))
        self._busy = True
        self._pending = True
        self._append(t('助手'), t('正在思考…'), "pending")
        self.edit.setEnabled(False)
        self.btn_send.setEnabled(False)
        self.btn_send.setText(t('思考中…'))
        self.btn_handoff.setEnabled(False)
        for b in getattr(self, "_quick_buttons", []):
            b.setEnabled(False)
        msgs = agent_support.chat_messages(self._history[:-1], text, self._context_note())
        base_url, api_key, model_id = ep

        def work():
            return agent_support.request_chat(
                base_url, msgs, api_key=api_key, model_id=model_id,
                timeout=180, max_tokens=1024, temperature=0.5)

        def done(s, e):
            self.reply_ready.emit(s, e)

        self._worker = _Worker(work, done)
        self._worker.start()

    def _on_reply(self, text, err):
        self._busy = False
        self._drop_pending()
        self.btn_send.setText(t('发送'))
        if text:
            self._append(t('助手'), text, "assistant")
            self._history.append(("assistant", text))
        else:
            # 未回答的问题不留在上下文里，避免下一轮重复带入
            if self._history and self._history[-1][0] == "user":
                self._history.pop()
            self._append(t('系统'), t('请求失败：{0}').format(err), "system")
        self._set_available(self._available)

    def _handoff_to_agent(self):
        win = self.parent()
        fn = getattr(win, "_open_startup_suggestions", None)
        if callable(fn):
            fn()

    def closeEvent(self, event):
        # 点 X 只隐藏，不销毁：再次点主界面按钮可继续对话
        event.ignore()
        self.hide()
        cb = getattr(self, "on_hidden", None)
        if cb:
            try:
                cb()
            except Exception:
                pass


def agent_support_endpoint(win):
    """从主窗口拿本机服务端点 (url, api_key, model_id)，未运行返回 None。"""
    if win is None:
        return None
    try:
        from ..launch_advisor import local_endpoint
        return local_endpoint(win)
    except Exception:
        return None


class AgentFileSuggestDialog(QDialog):
    """启动文件修改建议（只读结果）。

    只读取用户选择的启动脚本并让本机模型给出修改建议，不提供新旧文件对比、
    勾选写入或备份功能；窗口内没有任何写盘入口。
    """

    suggest_ready = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t('启动文件修改建议'))
        self.resize(780, 560)
        self.setMinimumSize(680, 460)
        self._busy = False
        self._worker = None
        self._suggestion_text = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        intro = QLabel(t('选择启动脚本，由本机模型给出修改建议；只读展示，不会改写、备份或保存任何文件。'))
        intro.setWordWrap(True)
        intro.setObjectName("Muted")
        root.addWidget(intro)

        row = QHBoxLayout()
        row.addWidget(QLabel(t('启动文件')))
        self.edit_path = QLineEdit()
        self.edit_path.setPlaceholderText(t('选择启动脚本（.bat/.cmd/.ps1/.sh）…'))
        self.edit_path.editingFinished.connect(self._on_path_changed)
        row.addWidget(self.edit_path, 1)
        self.btn_browse = QPushButton(t('选择文件…'))
        self.btn_browse.clicked.connect(self._browse)
        row.addWidget(self.btn_browse)
        root.addLayout(row)

        act = QHBoxLayout()
        self.btn_generate = QPushButton(t('生成修改建议'))
        self.btn_generate.setProperty("variant", "primary")
        self.btn_generate.clicked.connect(self._generate)
        act.addWidget(self.btn_generate)
        self.label_status = QLabel(t('先选择启动文件，再生成修改建议。'))
        self.label_status.setWordWrap(True)
        self.label_status.setObjectName("Muted")
        act.addWidget(self.label_status, 1)
        root.addLayout(act)

        tip = QLabel(t('修改建议（只读）'))
        tip.setObjectName("Muted")
        root.addWidget(tip)
        self.view_suggest = QPlainTextEdit()
        self.view_suggest.setReadOnly(True)
        self.view_suggest.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.view_suggest.setPlaceholderText(t('生成后在这里查看修改建议（只读，不会改写文件）。'))
        root.addWidget(self.view_suggest, 1)

        foot = QHBoxLayout()
        self.btn_copy = QPushButton(t('复制建议'))
        self.btn_copy.setEnabled(False)
        self.btn_copy.clicked.connect(self._copy)
        foot.addWidget(self.btn_copy)
        foot.addStretch(1)
        self.btn_close = QPushButton(t('关闭'))
        self.btn_close.clicked.connect(self.accept)
        foot.addWidget(self.btn_close)
        root.addLayout(foot)

        self.suggest_ready.connect(self._on_suggestion)

    def _browse(self):
        win = self.parent()
        start = os.path.expanduser("~")
        try:
            d = str(win.edit_dir.text().strip()) if win is not None else ""
            if d and os.path.isdir(d):
                start = d
        except Exception:
            pass
        path, _ = QFileDialog.getOpenFileName(
            self, t('选择启动文件'), start,
            t('启动脚本 (*.bat *.cmd *.ps1 *.sh);;所有文件 (*.*)'))
        if path:
            self.edit_path.setText(path)
            self._on_path_changed()

    def _on_path_changed(self):
        self._suggestion_text = ""
        self.view_suggest.clear()
        self.btn_copy.setEnabled(False)
        path = self.edit_path.text().strip()
        if not path or not os.path.isfile(path):
            self.label_status.setText(t('先选择启动文件，再生成修改建议。'))
            return
        try:
            size = os.path.getsize(path)
            self.label_status.setText(t('已读取文件（{0} 字节），可生成修改建议。').format(size))
        except Exception as exc:
            self.label_status.setText(t('读取失败：{0}').format(exc))

    def _context_note(self):
        win = self.parent()
        if win is None:
            return ""
        try:
            s = win._gather_server_cfg()
            model = win.combo_model.currentData() or ""
            return t('本机服务：{0}:{1}；模型：{2}；上下文：{3}。').format(
                s.get("host"), s.get("port"), model, s.get("ctx"))
        except Exception:
            return ""

    def _set_busy(self, busy):
        self._busy = bool(busy)
        self.btn_generate.setEnabled(not busy)
        self.btn_browse.setEnabled(not busy)
        self.edit_path.setEnabled(not busy)
        self.btn_generate.setText(t('生成中…') if busy else t('生成修改建议'))
        self.btn_close.setEnabled(not busy)
        if busy:
            self.btn_copy.setEnabled(False)

    def _generate(self):
        if self._busy:
            return
        path = self.edit_path.text().strip()
        if not path or not os.path.isfile(path):
            QMessageBox.information(self, t('提示'), t('请先选择要分析的启动文件。'))
            return
        if os.path.getsize(path) > 200 * 1024:
            QMessageBox.information(self, t('提示'), t('文件超过 200 KB，不适合由小模型分析。'))
            return
        try:
            orig, _meta = agent_support.read_text_file(path)
        except Exception as exc:
            self.label_status.setText(t('读取失败：{0}').format(exc))
            return
        ep = agent_support_endpoint(self.parent())
        if not ep:
            self.label_status.setText(t('需要先启动服务：生成启动文件修改建议需要本机模型。'))
            return
        base_url, api_key, model_id = ep
        note = self._context_note()
        self._suggestion_text = ""
        self.view_suggest.clear()
        self.btn_copy.setEnabled(False)
        self._set_busy(True)
        self.label_status.setText(t('正在生成修改建议…'))

        def work():
            try:
                text, err = agent_support.request_chat(
                    base_url,
                    agent_support.startup_suggest_messages(path, orig, note),
                    api_key=api_key, model_id=model_id, timeout=180,
                    max_tokens=2048, temperature=0.2)
                if not err:
                    text = agent_support.strip_code_fence(text)
                self.suggest_ready.emit(text or "", err or "")
            except Exception as exc:
                self.suggest_ready.emit("", str(exc))

        self._worker = _Worker(work, lambda *_: None)
        self._worker.start()

    def _on_suggestion(self, text, err):
        self._set_busy(False)
        err = str(err or "")
        if err:
            self.label_status.setText(t('生成修改建议失败：{0}').format(err))
            return
        text = str(text or "").strip()
        if not text:
            self.label_status.setText(t('模型没有返回修改建议。'))
            return
        self._suggestion_text = text
        self.view_suggest.setPlainText(text)
        self.btn_copy.setEnabled(True)
        self.label_status.setText(t('启动文件修改建议生成完成。'))

    def _copy(self):
        text = self.view_suggest.toPlainText().strip()
        if not text:
            return
        try:
            QApplication.clipboard().setText(text)
            self.label_status.setText(t('已复制修改建议。'))
        except Exception:
            pass

    def closeEvent(self, event):
        if self._busy:
            event.ignore()
            return
        super().closeEvent(event)

    def reject(self):
        if self._busy:
            return
        super().reject()


class AgentProgressDialog(QDialog):
    """隐藏主窗体时使用的极简进度小窗：进度 + 已解决的问题列表。"""

    step_signal = pyqtSignal(str)
    done_signal = pyqtSignal(object)

    def __init__(self, parent=None, title="", initial=""):
        super().__init__(parent)
        self.setWindowTitle(title or t('正在处理'))
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedSize(540, 360)
        self._running = True
        self._result = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)
        self.label_title = QLabel(title or t('正在处理'))
        self.label_title.setStyleSheet("font-size: 15px; font-weight: bold;")
        root.addWidget(self.label_title)
        self.label_status = QLabel(initial or t('正在准备…'))
        self.label_status.setWordWrap(True)
        root.addWidget(self.label_status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)  # busy
        self.bar.setTextVisible(False)
        root.addWidget(self.bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(300)
        self.log.setPlaceholderText(t('进度与已解决的问题会显示在这里'))
        root.addWidget(self.log, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_close = QPushButton(t('关闭'))
        self.btn_close.setProperty("variant", "primary")
        self.btn_close.setEnabled(False)
        self.btn_close.clicked.connect(self.accept)
        row.addWidget(self.btn_close)
        root.addLayout(row)

        self.step_signal.connect(self._on_step)
        self.done_signal.connect(self._on_done)

    def emit_step(self, text):
        self.step_signal.emit(str(text))

    def _on_step(self, text):
        if text:
            self.label_status.setText(text)
            self.append_log(text)

    def append_log(self, text):
        self.log.appendPlainText(str(text))

    def finish(self, result, summary=""):
        self.done_signal.emit({"result": result, "summary": summary})

    def _on_done(self, payload):
        self._running = False
        self._result = payload.get("result")
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        self.btn_close.setEnabled(True)
        summary = payload.get("summary") or ""
        if summary:
            self.label_status.setText(summary)
            self.append_log("")
            self.append_log(summary)

    def closeEvent(self, event):
        if self._running:
            event.ignore()
            return
        super().closeEvent(event)

    def reject(self):
        # Esc 也不能在任务运行时把进度窗关掉，避免主窗体一直被隐藏
        if self._running:
            return
        super().reject()