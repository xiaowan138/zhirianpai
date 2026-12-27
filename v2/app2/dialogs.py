# -*- coding: utf-8 -*-
"""V2 对话框：小组编辑 / 密码 / 3x3 手势密码 / 解锁提示"""
from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .data import Store
from .theme import Skin
from .widgets import SketchButton, draw_icon


class SketchDialog(QDialog):
    """统一外观的对话框底座（手绘边框 + 纸面）"""

    def __init__(self, parent, skin: Skin, title: str = ""):
        super().__init__(parent)
        self.skin = skin
        self.title = title
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self._title_h = 46
        self._pad = 18
        self._drag: Optional[QPointF] = None

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -3)
        skin = self.skin
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 55))
        p.drawRoundedRect(rect.translated(0, 5), skin.radius, skin.radius)
        theme.paint_panel(p, rect, skin, 1.0)

        # 标题 + 关闭
        p.setFont(theme.font(skin.title_font, 13, True, skin.title_spacing))
        p.setPen(theme.color(skin.text))
        p.drawText(QRectF(self._pad, 10, self.width() - self._pad * 2 - 30, 28),
                   Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setPen(QPen(theme.color(skin.sub, 0.28), 1.0))
        p.drawLine(QPointF(self._pad, self._title_h), QPointF(self.width() - self._pad,
                                                              self._title_h))
        draw_icon(p, "close", QRectF(self.width() - self._pad - 22, 14, 18, 18),
                  theme.color(skin.icon, 0.8), 1.6)
        p.end()

    # 拖动
    def mousePressEvent(self, e):
        if e.position().y() < self._title_h:
            self._drag = e.globalPosition()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(self.pos() + (e.globalPosition() - self._drag).toPoint())
            self._drag = e.globalPosition()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if (e.position().y() < self._title_h
                and e.position().x() > self.width() - self._pad - 30):
            self.reject()
        self._drag = None
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(e)


# ------------------------------------------------------------------ 小组编辑

class GroupDialog(SketchDialog):
    def __init__(self, parent, skin: Skin, group: dict, target: str = "shared"):
        super().__init__(parent, skin, "编辑小组")
        from .admin2 import TextField, MultiField
        self._skin = skin
        self.target = target
        self.setFixedSize(440, 400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(self._pad, self._title_h + 12, self._pad, self._pad)
        lay.setSpacing(10)

        lb1 = QLabel("组名")
        lb1.setFont(theme.font("yahei", 10.5))
        lay.addWidget(lb1)
        self.ed_name = TextField(skin, group.get("name", ""), "第3组")
        lay.addWidget(self.ed_name)

        lb2 = QLabel("成员（用顿号、逗号或空格分隔）")
        lb2.setFont(theme.font("yahei", 10.5))
        lay.addWidget(lb2)
        self.ed_members = MultiField(skin, "张三\n李四\n王五")
        self.ed_members.setPlainText((group.get("members", "") or "").replace("、", "\n"))
        lay.addWidget(self.ed_members, 1)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch(1)
        b_cancel = SketchButton("取消", skin)
        b_cancel.clicked.connect(self.reject)
        b_ok = SketchButton("保存", skin, primary=True)
        b_ok.clicked.connect(self.accept)
        row.addWidget(b_cancel)
        row.addWidget(b_ok)
        lay.addLayout(row)

    def result_values(self) -> Tuple[str, str]:
        name = self.ed_name.text().strip()
        raw = self.ed_members.toPlainText()
        names = [x.strip() for ln in raw.split("\n") for x in
                 ln.replace("、", ",").replace("，", ",").replace(" ", ",").split(",") if x.strip()]
        return name, "、".join(names)


# ------------------------------------------------------------------ 手势密码

class GestureWidget(QWidget):
    """3x3 手势锁：至少 4 点，返回点序列字符串如 "0-1-2-5-8" """

    done = Signal(str)

    def __init__(self, skin: Skin, parent=None):
        super().__init__(parent)
        self.skin = skin
        self.setMinimumSize(240, 240)
        self._points: List[int] = []
        self._cur: Optional[QPointF] = None
        self._error = False

    def clear(self) -> None:
        self._points = []
        self._cur = None
        self._error = False
        self.update()

    def set_error(self) -> None:
        self._error = True
        self.update()

    def _center(self, i: int) -> QPointF:
        r = self._circle_rect()
        col, row = i % 3, i // 3
        step = r.width() / 3
        return QPointF(r.left() + step * (col + 0.5), r.top() + step * (row + 0.5))

    def _circle_rect(self) -> QRectF:
        side = min(self.width(), self.height()) - 20
        return QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)

    def _hit(self, pos: QPointF) -> int:
        r = self._circle_rect()
        step = r.width() / 3
        rad = step * 0.30
        for i in range(9):
            c = self._center(i)
            if (c - pos).manhattanLength() < rad * 1.9:
                return i
        return -1

    def mousePressEvent(self, e):
        self._points = []
        self._error = False
        i = self._hit(e.position())
        if i >= 0:
            self._points.append(i)
        self._cur = e.position()
        self.update()

    def mouseMoveEvent(self, e):
        self._cur = e.position()
        i = self._hit(e.position())
        if i >= 0 and i not in self._points:
            self._points.append(i)
            self.update()

    def mouseReleaseEvent(self, e):
        self._cur = None
        if len(self._points) >= 4:
            self.done.emit("-".join(str(i) for i in self._points))
        else:
            self.set_error()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        skin = self.skin
        r = self._circle_rect()
        step = r.width() / 3
        rad = step * 0.13
        acc = QColor("#C4362E") if self._error else theme.color(skin.accent)
        # 连线
        if len(self._points) >= 1:
            p.setPen(QPen(theme.color(acc.name(), 0.65), 3.4))
            pts = [self._center(i) for i in self._points]
            if self._cur is not None:
                pts = pts + [self._cur]
            for a, b in zip(pts, pts[1:]):
                p.drawLine(a, b)
        # 圆点
        for i in range(9):
            c = self._center(i)
            active = i in self._points
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color(acc.name(), 0.85) if active else
                       theme.color(skin.text, 0.14))
            p.drawEllipse(c, rad, rad)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(theme.color(skin.text, 0.30), 1.2))
            p.drawEllipse(c, rad * 1.9, rad * 1.9)
        p.end()


class SecretDialog(SketchDialog):
    """设置/修改 密码 或 手势"""

    def __init__(self, parent, skin: Skin, store: Store, gesture: bool = False):
        super().__init__(parent, skin, "手势密码" if gesture else "设置密码")
        from .admin2 import TextField
        self.store = store
        self.gesture_mode = gesture
        self._skin = skin
        self._stage = 0
        self._first = ""
        self.setFixedSize(400, 470 if gesture else 320)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(self._pad, self._title_h + 10, self._pad, self._pad)
        lay.setSpacing(10)

        self.lb_hint = QLabel("")
        self.lb_hint.setFont(theme.font("yahei", 10.5))
        self.lb_hint.setWordWrap(True)
        lay.addWidget(self.lb_hint)

        if gesture:
            self.gesture = GestureWidget(skin)
            self.gesture.done.connect(self._on_gesture)
            lay.addWidget(self.gesture, 1)
            self.ed = None
            self.lb_hint.setText("请绘制手势（至少连接 4 个点）")
        else:
            self.ed = TextField(skin, "", "密码（至少 4 位）")
            self.ed.setEchoMode(TextField.Password)
            lay.addWidget(self.ed)
            self.lb_hint.setText("设置一个管理密码（至少 4 位）")

        row = QHBoxLayout()
        row.addStretch(1)
        b_cancel = SketchButton("取消", skin)
        b_cancel.clicked.connect(self.reject)
        row.addWidget(b_cancel)
        if not gesture:
            b_ok = SketchButton("确定", skin, primary=True)
            b_ok.clicked.connect(self._on_password)
            row.addWidget(b_ok)
        lay.addLayout(row)

    def _on_password(self) -> None:
        txt = self.ed.text()
        if len(txt) < 4:
            self.lb_hint.setText("密码太短，至少 4 位")
            return
        if self._stage == 0:
            self._first = txt
            self._stage = 1
            self.ed.clear()
            self.lb_hint.setText("再输入一次确认")
            return
        if txt != self._first:
            self._stage = 0
            self.ed.clear()
            self.lb_hint.setText("两次输入不一致，请重新设置")
            return
        self.store.set_secret(txt, gesture=False)
        self.accept()

    def _on_gesture(self, seq: str) -> None:
        if self._stage == 0:
            self._first = seq
            self._stage = 1
            self.gesture.clear()
            self.lb_hint.setText("再绘制一次确认")
            return
        if seq != self._first:
            self._stage = 0
            self.gesture.clear()
            self.lb_hint.setText("两次不一致，请重新绘制")
            return
        self.store.set_secret(seq, gesture=True)
        self.accept()


class UnlockDialog(SketchDialog):
    """进入管理界面/换组前的解锁"""

    def __init__(self, parent, skin: Skin, store: Store, hint: str = "请输入管理密码"):
        super().__init__(parent, skin, "解锁")
        from .admin2 import TextField
        self.store = store
        self.gesture_mode = bool(store.security.get("gesture"))
        self.setFixedSize(400, 460 if self.gesture_mode else 300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(self._pad, self._title_h + 10, self._pad, self._pad)
        lay.setSpacing(10)
        self.lb = QLabel(hint)
        self.lb.setFont(theme.font("yahei", 10.5))
        self.lb.setWordWrap(True)
        lay.addWidget(self.lb)
        if self.gesture_mode:
            self.gesture = GestureWidget(skin)
            self.gesture.done.connect(self._on_gesture)
            lay.addWidget(self.gesture, 1)
            self.ed = None
        else:
            self.ed = TextField(skin, "", "密码")
            self.ed.setEchoMode(TextField.Password)
            self.ed.returnPressed.connect(self._on_password)
            lay.addWidget(self.ed)
            row = QHBoxLayout()
            row.addStretch(1)
            b = SketchButton("解锁", skin, primary=True)
            b.clicked.connect(self._on_password)
            row.addWidget(b)
            lay.addLayout(row)

    def _on_password(self) -> None:
        if self.store.verify(self.ed.text()):
            self.accept()
        else:
            self.lb.setText("密码不对，再试一次")
            self.ed.clear()

    def _on_gesture(self, seq: str) -> None:
        if self.store.verify(seq):
            self.accept()
        else:
            self.gesture.set_error()
            self.lb.setText("手势不对，再试一次")


def require_unlock(parent, store: Store, skin: Skin, hint: str = "请输入管理密码") -> bool:
    """需要密码时弹窗；未启用安全直接返回 True"""
    if not store.security_enabled():
        return True
    dlg = UnlockDialog(parent, skin, store, hint)
    return bool(dlg.exec())
