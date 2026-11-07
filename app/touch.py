# -*- coding: utf-8 -*-
"""触屏滑动滚动：QScrollArea / QTableWidget 等滚动区域支持手指拖动和惯性

Windows 触摸一体机上，手指拖动不一定合成鼠标事件，所以同时处理：
- 鼠标拖动（普通鼠标 / 部分合成鼠标的触摸）
- 原生 QTouchEvent（Windows 触摸屏）
轻点不滚动时，把点击转发给下面的按钮、输入框等控件，避免触屏不能操作。
"""
from __future__ import annotations

import logging

from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (QAbstractButton, QAbstractScrollArea, QApplication,
                               QComboBox, QScrollArea, QSlider)

START_DISTANCE = 6.0      # 鼠标拖动阈值
TOUCH_START_DISTANCE = 14.0   # 手指点击常有小幅抖动，触摸阈值放宽，保证开关能点中
MAX_FLICK = 8.0           # 惯性最大速度（像素/毫秒）
FRICTION = 0.92           # 每帧速度衰减
_TOUCH_SEEN = False


class TouchDragScroller(QObject):
    """把鼠标/触摸拖动翻译成滚动条移动；轻点仍转发给原控件。"""

    def __init__(self, area: QAbstractScrollArea):
        super().__init__(area)
        self.area = area
        self._viewport = area.viewport()
        self._content = area.widget() if isinstance(area, QScrollArea) else None
        self._targets = [self._viewport]
        if self._content is not None:
            self._targets.append(self._content)
        for w in self._targets:
            w.setAttribute(Qt.WA_AcceptTouchEvents, True)
            w.installEventFilter(self)

        # 鼠标拖动状态
        self._pressed = False
        self._dragging = False
        self._press_global = QPointF()
        self._last_global = QPointF()
        self._press_v = 0
        self._press_h = 0
        self._velocity = 0.0
        self._clock = QElapsedTimer()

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
        return any(obj is t for t in self._targets)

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

        # ---------------- 鼠标
        if et in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) \
                and ev.button() == Qt.LeftButton:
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
            instant = max(-MAX_FLICK, min(MAX_FLICK, -dy / dt))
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
        if not _TOUCH_SEEN:
            logging.info("收到原生触摸事件，触摸滑动已启用")
            _TOUCH_SEEN = True
        et = ev.type()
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

            self._touch_target = self._deep_child(obj, p.position())
            w = self._touch_target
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
            instant = max(-MAX_FLICK, min(MAX_FLICK, -dy / dt))
            self._velocity = self._velocity * 0.7 + instant * 0.3
            self._touch_last = pos
            self._set_positions(self._press_v - delta.y(), self._press_h - delta.x())
            return True

        if et == QEvent.TouchEnd:
            if not self._touch_active:
                self._reset_touch()
                return True
            p = ev.points()[0] if ev.pointCount() else None
            if self._touch_slider is not None:
                gp = p.globalPosition() if p is not None else self._touch_global
                self._send_mouse(self._touch_slider, QEvent.MouseButtonRelease,
                                 gp, Qt.NoButton)
            elif self._touch_dragging:
                self._start_inertia()
            else:
                w = self._touch_target
                if w is not None:
                    if w.focusPolicy() != Qt.NoFocus:
                        w.setFocus(Qt.MouseFocusReason)
                    if isinstance(w, QAbstractButton):
                        # 开关/按钮直接触发 click()，不依赖合成鼠标，触屏更可靠
                        w.click()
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
        self._velocity *= FRICTION


def enable_touch_scroll(area: QAbstractScrollArea) -> None:
    """给滚动区域启用触屏拖动（幂等，可重复调用）"""
    if getattr(area, "_touch_scroller", None) is None:
        area._touch_scroller = TouchDragScroller(area)
