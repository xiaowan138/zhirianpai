# -*- coding: utf-8 -*-
"""锁定提示条：悬浮窗被锁定（穿透）后浮出的小窗，自带「解锁」按钮

为什么要有它：锁定后悬浮窗点不到，托盘图标又可能被 Win11 收进溢出区，
只靠托盘和热键都不够直观。这个提示条是独立窗口，不受穿透影响，
点一下就解锁；12 秒没人理会自己消失。
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)


class LockToast(QWidget):
    unlock_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool |
                            Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedWidth(360)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(10)

        self.lb_title = QLabel("悬浮窗已锁定，点不到了")
        f = QFont()
        f.setPixelSize(17)
        f.setBold(True)
        self.lb_title.setFont(f)
        self.lb_title.setStyleSheet("color:#ffffff;background:transparent;")
        lay.addWidget(self.lb_title)

        self.lb_hint = QLabel("")
        self.lb_hint.setWordWrap(True)
        self.lb_hint.setStyleSheet(
            "color:rgba(255,255,255,0.78);background:transparent;font-size:13px;")
        lay.addWidget(self.lb_hint)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.btn_unlock = QPushButton("立即解锁")
        self.btn_unlock.setCursor(Qt.PointingHandCursor)
        self.btn_unlock.setMinimumSize(112, 40)
        self.btn_unlock.setStyleSheet("""
            QPushButton {
                background: rgba(96,148,255,0.92);
                color: #ffffff; border: none; border-radius: 8px;
                font-size: 14px; font-weight: 600; padding: 6px 16px;
            }
            QPushButton:pressed { background: rgba(70,120,225,0.95); }
        """)
        self.btn_unlock.clicked.connect(self._on_unlock)
        row.addWidget(self.btn_unlock)
        lay.addLayout(row)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.close)

    # ---------------------------------------------------------------- 行为
    def show_for(self, hint: str = "按 Ctrl+Alt+L、单击托盘图标，或点下面的按钮") -> None:
        self.lb_hint.setText(
            f"{hint}即可解锁。（本窗口 12 秒后自动关闭）")
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()
        self._timer.start(12_000)

    def _place(self) -> None:
        """贴着屏幕右下角放，避开任务栏"""
        scr = QApplication.primaryScreen()
        if scr is None:
            return
        geo = scr.availableGeometry()
        x = geo.right() - self.width() - 28
        y = geo.bottom() - self.height() - 28
        self.move(max(geo.left() + 8, x), max(geo.top() + 8, y))

    def _on_unlock(self) -> None:
        self.unlock_requested.emit()
        self.close()

    # ---------------------------------------------------------------- 绘制
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(24, 32, 52, 238))
        p.setPen(QPen(QColor(255, 255, 255, 46), 1))
        p.drawRoundedRect(r, 14, 14)
        p.end()