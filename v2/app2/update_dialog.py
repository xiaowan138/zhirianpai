# -*- coding: utf-8 -*-
"""更新对话框：显示新版本信息、下载进度、一键更新并重启

设计上不弹一堆确认：查到新版就列出版本号和更新说明，用户点一次
「下载并更新」就走完 —— 下载 → 校验 → 退出 → 替换 → 自动重启。
界面刻意保持深蓝玻璃 + 细描边，不用大图标/彩色渐变。
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Dict

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QProgressBar,
                               QPushButton, QTextEdit, QVBoxLayout)

from . import __version__
from . import update as upd

QSS = """
QDialog { background: #161d30; }
QLabel { color: #eef2ff; font-size: 14px; background: transparent; }
QLabel#h1 { font-size: 20px; font-weight: 700; }
QLabel#hint { color: #9aa6c8; font-size: 13px; }
QLabel#ver { color: #7fb0ff; font-size: 15px; font-weight: 600; }
QTextEdit {
    background: rgba(255,255,255,0.05);
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 10px; padding: 9px 12px;
    color: #cfd8ee; font-size: 13px;
}
QProgressBar {
    background: rgba(255,255,255,0.07);
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 7px; height: 14px; text-align: center;
    color: #eef2ff; font-size: 12px;
}
QProgressBar::chunk { background: #4f8cff; border-radius: 6px; }
QPushButton {
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 9px; padding: 9px 18px;
    color: #eef2ff; font-size: 14px; min-height: 32px;
}
QPushButton:hover { background: rgba(255,255,255,0.15); }
QPushButton#primary { background: #4f8cff; border-color: #4f8cff; font-weight: 600; }
QPushButton:disabled { color: #6b7794; }
"""


def human_size(n: int) -> str:
    if n <= 0:
        return "未知大小"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TB"


class UpdateDialog(QDialog):
    """查到新版后展示；点「下载并更新」直接走完整流程"""

    progress = Signal(int, int)     # 已下载, 总大小（跨线程用信号）
    downloaded = Signal(bool, str)  # 成功与否, 路径或错误信息
    source_changed = Signal(str)

    def __init__(self, info: Dict, parent=None, *, mirrors=True) -> None:
        super().__init__(parent)
        self.mirrors = mirrors
        self.info = info
        self.setWindowTitle("发现新版本")
        self.setStyleSheet(QSS)
        self.setModal(True)
        self.setMinimumWidth(520)
        self._cancel = threading.Event()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 22)
        lay.setSpacing(10)

        t = QLabel("有新版本可以用")
        t.setObjectName("h1")
        lay.addWidget(t)

        v = QLabel(f"{__version__}  →  {info.get('version', '?')}")
        v.setObjectName("ver")
        lay.addWidget(v)

        note = QTextEdit()
        note.setReadOnly(True)
        note.setMinimumHeight(150)
        body = str(info.get("notes") or "").strip()
        note.setPlainText(body or "这次更新没有写说明，主要是细节改进。")
        lay.addWidget(note, 1)

        self.lb_state = QLabel("")
        self.lb_state.setObjectName("hint")
        self.lb_state.setWordWrap(True)
        lay.addWidget(self.lb_state)
        self.route = QLabel("")
        self.route.setObjectName("hint")
        self.route.hide()
        self.source_changed.connect(self.route.setText)
        lay.addWidget(self.route)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setVisible(False)
        lay.addWidget(self.bar)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.btn_open = QPushButton("打开发布页")
        self.btn_open.clicked.connect(self._open_page)
        row.addWidget(self.btn_open)
        row.addStretch(1)
        self.btn_later = QPushButton("以后再说")
        self.btn_later.clicked.connect(self.reject)
        row.addWidget(self.btn_later)
        self.btn_go = QPushButton("下载并更新")
        self.btn_go.setObjectName("primary")
        self.btn_go.clicked.connect(self._start)
        row.addWidget(self.btn_go)
        lay.addLayout(row)

        self.progress.connect(self._on_progress)
        self.downloaded.connect(self._on_done)
        self._center()

    # ------------------------------------------------------------ 动作
    def _open_page(self):
        import webbrowser
        try:
            webbrowser.open(str(self.info.get("url") or
                                f"https://github.com/{upd.REPO}/releases"))
        except Exception:
            self.lb_state.setText(str(self.info.get("url") or ""))

    def _start(self) -> None:
        asset = upd.pick_asset(self.info)
        if asset is None:
            self.lb_state.setText(
                "这个版本没有可直接下载的安装包，请点「打开发布页」手动下载。")
            self.btn_go.setEnabled(False)
            return

        if not getattr(sys, "frozen", False) or not upd.can_upgrade(Path(sys.executable)):
            self.lb_state.setText("请在发布页下载新版安装包，或下载新版免安装版。")
            return
        if getattr(self, "_running", False):
            return
        self._cancel.clear()
        self._running = True
        self.btn_go.setEnabled(False)
        self.btn_later.setText("取消下载")
        self.bar.setValue(0)
        self.bar.setVisible(True)
        self.lb_state.setText("正在比较 GitHub 和镜像的响应时间…" if self.mirrors else "正在连接 GitHub…")
        self.route.clear()
        self.route.show()
        try:
            dest = upd.staging_dir() / asset["name"]
        except OSError as exc:
            self._on_done(False, f"无法创建下载目录：{exc}")
            return

        def work():
            try:
                ok, msg = upd.download(asset, dest, self.progress.emit, self._cancel,
                                       mirrors=self.mirrors, on_source=self.source_changed.emit)
            except Exception as exc:
                ok, msg = False, f"下载未完成：{exc}"
            if not ok:
                try:
                    dest.parent.rmdir()
                except OSError:
                    pass
            self.downloaded.emit(ok, str(dest) if ok else msg)

        threading.Thread(target=work, daemon=True).start()

    def reject(self) -> None:
        if getattr(self, "_running", False):
            self._cancel.set()
            self.lb_state.setText("正在取消…")
        else:
            super().reject()

    def _on_progress(self, got: int, total: int) -> None:
        if self._cancel.is_set():
            return
        self.bar.setValue(int(got * 100 / total))
        self.lb_state.setText(f"正在下载 {human_size(got)} / {human_size(total)}")

    def _on_done(self, ok: bool, msg: str) -> None:
        self._running = False
        self.btn_later.setText("稍后再说")
        if not ok:
            self.lb_state.setText(msg)
            self.btn_go.setEnabled(True)
            self.bar.setVisible(False)
            return
        installer = Path(msg)
        if self._cancel.is_set():
            self._remove_download(installer)
            self.lb_state.setText("已取消下载。")
            self.btn_go.setEnabled(True)
            self.bar.hide()
            return
        try:
            upd.launch_installer(installer)
        except OSError as exc:
            self._remove_download(installer)
            self.lb_state.setText(f"无法启动更新安装程序：{exc}")
            self.btn_go.setEnabled(True)
            return
        self.accept()
        QApplication.instance().exit(0)

    @staticmethod
    def _remove_download(installer: Path) -> None:
        try:
            installer.unlink(missing_ok=True)
            installer.parent.rmdir()
        except OSError:
            pass

    def _center(self):
        scr = self.screen()
        if scr is None:
            return
        g = scr.availableGeometry()
        self.adjustSize()
        self.move(g.center() - self.rect().center())


class ReleaseCheck(QObject):
    finished = Signal(bool, object)

    def __init__(self, parent, done):
        super().__init__(parent)
        self._done = done
        self.finished.connect(self._deliver)
        threading.Thread(target=self._check, daemon=True).start()

    def _check(self):
        try:
            has_new, info = upd.check(__version__)
        except (OSError, ValueError, TypeError, KeyError):
            has_new, info = False, None
        self.finished.emit(has_new, info)

    def _deliver(self, has_new, info):
        self.deleteLater()
        self._done(has_new, info)
