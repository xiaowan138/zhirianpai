# -*- coding: utf-8 -*-
"""悬浮窗：半透明圆角竖向卡片，可拖动、可缩放、可置顶"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMenu, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .data import Store, split_members
from .theme import MENU_QSS, ui_font
from .touch import enable_touch_scroll

MIN_W, MIN_H = 268, 240
DEFAULT_W, DEFAULT_H = 344, 380
BASE_W = 344.0  # 字号缩放基准宽度


class DragBar(QWidget):
    """标题栏：按住拖动窗口（优先使用系统级拖动，触屏和鼠标都顺滑）"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._press: Optional[QPoint] = None
        self._win_pos: Optional[QPoint] = None
        self.setMinimumHeight(44)
        self.setCursor(Qt.OpenHandCursor)

    def mousePressEvent(self, e):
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
        if self._press is None or not (e.buttons() & Qt.LeftButton):
            return super().mouseMoveEvent(e)
        delta = e.globalPosition().toPoint() - self._press
        if delta.manhattanLength() > 2:
            self.setCursor(Qt.ClosedHandCursor)
        self.window().move(self._win_pos + delta)

    def mouseReleaseEvent(self, e):
        self._press = None
        self.setCursor(Qt.OpenHandCursor)
        super().mouseReleaseEvent(e)


class ResizeHandle(QWidget):
    """右下角缩放手柄（触屏热区放大）"""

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
        pen = QPen(QColor(255, 255, 255, 95))
        pen.setWidth(2)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        w, h = self.width(), self.height()
        for i, off in enumerate((6, 11, 16)):
            p.drawLine(w - off, h - 8, w - 8, h - off)
        p.end()

    def mousePressEvent(self, e):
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


class FloatWindow(QWidget):
    open_settings = Signal()
    hide_to_tray = Signal()
    quit_app = Signal()

    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self._scale = 1.0
        self._font_cache: dict = {}
        self._last_pair = None
        self._last_show_members = None
        self._fade_effect = None
        self._fade_anim = None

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

        self.refresh()

        # 高度贴合内容，避免部署后出现大片空白
        self._fit_to_content()

    def _fit_to_content(self, shrink_only: bool = False):
        """按实际内容计算合适高度（QScrollArea 的 sizeHint 不反映内容，需用卡片计算）"""
        try:
            self.root.layout().activate()
            self.card_today.layout().activate()
            self.area_box.layout().activate()
            body_lay = self.body.layout()
            body_h = (self.card_today.sizeHint().height()
                      + self.area_box.sizeHint().height()
                      + body_lay.spacing()
                      + body_lay.contentsMargins().top()
                      + body_lay.contentsMargins().bottom())
            lay = self.root.layout()
            m = lay.contentsMargins()
            sp = lay.spacing()
            h = (m.top() + m.bottom()
                 + self.bar.sizeHint().height()
                 + body_h
                 + self.lb_last_switch.sizeHint().height()
                 + sp * 3 + 16)
        except Exception:
            return
        max_h = 760
        try:
            scr = QApplication.primaryScreen()
            if scr is not None:
                max_h = max(MIN_H, scr.availableGeometry().height() - 80)
        except Exception:
            pass
        h = max(MIN_H, min(760, max_h, h))
        if shrink_only and h >= self.height() - 6:
            return
        if abs(self.height() - h) > 2:
            self.resize(self.width(), h)

    # ------------------------------------------------------------ 基础
    def _flags(self):
        f = Qt.FramelessWindowHint | Qt.Tool
        if self.store.settings.get("always_on_top", True):
            f |= Qt.WindowStaysOnTopHint
        return f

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
            # 防止出现在已拔掉的显示器上
            for scr in QApplication.screens():
                if scr.availableGeometry().intersects(QRect(x, y, w, h)):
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
            self.move(scr.right() - DEFAULT_W - 24, scr.top() + 80)

    def _save_geometry(self):
        g = self.geometry()
        self.store.set_setting("geometry", [g.x(), g.y(), g.width(), g.height()], notify=False)

    def moveEvent(self, e):
        super().moveEvent(e)
        if hasattr(self, "_save_timer"):
            self._save_timer.start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "_handle"):
            self._handle.move(self.width() - self._handle.width() - 4,
                              self.height() - self._handle.height() - 4)
        if hasattr(self, "_save_timer"):
            self._save_timer.start()
        self._update_scale()

    # ------------------------------------------------------------ 界面
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.root = QWidget(self)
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

        # 教室值日卡片：与清洁区使用同一种信息结构，只展示姓名
        self.card_today = QFrame()
        self.card_today.setObjectName("dutyCard")
        self.card_today.setAttribute(Qt.WA_StyledBackground, True)
        cl = QVBoxLayout(self.card_today)
        cl.setContentsMargins(15, 11, 15, 13)
        cl.setSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.lb_dot_today = QLabel("●")
        self.lb_dot_today.setObjectName("cardDot")
        self.lb_today_tag = QLabel("教室值日")
        self.lb_today_tag.setObjectName("cardLabel")
        row.addWidget(self.lb_dot_today)
        row.addWidget(self.lb_today_tag)
        row.addStretch(1)
        cl.addLayout(row)

        self.lb_members = QLabel("—")
        self.lb_members.setObjectName("dutyNames")
        self.lb_members.setWordWrap(True)
        cl.addWidget(self.lb_members)

        body_lay.addWidget(self.card_today)

        # 清洁区合并为一张卡片，不显示具体区域名称
        self.area_box = QWidget()
        self.area_lay = QVBoxLayout(self.area_box)
        self.area_lay.setContentsMargins(0, 0, 0, 0)
        self.area_lay.setSpacing(6)
        body_lay.addWidget(self.area_box)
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

        # 缩放手柄
        self._handle = ResizeHandle(self.root)
        self._handle.raise_()

    def _show_menu(self):
        m = QMenu(self)
        m.setObjectName("floatMenu")
        m.setStyleSheet(MENU_QSS)
        act_next = QAction(f"换下一组（距上次 {self.store.last_switch_text}）", m)
        act_next.setEnabled(bool(self.store.groups))
        act_next.triggered.connect(self._advance)
        m.addAction(act_next)
        act_class = QAction("只换教室值日", m)
        act_class.setEnabled(bool(self.store.groups))
        act_class.triggered.connect(lambda: self._advance_kind("classroom"))
        m.addAction(act_class)
        act_clean = QAction("只换清洁区值日", m)
        act_clean.setEnabled(bool(self.store.groups))
        act_clean.triggered.connect(lambda: self._advance_kind("cleaning"))
        m.addAction(act_clean)

        m.addSeparator()
        act_top = QAction("悬浮窗置顶", m)
        act_top.setCheckable(True)
        act_top.setChecked(bool(self.store.settings.get("always_on_top", True)))
        act_top.toggled.connect(self.apply_topmost)
        m.addAction(act_top)

        act_fit = QAction("贴合内容高度", m)
        act_fit.triggered.connect(lambda: self._fit_to_content())
        m.addAction(act_fit)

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

        m.exec(self.btn_menu.mapToGlobal(QPoint(0, self.btn_menu.height() + 4)))

    def _advance(self):
        self.store.advance()

    def _advance_kind(self, kind: str):
        self.store.advance(kind)

    # ------------------------------------------------------------ 样式
    def _update_scale(self):
        s = max(0.80, min(1.75, self.width() / BASE_W))
        if abs(s - self._scale) < 0.02:
            return
        self._scale = s
        self._apply_fonts()

    def _fs(self, base: float) -> float:
        return max(7.5, base * self._scale)

    def _apply_fonts(self):
        self.lb_title.setFont(ui_font(self._fs(12), True))
        self.lb_date.setFont(ui_font(self._fs(9)))
        self.lb_today_tag.setFont(ui_font(self._fs(10.2), True))
        self.lb_dot_today.setFont(ui_font(self._fs(8), True))
        self.lb_members.setFont(ui_font(self._fs(16), True))
        self.lb_last_switch.setFont(ui_font(self._fs(8.6)))
        self.lb_last_switch.setMinimumHeight(self.lb_last_switch.fontMetrics().height() + 2)
        for b in (self.btn_menu, self.btn_hide):
            b.setFont(ui_font(self._fs(12), True))
        for row in self._area_rows():
            row["dot"].setFont(ui_font(self._fs(8), True))
            row["label"].setFont(ui_font(self._fs(10.2), True))
            row["names"].setFont(ui_font(self._fs(16), True))
        self._apply_qss()

    def _apply_qss(self):
        a = int(255 * float(self.store.settings.get("opacity", 0.82)))
        r = int(18 * min(1.3, self._scale))
        card_r = int(13 * min(1.3, self._scale))
        self.setStyleSheet(f"""
            #root {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(44, 44, 52, {a}),
                    stop:1 rgba(20, 20, 24, {a}));
                border: 1px solid rgba(255, 255, 255, 34);
                border-radius: {r}px;
            }}
            #title {{ color: #f7f7fa; }}
            #sub {{ color: #b1b1ba; }}
            #cardLabel {{ color: #cfd8e8; }}
            #cardDot {{ color: #7fa8ff; }}
            #dutyNames {{ color: #ffffff; }}
            #section {{ color: #a3a3a8; padding-top: 2px; }}
            #foot {{ color: rgba(205, 205, 214, 0.72); padding-right: 30px; }}
            QFrame#dutyCard {{
                background: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 16);
                border-radius: {card_r}px;
            }}
            QPushButton#iconBtn {{
                background: transparent;
                border: none;
                border-radius: 12px;
                color: #c7c7cc;
            }}
            QPushButton#iconBtn:hover {{ background: rgba(255, 255, 255, 22); }}
            QPushButton#iconBtn:pressed {{ background: rgba(255, 255, 255, 36); }}
            QScrollArea, QWidget#body {{ background: transparent; border: none; }}
            QScrollBar:vertical {{
                background: transparent; width: 6px; margin: 2px 0 2px 0;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(255, 255, 255, 48);
                border-radius: 3px; min-height: 26px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)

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
        self.lb_last_switch.setText("距上次换组：" + self.store.last_switch_text)

    def refresh(self):
        plan = self.store.resolve()
        show_members = bool(self.store.settings.get("show_members", True))
        cid = plan.classroom.get("id") if plan.classroom else None
        qid = plan.areas[0][1].get("id") if plan.areas and plan.areas[0][1] else None
        pair = (cid, qid)
        pair_changed = self._last_pair is not None and pair != self._last_pair
        members_changed = (self._last_show_members is not None
                           and show_members != self._last_show_members)

        self.lb_date.setText(f"{plan.date_cn} {plan.weekday_cn}")
        self.lb_members.setText(self._names_of(plan.classroom))

        # 清洁区合并展示，不显示具体区域名称
        self._clear_area_rows()
        area_names: list[str] = []
        has_cleaning_group = False
        for _area, group in plan.areas:
            if not group:
                continue
            has_cleaning_group = True
            area_names.extend(split_members(group.get("members", "")))
        combined_group = {"members": "、".join(area_names)} if has_cleaning_group else None
        self.area_lay.addWidget(self._make_area_row({"name": "清洁区"}, combined_group))

        self._last_pair = pair
        self._last_show_members = show_members
        self._update_last_switch()
        self._apply_fonts()
        if pair_changed:
            self._animate_switch()
        # 等这一轮布局完成后再量高度，避免刚换文字/卡片时量到旧高度
        full_fit = pair_changed or members_changed
        QTimer.singleShot(0, lambda full=full_fit: self._fit_to_content(shrink_only=not full))

    def _animate_switch(self):
        """换组时让内容淡入，给出切换反馈"""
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
        card = QFrame()
        card.setObjectName("dutyCard")
        card.setAttribute(Qt.WA_StyledBackground, True)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(15, 11, 15, 13)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        dot = QLabel("●")
        dot.setObjectName("cardDot")
        label = QLabel(area.get("name", "清洁区"))
        label.setObjectName("cardLabel")
        top.addWidget(dot)
        top.addWidget(label)
        top.addStretch(1)
        names = QLabel(self._names_of(group))
        names.setObjectName("dutyNames")
        names.setWordWrap(True)
        lay.addLayout(top)
        lay.addWidget(names)

        self._rows = getattr(self, "_rows", []) + [
            {"dot": dot, "label": label, "names": names, "widget": card}]
        return card

    # ------------------------------------------------------------ 显示
    def show_and_raise(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.refresh()
