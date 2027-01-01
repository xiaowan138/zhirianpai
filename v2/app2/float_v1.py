# -*- coding: utf-8 -*-
"""悬浮窗：半透明圆角竖向卡片，可拖动、可缩放、可置顶"""
from __future__ import annotations

import logging
import os
import time
from typing import Optional

from PySide6.QtCore import (QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF,
                            QSize, Qt, QTimer, Signal)
from PySide6.QtGui import (QAction, QColor, QFont, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea, QSizePolicy,
    QToolTip, QVBoxLayout, QWidget,
)

from .data import Store, app_dir, split_members
from . import theme
from .theme_v1 import MENU_QSS, ui_font
from .touch import enable_touch_scroll, enable_global_touch

MIN_W, MIN_H = 172, 160
DEFAULT_W, DEFAULT_H = 344, 380
BASE_W = 344.0  # 字号缩放基准宽度
MIN_SCALE, MAX_SCALE = 0.60, 1.75   # 缩放范围：大缩放率下也能缩到很小


class DragBar(QWidget):
    """标题栏：按住拖动窗口（优先使用系统级拖动，触屏和鼠标都顺滑）"""

    touch_role = "move"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._press: Optional[QPoint] = None
        self._win_pos: Optional[QPoint] = None
        self.setMinimumHeight(44)
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, e):
        if self.window().property("position_locked"):
            self._press = None
            e.accept()
            return
        if e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        self._press = e.globalPosition().toPoint()
        self._win_pos = self.window().pos()
        wh = self.window().windowHandle()
        if wh is not None:
            try:
                if wh.startSystemMove():   # 系统级拖动，触屏体验最佳
                    self._press = None
                    return
            except Exception:
                pass
        e.accept()

    def mouseMoveEvent(self, e):
        if self.window().property("position_locked") or self._press is None or not (e.buttons() & Qt.LeftButton):
            return super().mouseMoveEvent(e)
        delta = e.globalPosition().toPoint() - self._press
        if delta.manhattanLength() > 2:
            self.setCursor(Qt.ClosedHandCursor)
        self.window().move(self._win_pos + delta)

    def mouseReleaseEvent(self, e):
        self._press = None
        self.setCursor(Qt.ArrowCursor if self.window().property("position_locked") else Qt.OpenHandCursor)
        super().mouseReleaseEvent(e)


class ResizeHandle(QWidget):
    """右下角缩放手柄（触屏热区放大）"""

    touch_role = "resize"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(34, 34)
        self.setCursor(Qt.SizeFDiagCursor)
        self.setToolTip("拖动调整大小")
        self._press: Optional[QPoint] = None
        self._start = QSize()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        col = QColor(255, 255, 255, 95)
        store = getattr(self.window(), "store", None)
        if store is not None:
            try:
                skin = theme.get(store.settings.get("skin"))
                if skin.kind == "fluent":
                    col = QColor(skin.sub)
                    col.setAlpha(170)
            except Exception:
                pass
        pen = QPen(col)
        pen.setWidth(2)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        w, h = self.width(), self.height()
        for i, off in enumerate((6, 11, 16)):
            p.drawLine(w - off, h - 8, w - 8, h - off)
        p.end()

    def mousePressEvent(self, e):
        if self.window().property("resize_locked"):
            e.accept()
            return
        if e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        self._press = e.globalPosition().toPoint()
        self._start = self.window().size()
        wh = self.window().windowHandle()
        if wh is not None:
            try:
                if wh.startSystemResize(Qt.RightEdge | Qt.BottomEdge):
                    self._press = None
                    return
            except Exception:
                pass
        e.accept()

    def mouseMoveEvent(self, e):
        if self._press is None or not (e.buttons() & Qt.LeftButton):
            return super().mouseMoveEvent(e)
        delta = e.globalPosition().toPoint() - self._press
        self.window().resize(
            max(MIN_W, self._start.width() + delta.x()),
            max(MIN_H, self._start.height() + delta.y()),
        )

    def mouseReleaseEvent(self, e):
        self._press = None
        super().mouseReleaseEvent(e)


class FloatPanel(QWidget):
    def __init__(self, store, parent):
        super().__init__(parent)
        self.store = store

    def paintEvent(self, event):
        skin = theme.float_skin(self.store)
        with QPainter(self) as painter:
            theme.paint_panel(painter, QRectF(self.rect()), skin, self.store.settings["opacity"])


class DutyCard(QFrame):
    """可点击的值日卡片：轻点打开快捷换组，拖动仍交给外层滚动"""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._press = None
        self._touch_active = False
        self._ignore_mouse_until = 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.skin = theme.get("glass")
        self.card_index = 0

    def paintEvent(self, event):
        with QPainter(self) as painter:
            theme.paint_card(painter, QRectF(self.rect()).adjusted(1, 1, -1, -1),
                             self.skin, self.card_index)

    def _ignore_mouse(self) -> bool:
        return self._touch_active or time.monotonic() < self._ignore_mouse_until

    def touch_begin(self):
        self._touch_active = True
        self._press = None

    def touch_end(self):
        self._touch_active = False
        self._ignore_mouse_until = time.monotonic() + 0.45

    def touch_click(self):
        """触屏轻点：等触摸序列结束再弹出面板，避免被松手事件立刻关掉"""
        # Windows 触摸还会合成一次鼠标点击，这里把紧随其后的模拟点击忽略掉
        self._touch_active = False
        self._ignore_mouse_until = time.monotonic() + 0.45
        QTimer.singleShot(90, self._touch_clicked)

    def _touch_clicked(self):
        try:
            self.clicked.emit()
        except RuntimeError:
            pass

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self._ignore_mouse():
                self._press = None
                e.accept()
                return
            self._press = e.position()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._press is not None and (
                e.position() - self._press).manhattanLength() > 8:
            self._press = None
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._ignore_mouse():
            self._press = None
            e.accept()
            return
        if e.button() == Qt.LeftButton and self._press is not None and (
                e.position() - self._press).manhattanLength() <= 8:
            self._press = None
            self.clicked.emit()
            e.accept()
            return
        self._press = None
        super().mouseReleaseEvent(e)


class QuickGroupPopup(QFrame):
    """悬浮窗左侧的快捷换组面板，支持触屏滑动"""

    def __init__(self, parent, title: str, groups, current_id, on_pick, show_members=True):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self._on_pick = on_pick
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("quickGroupPopup")
        self.setStyleSheet("""
            QFrame#quickGroupPopup {
                background: #FFFFFF;
                border: 1px solid #D0D5DD;
                border-radius: 8px;
            }
            QLabel { color: #1F1F1F; background: transparent; }
            QLabel#qHint { color: #616161; font-size: 12px; }
            QListWidget {
                background: transparent; border: none;
                color: #1F1F1F; font-size: 14px; outline: none;
            }
            QListWidget::item {
                background: #FAFAFA;
                border: 1px solid #ECECEC;
                border-radius: 6px;
                padding: 7px 10px;
                margin: 2px 0;
                min-height: 44px;
            }
            QListWidget::item:selected {
                background: #EBF3FC;
                border-color: #C7DFF3;
                color: #0F548C;
            }
            QListWidget::item:hover {
                background: #F5F8FC;
            }
            QScrollBar:vertical {
                background: transparent; width: 6px;
            }
            QScrollBar::handle:vertical {
                background: #C8CDD4; border-radius: 3px;
                min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QPushButton#qClose {
                background: transparent; border: none;
                color: #424242; font-size: 18px; border-radius: 4px;
            }
            QPushButton#qClose:hover { background: #F0F0F0; }
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        trow = QHBoxLayout()
        trow.setSpacing(6)
        lb = QLabel(title)
        lb.setFont(ui_font(11, True))
        trow.addWidget(lb)
        trow.addStretch(1)
        self.btn_close = QPushButton("×")
        self.btn_close.setObjectName("qClose")
        self.btn_close.setFixedSize(34, 34)
        self.btn_close.setToolTip("关闭")
        self.btn_close.clicked.connect(self.close)
        trow.addWidget(self.btn_close)
        lay.addLayout(trow)
        hint = QLabel("上下滑动选择，轻点直接切换")
        hint.setObjectName("qHint")
        lay.addWidget(hint)

        self.list = QListWidget()
        self.list.setWordWrap(True)
        for g in groups:
            members = ("、".join(split_members(g.get("members", ""))) or "未填写姓名"
                       if show_members else "姓名已隐藏")
            item_text = f"{g.get('name', '')}\n{members}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.UserRole, g.get("id"))
            item.setSizeHint(QSize(250, 62))
            self.list.addItem(item)
            if g.get("id") == current_id:
                self.list.setCurrentItem(item)
        self.list.itemClicked.connect(self._pick)
        # 快捷切换面板单独调慢惯性，避免手指轻轻一划跳过好几组。
        enable_touch_scroll(self.list, max_flick=1.15, friction=0.76, gain=0.5)
        lay.addWidget(self.list, 1)

        self.setFixedWidth(292)
        h = min(480, 108 + min(max(len(groups), 3), 8) * 62)
        self.resize(292, h)

    def paintEvent(self, e):
        # 顶层弹出窗在部分 Windows 缩放比下不会绘制样式表背景，直接自绘
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(QColor("#D0D5DD"), 1))
        p.drawRoundedRect(rect, 8, 8)
        p.end()

    def _pick(self, item):
        if item is not None:
            self._on_pick(item.data(Qt.UserRole))
        self.close()


class DirectionUnlockPopup(QFrame):
    """悬浮窗换组方向解锁：依次点 ↑ ↓ ← →"""

    SEQUENCE = ("up", "down", "left", "right")

    def __init__(self, parent, on_success):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self._on_success = on_success
        self._entries = []
        self._last_press_at = {}
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("dirLockPopup")
        self.setStyleSheet("""
            QFrame#dirLockPopup {
                background: #FFFFFF;
                border: 1px solid #D0D5DD;
                border-radius: 8px;
            }
            QLabel { color: #1F1F1F; background: transparent; }
            QLabel#dHint { color: #616161; font-size: 12px; }
            QLabel#dErr { color: #B42318; font-size: 12px; }
            QPushButton {
                background: #FFFFFF;
                border: 1px solid #D1D1D1;
                border-radius: 6px;
                color: #1F1F1F; font-size: 22px;
            }
            QPushButton:hover { background: #F5F5F5; border-color: #B3B3B3; }
            QPushButton:pressed { background: #EBF3FC; border-color: #0F6CBD; }
            QPushButton#dCancel { font-size: 13px; }
            QPushButton#dClose {
                background: transparent; border: none;
                color: #424242; font-size: 18px; border-radius: 4px;
            }
            QPushButton#dClose:hover { background: #F0F0F0; }
        """)
        self.setFixedSize(276, 330)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(6)

        top = QHBoxLayout()
        title = QLabel("解锁换组")
        title.setStyleSheet("font-size:16px;font-weight:700;")
        top.addWidget(title)
        top.addStretch(1)
        close = QPushButton("×")
        close.setObjectName("dClose")
        close.setFixedSize(34, 34)
        close.setToolTip("关闭")
        close.clicked.connect(self.close)
        top.addWidget(close)
        lay.addLayout(top)
        hint = QLabel("请按顺序轻点方向键")
        hint.setObjectName("dHint")
        lay.addWidget(hint)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.grid = grid
        self._add_arrow(grid, "↑", "up", 0, 1)
        self._add_arrow(grid, "←", "left", 1, 0)
        cancel = QPushButton("取消")
        cancel.setObjectName("dCancel")
        cancel.setFixedSize(64, 54)
        cancel.clicked.connect(self.close)
        grid.addWidget(cancel, 1, 1)
        self._add_arrow(grid, "→", "right", 1, 2)
        self._add_arrow(grid, "↓", "down", 2, 1)
        lay.addLayout(grid)

        self.lb_progress = QLabel("已输入 0 / 4")
        self.lb_progress.setObjectName("dHint")
        self.lb_progress.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.lb_progress)
        self.lb_err = QLabel("")
        self.lb_err.setObjectName("dErr")
        self.lb_err.setAlignment(Qt.AlignCenter)
        self.lb_err.setMinimumHeight(18)
        lay.addWidget(self.lb_err)

    def _add_arrow(self, grid, text, direction, row, col):
        btn = QPushButton(text)
        btn.setFixedSize(64, 54)
        btn.setToolTip({"up": "上", "down": "下", "left": "左", "right": "右"}[direction])
        btn.clicked.connect(lambda _=False, d=direction: self._press(d))
        grid.addWidget(btn, row, col)

    def _press(self, direction):
        now = time.monotonic()
        if now - self._last_press_at.get(direction, 0.0) < 0.25:
            return
        self._last_press_at[direction] = now
        expected = self.SEQUENCE[len(self._entries)]
        self._entries.append(direction)
        if direction != expected:
            self._entries = []
            self.lb_err.setText("方向不对，请重试")
            self.lb_progress.setText("已输入 0 / 4")
            return
        self.lb_err.setText("")
        self.lb_progress.setText(f"已输入 {len(self._entries)} / {len(self.SEQUENCE)}")
        if len(self._entries) == len(self.SEQUENCE):
            self._entries = []
            self.close()
            QTimer.singleShot(80, self._on_success)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(QColor("#D0D5DD"), 1))
        p.drawRoundedRect(rect, 8, 8)
        p.end()


class FloatWindow(QWidget):
    open_settings = Signal()
    hide_to_tray = Signal()
    quit_app = Signal()
    open_assistant = Signal()
    click_through_changed = Signal(bool)

    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self._scale = 1.0
        self._font_cache: dict = {}
        self._last_pair = None
        self._last_show_members = None
        self._fade_effect = None
        self._fade_anim = None
        self._entrance_anims: list = []
        self._entrance_done = False
        self._bg_key = None
        self._switch_unlock_until = 0.0
        self._pending_switch = None
        self._unlock_popup = None
        self._menu = None

        self.setWindowTitle("值日安排")
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMinimumSize(MIN_W, MIN_H)
        self.setWindowFlags(self._flags())

        self._build()
        self.restore_geometry()

        self.store.changed.connect(self.refresh)

        # 跨天自动刷新
        self._day_timer = QTimer(self)
        self._day_timer.timeout.connect(self._check_day_change)
        self._day_timer.start(30_000)
        self._today = self._current_date()

        # 几何变化防抖保存
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self._save_geometry)

        # 自定义背景缩放防抖
        self._bg_timer = QTimer(self)
        self._bg_timer.setSingleShot(True)
        self._bg_timer.setInterval(60)
        self._bg_timer.timeout.connect(self._render_custom_background)

        self.refresh()

        # 高度贴合内容，避免部署后出现大片空白
        self._fit_to_content()

    def _fit_to_content(self, shrink_only: bool = False,
                        expand_only: bool = False):
        """按内容实际高度调整窗口高度

        QScrollArea 的 sizeHint 不反映内容，直接用 body 的 sizeHint。
        开启「锁定放大缩小」后不再自动改高度，保持用户锁定的尺寸。
        """
        if bool(self.store.settings.get("float_resize_locked", False)):
            return
        try:
            self.root.layout().activate()
            body_lay = self.body.layout()
            body_lay.activate()
            width = max(1, self.scroll.width() - 2 * self.scroll.frameWidth())
            body_h = body_lay.totalHeightForWidth(width)
            if body_h < 0:
                body_h = body_lay.sizeHint().height()
            lay = self.root.layout()
            m = lay.contentsMargins()
            sp = max(0, lay.spacing())
            h = (m.top() + m.bottom()
                 + self.bar.sizeHint().height()
                 + body_h
                 + (0 if self.lb_last_switch.isHidden() else
                    max(self.lb_last_switch.sizeHint().height(), self.lb_last_switch.heightForWidth(width)) + sp)
                 + sp + 8)
        except Exception:
            return
        max_h = 760
        try:
            scr = self.screen()
            if scr is not None:
                max_h = max(MIN_H, scr.availableGeometry().height() - 80)
        except Exception:
            pass
        h = max(MIN_H, min(760, max_h, h))
        if shrink_only and h >= self.height() - 6:
            return
        if expand_only and h <= self.height() + 2:
            return
        if abs(self.height() - h) > 2:
            self.resize(self.width(), h)

    # ------------------------------------------------------------ 基础
    def _flags(self):
        f = Qt.FramelessWindowHint | Qt.Tool
        if self.store.settings.get("always_on_top", False):
            f |= Qt.WindowStaysOnTopHint
        if self.store.settings.get("click_through", False):
            f |= Qt.WindowTransparentForInput   # 鼠标/触摸穿透，点不到窗口
        return f

    def set_click_through(self, on: bool) -> None:
        """锁定悬浮窗：置为穿透模式，鼠标和手指都直接穿到桌面"""
        on = bool(on)
        if bool(self.store.settings.get("click_through", False)) == on:
            self._apply_window_flags()
            return
        self.store.set_setting("click_through", on, notify=False)
        self._apply_window_flags()
        self.click_through_changed.emit(on)

    def _apply_window_flags(self) -> None:
        """重建窗口标志（穿透/置顶切换后必须重设一次才生效）"""
        geo = self.geometry()
        was_visible = self.isVisible()
        self.setWindowFlags(self._flags())
        self.setGeometry(geo)
        if was_visible:
            self.show()

    def sync_click_through(self) -> None:
        """启动时按已保存的设置恢复穿透态"""
        self._apply_window_flags()
        self.click_through_changed.emit(
            bool(self.store.settings.get("click_through", False)))

    def apply_topmost(self, on: bool) -> None:
        self.store.set_setting("always_on_top", bool(on))
        geo = self.geometry()
        self.setWindowFlags(self._flags())
        self.setGeometry(geo)
        self.show()

    @staticmethod
    def _current_date() -> str:
        from .data import today_iso
        return today_iso()

    def _check_day_change(self):
        d = self._current_date()
        if d != self._today:
            self._today = d
            self.refresh()
        else:
            self._update_last_switch()

    def restore_geometry(self):
        geo = self.store.settings.get("geometry")
        ok = False
        if isinstance(geo, (list, tuple)) and len(geo) == 4:
            x, y, w, h = [int(v) for v in geo]
            w, h = max(MIN_W, w), max(MIN_H, h)
            # 防止出现在已拔掉的显示器上，并限制在当前屏幕内
            for scr in QApplication.screens():
                avail = scr.availableGeometry()
                if avail.intersects(QRect(x, y, w, h)):
                    w = min(w, max(MIN_W, avail.width() - 16))
                    h = min(h, max(MIN_H, avail.height() - 40))
                    x = max(avail.left() + 8, min(x, avail.right() - w - 8))
                    y = max(avail.top() + 8, min(y, avail.bottom() - h - 8))
                    self.setGeometry(x, y, w, h)
                    ok = True
                    break
        if not ok:
            # 首次运行：按内容实际高度自适应，避免大片留白
            self.resize(DEFAULT_W, DEFAULT_H)
            try:
                hint = self.root.layout().sizeHint().height()
                h = max(MIN_H, min(720, hint + 6))
            except Exception:
                h = DEFAULT_H
            self.resize(DEFAULT_W, h)
            scr = QApplication.primaryScreen().availableGeometry()
            h = min(self.height(), max(MIN_H, scr.height() - 40))
            self.resize(min(DEFAULT_W, max(MIN_W, scr.width() - 16)), h)
            self.move(max(scr.left() + 8, scr.right() - self.width() - 24),
                      min(scr.top() + 80, max(scr.top() + 8, scr.bottom() - self.height() - 8)))

    def _save_geometry(self):
        g = self.geometry()
        self.store.set_setting("geometry", [g.x(), g.y(), g.width(), g.height()], notify=False)

    def flush_pending_geometry(self):
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save_geometry()

    def _close_quick_popup(self):
        popup = getattr(self, "_quick_popup", None)
        if popup is not None:
            self._quick_popup = None
            popup.close()
            popup.deleteLater()

    def moveEvent(self, e):
        super().moveEvent(e)
        self._close_quick_popup()
        self._close_unlock_popup()
        if hasattr(self, "_save_timer"):
            self._save_timer.start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._close_quick_popup()
        self._close_unlock_popup()
        if hasattr(self, "_handle"):
            self._handle.move(self.width() - self._handle.width() - 4,
                              self.height() - self._handle.height() - 4)
        if hasattr(self, "bg_label"):
            self.bg_label.setGeometry(0, 0, self.width(), self.height())
            if hasattr(self, "_bg_timer"):
                self._bg_timer.start()
        if hasattr(self, "_save_timer"):
            self._save_timer.start()
        self._update_scale()
        if hasattr(self, "classroom_lay"):
            self._apply_dual_layout()
        if getattr(self, "_handle", None) is not None:
            self._handle.raise_()

    # ------------------------------------------------------------ 界面
    def _custom_background_path(self) -> str:
        name = str(self.store.settings.get("background_image") or "")
        if not name:
            return ""
        return name if os.path.isabs(name) else os.path.join(app_dir(), name)

    def _render_custom_background(self):
        """把用户选择的 PNG 铺满窗口，并叠一层深色遮罩保证文字可读"""
        if not hasattr(self, "bg_label"):
            return
        path = self._custom_background_path()
        if not path or not os.path.exists(path):
            self._bg_key = None
            self.bg_label.hide()
            return
        w, h = self.width(), self.height()
        if w < 20 or h < 20:
            return
        dpr = float(self.devicePixelRatioF() or 1.0)
        opacity = float(self.store.settings.get("opacity", 0.65))
        try:
            stamp = os.stat(path).st_mtime_ns
        except OSError:
            self.bg_label.hide()
            return
        skin = theme.float_skin(self.store)
        key = (path, stamp, w, h, round(dpr, 2), round(opacity, 2), skin.key, skin.radius)
        if key == self._bg_key:
            return
        img = QImage(path)
        if img.isNull():
            self._bg_key = None
            self.bg_label.hide()
            return
        pw, ph = max(1, int(w * dpr)), max(1, int(h * dpr))
        scaled = img.scaled(pw, ph, Qt.KeepAspectRatioByExpanding,
                           Qt.SmoothTransformation)
        x = max(0, (scaled.width() - pw) // 2)
        y = max(0, (scaled.height() - ph) // 2)
        cropped = scaled.copy(x, y, pw, ph)

        canvas = QPixmap(pw, ph)
        canvas.fill(Qt.transparent)
        p = QPainter(canvas)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        radius = int(skin.radius * dpr)
        shape = QPainterPath()
        shape.addRoundedRect(0, 0, pw, ph, radius, radius)
        p.setClipPath(shape)
        p.setOpacity(max(0.25, min(0.85, 0.30 + opacity * 0.45)))
        p.drawImage(0, 0, cropped)
        p.setOpacity(1.0)
        veil = QLinearGradient(0, 0, 0, ph)
        veil.setColorAt(0.0, theme.color(skin.bg_a, .60))
        veil.setColorAt(1.0, theme.color(skin.bg_b or skin.bg_a, .74))
        p.fillRect(0, 0, pw, ph, veil)
        p.setClipping(False)
        border_color = QColor("#D5DBE2") if skin.kind == "fluent" else QColor(255, 255, 255, 38)
        p.setPen(QPen(border_color, max(1.0, dpr)))
        p.drawRoundedRect(0.5, 0.5, pw - 1, ph - 1, radius, radius)
        p.end()

        canvas.setDevicePixelRatio(dpr)
        self.bg_label.setGeometry(0, 0, w, h)
        self.bg_label.setPixmap(canvas)
        self.bg_label.show()
        self.bg_label.lower()
        self._bg_key = key

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.root = FloatPanel(self.store, self)
        self.root.setObjectName("root")
        self.root.setAttribute(Qt.WA_StyledBackground, True)
        outer.addWidget(self.root)

        lay = QVBoxLayout(self.root)
        lay.setContentsMargins(16, 12, 16, 10)
        lay.setSpacing(8)

        # ---- 标题栏
        self.bar = DragBar(self.root)
        bar_lay = QHBoxLayout(self.bar)
        bar_lay.setContentsMargins(0, 0, 0, 0)
        bar_lay.setSpacing(4)

        head_box = QVBoxLayout()
        head_box.setSpacing(1)
        head_box.setContentsMargins(0, 0, 0, 0)
        self.lb_title = QLabel("今日值日")
        self.lb_title.setObjectName("title")
        self.lb_date = QLabel("")
        self.lb_date.setObjectName("sub")
        head_box.addWidget(self.lb_title)
        head_box.addWidget(self.lb_date)
        bar_lay.addLayout(head_box)
        bar_lay.addStretch(1)

        from .ai_assistant import draw_avatar
        from PySide6.QtGui import QIcon
        self.buddy = QPushButton()
        self.buddy.setObjectName('iconBtn')
        self.buddy.setFixedSize(36, 36)
        self.buddy.setIcon(QIcon(draw_avatar(64, 'happy')))
        self.buddy.setIconSize(QSize(34,34))
        self.buddy.setAccessibleName('与小值聊天')
        self.buddy.setToolTip('与小值聊天 · 文字或语音')
        self.buddy.clicked.connect(self.open_assistant.emit)
        bar_lay.addWidget(self.buddy)
        self.btn_menu = QPushButton("⋯")
        self.btn_menu.setObjectName("iconBtn")
        self.btn_menu.setCursor(Qt.PointingHandCursor)
        self.btn_menu.setToolTip("更多")
        self.btn_menu.clicked.connect(self._show_menu)

        self.btn_hide = QPushButton("—")
        self.btn_hide.setObjectName("iconBtn")
        self.btn_hide.setCursor(Qt.PointingHandCursor)
        self.btn_hide.setToolTip("收起（最小化到托盘）")
        self.btn_hide.clicked.connect(self.hide_to_tray.emit)

        for b in (self.btn_menu, self.btn_hide):
            b.setFixedSize(40, 40)
            bar_lay.addWidget(b)

        lay.addWidget(self.bar)

        # ---- 可滚动内容
        self.scroll = QScrollArea(self.root)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setObjectName("scroll")

        self.body = QWidget()
        self.body.setObjectName("body")
        body_lay = QVBoxLayout(self.body)
        body_lay.setContentsMargins(0, 0, 4, 0)
        body_lay.setSpacing(10)

        # 教室值日卡片：轻点可从左侧快捷换组
        self.card_today = DutyCard()
        self.card_today.setObjectName("dutyCard")
        self.card_today.setAttribute(Qt.WA_StyledBackground, True)
        self.card_today.setToolTip("轻点快速切换教室值日组")
        self.card_today.clicked.connect(
            lambda: self._require_unlock(lambda: self._quick_switch("classroom")))
        cl = QVBoxLayout(self.card_today)
        cl.setContentsMargins(15, 11, 15, 13)
        cl.setSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.lb_dot_today = QLabel("●")
        self.lb_dot_today.setObjectName("cardDot")
        self.lb_dot_today.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lb_today_tag = QLabel("教室值日")
        self.lb_today_tag.setObjectName("cardLabel")
        self.lb_today_tag.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        row.addWidget(self.lb_dot_today)
        row.addWidget(self.lb_today_tag)
        row.addStretch(1)
        cl.addLayout(row)

        self.lb_members = QLabel("—")
        self.lb_members.setObjectName("dutyNames")
        self.lb_members.setWordWrap(True)
        self.lb_members.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        cl.addWidget(self.lb_members)

        self.classroom_lay = QVBoxLayout()
        self.classroom_lay.setContentsMargins(0, 0, 0, 0)
        self.classroom_lay.setSpacing(10)
        self.classroom_lay.addWidget(self.card_today)
        self.classroom_lay.addWidget(self._make_next_card())
        body_lay.addLayout(self.classroom_lay)
        self._dual_card.hide()

        # 清洁区根据当前排班显示一或两张卡片。
        self.area_box = QWidget()
        self.area_lay = QVBoxLayout(self.area_box)
        self.area_lay.setContentsMargins(0, 0, 0, 0)
        self.area_lay.setSpacing(6)
        body_lay.addWidget(self.area_box)

        # 被罚小组：独立于正式轮换，单独显示一张卡片；没有成员时隐藏。
        self.penalty_card = DutyCard()
        self.penalty_card.setObjectName("dutyCard")
        self.penalty_card.setAttribute(Qt.WA_StyledBackground, True)
        self.penalty_card.setCursor(Qt.ArrowCursor)
        self.penalty_card.setToolTip("被罚小组（不参与正式轮换）")
        pl = QVBoxLayout(self.penalty_card)
        pl.setContentsMargins(15, 11, 15, 13)
        pl.setSpacing(6)
        ptop = QHBoxLayout()
        ptop.setSpacing(6)
        self.lb_penalty_dot = QLabel("●")
        self.lb_penalty_dot.setObjectName("cardDot")
        self.lb_penalty_dot.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lb_penalty_tag = QLabel("被罚小组")
        self.lb_penalty_tag.setObjectName("cardLabel")
        self.lb_penalty_tag.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        ptop.addWidget(self.lb_penalty_dot)
        ptop.addWidget(self.lb_penalty_tag)
        ptop.addStretch(1)
        pl.addLayout(ptop)
        self.lb_penalty_names = QLabel("")
        self.lb_penalty_names.setObjectName("dutyNames")
        self.lb_penalty_names.setWordWrap(True)
        self.lb_penalty_names.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        pl.addWidget(self.lb_penalty_names)
        self.penalty_card.hide()
        body_lay.addWidget(self.penalty_card)

        body_lay.addStretch(1)

        self.scroll.setWidget(self.body)
        enable_touch_scroll(self.scroll)
        lay.addWidget(self.scroll, 1)

        # 距上次换组的时间（不自动换组，用来提醒老师）
        self.lb_last_switch = QLabel("距上次换组：")
        self.lb_last_switch.setObjectName("foot")
        self.lb_last_switch.setWordWrap(True)
        self.lb_last_switch.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        lay.addWidget(self.lb_last_switch)

        # 左下角虚化角色背景（本地素材；公开版缺失时自动隐藏）
        # 自定义背景层（本地 PNG；没有设置时隐藏）
        self.bg_label = QLabel(self.root)
        self.bg_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.bg_label.setGeometry(0, 0, self.width(), self.height())
        self.bg_label.hide()
        self.bg_label.lower()

        # 缩放手柄
        self._handle = ResizeHandle(self.root)
        self._handle.raise_()
        self._render_custom_background()

    def _quick_switch(self, kind: str):
        if self._web_only_locked():
            self._show_web_only_tip()
            return
        if kind not in self.store.visible_kinds:
            return
        self._close_quick_popup()
        groups = list(self.store.groups_for(kind))
        if not groups:
            return
        pg = self.store.penalty_group
        if pg:
            # 被罚小组也可一键接管本区域值日（选择后由被罚小组成员显示为教室值日/清洁区）
            groups.append({"id": "__penalty__", "name": pg.get("name") or "被罚小组",
                           "members": pg.get("members", "")})
        logging.info("打开快捷换组面板：%s，共 %d 组", kind, len(groups))
        plan = self.store.resolve()
        current = plan.classroom if kind == "classroom" else (
            plan.areas[0][1] if plan.areas else None)
        current_id = "__penalty__" if self.store.penalty_duty_active(kind) else (
            current.get("id") if current else None)
        title = "切换教室值日组" if kind == "classroom" else "切换清洁区值日组"
        popup = QuickGroupPopup(self, title, groups, current_id,
                                lambda gid: self._pick_group(kind, gid),
                                show_members=self.store.settings.get("show_members", True))
        self._quick_popup = popup
        scr = QApplication.screenAt(self.mapToGlobal(QPoint(0, 0)))
        if scr is None:
            scr = QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr is not None else QRect(0, 0, 1280, 720)
        popup.resize(292, min(popup.height(), max(220, avail.height() - 16)))
        x = self.x() - popup.width() - 8
        y = self.y() + 64
        if x < avail.left() + 8:
            x = self.x() + self.width() + 8
        x = max(avail.left() + 8, min(x, avail.right() - popup.width() - 8))
        y = max(avail.top() + 8, min(y, avail.bottom() - popup.height() - 8))
        popup.move(x, y)
        popup.show()
        popup.raise_()

    def _pick_group(self, kind: str, gid: str):
        if self._web_only_locked():
            self._show_web_only_tip()
            return
        logging.info("快捷面板选择：%s", kind)
        if gid == "__penalty__":
            try:
                self.store.apply_penalty_group_to(kind)
            except ValueError:
                return
            return
        if kind == "classroom":
            self.store.set_current_classroom(gid)
        else:
            self.store.set_current_cleaning(gid)

    def _show_menu(self):
        self._close_quick_popup()
        self._close_unlock_popup()
        m = QMenu(self)
        m.setObjectName("floatMenu")
        m.setStyleSheet(theme.menu_qss(theme.get(self.store.settings.get("skin"))))
        class_groups = self.store.groups_for("classroom")
        clean_groups = self.store.groups_for("cleaning")
        both = self.store.display_scope == "both"
        locked = self._switch_is_locked()
        web_locked = self._web_only_locked()
        next_text = f"换下一组（距上次 {self.store.last_switch_text}）"
        if web_locked:
            next_text += " · 仅网页换组"
        elif locked:
            next_text += " · 需解锁"
        act_next = QAction(next_text, m)
        act_next.setEnabled(not web_locked and any(self.store.groups_for(kind) for kind in self.store.visible_kinds))
        act_next.triggered.connect(self._advance)
        m.addAction(act_next)
        act_class = QAction("只换教室值日", m)
        act_class.setEnabled(not web_locked and bool(class_groups))
        act_class.setVisible(both)
        act_class.triggered.connect(lambda: self._advance_kind("classroom"))
        m.addAction(act_class)
        act_clean = QAction("只换清洁区值日", m)
        act_clean.setEnabled(not web_locked and bool(clean_groups))
        act_clean.setVisible(both)
        act_clean.triggered.connect(lambda: self._advance_kind("cleaning"))
        m.addAction(act_clean)

        if web_locked:
            info = QAction("仅网页换组已开启：请到网页控制台切换小组", m)
            info.setEnabled(False)
            m.addAction(info)

        m.addSeparator()
        act_top = QAction("悬浮窗置顶", m)
        act_top.setCheckable(True)
        act_top.setChecked(bool(self.store.settings.get("always_on_top", False)))
        act_top.toggled.connect(self.apply_topmost)
        m.addAction(act_top)

        act_fit = QAction("贴合内容高度", m)
        act_fit.triggered.connect(lambda: self._fit_to_content())
        m.addAction(act_fit)

        fixed = m.addAction("锁定位置")
        fixed.setCheckable(True)
        fixed.setChecked(bool(self.store.settings.get('position_locked')))
        fixed.toggled.connect(lambda on: self.store.set_setting('position_locked', on))
        act_through = QAction("鼠标穿透", m)
        act_through.setCheckable(True)
        act_through.setChecked(bool(self.store.settings.get("click_through", False)))
        act_through.toggled.connect(self.set_click_through)
        m.addAction(act_through)

        m.addSeparator()
        act_ai = QAction("叫出小值（AI 助手）…", m)
        act_ai.setVisible(bool(self.store.settings.get("ai_enabled", False)))
        act_ai.triggered.connect(self.open_assistant.emit)
        m.addAction(act_ai)

        m.addSeparator()
        act_tune = QAction("今日调整 / 设置…", m)
        act_tune.triggered.connect(self.open_settings.emit)
        m.addAction(act_tune)

        act_hide = QAction("最小化到托盘", m)
        act_hide.triggered.connect(self.hide_to_tray.emit)
        m.addAction(act_hide)

        m.addSeparator()
        act_quit = QAction("退出", m)
        act_quit.triggered.connect(self.quit_app.emit)
        m.addAction(act_quit)

        # 非阻塞弹出：不再用 exec() 进入嵌套事件循环。旧做法在某些触摸合成事件、
        # 或后台线程/托盘通知并发时会让菜单卡住或点不动。先关掉旧菜单再弹出。
        if self._menu is not None:
            try:
                self._menu.close()
                self._menu.deleteLater()
            except RuntimeError:
                pass
        self._menu = m
        m.aboutToHide.connect(lambda menu=m: self._menu_closed(menu))
        pos = self.btn_menu.mapToGlobal(QPoint(0, self.btn_menu.height() + 4))
        m.popup(pos)

    def _menu_closed(self, menu=None):
        m = self._menu
        if menu is not None and m is not menu:
            try:
                menu.deleteLater()
            except RuntimeError:
                pass
            return
        self._menu = None
        if m is not None:
            try:
                m.deleteLater()
            except RuntimeError:
                pass

    def _switch_is_locked(self) -> bool:
        return (self.store.float_switch_locked
                and time.monotonic() > self._switch_unlock_until)

    def _web_only_locked(self) -> bool:
        return bool(self.store.settings.get("web_only_switch", False))

    def _show_web_only_tip(self):
        QToolTip.showText(
            self.mapToGlobal(QPoint(self.width() // 2, max(0, self.height() // 2))),
            "仅网页换组已开启，请在网页控制台切换小组", self)

    def _require_unlock(self, action):
        if not self._switch_is_locked():
            action()
            return
        self._pending_switch = action
        QTimer.singleShot(80, self._show_unlock_popup)

    def _show_unlock_popup(self):
        if self._pending_switch is None or not self._switch_is_locked():
            return
        self._close_quick_popup()
        if self._unlock_popup is not None and self._unlock_popup.isVisible():
            self._unlock_popup.raise_()
            return
        if self._unlock_popup is not None:
            self._unlock_popup.deleteLater()
        popup = DirectionUnlockPopup(self, self._unlock_success)
        if self.store.settings.get("always_on_top", False):
            popup.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self._unlock_popup = popup
        scr = QApplication.screenAt(self.mapToGlobal(QPoint(0, 0)))
        if scr is None:
            scr = QApplication.primaryScreen()
        avail = scr.availableGeometry() if scr is not None else QRect(0, 0, 1280, 720)
        x = self.x() - popup.width() - 8
        if x < avail.left() + 8:
            x = self.x() + self.width() + 8
        x = max(avail.left() + 8, min(x, avail.right() - popup.width() - 8))
        y = self.y() + max(0, (self.height() - popup.height()) // 2)
        y = max(avail.top() + 8, min(y, avail.bottom() - popup.height() - 8))
        popup.move(x, y)
        popup.show()
        popup.raise_()

    def _unlock_success(self):
        self._switch_unlock_until = time.monotonic() + 300
        action = self._pending_switch
        self._pending_switch = None
        if action is not None:
            action()

    def _close_unlock_popup(self):
        if self._unlock_popup is not None and self._unlock_popup.isVisible():
            self._unlock_popup.close()
        self._pending_switch = None

    def _advance(self):
        if self._web_only_locked():
            self._show_web_only_tip()
            return
        self._require_unlock(lambda: self.store.advance())

    def _advance_kind(self, kind: str):
        if self._web_only_locked():
            self._show_web_only_tip()
            return
        self._require_unlock(lambda: self.store.advance(kind))

    # ------------------------------------------------------------ 样式
    def _update_scale(self):
        s = max(MIN_SCALE, min(MAX_SCALE, self.width() / BASE_W))
        if abs(s - self._scale) < 0.02:
            return
        self._scale = s
        self._apply_fonts()

    def _fs(self, base: float) -> float:
        return max(6.5, base * self._scale)

    def _apply_metrics(self):
        """按钮尺寸与边距跟着缩放，窗口才能继续缩小而不被布局撑住"""
        s = self._scale
        # 按钮不跟着缩到太小：触摸时需要足够的点击热区
        btn = int(round(min(44, max(34, 38 * s))))
        m = int(round(min(18, max(8, 15 * s))))
        self.btn_menu.setFixedSize(btn, btn)
        self.btn_hide.setFixedSize(btn, btn)
        self.bar.setMinimumHeight(int(round(min(48, max(30, 40 * s)))))
        if hasattr(self, "_handle") and self._handle is not None:
            side = int(round(min(34, max(18, 34 * s))))
            self._handle.setFixedSize(side, side)
            self._handle.move(self.width() - side - 4, self.height() - side - 4)
        lay = self.root.layout()
        if lay is not None:
            lay.setContentsMargins(m, max(5, int(m * 0.8)), m, max(4, int(m * 0.7)))
            lay.setSpacing(max(4, int(round(8 * s))))

    def _apply_fonts(self):
        self._apply_metrics()
        skin = theme.float_skin(self.store)
        self.lb_title.setFont(theme.font(skin.title_font, self._fs(12), True, skin.title_spacing))
        self.lb_date.setFont(ui_font(self._fs(9)))
        self.lb_today_tag.setFont(ui_font(self._fs(10.2), True))
        self.lb_dot_today.setFont(ui_font(self._fs(8), True))
        name_font = theme.font(skin.name_font, self._fs(16) * self.store.settings.get("float_scale", 1.0),
                               True, skin.name_spacing * self._scale)
        self.lb_members.setFont(name_font)
        self._dual_names.setFont(name_font)
        self._dual_tag.setFont(self.lb_today_tag.font())
        self._dual_dot.setFont(self.lb_dot_today.font())
        self.lb_last_switch.setFont(ui_font(self._fs(8.6)))
        self.lb_last_switch.setMinimumHeight(self.lb_last_switch.fontMetrics().height() + 2)
        for b in (self.btn_menu, self.btn_hide):
            b.setFont(ui_font(self._fs(12), True))
        for row in self._area_rows():
            row["dot"].setFont(ui_font(self._fs(8), True))
            row["label"].setFont(ui_font(self._fs(10.2), True))
            row["names"].setFont(name_font)
        self.lb_penalty_dot.setFont(ui_font(self._fs(8), True))
        self.lb_penalty_tag.setFont(ui_font(self._fs(10.2), True))
        self.lb_penalty_names.setFont(name_font)
        for i, card in enumerate([self.card_today, self._dual_card] +
                                 [row["widget"] for row in self._area_rows()] +
                                 [self.penalty_card]):
            card.skin = skin
            card.card_index = i if i < 2 else i - 1
            card.update()
        self.root.update()
        self._apply_qss()

    def _apply_qss(self):
        skin = theme.get(self.store.settings.get("skin"))
        if getattr(self, "_styled_skin", None) == skin.key:
            return
        self._styled_skin = skin.key
        light = skin.kind == "fluent"
        hover_bg = "rgba(0, 0, 0, 18)" if light else "rgba(255, 255, 255, 26)"
        press_bg = "rgba(0, 0, 0, 32)" if light else "rgba(255, 255, 255, 42)"
        scroll_bg = "rgba(0, 0, 0, 55)" if light else "rgba(255, 255, 255, 62)"
        self.setStyleSheet(f"""
            #title, #cardLabel, #dutyNames {{ color: {skin.text}; }}
            #sub {{ color: {skin.sub}; }}
            #cardDot {{ color: {skin.accent}; }}
            #foot {{ color: {skin.sub}; padding-right: 30px; }}
            QFrame#dutyCard {{ background: transparent; border: none; }}
            QPushButton#iconBtn {{
                background: transparent;
                border: none;
                border-radius: 12px;
                color: {skin.icon};
            }}
            QPushButton#iconBtn:hover {{ background: {hover_bg}; }}
            QPushButton#iconBtn:pressed {{ background: {press_bg}; }}
            QScrollArea, QWidget#body {{ background: transparent; border: none; }}
            QScrollBar:vertical {{
                background: transparent; width: 6px; margin: 2px 0 2px 0;
            }}
            QScrollBar::handle:vertical {{
                background: {scroll_bg};
                border-radius: 3px; min-height: 26px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)

    def _dual_on(self) -> bool:
        """双组同显开关（设置里的 layout == dual；不跟着 clean 区开关走）"""
        return self.store.show_classroom and self.store.settings.get("layout") == "dual"

    def _make_next_card(self) -> QWidget:
        """第二张卡：下一组（或并排两组时用 dual_groups 的第二组）"""
        card = DutyCard()
        card.setObjectName("dutyCard")
        card.setAttribute(Qt.WA_StyledBackground, True)
        card.setToolTip("轻点快速切到下一组")
        card.clicked.connect(self._second_card_clicked)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(15, 11, 15, 13)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        dot = QLabel("●")
        dot.setObjectName("cardDot")
        dot.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        label = QLabel("下一组")
        label.setObjectName("cardLabel")
        label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        top.addWidget(dot)
        top.addWidget(label)
        top.addStretch(1)
        names = QLabel("—")
        names.setObjectName("dutyNames")
        names.setWordWrap(True)
        names.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addLayout(top)
        lay.addWidget(names)

        self._dual_card = card
        self._dual_dot = dot
        self._dual_tag = label
        self._dual_names = names
        return card

    def _second_card_clicked(self):
        if self.store.paired:
            self._require_unlock(lambda: self._quick_switch("classroom"))
        else:
            self._advance_kind("classroom")

    def _sync_dual_card(self, plan) -> None:
        """双组模式：把第二组写进第二张卡；单组模式隐藏"""
        card = getattr(self, "_dual_card", None)
        if card is None:
            return
        self.lb_today_tag.setText("教室值日 1" if self.store.paired else "教室值日")
        self._dual_tag.setText("教室值日 2" if self.store.paired else "下一组")
        card.setToolTip(
            "仅网页换组已开启，请在网页控制台切换" if self._web_only_locked()
            else ("切换教室值日组" if self.store.paired else "轻点快速切到下一组"))
        if not self._dual_on():
            card.hide()
            return
        groups = self.store.dual_groups()
        nxt = groups[1] if len(groups) > 1 else None
        card.setVisible(nxt is not None)
        names = self._names_of(nxt)
        if getattr(self, "_dual_names", None) is not None:
            self._dual_names.setText(names or "暂未安排")

    def _apply_dual_layout(self) -> None:
        mode = self.store.settings.get("dual_mode") if self._dual_on() else "single"
        self.classroom_lay.setDirection(QVBoxLayout.LeftToRight if mode == "side" and self.width() >= 320
                                        else QVBoxLayout.TopToBottom)
        outer = self.body.layout()
        if mode == "current_next" and outer.indexOf(self._dual_card) < 0:
            self.classroom_lay.removeWidget(self._dual_card)
            outer.insertWidget(2, self._dual_card)
        elif mode != "current_next" and self.classroom_lay.indexOf(self._dual_card) < 0:
            outer.removeWidget(self._dual_card)
            self.classroom_lay.addWidget(self._dual_card)

    # ------------------------------------------------------------ 刷新
    def _area_rows(self):
        return getattr(self, "_rows", [])

    def _clear_area_rows(self):
        while self.area_lay.count():
            item = self.area_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self._rows = []

    def _names_of(self, group) -> str:
        """悬浮窗只显示人员姓名，不显示组名。"""
        if not group:
            return "暂未安排"
        if not self.store.settings.get("show_members", True):
            return "姓名已隐藏"
        members = split_members(group.get("members", ""))
        return "、".join(members) if members else "未填写姓名"

    def _update_last_switch(self):
        suffix = " · 仅网页换组" if self._web_only_locked() else ""
        self.lb_last_switch.setText("距上次换组：" + self.store.last_switch_text + suffix)

    def refresh(self):
        fixed = bool(self.store.settings.get('position_locked'))
        self.setProperty('position_locked', fixed)
        resize_locked = bool(self.store.settings.get('float_resize_locked', False))
        self.setProperty('resize_locked', resize_locked)
        self._handle.setVisible(not resize_locked)
        if resize_locked:
            self.setMinimumSize(120, 120)
        else:
            self.setMinimumSize(MIN_W, MIN_H)
        self.bar.setCursor(Qt.ArrowCursor if fixed else Qt.OpenHandCursor)
        self.buddy.setVisible(bool(self.store.settings.get('ai_enabled')))
        if (bool(self.windowFlags() & Qt.WindowStaysOnTopHint) != bool(self.store.settings.get("always_on_top"))
            or bool(self.windowFlags() & Qt.WindowTransparentForInput) != bool(self.store.settings.get('click_through'))):
            self._apply_window_flags()
        self._close_quick_popup()
        if not self.store.float_switch_locked:
            self._close_unlock_popup()
            self._switch_unlock_until = 0.0
        plan = self.store.resolve()
        show_members = bool(self.store.settings.get("show_members", True))
        cid = plan.classroom.get("id") if plan.classroom else None
        qid = plan.areas[0][1].get("id") if plan.areas and plan.areas[0][1] else None
        pair = (cid, qid)
        pair_changed = self._last_pair is not None and pair != self._last_pair
        members_changed = (self._last_show_members is not None
                           and show_members != self._last_show_members)

        settings = self.store.settings
        date_text = " ".join(text for key, text in (("show_date", plan.date_cn),
                                                    ("show_weekday", plan.weekday_cn))
                             if settings.get(key, True))
        self.lb_date.setText(date_text)
        self.lb_date.setVisible(bool(date_text))
        self.lb_last_switch.setVisible(settings.get("show_elapsed", True))
        web_only = self._web_only_locked()
        self.card_today.setToolTip(
            "仅网页换组已开启，请在网页控制台切换" if web_only else "轻点快速切换教室值日组")
        self.card_today.setVisible(self.store.show_classroom)
        self.lb_members.setText(self._names_of(plan.classroom))
        self._sync_dual_card(plan)
        self._apply_dual_layout()

        self.area_box.setVisible(self.store.show_cleaning)
        if len(self._area_rows()) != len(plan.areas):
            self._clear_area_rows()
            for i, (_, group) in enumerate(plan.areas, 1):
                title = f"清洁区 {i}" if len(plan.areas) > 1 else "清洁区"
                self.area_lay.addWidget(self._make_area_row({"name": title}, group))
        else:
            for row, (_, group) in zip(self._area_rows(), plan.areas):
                row["names"].setText(self._names_of(group))

        pg = self.store.penalty_group
        # 被罚小组同一时间只显示一处：被切为教室/清洁区值日时，它已经显示在该区域卡片里，
        # 不再另外显示独立的被罚小组卡片。
        show_penalty_card = bool(pg) and not self.store.penalty_duty_kind()
        self.penalty_card.setVisible(show_penalty_card)
        if show_penalty_card:
            self.lb_penalty_tag.setText(pg.get("name") or "被罚小组")
            self.lb_penalty_names.setText(
                ("、".join(split_members(pg.get("members", ""))) or "未填写姓名")
                if show_members else "姓名已隐藏")
        self._last_pair = pair
        self._last_show_members = show_members
        self._update_last_switch()
        self._apply_fonts()
        if pair_changed:
            self._animate_switch()
        if hasattr(self, "_bg_timer"):
            self._bg_timer.start()
        # 等这一轮布局完成后再量高度，避免刚换文字/卡片时量到旧高度
        full_fit = pair_changed or members_changed
        QTimer.singleShot(0, lambda full=full_fit: self._fit_to_content(shrink_only=not full))
        # 布局稳定后再量一次（隐藏的卡片刚显示时 sizeHint 还是 0）
        QTimer.singleShot(30, lambda: self._fit_to_content())

    def _anim_on(self, key: str = "anim_switch") -> bool:
        """动画总开关 + 分项开关；低性能模式下一律关闭"""
        s = self.store.settings
        if not bool(s.get("anim_enabled", True)):
            return False
        if bool(s.get("anim_low_power", False)):
            return False
        return bool(s.get(key, True))

    def _animate_switch(self):
        """换组时让内容淡入，给出切换反馈"""
        if not self._anim_on("anim_switch"):
            self._clear_fade_effect()
            return
        try:
            if self._fade_anim is not None:
                self._fade_anim.stop()
            self._clear_fade_effect()
            effect = QGraphicsOpacityEffect(self.body)
            self.body.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", self)
            anim.setDuration(280)
            anim.setStartValue(0.15)
            anim.setEndValue(1.0)
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.finished.connect(lambda a=anim: self._finish_fade(a))
            self._fade_effect = effect
            self._fade_anim = anim
            anim.start()
        except Exception:
            pass

    def _clear_fade_effect(self):
        if self._fade_anim is not None:
            try:
                self._fade_anim.stop()
            except Exception:
                pass
            self._fade_anim.deleteLater()
            self._fade_anim = None
        if self._fade_effect is not None:
            try:
                self.body.setGraphicsEffect(None)
            except Exception:
                pass
            self._fade_effect = None

    def _finish_fade(self, anim):
        if self._fade_anim is not anim:
            return
        self._clear_fade_effect()

    def _make_area_row(self, area, group) -> QWidget:
        card = DutyCard()
        card.setObjectName("dutyCard")
        card.setAttribute(Qt.WA_StyledBackground, True)
        card.setToolTip("轻点快速切换清洁区值日组")
        card.clicked.connect(
            lambda: self._require_unlock(lambda: self._quick_switch("cleaning")))
        lay = QVBoxLayout(card)
        lay.setContentsMargins(15, 11, 15, 13)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        dot = QLabel("●")
        dot.setObjectName("cardDot")
        dot.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        label = QLabel(area.get("name", "清洁区"))
        label.setObjectName("cardLabel")
        label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        top.addWidget(dot)
        top.addWidget(label)
        top.addStretch(1)
        names = QLabel(self._names_of(group))
        names.setObjectName("dutyNames")
        names.setWordWrap(True)
        names.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        lay.addLayout(top)
        lay.addWidget(names)

        self._rows = getattr(self, "_rows", []) + [
            {"dot": dot, "label": label, "names": names, "widget": card}]
        return card

    # ------------------------------------------------------------ 显示
    def hideEvent(self, e):
        self._close_quick_popup()
        self._close_unlock_popup()
        self._switch_unlock_until = 0.0
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        # 恢复的旧高度可能小于当前内容，显示时补足，避免卡片被裁切
        QTimer.singleShot(0, lambda: self._fit_to_content(expand_only=True))
        if self._anim_on("anim_entrance") and not self._entrance_done:
            self._entrance_done = True
            QTimer.singleShot(0, self._animate_entrance)

    def _animate_entrance(self):
        """首次显示时整体淡入 + 轻微上浮，避免突然出现"""
        try:
            start = self.pos()
            effect = QGraphicsOpacityEffect(self.root)
            self.root.setGraphicsEffect(effect)
            fade = QPropertyAnimation(effect, b"opacity", self)
            fade.setDuration(260)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setEasingCurve(QEasingCurve.OutCubic)
            move = QPropertyAnimation(self, b"pos", self)
            move.setDuration(260)
            move.setStartValue(start + QPoint(0, 14))
            move.setEndValue(start)
            move.setEasingCurve(QEasingCurve.OutCubic)

            def done():
                try:
                    self.root.setGraphicsEffect(None)
                except Exception:
                    pass
                self._entrance_anims = []

            fade.finished.connect(done)
            self._entrance_anims = [fade, move]
            fade.start()
            move.start()
        except Exception:
            pass

    def show_and_raise(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.refresh()
        self._fit_to_content(expand_only=True)
