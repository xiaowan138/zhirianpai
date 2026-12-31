# -*- coding: utf-8 -*-
"""触屏滑动滚动：QScrollArea / QTableWidget 等滚动区域支持手指拖动和惯性

Windows 触摸一体机上，手指拖动不一定合成鼠标事件，所以同时处理：
- 鼠标拖动（普通鼠标 / 部分合成鼠标的触摸）
- 原生 QTouchEvent（Windows 触摸屏）
轻点不滚动时，把点击转发给下面的按钮、输入框等控件，避免触屏不能操作。
"""
from __future__ import annotations

import logging
import time

from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from shiboken6 import isValid
from PySide6.QtWidgets import (QAbstractButton, QAbstractScrollArea, QAbstractSpinBox,
                               QApplication, QComboBox, QLineEdit, QScrollArea,
                               QSlider, QWidget)

INTERACTIVE = (QAbstractButton, QComboBox, QLineEdit, QSlider, QAbstractSpinBox)

START_DISTANCE = 6.0      # 鼠标拖动阈值
TOUCH_START_DISTANCE = 14.0   # 手指点击常有小幅抖动，触摸阈值放宽，保证开关能点中
MAX_FLICK = 3.2           # 惯性最大速度（像素/毫秒）
FRICTION = 0.86           # 每帧速度衰减（越小停得越快）
INERTIA_GAIN = 0.75       # 松手后的惯性力度
_TOUCH_SEEN = False
_LAST_TOUCH = None


def _remember_touch(point):
    global _LAST_TOUCH
    _LAST_TOUCH = (time.monotonic(), point)


class TouchDragScroller(QObject):
    """把鼠标/触摸拖动翻译成滚动条移动；轻点仍转发给原控件。"""

    def __init__(self, area: QAbstractScrollArea, *, max_flick: float = MAX_FLICK,
                 friction: float = FRICTION, gain: float = INERTIA_GAIN):
        super().__init__(area)
        self._max_flick = max(0.4, float(max_flick))
        self._friction = max(0.70, min(0.98, float(friction)))
        self._gain = max(0.0, min(1.2, float(gain)))
        self.area = area
        self._viewport = area.viewport()
        self._content = area.widget() if isinstance(area, QScrollArea) else None
        self._targets = [self._viewport]
        if self._content is not None:
            self._targets.append(self._content)
        for w in self._targets:
            w.setAttribute(Qt.WA_AcceptTouchEvents, True)
            w.installEventFilter(self)
        # 正文里的输入框、列表、按钮在触屏上会抢先拿到 TouchUpdate（比如 QLineEdit
        # 把手指拖动当成选字），导致外层滚动区收不到事件。这里把内容区所有后代控件
        # 都纳入触摸过滤，并用 ChildAdded 覆盖刷新时重建出来的新行。
        if self._content is not None:
            self._content.installEventFilter(self)
            for w in self._content.findChildren(QWidget):
                self._watch(w)

        # 鼠标拖动状态
        self._pressed = False
        self._dragging = False
        self._press_global = QPointF()
        self._last_global = QPointF()
        self._press_v = 0
        self._press_h = 0
        self._velocity = 0.0
        self._clock = QElapsedTimer()
        self._last_touch_at = 0.0

        # 触摸状态
        self._touch_active = False
        self._touch_dragging = False
        self._touch_global = QPointF()
        self._touch_last = QPointF()
        self._touch_target = None
        self._touch_slider = None

        self._inertia = QTimer(self)
        self._inertia.setInterval(16)
        self._inertia.timeout.connect(self._step_inertia)

    def _mine(self, obj) -> bool:
        if any(obj is t for t in self._targets):
            return True
        content = self._content
        if content is None or not isValid(content) or not isValid(obj):
            return False
        try:
            return isinstance(obj, QWidget) and (obj is content or content.isAncestorOf(obj))
        except RuntimeError:
            return False

    def _watch(self, widget: QWidget) -> None:
        if widget is None:
            return
        try:
            widget.setAttribute(Qt.WA_AcceptTouchEvents, True)
            widget.installEventFilter(self)
        except RuntimeError:
            pass

    # ---------------------------------------------------------------- 工具
    def _ancestor(self, widget, cls):
        while widget is not None:
            if isinstance(widget, cls):
                return widget
            widget = widget.parentWidget()
        return None

    def _deep_child(self, widget, pos: QPointF):
        """在滚动区内部找手指下面最深的控件（不依赖窗口层叠）"""
        child = widget.childAt(pos.toPoint())
        while child is not None and child is not widget:
            pos = QPointF(child.mapFrom(widget, pos.toPoint()))
            widget = child
            child = widget.childAt(pos.toPoint())
        return widget

    def _send_mouse(self, target, typ, global_pos: QPointF, buttons) -> None:
        if target is None or not isValid(target):
            return
        local = target.mapFromGlobal(global_pos.toPoint())
        ev = QMouseEvent(typ, QPointF(local), QPointF(global_pos),
                         Qt.LeftButton if typ != QEvent.MouseMove else Qt.NoButton,
                         buttons, Qt.NoModifier)
        QApplication.sendEvent(target, ev)

    def _reset_touch(self) -> None:
        self._touch_active = False
        self._touch_dragging = False
        self._touch_target = None
        self._touch_slider = None

    # ---------------------------------------------------------------- 事件
    def eventFilter(self, obj, ev):
        if not self._mine(obj):
            return False
        et = ev.type()

        # ---------------- 原生触摸
        if et in (QEvent.TouchBegin, QEvent.TouchUpdate,
                  QEvent.TouchEnd, QEvent.TouchCancel):
            return self._handle_touch(ev, obj)
        if et == QEvent.ChildAdded and obj is self._content:
            child = ev.child()
            if isinstance(child, QWidget):
                self._watch(child)
                for w in child.findChildren(QWidget):
                    self._watch(w)
            return False

        # ---------------- 鼠标
        if et in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) \
                and ev.button() == Qt.LeftButton:
            # 原生触摸已经处理过这次滑动时，忽略 Windows 随后合成的鼠标拖动；
            # 自己转发给控件的鼠标事件（source 为 NotSynthesized）要放行
            source = getattr(ev, "source", None)
            if (source is not None
                    and source() != Qt.MouseEventNotSynthesized
                    and time.monotonic() - self._last_touch_at < 0.6):
                logging.info("忽略触摸合成的鼠标拖动")
                self._pressed = False
                self._dragging = False
                return True
            self._inertia.stop()
            self._pressed = True
            self._dragging = False
            self._press_global = ev.globalPosition()
            self._last_global = self._press_global
            self._press_v = self.area.verticalScrollBar().value()
            self._press_h = self.area.horizontalScrollBar().value()
            self._velocity = 0.0
            self._clock.start()
            return False

        if et == QEvent.MouseMove and self._pressed:
            if not (ev.buttons() & Qt.LeftButton):
                self._pressed = False
                self._dragging = False
                return False
            pos = ev.globalPosition()
            delta = pos - self._press_global
            if not self._dragging:
                if abs(delta.x()) < START_DISTANCE and abs(delta.y()) < START_DISTANCE:
                    return False
                self._dragging = True

            dt = max(1, self._clock.restart())
            dy = pos.y() - self._last_global.y()
            instant = max(-self._max_flick, min(self._max_flick, -dy / dt))
            self._velocity = self._velocity * 0.7 + instant * 0.3
            self._last_global = pos

            self._set_positions(self._press_v - delta.y(), self._press_h - delta.x())
            return True

        if et == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton:
            was_dragging = self._dragging
            self._pressed = False
            self._dragging = False
            if was_dragging:
                self._start_inertia()
                return True
            return False

        return False

    def _handle_touch(self, ev, obj) -> bool:
        global _TOUCH_SEEN
        self._last_touch_at = time.monotonic()
        if not _TOUCH_SEEN:
            logging.info("收到原生触摸事件，触摸滑动已启用")
            _TOUCH_SEEN = True
        et = ev.type()
        if ev.pointCount():
            _remember_touch(ev.points()[0].globalPosition())
        if et == QEvent.TouchBegin:
            self._inertia.stop()
            if ev.pointCount() != 1:
                self._reset_touch()
                return True
            p = ev.points()[0]
            self._touch_active = True
            self._touch_dragging = False
            self._touch_global = p.globalPosition()
            self._touch_last = self._touch_global
            self._press_v = self.area.verticalScrollBar().value()
            self._press_h = self.area.horizontalScrollBar().value()
            self._velocity = 0.0
            self._clock.start()

            self._touch_target = self._target_at(p.globalPosition())
            w = self._touch_target
            if w is not None and hasattr(w, "touch_begin"):
                w.touch_begin()
            self._touch_slider = self._ancestor(w, QSlider) if w is not None else None
            if self._touch_slider is not None:
                # 滑块需要持续拖动，直接把触摸翻译成鼠标按住拖动
                self._touch_slider.setFocus(Qt.MouseFocusReason)
                self._send_mouse(self._touch_slider, QEvent.MouseButtonPress,
                                 self._touch_global, Qt.LeftButton)
            return True

        if et == QEvent.TouchUpdate:
            if not self._touch_active:
                return True
            if ev.pointCount() != 1:
                # 多指触碰（缩放/误触）时取消本次滚动，避免松手后误点
                if self._touch_slider is not None:
                    self._send_mouse(self._touch_slider, QEvent.MouseButtonRelease,
                                     self._touch_last, Qt.NoButton)
                self._reset_touch()
                return True
            p = ev.points()[0]
            if self._touch_slider is not None:
                self._send_mouse(self._touch_slider, QEvent.MouseMove,
                                 p.globalPosition(), Qt.LeftButton)
                return True

            pos = p.globalPosition()
            delta = pos - self._touch_global
            if not self._touch_dragging:
                if abs(delta.x()) < TOUCH_START_DISTANCE and abs(delta.y()) < TOUCH_START_DISTANCE:
                    return True
                self._touch_dragging = True

            dt = max(1, self._clock.restart())
            dy = pos.y() - self._touch_last.y()
            instant = max(-self._max_flick, min(self._max_flick, -dy / dt))
            self._velocity = self._velocity * 0.7 + instant * 0.3
            self._touch_last = pos
            self._set_positions(self._press_v - delta.y(), self._press_h - delta.x())
            return True

        if et == QEvent.TouchEnd:
            if not self._touch_active:
                self._reset_touch()
                return True
            p = ev.points()[0] if ev.pointCount() else None
            if self._touch_target is not None and not isValid(self._touch_target):
                self._reset_touch()
                return True
            if self._touch_target is not None and hasattr(self._touch_target, "touch_end"):
                self._touch_target.touch_end()
            if self._touch_slider is not None:
                gp = p.globalPosition() if p is not None else self._touch_global
                self._send_mouse(self._touch_slider, QEvent.MouseButtonRelease,
                                 gp, Qt.NoButton)
            elif self._touch_dragging:
                logging.info("触摸滑动结束：速度 %.2f px/ms", self._velocity)
                self._start_inertia()
            else:
                w = self._touch_target
                if w is not None:
                    logging.info("触摸轻点：%s", w.__class__.__name__)
                    if w.focusPolicy() != Qt.NoFocus:
                        w.setFocus(Qt.MouseFocusReason)
                    if isinstance(w, QAbstractButton):
                        # 开关/按钮直接触发 click()，不依赖合成鼠标，触屏更可靠
                        w.click()
                    elif hasattr(w, "touch_click"):
                        # 可点击卡片：直接走触摸回调，避免合成鼠标松开把弹出面板关掉
                        logging.info("触摸卡片：%s", w.__class__.__name__)
                        w.touch_click()
                    elif isinstance(w, QComboBox):
                        # 触摸轻点下拉框直接展开，避免合成鼠标在部分系统上不触发
                        w.showPopup()
                    else:
                        self._send_mouse(w, QEvent.MouseButtonPress,
                                         self._touch_global, Qt.LeftButton)
                        self._send_mouse(w, QEvent.MouseButtonRelease,
                                         self._touch_global, Qt.NoButton)
            self._reset_touch()
            return True

        # TouchCancel
        if self._touch_slider is not None:
            self._send_mouse(self._touch_slider, QEvent.MouseButtonRelease,
                             self._touch_global, Qt.NoButton)
        if self._touch_target is not None and isValid(self._touch_target) and hasattr(self._touch_target, "touch_end"):
            self._touch_target.touch_end()
        self._reset_touch()
        return True

    # ---------------------------------------------------------------- 滚动
    def _set_positions(self, vertical: float, horizontal: float) -> None:
        vb = self.area.verticalScrollBar()
        if vb.maximum() > vb.minimum():
            vb.setValue(int(round(vertical)))
        hb = self.area.horizontalScrollBar()
        if hb.maximum() > hb.minimum():
            hb.setValue(int(round(horizontal)))

    def _start_inertia(self) -> None:
        self._velocity *= self._gain
        vb = self.area.verticalScrollBar()
        if vb.maximum() > vb.minimum() and abs(self._velocity) > 0.15:
            self._inertia.start()

    def _step_inertia(self) -> None:
        if abs(self._velocity) < 0.02:
            self._inertia.stop()
            self._velocity = 0.0
            return
        vb = self.area.verticalScrollBar()
        if vb.maximum() <= vb.minimum():
            self._inertia.stop()
            self._velocity = 0.0
            return
        before = vb.value()
        vb.setValue(int(round(before + self._velocity * self._inertia.interval())))
        if vb.value() == before:
            self._inertia.stop()
            self._velocity = 0.0
            return
        self._velocity *= self._friction

    def _target_at(self, global_pos: QPointF):
        """按全局坐标找触摸下面最深的子控件（不依赖事件由哪个控件收到）。"""
        root = self._content or self._viewport
        local = root.mapFromGlobal(global_pos.toPoint())
        child = self._deep_child(root, QPointF(local))
        if child is root:
            # 有些控件（输入框、文本区）会自己接收触摸事件，此时从窗口层级再确认一次
            w = QApplication.widgetAt(global_pos.toPoint())
            if w is not None and (root is w or root.isAncestorOf(w)):
                return w
        return child


class TouchTapForwarder(QObject):
    """给不在滚动区里的控件补上原生触摸：标题栏拖动、页签、按钮、输入框等

    滚动区仍由 TouchDragScroller 处理；本类只接管不在滚动区内的触摸，
    把手指动作翻译成鼠标按下/移动/松开，避免依赖 Windows 的鼠标合成。
    """

    MOVE_DISTANCE = 10.0

    def __init__(self, app: QApplication):
        super().__init__(app)
        self.app = app
        self._active = False
        self._target: QWidget | None = None
        self._role = ""
        self._role_widget: QWidget | None = None
        self._window: QWidget | None = None
        self._window_pos = None
        self._window_size = None
        self._start = QPointF()
        self._last = QPointF()
        self._moved = False
        app.installEventFilter(self)

    # ---------------------------------------------------------------- 工具
    @staticmethod
    def _in_scroller(widget: QWidget | None) -> bool:
        """只在滚动内容/视口上跳过，滚动条、页签等仍交给全局触摸处理"""
        target = widget
        w = widget
        while w is not None:
            sc = getattr(w, "_touch_scroller", None)
            if sc is not None:
                if target is sc._viewport or sc._viewport.isAncestorOf(target):
                    return True
                if sc._content is not None and (
                        target is sc._content or sc._content.isAncestorOf(target)):
                    return True
            w = w.parentWidget()
        return False

    @staticmethod
    def _deep_child(widget: QWidget | None, global_pos: QPointF):
        """沿窗口层级往下找手指正下方最深的控件

        半透明无边框窗口上 QApplication.widgetAt() 常返回 None，
        不能只靠它定位，否则触摸总是落在窗口本身、按钮点不动。
        """
        w = widget
        if w is None:
            return None
        for _ in range(24):
            local = w.mapFromGlobal(global_pos.toPoint())
            child = w.childAt(local)
            if child is None or child is w or child is w.window() and child is not w:
                break
            w = child
        return w

    @staticmethod
    def _find_role(widget: QWidget | None):
        """从手指下的控件往上找拖动/缩放角色；碰到可交互控件就停手

        标题栏里的「⋯ / —」按钮属于 DragBar（touch_role=move），
        手指点它们时不能当成拖动窗口，必须让按钮自己接收点击。
        """
        w = widget
        while w is not None:
            if isinstance(w, INTERACTIVE):
                return None, ""
            role = getattr(w, "touch_role", "")
            if role in ("move", "resize"):
                return w, role
            w = w.parentWidget()
        return None, ""

    @staticmethod
    def _send_mouse(target: QWidget, typ, global_pos: QPointF, buttons) -> None:
        if target is None or not isValid(target):
            return
        local = target.mapFromGlobal(global_pos.toPoint())
        button = Qt.LeftButton if typ in (QEvent.MouseButtonPress,
                                          QEvent.MouseButtonDblClick,
                                          QEvent.MouseButtonRelease) else Qt.NoButton
        ev = QMouseEvent(typ, QPointF(local), QPointF(global_pos),
                         button, buttons, Qt.NoModifier)
        QApplication.sendEvent(target, ev)

    def _cancel(self) -> None:
        if self._active and self._role == "" and self._target is not None and isValid(self._target):
            if isinstance(self._target, QAbstractButton):
                self._target.setDown(False)
                self._reset()
                return
            self._send_mouse(self._target, QEvent.MouseButtonRelease,
                             self._last, Qt.NoButton)
        self._reset()

    def _reset(self) -> None:
        self._active = False
        self._target = None
        self._role = ""
        self._role_widget = None
        self._window = None
        self._window_pos = None
        self._window_size = None
        self._moved = False

    # ---------------------------------------------------------------- 事件
    def eventFilter(self, obj, ev):
        et = ev.type()
        if et in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                  QEvent.MouseButtonDblClick):
            source = getattr(ev, "source", None)
            if (source is not None and source() != Qt.MouseEventNotSynthesized
                    and _LAST_TOUCH is not None and time.monotonic() - _LAST_TOUCH[0] < 0.55
                    and (_LAST_TOUCH[1] - ev.globalPosition()).manhattanLength() < 36):
                target = QApplication.widgetAt(ev.globalPosition().toPoint())
                w = target
                while w is not None:
                    if isinstance(w, QAbstractButton):
                        logging.info("忽略触摸合成的按钮点击")
                        return True
                    w = w.parentWidget()
            return False
        if et not in (QEvent.TouchBegin, QEvent.TouchUpdate,
                      QEvent.TouchEnd, QEvent.TouchCancel):
            return False

        if ev.pointCount():
            _remember_touch(ev.points()[0].globalPosition())
        if et == QEvent.TouchBegin:
            self._reset()
            if ev.pointCount() != 1:
                return False
            p = ev.points()[0]
            gp = p.globalPosition()
            target = QApplication.widgetAt(gp.toPoint())
            if target is None and isinstance(obj, QWidget):
                target = obj
            target = self._deep_child(target, gp) or target
            if target is None or self._in_scroller(target):
                return False

            self._active = True
            self._target = target
            self._start = gp
            self._last = gp
            role_widget, role = self._find_role(target)
            if role:
                self._role = role
                self._role_widget = role_widget
                self._window = role_widget.window()
                self._window_pos = self._window.pos()
                self._window_size = self._window.size()
                logging.info("触摸%s：%s",
                             "移动窗口" if role == "move" else "缩放窗口",
                             role_widget.__class__.__name__)
            else:
                logging.info("触摸控件：%s", target.__class__.__name__)
                win = target.window()
                if win is not None and not win.isActiveWindow():
                    win.activateWindow()
                if target.focusPolicy() != Qt.NoFocus:
                    target.setFocus(Qt.MouseFocusReason)
                self._send_mouse(target, QEvent.MouseButtonPress, gp, Qt.LeftButton)
            ev.accept()
            return True

        if not self._active:
            return False

        if et == QEvent.TouchCancel:
            self._cancel()
            ev.accept()
            return True

        if ev.pointCount() != 1:
            self._cancel()
            ev.accept()
            return True

        gp = ev.points()[0].globalPosition()
        delta = gp - self._start

        if et == QEvent.TouchUpdate:
            if self._role == "move":
                if not self._moved and delta.manhattanLength() > 4:
                    self._moved = True
                if self._moved and self._window is not None and not self._window.property("position_locked"):
                    self._window.move(self._window_pos + delta.toPoint())
            elif self._role == "resize":
                if self._window is not None and self._window_size is not None:
                    w = max(self._window.minimumWidth(),
                            self._window_size.width() + int(delta.x()))
                    h = max(self._window.minimumHeight(),
                            self._window_size.height() + int(delta.y()))
                    self._window.resize(w, h)
            else:
                if not self._moved and delta.manhattanLength() > self.MOVE_DISTANCE:
                    self._moved = True
                if self._moved:
                    self._send_mouse(self._target, QEvent.MouseMove, gp, Qt.LeftButton)
            self._last = gp
            ev.accept()
            return True

        # TouchEnd
        if self._role == "":
            if self._moved and isinstance(self._target, QAbstractButton):
                self._cancel()
                ev.accept()
                return True
            self._send_mouse(self._target, QEvent.MouseButtonRelease,
                             gp, Qt.NoButton)
        self._reset()
        ev.accept()
        return True


def enable_global_touch(app: QApplication | None = None) -> None:
    """安装全局触摸转发（幂等）"""
    app = app or QApplication.instance()
    if app is None:
        return
    if getattr(app, "_touch_forwarder", None) is None:
        app._touch_forwarder = TouchTapForwarder(app)


def enable_touch_scroll(area: QAbstractScrollArea, *,
                        max_flick: float | None = None,
                        friction: float | None = None,
                        gain: float | None = None) -> TouchDragScroller:
    """给滚动区域启用触屏拖动（幂等，可重复调用）。

    指定 max_flick / friction / gain 时总是应用到已有实例，便于单独调整
    快捷切换面板的滑动速度；都不指定时只创建一次。
    """
    scroller = getattr(area, "_touch_scroller", None)
    if scroller is None:
        kwargs = {}
        if max_flick is not None:
            kwargs["max_flick"] = max_flick
        if friction is not None:
            kwargs["friction"] = friction
        if gain is not None:
            kwargs["gain"] = gain
        scroller = TouchDragScroller(area, **kwargs)
        area._touch_scroller = scroller
    else:
        if max_flick is not None:
            scroller._max_flick = max(0.4, float(max_flick))
        if friction is not None:
            scroller._friction = max(0.70, min(0.98, float(friction)))
        if gain is not None:
            scroller._gain = max(0.0, min(1.2, float(gain)))
    return scroller
