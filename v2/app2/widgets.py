# -*- coding: utf-8 -*-
"""V2 控件库：全部自绘，跟着皮肤走

设计约束（触屏优先）
- 所有可点区域 >= 44x44 逻辑像素
- 不依赖 hover，pressed/focus 状态必须明显
- 开关/滑条/按钮自绘，避免 Qt 默认样式的「AI 味」
"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QSlider, QVBoxLayout, QWidget)

from . import theme
from .theme import Skin


# ------------------------------------------------------------------ 基础

class Sketchy:
    """手绘抖动路径工具：同一 seed 得到同一形状（避免重绘时跳动）"""

    @staticmethod
    def wobble_path(rect: QRectF, seed: int = 7, amp: float = 1.1, radius: float = 6.0) -> QPainterPath:
        import random as _r
        rnd = _r.Random(seed)
        p = QPainterPath()
        r = min(radius, rect.width() / 2, rect.height() / 2)
        # 用四段近似圆弧 + 轻微抖动
        def j(v: float) -> float:
            return v + rnd.uniform(-amp, amp)
        x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
        p.moveTo(j(x0 + r), j(y0))
        p.lineTo(j(x1 - r), j(y0))
        p.quadTo(j(x1), j(y0), j(x1), j(y0 + r))
        p.lineTo(j(x1), j(y1 - r))
        p.quadTo(j(x1), j(y1), j(x1 - r), j(y1))
        p.lineTo(j(x0 + r), j(y1))
        p.quadTo(j(x0), j(y1), j(x0), j(y1 - r))
        p.lineTo(j(x0), j(y0 + r))
        p.quadTo(j(x0), j(y0), j(x0 + r), j(y0))
        p.closeSubpath()
        return p


class SkinPanel(QFrame):
    """管理界面的白纸卡片：浅色底 + 手描边，不跟随悬浮窗皮肤"""

    def __init__(self, skin: Skin, parent=None, padded: bool = True, spacing: int = 10):
        super().__init__(parent)
        self.skin = skin
        self.setAttribute(Qt.WA_StyledBackground, False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(*(16, 14, 16, 16) if padded else (0, 0, 0, 0))
        lay.setSpacing(spacing)
        self._lay = lay

    def layout(self):
        return self._lay

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 18))
        p.drawRoundedRect(rect.translated(0, 2), 8, 8)
        p.setBrush(QColor("#FFFDF8"))
        p.drawRoundedRect(rect, 8, 8)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 34), 1.2))
        p.drawRoundedRect(rect, 8, 8)
        p.end()
        super().paintEvent(e)


class SketchButton(QAbstractButton):
    """手绘按钮：pressed 时整体下沉 2px（触屏可感知）"""

    def __init__(self, text: str, skin: Skin, parent=None, primary: bool = False,
                 height: int = 44):
        super().__init__(parent)
        self.setText(text)
        self.skin = skin
        self.primary = primary
        self.setMinimumHeight(height)
        self.setCursor(Qt.PointingHandCursor)
        self._down = False

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def sizeHint(self) -> QSize:
        fm = QFontMetricsF(theme.font(self.skin.body_font, 10.5, True))
        return QSize(int(fm.horizontalAdvance(self.text()) + 34), max(44, self.minimumHeight()))

    def mousePressEvent(self, e):
        self._down = True
        self.update()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._down = False
        self.update()
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        s = self.skin
        r = self.rect().adjusted(0, 0, -1, -1)
        if self._down:
            r = r.translated(0, 2)
        rect = QRectF(r)
        # 按钮统一走管理界面的纸面配色，保证在浅色页面上始终可读
        A = theme.ADMIN
        fill = QColor(A["accent"]) if self.primary else QColor("#FFFFFF")
        ink = QColor("#FAF7EF") if self.primary else QColor(A["ink"])

        # 硬阴影
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 34 if not self._down else 12))
        p.drawRoundedRect(rect.translated(2, 2), max(2, s.radius * 0.5), max(2, s.radius * 0.5))
        p.setBrush(fill)
        p.drawRoundedRect(rect, max(2, s.radius * 0.5), max(2, s.radius * 0.5))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(A["ink"]), 1.6))
        p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), max(2, s.radius * 0.5), max(2, s.radius * 0.5))

        f = theme.font("yahei", 10.5, True)
        p.setFont(f)
        p.setPen(ink)
        p.drawText(rect, Qt.AlignCenter, self.text())
        p.end()


class SketchSwitch(QAbstractButton):
    """手绘开关：圆角胶囊 + 手描边框，状态变化有滑动动画"""

    toggled_anim = Signal()

    def __init__(self, skin: Skin, parent=None, checked: bool = False):
        super().__init__(parent)
        self.skin = skin
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(64, 34)
        self.setCursor(Qt.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self._anim_from = self._pos
        self._anim_to = self._pos
        self._t = QTimer(self)
        self._t.setInterval(16)
        self._t.timeout.connect(self._step)
        self._elapsed = 0
        self.toggled.connect(self._on_toggle)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def _on_toggle(self, on: bool):
        self._anim_from = self._pos
        self._anim_to = 1.0 if on else 0.0
        self._elapsed = 0
        self._t.start()

    def _step(self):
        self._elapsed += 16
        k = min(1.0, self._elapsed / 150.0)
        k = 1 - (1 - k) ** 3
        self._pos = self._anim_from + (self._anim_to - self._anim_from) * k
        self.update()
        if k >= 1.0:
            self._t.stop()

    def mousePressEvent(self, e):
        super().mousePressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        s = self.skin
        h = self.height()
        rect = QRectF(1, 1, self.width() - 2, h - 2)
        rad = rect.height() / 2
        A = theme.ADMIN
        on_bg = QColor(A["accent"])
        off_bg = QColor("#D8D2C2")
        mix = QColor(
            int(off_bg.red() + (on_bg.red() - off_bg.red()) * self._pos),
            int(off_bg.green() + (on_bg.green() - off_bg.green()) * self._pos),
            int(off_bg.blue() + (on_bg.blue() - off_bg.blue()) * self._pos),
        )
        p.setPen(Qt.NoPen)
        p.setBrush(mix)
        p.drawRoundedRect(rect, rad, rad)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(A["ink"]), 1.6))
        p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), rad, rad)

        # 滑块
        knob_d = h - 12
        x = 6 + self._pos * (self.width() - knob_d - 12)
        knob = QRectF(x, 6, knob_d, knob_d)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 30))
        p.drawEllipse(knob.translated(0.8, 1.2))
        p.setBrush(theme.color("#FFFFFF"))
        p.drawEllipse(knob)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.color("#2B2B2B", 0.55), 1.3))
        p.drawEllipse(knob.adjusted(0.6, 0.6, -0.6, -0.6))
        p.end()


class SketchSlider(QSlider):
    """手绘滑条（水平），轨道两端带手描点"""

    def __init__(self, skin: Skin, parent=None):
        super().__init__(Qt.Horizontal, parent)
        self.skin = skin
        self.setFixedHeight(34)
        self.setMinimumWidth(160)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        s = self.skin
        h = self.height()
        y = h / 2
        x0, x1 = 10, self.width() - 10
        A = theme.ADMIN
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(A["line"]))
        p.drawRoundedRect(QRectF(x0, y - 3, x1 - x0, 6), 3, 3)
        rng = max(1, self.maximum() - self.minimum())
        k = (self.value() - self.minimum()) / rng
        p.setBrush(QColor(A["accent"]))
        p.drawRoundedRect(QRectF(x0, y - 3, (x1 - x0) * k, 6), 3, 3)
        cx = x0 + (x1 - x0) * k
        p.setBrush(theme.color("#FFFFFF"))
        p.drawEllipse(QPointF(cx, y), 9, 9)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(A["ink"]), 1.6))
        p.drawEllipse(QPointF(cx, y), 9, 9)
        p.end()

    def mousePressEvent(self, e):
        self._jump(e.position().x())
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if e.buttons():
            self._jump(e.position().x())
        super().mouseMoveEvent(e)

    def _jump(self, x: float):
        x0, x1 = 10, self.width() - 10
        k = max(0.0, min(1.0, (x - x0) / max(1, x1 - x0)))
        self.setValue(int(self.minimum() + k * (self.maximum() - self.minimum())))


class PillLabel(QLabel):
    """小标签（皮肤配色），用于「值日中」「默认」等"""

    def __init__(self, text: str, skin: Skin, parent=None):
        super().__init__(text, parent)
        self.skin = skin
        self.setAlignment(Qt.AlignCenter)
        self._pad = 8
        f = theme.font("yahei", 9, True)
        self.setFont(f)
        fm = QFontMetricsF(f)
        self.setFixedHeight(int(fm.height() + 6))
        self.setMinimumWidth(int(fm.horizontalAdvance(text) + self._pad * 2))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.color(self.skin.accent, 0.16))
        p.drawRoundedRect(r, 3, 3)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.color(self.skin.accent, 0.55), 1.0))
        p.drawRoundedRect(r, 3, 3)
        p.setFont(self.font())
        p.setPen(theme.color(self.skin.accent, 0.95)
                 if self.skin.kind in ("glass", "teal", "warm", "chalk")
                 else theme.color(self.skin.accent))
        p.drawText(self.rect(), Qt.AlignCenter, self.text())
        p.end()


class Dot(QLabel):
    """卡片标题前的圆点/方块，颜色随皮肤"""

    def __init__(self, skin: Skin, parent=None, shape: str = "dot"):
        super().__init__("", parent)
        self.skin = skin
        self.shape = shape
        self.setFixedSize(12, 14)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setPen(Qt.NoPen)
        p.setBrush(theme.color(self.skin.accent))
        r = QRectF(self.rect())
        if self.shape == "square":
            p.drawRect(QRectF(r.left() + 2, r.top() + 3, 7, 8))
        elif self.shape == "bar":
            p.drawRect(QRectF(r.left() + 1, r.top() + 1, 4, r.height() - 2))
        else:
            p.drawEllipse(QPointF(r.center().x(), r.center().y()), 4, 4)
        p.end()


# ------------------------------------------------------------------ 布局辅助

def hbox(*widgets, spacing: int = 10, stretch_last: bool = False) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for x in widgets:
        if x == "stretch":
            lay.addStretch(1)
        elif isinstance(x, QWidget):
            lay.addWidget(x)
    if stretch_last:
        lay.addStretch(1)
    return w


class CardFrame(QFrame):
    """值日卡片（自绘，随皮肤）"""

    clicked = Signal()

    def __init__(self, skin: Skin, index: int = 0, parent=None):
        super().__init__(parent)
        self.skin = skin
        self.index = index
        self.setAttribute(Qt.WA_StyledBackground, False)
        self._down = False
        self._hover = False
        self.setCursor(Qt.PointingHandCursor)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def mousePressEvent(self, e):
        self._down = True
        self.update()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        was = self._down
        self._down = False
        self.update()
        super().mouseReleaseEvent(e)
        if was and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def paintEvent(self, e):
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.skin.rotate_cards:
            import math
            ang = self.skin.rotate_cards if self.index % 2 == 0 else -self.skin.rotate_cards
            p.translate(r.center())
            p.rotate(ang)
            p.translate(-r.center())
        if self._down:
            r = r.translated(0, 1)
        if self.skin.shadow:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 22))
            p.drawRoundedRect(r.translated(0, 2), self.skin.card_radius, self.skin.card_radius)
        theme.paint_card(p, r, self.skin, self.index)
        p.end()
        super().paintEvent(e)


# ------------------------------------------------------------------ 手绘图标

def draw_icon(p: QPainter, name: str, rect: QRectF, color: QColor, width: float = 1.8) -> None:
    """在 rect 内画一个极简手绘线性图标（不依赖图片资源）"""
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(color, width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    l, t, w, h = rect.left(), rect.top(), rect.width(), rect.height()
    cx, cy = l + w / 2, t + h / 2
    if name == "more":
        for i in (-1, 0, 1):
            p.drawEllipse(QPointF(cx + i * 4.2, cy), 1.4, 1.4)
    elif name == "min":
        p.drawLine(QPointF(l + 2, cy), QPointF(l + w - 2, cy))
    elif name == "close":
        p.drawLine(QPointF(l + 3, t + 3), QPointF(l + w - 3, t + h - 3))
        p.drawLine(QPointF(l + w - 3, t + 3), QPointF(l + 3, t + h - 3))
    elif name == "next":
        path = QPolygonF([QPointF(l + w * 0.35, t + h * 0.25),
                          QPointF(l + w * 0.7, cy),
                          QPointF(l + w * 0.35, t + h * 0.75)])
        p.drawPolyline(path)
    elif name == "lock":
        p.drawRoundedRect(QRectF(cx - 5, cy - 1, 10, 9), 2, 2)
        p.drawArc(QRectF(cx - 4, cy - 8, 8, 10), 0, 180 * 16)
    elif name == "gear":
        p.drawEllipse(QPointF(cx, cy), 5.5, 5.5)
        for i in range(6):
            import math
            a = math.pi * i / 3
            p.drawLine(QPointF(cx + math.cos(a) * 6.8, cy + math.sin(a) * 6.8),
                       QPointF(cx + math.cos(a) * 9, cy + math.sin(a) * 9))
    elif name == "check":
        p.drawPolyline(QPolygonF([QPointF(l + 3, cy), QPointF(cx, t + h - 4),
                                  QPointF(l + w - 3, t + 4)]))
    elif name == "plus":
        p.drawLine(QPointF(cx, t + 4), QPointF(cx, t + h - 4))
        p.drawLine(QPointF(l + 4, cy), QPointF(l + w - 4, cy))
    elif name == "trash":
        p.drawLine(QPointF(l + 4, t + 4), QPointF(l + w - 4, t + 4))
        p.drawPolyline(QPolygonF([QPointF(l + 6, t + 4), QPointF(l + 7, t + h - 3),
                                  QPointF(l + w - 7, t + h - 3), QPointF(l + w - 6, t + 4)]))
        p.drawLine(QPointF(cx - 3, t + 1), QPointF(cx + 3, t + 1))
    elif name == "drag":
        for i in range(3):
            y = t + 4 + i * 5
            p.drawLine(QPointF(l + 3, y), QPointF(l + w - 3, y))
    elif name == "tear":
        p.drawEllipse(QPointF(cx, cy), 3, 3)


class IconButton(QAbstractButton):
    """自绘图标按钮（多于/最小化/关闭/齿轮）"""

    def __init__(self, icon: str, skin: Skin, parent=None, size: int = 34):
        super().__init__(parent)
        self.icon_name = icon
        self.skin = skin
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self._down = False

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def mousePressEvent(self, e):
        self._down = True
        self.update()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._down = False
        self.update()
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self._down:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color("#FFFFFF" if self.skin.kind in ("glass", "teal", "warm", "chalk")
                                   else "#000000", 0.14))
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        draw_icon(p, self.icon_name, r.adjusted(6, 6, -6, -6),
                  theme.color(self.skin.icon), 1.8)
        p.end()


def icon_pixmap(name: str, color: QColor, size: int = 20) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    draw_icon(p, name, QRectF(0, 0, size, size), color, 1.8)
    p.end()
    return pm
