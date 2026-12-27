# -*- coding: utf-8 -*-
"""快捷换组面板：轻点悬浮窗卡片后从左侧弹出，列出全部小组

触屏要点：
- 每行高度 >= 56px，整行可点，不依赖小按钮
- 面板自己处理滚动手势（不用 QScrollArea，避免和全局触摸转发打架）
- 点外部/ESC 关闭
"""
from __future__ import annotations

from typing import List, Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from . import theme
from .data import Store, split_members
from .theme import Skin


ROW_H = 56
PAD = 10
SERVER_MARGIN = 8


class QuickPicker(QWidget):
    chosen = Signal(str, str)          # kind, group_id

    def __init__(self, parent: QWidget, store: Store, skin: Skin, kind: str):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.store = store
        self.skin = skin
        self.kind = kind
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self._rows = store.groups_for(kind)
        self._scroll = 0.0
        self._scroll_max = 0.0
        self._drag_y: Optional[float] = None
        self._drag_start = 0.0
        self._press_row = -1
        self._current = self._current_id()
        self._hover_row = -1
        self._build_size()

    # ------------------------------------------------------------ 尺寸
    def _current_id(self) -> str:
        cur = self.store.state["current"]
        return cur.get("classroom") if self.kind == "classroom" else cur.get("cleaning")

    def _rows_height(self) -> float:
        return max(1, len(self._rows)) * ROW_H

    def _build_size(self) -> None:
        w = 300
        h_header = 62
        h_footer = 18
        visible = min(self._rows_height(), 7 * ROW_H)
        self.resize(w, int(h_header + visible + h_footer))
        self._scroll_max = max(0.0, self._rows_height() - visible)
        self._header_h = h_header
        self._footer_h = h_footer

    # ------------------------------------------------------------ 定位
    def popup_near(self, anchor: QWidget) -> None:
        scr = QGuiApplication.screenAt(anchor.geometry().center()) or QGuiApplication.primaryScreen()
        avail = scr.availableGeometry()
        x = anchor.x() - self.width() - SERVER_MARGIN
        if x < avail.left() + SERVER_MARGIN:
            x = anchor.x() + anchor.width() + SERVER_MARGIN
        x = max(avail.left() + SERVER_MARGIN, min(x, avail.right() - self.width() - SERVER_MARGIN))
        # 让当前项尽量居中可见
        idx = next((i for i, g in enumerate(self._rows) if g["id"] == self._current), 0)
        self._scroll = max(0.0, min(self._scroll_max, idx * ROW_H - (self.height() - self._header_h - self._footer_h) / 2 + ROW_H / 2))
        y = anchor.y() + (anchor.height() - self.height()) // 2
        y = max(avail.top() + SERVER_MARGIN, min(y, avail.bottom() - self.height() - SERVER_MARGIN))
        self.move(int(x), int(y))
        self.show()
        self.raise_()
        self.setFocus()

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        skin = self.skin
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -3)
        if skin.shadow:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 40))
            p.drawRoundedRect(rect.translated(0, 4), skin.radius, skin.radius)
        theme.paint_panel(p, rect, skin, max(0.92, float(self.store.settings.get("opacity", 0.65))))

        # 头部
        p.setFont(theme.font(skin.title_font, 13, True, skin.title_spacing))
        p.setPen(theme.color(skin.text))
        title = "选择教室小组" if self.kind == "classroom" else "选择清洁区小组"
        p.drawText(QRectF(PAD + 6, 12, self.width() - 2 * PAD - 12, 22),
                   Qt.AlignLeft | Qt.AlignVCenter, title)
        p.setPen(QPen(theme.color(skin.sub, 0.35), 1.0))
        p.drawLine(QPointF(PAD + 6, 44), QPointF(self.width() - PAD - 6, 44))

        # 列表
        p.save()
        list_rect = QRectF(PAD + 2, self._header_h - 6,
                           self.width() - 2 * PAD - 4,
                           self.height() - self._header_h - self._footer_h + 2)
        p.setClipRect(list_rect)
        for i, g in enumerate(self._rows):
            y = list_rect.top() - self._scroll + i * ROW_H
            if y + ROW_H < list_rect.top() - 4 or y > list_rect.bottom() + 4:
                continue
            row = QRectF(list_rect.left() + 2, y + 2, list_rect.width() - 4, ROW_H - 4)
            self._paint_row(p, row, g, i)
        p.restore()

        # 底部提示
        p.setFont(theme.font(skin.body_font, 9.5))
        p.setPen(theme.color(skin.sub, 0.75))
        p.drawText(QRectF(0, self.height() - self._footer_h - 2, self.width(), self._footer_h),
                   Qt.AlignCenter, "轻点选择 · 上下滑动查看更多")
        p.end()

    def _paint_row(self, p: QPainter, row: QRectF, g: dict, i: int) -> None:
        skin = self.skin
        is_cur = g["id"] == self._current
        is_hover = i == self._hover_row
        r = 8.0 if skin.kind in ("glass", "teal", "warm") else 3.0
        if is_cur or is_hover:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color(skin.accent, 0.20 if is_cur else 0.10))
            p.drawRoundedRect(row, r, r)
            if is_cur:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(theme.color(skin.accent, 0.75), 1.4))
                p.drawRoundedRect(row.adjusted(0.7, 0.7, -0.7, -0.7), r, r)

        # 组名
        p.setFont(theme.font(skin.body_font, 12, True))
        p.setPen(theme.color(skin.text))
        p.drawText(QRectF(row.left() + 12, row.top() + 7, row.width() - 90, 20),
                   Qt.AlignLeft | Qt.AlignVCenter, g.get("name", ""))

        if is_cur:
            p.setFont(theme.font("yahei", 9, True))
            p.setPen(theme.color(skin.accent))
            p.drawText(QRectF(row.right() - 70, row.top() + 7, 58, 20),
                       Qt.AlignRight | Qt.AlignVCenter, "值日中")

        # 成员
        names = split_members(g.get("members", ""))
        p.setFont(theme.font(skin.name_font, 11))
        p.setPen(theme.color(skin.sub))
        text = "、".join(names) if names else "（未填写成员）"
        fm = QFontMetricsF(p.font())
        text = fm.elidedText(text, Qt.ElideRight, row.width() - 24)
        p.drawText(QRectF(row.left() + 12, row.top() + 26, row.width() - 24, 20),
                   Qt.AlignLeft | Qt.AlignVCenter, text)

    # ------------------------------------------------------------ 交互
    def _row_at(self, y: float) -> int:
        top = self._header_h - 6 - self._scroll
        idx = int((y - top) // ROW_H)
        if 0 <= idx < len(self._rows):
            return idx
        return -1

    def mousePressEvent(self, e):
        self._drag_y = e.position().y()
        self._drag_start = self._scroll
        self._moved = False
        self._press_row = self._row_at(e.position().y())

    def mouseMoveEvent(self, e):
        if self._drag_y is not None:
            dy = e.position().y() - self._drag_y
            if abs(dy) > 8:
                self._moved = True
            if self._moved:
                self._scroll = max(0.0, min(self._scroll_max, self._drag_start - dy))
                self.update()
        else:
            row = self._row_at(e.position().y())
            if row != self._hover_row:
                self._hover_row = row
                self.update()

    def mouseReleaseEvent(self, e):
        if self._drag_y is not None and not self._moved:
            idx = self._press_row
            if 0 <= idx < len(self._rows):
                gid = self._rows[idx]["id"]
                self.chosen.emit(self.kind, gid)
                self.close()
                return
        self._drag_y = None
        self._press_row = -1

    def wheelEvent(self, e):
        self._scroll = max(0.0, min(self._scroll_max, self._scroll - e.angleDelta().y() / 2.0))
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            return
        if e.key() in (Qt.Key_Down, Qt.Key_Up):
            idx = next((i for i, g in enumerate(self._rows) if g["id"] == self._current), 0)
            idx = max(0, min(len(self._rows) - 1, idx + (1 if e.key() == Qt.Key_Down else -1)))
            self.chosen.emit(self.kind, self._rows[idx]["id"])
            self.close()
            return
        super().keyPressEvent(e)
