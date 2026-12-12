# -*- coding: utf-8 -*-
"""3x3 手势密码：设置与输入

手绘感画法，不用彩色光球那种 AI 风：
- 圆点只有描边，连线是手抖的细线（不是发光粗线）
- 命中时圆点填实，线段末端留一点点笔锋
- 错误时整体轻晃 + 短线变红，不弹大红叉
"""
from __future__ import annotations

import random
from typing import List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

BG = QColor("#161d30")
DOT_LINE = QColor(255, 255, 255, 60)
DOT_ON = QColor("#e0705a")
PATH_LINE = QColor(240, 226, 210, 210)
ERR_LINE = QColor("#e2705a")
TEXT = QColor("#eef2ff")
SUB = QColor("#9aa6c8")

DIALOG_QSS = """
QDialog { background: #161d30; }
QLabel { color: #eef2ff; font-size: 15px; }
QLabel#hint { color: #9aa6c8; font-size: 13px; }
QLabel#err { color: #ff9aa8; font-size: 13px; }
QPushButton {
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 9px; padding: 8px 18px;
    color: #eef2ff; font-size: 14px; min-height: 32px;
}
QPushButton#primary { background: #4f8cff; border-color: #4f8cff; font-weight: 600; }
"""


class GesturePad(QWidget):
    """3x3 连点盘。完成一条连线后发 done(序列字符串)"""

    done = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(300, 300)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self._seq: List[int] = []
        self._pos = None            # 手指当前位置
        self._error = False
        self._rnd = random.Random(7)
        self._jitter = self._make_jitter()

    def _make_jitter(self):
        """每条线段预生成的抖动值，让线看起来是手画的"""
        return [self._rnd.uniform(-1.4, 1.4) for _ in range(64)]

    # ---------------------------------------------------------- 几何
    def _center(self, i: int) -> QPointF:
        col, row = i % 3, i // 3
        step = 84.0
        return QPointF(66 + col * step, 66 + row * step)

    def _hit(self, pos: QPointF) -> int:
        for i in range(9):
            c = self._center(i)
            if (pos - c).manhattanLength() < 1e9:
                dx, dy = abs(pos.x() - c.x()), abs(pos.y() - c.y())
                if dx * dx + dy * dy <= 30 * 30:
                    return i
        return -1

    # ---------------------------------------------------------- 交互
    def clear(self) -> None:
        self._seq = []
        self._pos = None
        self._error = False
        self.update()

    def set_error(self) -> None:
        self._error = True
        self.update()
        QTimer.singleShot(520, self.clear)

    def mousePressEvent(self, e):
        self._error = False
        self._seq = []
        p = e.position()
        i = self._hit(p)
        if i >= 0:
            self._seq.append(i)
        self._pos = p
        self.update()

    def mouseMoveEvent(self, e):
        if not (e.buttons() & Qt.LeftButton):
            return
        p = e.position()
        i = self._hit(p)
        if i >= 0 and i not in self._seq:
            self._seq.append(i)
        self._pos = p
        self.update()

    def mouseReleaseEvent(self, e):
        self._pos = None
        if len(self._seq) >= 4:
            self.done.emit(",".join(str(x) for x in self._seq))
        elif self._seq:
            self.set_error()
        else:
            self.update()

    # ---------------------------------------------------------- 绘制
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)

        base = ERR_LINE if self._error else DOT_LINE
        p.setBrush(Qt.NoBrush)

        # 圆点：纯描边
        for i in range(9):
            c = self._center(i)
            if i in self._seq:
                p.setPen(Qt.NoPen)
                p.setBrush(ERR_LINE if self._error else DOT_ON)
                p.drawEllipse(c, 11.5, 11.5)
            else:
                p.setPen(QPen(base, 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, 11.5, 11.5)

        # 连线：手抖细线
        if len(self._seq) >= 1:
            line_col = ERR_LINE if self._error else PATH_LINE
            p.setPen(QPen(line_col, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            pts = [self._center(i) for i in self._seq]
            if self._pos is not None and not self._error:
                pts.append(self._pos)
            path = QPainterPath(pts[0])
            for k, pt in enumerate(pts[1:], start=1):
                j = self._jitter[k % len(self._jitter)]
                path.quadTo((pts[k - 1].x() + pt.x()) / 2 + j,
                            (pts[k - 1].y() + pt.y()) / 2 - j, pt.x(), pt.y())
            p.drawPath(path)

        p.end()


class GestureSetDialog(QDialog):
    """设置手势：画两遍，一致才保存"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("设置手势密码")
        self.setStyleSheet(DIALOG_QSS)
        self.setModal(True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setFixedWidth(380)
        self.result_seq: Optional[str] = None
        self._first: Optional[str] = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)

        head = QLabel("设置手势密码")
        head.setStyleSheet("font-size: 18px; font-weight: 700;")
        lay.addWidget(head)

        self.lb_hint = QLabel("请至少连接 4 个点，画一遍你的手势")
        self.lb_hint.setObjectName("hint")
        self.lb_hint.setWordWrap(True)
        lay.addWidget(self.lb_hint)

        self.pad = GesturePad()
        self.pad.done.connect(self._on_done)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.pad)
        row.addStretch(1)
        lay.addLayout(row)

        self.lb_err = QLabel("")
        self.lb_err.setObjectName("err")
        self.lb_err.setWordWrap(True)
        lay.addWidget(self.lb_err)

        brow = QHBoxLayout()
        brow.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setMinimumHeight(42)
        cancel.clicked.connect(self.reject)
        brow.addWidget(cancel)
        lay.addLayout(brow)

        self._center()

    def _on_done(self, seq: str) -> None:
        if self._first is None:
            self._first = seq
            self.lb_hint.setText("请再画一遍确认")
            self.lb_err.setText("")
            self.pad.clear()
            return
        if seq != self._first:
            self.lb_err.setText("两次手势不一致，请重新设置")
            self._first = None
            self.lb_hint.setText("请至少连接 4 个点，画一遍你的手势")
            self.pad.set_error()
            return
        self.result_seq = seq
        self.accept()

    def _center(self):
        scr = self.screen()
        if scr is None:
            return
        g = scr.availableGeometry()
        self.adjustSize()
        self.move(g.center() - self.rect().center())


class GestureAskDialog(QDialog):
    """输入手势解锁"""

    def __init__(self, store, parent=None, hint: str = "") -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("手势密码")
        self.setStyleSheet(DIALOG_QSS)
        self.setModal(True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setFixedWidth(380)
        self.result_seq: Optional[str] = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)

        head = QLabel("画出手势解锁")
        head.setStyleSheet("font-size: 18px; font-weight: 700;")
        lay.addWidget(head)
        if hint:
            lb = QLabel(hint)
            lb.setObjectName("hint")
            lb.setWordWrap(True)
            lay.addWidget(lb)

        self.pad = GesturePad()
        self.pad.done.connect(self._on_done)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.pad)
        row.addStretch(1)
        lay.addLayout(row)

        self.lb_err = QLabel("")
        self.lb_err.setObjectName("err")
        self.lb_err.setWordWrap(True)
        lay.addWidget(self.lb_err)

        brow = QHBoxLayout()
        brow.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setMinimumHeight(42)
        cancel.clicked.connect(self.reject)
        brow.addWidget(cancel)
        lay.addLayout(brow)

        self._center()

    def _on_done(self, seq: str) -> None:
        if self.store.verify(seq):
            self.result_seq = seq
            self.accept()
        else:
            self.lb_err.setText("手势不正确，请重试")
            self.pad.set_error()

    def _center(self):
        scr = self.screen()
        if scr is None:
            return
        g = scr.availableGeometry()
        self.adjustSize()
        self.move(g.center() - self.rect().center())


# ---------------------------------------------------------------- 便捷入口
def set_gesture(parent, store) -> bool:
    dlg = GestureSetDialog(parent)
    if dlg.exec() != QDialog.Accepted or not dlg.result_seq:
        return False
    store.set_secret(dlg.result_seq, gesture=True)
    return True


def ask_gesture(parent, store, hint: str = "") -> Optional[str]:
    dlg = GestureAskDialog(store, parent, hint)
    if dlg.exec() != QDialog.Accepted:
        return None
    return dlg.result_seq