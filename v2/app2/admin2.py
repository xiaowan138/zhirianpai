# -*- coding: utf-8 -*-
"""V2 管理界面

左导航 + 纸张卡片式内容区。所有可点元素 >= 44px。
页面：当前值日 / 小组设置 / 外观 / 提醒 / 隐私与密码 / 更换记录 / 设置
"""
from __future__ import annotations

import datetime as _dt
from typing import Dict, List, Optional

from PySide6.QtCore import (QEvent, QEventLoop, QPoint, QPointF, QRect, QRectF, QSize, Qt,
                            QTimer, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractScrollArea, QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QScrollArea, QSizePolicy, QSpinBox,
                               QVBoxLayout, QWidget)

from . import __version__, theme
from .data import Store, elapsed_text, members_text, split_members
from .theme import Skin
from .widgets import (CardFrame, Dot, IconButton, PillLabel, SketchButton, SketchSlider,
                      SketchSwitch, SkinPanel, draw_icon, hbox)


# ------------------------------------------------------------------ 基础

class NavItem(QWidget):
    clicked = Signal(int)

    def __init__(self, index: int, text: str, skin: Skin, parent=None):
        super().__init__(parent)
        self.index = index
        self.text = text
        self.skin = skin
        self.active = False
        self.setFixedHeight(46)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumWidth(120)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def set_active(self, on: bool) -> None:
        if self.active != on:
            self.active = on
            self.update()

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.index)
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        skin = self.skin
        r = QRectF(self.rect()).adjusted(2, 3, -2, -3)
        A = theme.ADMIN
        if self.active:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(A["ink"]))
            p.drawRoundedRect(r, 7, 7)
        p.setFont(theme.font("yahei", 11.5, self.active))
        p.setPen(QColor("#FAF7EF") if self.active else QColor(A["sub"]))
        p.drawText(QRectF(r.left() + 14, r.top(), r.width() - 30, r.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, self.text)
        if self.active:
            p.setFont(theme.font("yahei", 12, True))
            p.drawText(QRectF(r.right() - 22, r.top(), 16, r.height()),
                       Qt.AlignCenter, "›")
        p.end()


class SectionTitle(QWidget):
    def __init__(self, title: str, sub: str = "", skin: Optional[Skin] = None, parent=None):
        super().__init__(parent)
        self.title = title
        self.sub = sub
        self.skin = skin or theme.get(theme.DEFAULT_SKIN)
        self.setFixedHeight(56 if sub else 34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        A = theme.ADMIN
        p.setFont(theme.font("kai", 16, True, 0.6))
        p.setPen(QColor(A["ink"]))
        p.drawText(QRectF(0, 0, self.width(), 30), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        if self.sub:
            p.setFont(theme.font("yahei", 9.5))
            p.setPen(QColor(A["sub"]))
            p.drawText(QRectF(0, 30, self.width(), 20), Qt.AlignLeft | Qt.AlignVCenter, self.sub)
        p.end()


class TextField(QLineEdit):
    """手绘输入框（44px 高，触屏友好）"""

    def __init__(self, skin: Skin, text: str = "", placeholder: str = "", parent=None):
        super().__init__(text, parent)
        self.skin = skin
        self.setPlaceholderText(placeholder)
        self.setMinimumHeight(44)
        self.setFont(theme.font("yahei", 11))
        self.setStyleSheet("QLineEdit { background: transparent; border: none; padding: 0 10px; }")
        self._pad = 10

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        skin = self.skin
        p.setPen(Qt.NoPen)
        p.setBrush(theme.color("#FFFFFF" if skin.kind in ("paper", "sticky", "kraft", "exercise")
                               else "#000000", 0.85 if skin.kind in ("paper", "sticky", "kraft",
                                                                     "exercise") else 0.22))
        p.drawRoundedRect(r, 6, 6)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.color(skin.accent if self.hasFocus() else "#2B2B2B",
                                  1.0 if self.hasFocus() else 0.25),
                      2.0 if self.hasFocus() else 1.2))
        p.drawRoundedRect(r, 6, 6)
        p.end()
        super().paintEvent(e)


class MultiField(QPlainTextEdit):
    """多行输入（批量粘贴姓名）"""

    def __init__(self, skin: Skin, placeholder: str = "", parent=None):
        super().__init__(parent)
        self.skin = skin
        self.setPlaceholderText(placeholder)
        self.setMinimumHeight(120)
        self.setFont(theme.font("yahei", 10.5))
        self.setStyleSheet("QPlainTextEdit { background: transparent; border: none; padding: 8px 10px; }")

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        skin = self.skin
        p.setPen(Qt.NoPen)
        p.setBrush(theme.color("#FFFFFF" if skin.kind in ("paper", "sticky", "kraft", "exercise")
                               else "#000000", 0.85 if skin.kind in ("paper", "sticky", "kraft",
                                                                     "exercise") else 0.22))
        p.drawRoundedRect(r, 6, 6)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(theme.color(skin.accent if self.hasFocus() else "#2B2B2B",
                                  1.0 if self.hasFocus() else 0.25),
                      2.0 if self.hasFocus() else 1.2))
        p.drawRoundedRect(r, 6, 6)
        p.end()
        super().paintEvent(e)


class SkinChip(QWidget):
    """外观页的皮肤缩略选择卡"""

    picked = Signal(str)

    def __init__(self, skin_info: Skin, active: bool, parent=None):
        super().__init__(parent)
        self.info = skin_info
        self.active = active
        self.setFixedHeight(96)
        self.setMinimumWidth(150)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if self.rect().contains(e.position().toPoint()):
            self.picked.emit(self.info.key)
        super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        preview = QRectF(r.left() + 8, r.top() + 8, 62, 80)
        theme.paint_panel(p, preview, self.info, 1.0)
        # 预览里的两条卡片
        for i in range(2):
            cr = QRectF(preview.left() + 6, preview.top() + 20 + i * 26, preview.width() - 12, 20)
            theme.paint_card(p, cr, self.info, i)
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color(self.info.accent))
            p.drawEllipse(QPointF(cr.left() + 8, cr.top() + 7), 2, 2)
            p.setPen(QPen(theme.color(self.info.text, 0.85), 3.0))
            p.drawLine(QPointF(cr.left() + 15, cr.top() + 11),
                       QPointF(cr.right() - 8, cr.top() + 11))

        p.setFont(theme.font("yahei", 11, True))
        p.setPen(theme.color("#2B2B2B" if self.info.kind != "kraft" else "#3C2E1E"))
        p.drawText(QRectF(preview.right() + 12, r.top() + 12, r.width() - preview.width() - 26, 20),
                   Qt.AlignLeft | Qt.AlignVCenter, self.info.name)
        p.setFont(theme.font("yahei", 9))
        p.setPen(QColor(120, 113, 103))
        fm = QFontMetricsF(p.font())
        sub = fm.elidedText(self.info.desc, Qt.ElideRight,
                            int(r.width() - preview.width() - 26))
        p.drawText(QRectF(preview.right() + 12, r.top() + 34,
                          r.width() - preview.width() - 26, 18),
                   Qt.AlignLeft | Qt.AlignVCenter, sub)

        if self.active:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#2F5D50"), 2.4))
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 8, 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#2F5D50"))
            p.drawEllipse(QPointF(r.right() - 12, r.top() + 12), 7, 7)
            draw_icon(p, "check", QRectF(r.right() - 18, r.top() + 6, 12, 12), QColor("#FFFFFF"), 1.6)
        p.end()


class GroupRow(QWidget):
    """小组列表的一行：拖动排序 + 点开编辑"""

    edit_requested = Signal(str, str)       # gid, target
    delete_requested = Signal(str, str)
    move_requested = Signal(str, str, int)

    def __init__(self, g: dict, index: int, target: str, skin: Skin, is_current: bool,
                 parent=None):
        super().__init__(parent)
        self.g = g
        self.index = index
        self.target = target
        self.skin = skin
        self.is_current = is_current
        self.setFixedHeight(58)
        self.setCursor(Qt.PointingHandCursor)
        self._drag_y: Optional[float] = None
        self._moved = False

    def mousePressEvent(self, e):
        self._drag_y = e.position().y()
        self._moved = False

    def mouseMoveEvent(self, e):
        if self._drag_y is not None and abs(e.position().y() - self._drag_y) > 24:
            self._moved = True

    def mouseReleaseEvent(self, e):
        if self._drag_y is not None and not self._moved:
            self.edit_requested.emit(self.g["id"], self.target)
        self._drag_y = None

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        skin = self.skin
        r = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        A = theme.ADMIN
        if self.is_current:
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color(A["accent"], 0.10))
            p.drawRoundedRect(r.adjusted(2, 1, -2, -1), 6, 6)
        # 分隔虚线
        p.setPen(QPen(QColor(A["line"]), 1.0, Qt.DashLine))
        p.drawLine(QPointF(r.left() + 8, r.bottom()), QPointF(r.right() - 8, r.bottom()))

        p.setFont(theme.font("kai", 13, True))
        p.setPen(QColor(A["danger"]))
        p.drawText(QRectF(r.left() + 14, r.top(), 30, r.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, str(self.index + 1))

        p.setFont(theme.font("yahei", 11.5, True))
        p.setPen(QColor(A["ink"]))
        p.drawText(QRectF(r.left() + 48, r.top(), 110, r.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, self.g.get("name", ""))

        names = split_members(self.g.get("members", ""))
        p.setFont(theme.font("yahei", 10.5))
        p.setPen(QColor(A["sub"]))
        fm = QFontMetricsF(p.font())
        text = fm.elidedText("、".join(names) if names else "（未填写成员）", Qt.ElideRight,
                             int(r.width() - 200))
        p.drawText(QRectF(r.left() + 166, r.top(), r.width() - 200, r.height()),
                   Qt.AlignLeft | Qt.AlignVCenter, text)

        if self.is_current:
            p.setFont(theme.font("yahei", 9, True))
            p.setPen(QColor(A["accent"]))
            p.drawText(QRectF(r.right() - 74, r.top(), 44, r.height()),
                       Qt.AlignRight | Qt.AlignVCenter, "值日中")

        draw_icon(p, "drag", QRectF(r.right() - 26, r.top() + 20, 18, 18),
                  QColor(A["line"]), 1.4)
        p.end()


# ------------------------------------------------------------------ 主窗口

class AdminWindow(QWidget):
    changed = Signal()

    PAGES = ["current", "groups", "appearance", "remind", "privacy", "history", "settings"]
    PAGE_TITLES = ["当前值日", "小组设置", "外观", "提醒", "隐私与密码", "更换记录", "设置"]

    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self.store = store
        self.skin = theme.get(store.settings.get("skin", theme.DEFAULT_SKIN))
        self._page = 0
        self._nav: List[NavItem] = []
        self.setWindowTitle("值日安排 · 管理")
        self.setMinimumSize(520, 420)
        self.resize(880, 660)
        # 管理界面是浅色纸面，默认文字统一用深墨色
        A = theme.ADMIN
        self.setStyleSheet(
            f"QLabel {{ color: {A['ink']}; background: transparent; }}"
            f"QLineEdit, QPlainTextEdit, QSpinBox {{ color: {A['ink']}; }}"
            f"QSpinBox {{ background: #FFFFFF; border: 1px solid {A['line']};"
            f" border-radius: 6px; padding: 2px 6px; min-height: 36px; }}"
            f"QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}"
            f"QScrollBar::handle:vertical {{ background: {A['line']};"
            f" border-radius: 5px; min-height: 40px; }}"
            f"QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}"
        )
        self._build()
        store.changed.connect(self._on_store_changed)

    # ------------------------------------------------------------ 构建
    def _build(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.nav = QWidget()
        self.nav.setFixedWidth(148)
        nav_lay = QVBoxLayout(self.nav)
        nav_lay.setContentsMargins(10, 16, 10, 12)
        nav_lay.setSpacing(3)
        for i, t in enumerate(self.PAGE_TITLES):
            item = NavItem(i, t, self.skin)
            item.clicked.connect(self.set_page)
            self._nav.append(item)
            nav_lay.addWidget(item)
        nav_lay.addStretch(1)
        self.lb_version = QLabel(f"V{__version__}")
        self.lb_version.setFont(theme.font("yahei", 9))
        self.lb_version.setAlignment(Qt.AlignCenter)
        nav_lay.addWidget(self.lb_version)
        root.addWidget(self.nav)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.body.setAttribute(Qt.WA_StyledBackground, False)
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(22, 18, 22, 22)
        self.body_lay.setSpacing(12)
        self.scroll.setWidget(self.body)
        root.addWidget(self.scroll, 1)

        self._clear_body()
        self.set_page(0)

    def _clear_body(self) -> None:
        """清空内容区：先把控件从布局摘掉并隐藏，再 deferred 销毁"""
        while self.body_lay.count():
            item = self.body_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
            elif item.layout() is not None:
                self._drop_layout(item.layout())
        # 强制立即处理 deleteLater 队列里已排队的控件，
        # 保证下一次切页时不会和旧控件抢焦点/重叠
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    @staticmethod
    def _drop_layout(lay) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()
            elif item.layout() is not None:
                AdminWindow._drop_layout(item.layout())

    # ------------------------------------------------------------ 导航
    def set_page(self, index: int) -> None:
        self._page = index
        for i, n in enumerate(self._nav):
            n.set_active(i == index)
        self._clear_body()
        self._cur_cards = []          # 旧页面的卡片引用一律作废
        builder = {
            0: self._page_current,
            1: self._page_groups,
            2: self._page_appearance,
            3: self._page_remind,
            4: self._page_privacy,
            5: self._page_history,
            6: self._page_settings,
        }[index]
        builder()
        self.body_lay.addStretch(1)
        self.scroll.verticalScrollBar().setValue(0)
        if index == 0:
            self.refresh_current()

    # ------------------------------------------------------------ 页：当前值日
    def _page_current(self) -> None:
        self.body_lay.addWidget(SectionTitle("当前值日", "轻点卡片可切换小组", self.skin))
        card = self._panel()
        lay = card.layout()

        self._cur_cards = []          # 每次重建页面都要清空，避免引用已删除控件
        self.lb_elapsed = QLabel(f"距上次换组 {self.store.elapsed()}")
        self.lb_elapsed.setFont(theme.font("yahei", 10.5))
        lay.addWidget(self.lb_elapsed)

        row = QHBoxLayout()
        row.setSpacing(12)
        self._cur_cards = []
        for kind, label in (("classroom", "教室值日"), ("cleaning", "清洁区")):
            box = self._cur_card(kind, label)
            row.addWidget(box, 1)
        lay.addLayout(row)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        b_adv = SketchButton("换下一组", self.skin, primary=True)
        b_adv.clicked.connect(lambda: self.store.advance("both"))
        b_c = SketchButton("只换教室", self.skin)
        b_c.clicked.connect(lambda: self.store.advance("classroom"))
        b_q = SketchButton("只换清洁区", self.skin)
        b_q.clicked.connect(lambda: self.store.advance("cleaning"))
        for b in (b_adv, b_c, b_q):
            btns.addWidget(b)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.body_lay.addWidget(card)

    def _cur_card(self, kind: str, label: str) -> QWidget:
        skin = self.skin
        card = CardFrame(skin, 0 if kind == "classroom" else 1)
        card.setMinimumHeight(120)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(Dot(skin, shape={"chalk": "square", "kraft": "bar"}.get(skin.kind, "dot")))
        A = theme.ADMIN
        lb = QLabel(label)
        lb.setFont(theme.font("yahei", 10.5, True))
        lb.setStyleSheet(f"QLabel {{ color: {A['ink']}; }}")
        head.addWidget(lb)
        head.addStretch(1)
        gname = QLabel("")
        gname.setFont(theme.font("yahei", 10))
        gname.setStyleSheet(f"QLabel {{ color: {A['sub']}; }}")
        head.addWidget(gname)
        lay.addLayout(head)
        names = QLabel("")
        names.setWordWrap(True)
        names.setStyleSheet(f"QLabel {{ color: {A['ink']}; }}")
        names.setFont(theme.font("yahei", 15, True))
        lay.addWidget(names)
        card.clicked.connect(lambda k=kind: self._pick_group(k))
        card._labels = (lb, gname, names)
        self._cur_cards.append((kind, card))
        return card

    def _pick_group(self, kind: str) -> None:
        from .picker import QuickPicker
        if getattr(self, "_admin_picker", None):
            self._admin_picker.close()
        self._admin_picker = QuickPicker(self, self.store, self.skin, kind)
        self._admin_picker.chosen.connect(lambda k, gid: self.store.set_current(k, gid))
        self._admin_picker.popup_near(self)
        self._admin_picker.show()

    # ------------------------------------------------------------ 页：小组设置
    def _page_groups(self) -> None:
        mode = self.store.settings.get("group_mode", "shared")
        self.body_lay.addWidget(SectionTitle(
            "小组设置",
            "粘贴一整列姓名即可自动分组；点一行改名，长按拖不动时用箭头微调" if mode == "shared"
            else "教室与清洁区各自维护名单", self.skin))

        # 模式切换
        row = QHBoxLayout()
        row.setSpacing(8)
        lb = QLabel("名单模式")
        lb.setFont(theme.font("yahei", 10.5))
        row.addWidget(lb)
        for key, text in (("shared", "共用一份"), ("separate", "分开两套")):
            b = SketchButton(text, self.skin, primary=(mode == key))
            b.setMinimumWidth(110)
            b.clicked.connect(lambda _=False, k=key: self.store.set_group_mode(k))
            row.addWidget(b)
        row.addStretch(1)
        self.body_lay.addLayout(row)

        targets = [("shared", "教室小组")]
        if mode == "separate":
            targets = [("shared", "教室小组"), ("cleaning_separate", "清洁区小组")]
        for target, title in targets:
            self.body_lay.addWidget(self._group_list_panel(target, title))

        # 批量粘贴
        self.body_lay.addWidget(self._bulk_panel())

    def _group_list_panel(self, target: str, title: str) -> QWidget:
        card = self._panel()
        lay = card.layout()
        head = QHBoxLayout()
        t = QLabel(title)
        t.setFont(theme.font("yahei", 12, True))
        head.addWidget(t)
        head.addStretch(1)
        add = SketchButton("添加一组", self.skin, height=40)
        add.clicked.connect(lambda: self._add_group(target))
        head.addWidget(add)
        lay.addLayout(head)

        groups = self.store.state["q_groups"] if target == "cleaning_separate" \
            else self.store.state["groups"]
        cur = self.store.state["current"]
        for i, g in enumerate(groups):
            is_cur = g["id"] in (cur.get("classroom"), cur.get("cleaning"))
            row = GroupRow(g, i, target, self.skin, is_cur)
            row.edit_requested.connect(self._edit_group)
            row.move_requested.connect(self.store.move_group)
            lay.addWidget(row)
        return card

    def _add_group(self, target: str) -> None:
        g = self.store.add_group(target)
        self._edit_group(g["id"], target)

    def _edit_group(self, gid: str, target: str) -> None:
        from .dialogs import GroupDialog
        gid_obj = self.store.group_by_id(gid)
        if not gid_obj:
            return
        dlg = GroupDialog(self, self.skin, gid_obj, target)
        if dlg.exec():
            name, members = dlg.result_values()
            self.store.update_group(gid, name, members)

    def _bulk_panel(self) -> QWidget:
        card = self._panel()
        lay = card.layout()
        t = QLabel("批量粘贴")
        t.setFont(theme.font("yahei", 12, True))
        lay.addWidget(t)
        hint = QLabel("每行一个学生，或每行一组（用顿号/逗号分隔）。选人数则自动均分。")
        hint.setFont(theme.font("yahei", 9.5))
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.bulk_text = MultiField(self.skin, "张三\n李四\n王五\n……")
        lay.addWidget(self.bulk_text)

        row = QHBoxLayout()
        row.setSpacing(10)
        lb = QLabel("每组成员数")
        lb.setFont(theme.font("yahei", 10.5))
        row.addWidget(lb)
        self.spin_per = QSpinBox()
        self.spin_per.setRange(0, 20)
        self.spin_per.setValue(0)
        self.spin_per.setMinimumHeight(40)
        self.spin_per.setSpecialValueText("自动/按行")
        row.addWidget(self.spin_per)
        b_go = SketchButton("生成小组", self.skin, primary=True)
        b_go.clicked.connect(self._apply_bulk)
        row.addWidget(b_go)
        row.addStretch(1)
        lay.addLayout(row)
        return card

    def _apply_bulk(self) -> None:
        text = self.bulk_text.toPlainText()
        per = self.spin_per.value()
        n = self.store.bulk_import_members(text, per)
        if n:
            self.bulk_text.clear()

    # ------------------------------------------------------------ 页：外观
    def _page_appearance(self) -> None:
        self.body_lay.addWidget(SectionTitle("外观", "8 套皮肤，即时生效", self.skin))
        card = self._panel()
        lay = card.layout()
        cur = self.store.settings.get("skin", theme.DEFAULT_SKIN)
        for chunk_start in range(0, len(theme.SKIN_ORDER), 2):
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(10)
            for key in theme.SKIN_ORDER[chunk_start:chunk_start + 2]:
                info = theme.SKINS[key]
                chip = SkinChip(info, key == cur)
                chip.picked.connect(self._set_skin)
                row.addWidget(chip, 1)
            lay.addWidget(holder)

        # 透明度
        lay.addWidget(self._slider_row("不透明度", 30, 100,
                                       int(float(self.store.settings.get("opacity", 0.65)) * 100),
                                       self._set_opacity, "%"))

        # 布局
        row = QHBoxLayout()
        row.setSpacing(8)
        lb = QLabel("悬浮窗布局")
        lb.setFont(theme.font("yahei", 10.5))
        row.addWidget(lb)
        layout = self.store.settings.get("layout", "single")
        for key, text in (("single", "单组"), ("dual", "双组")):
            b = SketchButton(text, self.skin, primary=(layout == key))
            b.setMinimumWidth(90)
            b.clicked.connect(lambda _=False, k=key: self._set_layout(k))
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)

        if layout == "dual":
            row2 = QHBoxLayout()
            row2.setSpacing(8)
            lb2 = QLabel("双组排布")
            lb2.setFont(theme.font("yahei", 10.5))
            row2.addWidget(lb2)
            mode = self.store.settings.get("dual_mode", "current_next")
            for key, text in (("current_next", "当前+下一组"), ("side", "并排两组"),
                              ("stack", "上下两组")):
                b = SketchButton(text, self.skin, primary=(mode == key))
                b.setMinimumWidth(104)
                b.clicked.connect(lambda _=False, k=key: self.store.set_setting("dual_mode", k))
                row2.addWidget(b)
            row2.addStretch(1)
            lay.addLayout(row2)

        # 显示项开关
        for key, text in (("show_cleaning", "显示清洁区"),
                          ("show_members", "显示成员姓名"),
                          ("show_group_name", "显示组名"),
                          ("show_area_name", "显示清洁区名称"),
                          ("show_elapsed", "显示距上次换组"),
                          ("show_date", "显示日期"),
                          ("show_weekday", "显示星期"),
                          ("always_on_top", "始终置顶"),
                          ("background_dim", None)):
            if key == "background_dim":
                continue
            lay.addWidget(self._switch_row(text, bool(self.store.settings.get(key, True)), key))

        # 背景图
        bg = self.store.settings.get("background_image", "")
        row3 = QHBoxLayout()
        row3.setSpacing(8)
        b1 = SketchButton("选择背景图片", self.skin)
        b1.clicked.connect(self._choose_bg)
        b2 = SketchButton("清除背景", self.skin)
        b2.clicked.connect(self._clear_bg)
        row3.addWidget(b1)
        row3.addWidget(b2)
        row3.addStretch(1)
        self.lb_bg = QLabel("已设置" if bg else "未设置")
        self.lb_bg.setFont(theme.font("yahei", 9.5))
        row3.addWidget(self.lb_bg)
        lay.addLayout(row3)
        self.body_lay.addWidget(card)

    def _slider_row(self, label: str, lo: int, hi: int, value: int, cb, suffix: str = "") -> QWidget:
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        lb = QLabel(label)
        lb.setFont(theme.font("yahei", 10.5))
        lb.setFixedWidth(96)
        row.addWidget(lb)
        s = SketchSlider(self.skin)
        s.setRange(lo, hi)
        s.setValue(value)
        val_lb = QLabel(f"{value}{suffix}")
        val_lb.setFont(theme.font("yahei", 9.5))
        val_lb.setFixedWidth(52)

        def on_change(v):
            val_lb.setText(f"{v}{suffix}")
            cb(v)
        s.valueChanged.connect(on_change)
        row.addWidget(s, 1)
        row.addWidget(val_lb)
        return w

    def _switch_row(self, text: str, checked: bool, key: str,
                    on_change=None) -> QWidget:
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        lb = QLabel(text)
        lb.setFont(theme.font("yahei", 10.5))
        row.addWidget(lb)
        row.addStretch(1)
        sw = SketchSwitch(self.skin, checked=checked)
        sw.toggled.connect(on_change or (lambda v, k=key: self.store.set_setting(k, v)))
        row.addWidget(sw)
        return w

    def _set_skin(self, key: str) -> None:
        self.store.set_setting("skin", key)
        self.skin = theme.get(key)
        self.set_page(2)

    def _set_opacity(self, v: int) -> None:
        self.store.settings["opacity"] = v / 100.0
        self.store.save()
        self.store.changed.emit()

    def _set_layout(self, key: str) -> None:
        self.store.set_setting("layout", key)
        self.set_page(2)

    def _choose_bg(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择背景图片", "",
                                              "图片 (*.png *.jpg *.jpeg *.webp)")
        if path:
            self.store.set_setting("background_image", path)

    def _clear_bg(self) -> None:
        self.store.set_setting("background_image", "")

    # ------------------------------------------------------------ 页：提醒
    def _page_remind(self) -> None:
        self.body_lay.addWidget(SectionTitle("提醒", "到点提醒谁该值日了", self.skin))
        card = self._panel()
        lay = card.layout()
        lay.addWidget(self._switch_row("程序自带提醒（托盘气泡）",
                                       bool(self.store.settings.get("remind_native")),
                                       "remind_native"))
        lay.addWidget(self._switch_row("ClassIsland 插件提醒",
                                       bool(self.store.settings.get("remind_classisland")),
                                       "remind_classisland"))
        lb = QLabel("提醒时间（每行一个，格式 07:40）")
        lb.setFont(theme.font("yahei", 10.5))
        lay.addWidget(lb)
        self.remind_text = MultiField(self.skin, "07:40\n12:30")
        self.remind_text.setPlainText(self.store.settings.get("remind_times", ""))
        self.remind_text.setMinimumHeight(100)
        lay.addWidget(self.remind_text)
        b = SketchButton("保存提醒时间", self.skin, primary=True)
        b.clicked.connect(lambda: self.store.set_setting(
            "remind_times", self.remind_text.toPlainText()))
        lay.addWidget(b, alignment=Qt.AlignLeft)
        self.body_lay.addWidget(card)

    # ------------------------------------------------------------ 页：隐私与密码
    def _page_privacy(self) -> None:
        self.body_lay.addWidget(SectionTitle("隐私与密码", "防止学生偷改小组", self.skin))
        card = self._panel()
        lay = card.layout()
        enabled = self.store.security_enabled()
        lay.addWidget(self._switch_row("启用密码/手势保护", enabled, "lock_scope",
                                       on_change=self._toggle_security))
        lay.addWidget(self._switch_row("使用手势密码（3x3 连线）",
                                       bool(self.store.security.get("gesture")),
                                       "gesture_enabled", on_change=self._toggle_gesture))
        b = SketchButton("设置/修改密码", self.skin, primary=True)
        b.clicked.connect(self._change_secret)
        lay.addWidget(b, alignment=Qt.AlignLeft)

        hint = QLabel("导出配置不会带走密码，换电脑不会被锁死。忘记密码需手动编辑数据文件。")
        hint.setFont(theme.font("yahei", 9.5))
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.body_lay.addWidget(card)

    def _toggle_security(self, on: bool) -> None:
        if on:
            self._change_secret()
        else:
            self.store.clear_secret()

    def _toggle_gesture(self, on: bool) -> None:
        self.store.security["gesture"] = "1" if on else ""
        self.store.touch()

    def _change_secret(self) -> None:
        from .dialogs import SecretDialog
        dlg = SecretDialog(self, self.skin, self.store,
                           gesture=bool(self.store.security.get("gesture")))
        dlg.exec()

    # ------------------------------------------------------------ 页：更换记录
    def _page_history(self) -> None:
        self.body_lay.addWidget(SectionTitle("更换记录", "最近 200 条", self.skin))
        card = self._panel()
        lay = card.layout()
        hist = self.store.history
        if not hist:
            lb = QLabel("还没有换组记录。")
            lb.setFont(theme.font("yahei", 10.5))
            lay.addWidget(lb)
            self.body_lay.addWidget(card)
            return
        for item in hist[:60]:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(2, 4, 2, 4)
            t = item.get("at", "")
            try:
                dt = _dt.datetime.fromisoformat(t)
                t = dt.strftime("%m月%d日 %H:%M")
            except Exception:
                pass
            lb_t = QLabel(t)
            lb_t.setFont(theme.font("yahei", 9.5))
            lb_t.setFixedWidth(110)
            h.addWidget(lb_t)
            txt = f"教室 {item.get('classroom_before','')} → {item.get('classroom_after','')}"
            if self.store.show_cleaning:
                txt += f"　清洁区 {item.get('cleaning_before','')} → {item.get('cleaning_after','')}"
            lb_c = QLabel(txt)
            lb_c.setFont(theme.font("yahei", 10))
            h.addWidget(lb_c, 1)
            lay.addWidget(row)
        self.body_lay.addWidget(card)

    # ------------------------------------------------------------ 页：设置
    def _page_settings(self) -> None:
        self.body_lay.addWidget(SectionTitle("设置", "开机自启、动画、数据", self.skin))

        card = self._panel()
        lay = card.layout()
        for key, text in (("autostart", "开机自动启动"),
                          ("click_through", "悬浮窗鼠标穿透（锁定）"),
                          ("anim_enabled", "启用动画"),
                          ("anim_splash", "开机动画"),
                          ("anim_switch", "换组动画"),
                          ("anim_entrance", "卡片入场动画"),
                          ("anim_low_power", "低配模式（关闭全部动画）")):
            lay.addWidget(self._switch_row(text, bool(self.store.settings.get(key)), key))
        self.body_lay.addWidget(card)

        card2 = self._panel()
        lay2 = card2.layout()
        lay2.addWidget(SectionTitle("数据", "导入导出配置（不含密码与图片）", self.skin))
        row = QHBoxLayout()
        row.setSpacing(10)
        b1 = SketchButton("导出配置", self.skin, primary=True)
        b1.clicked.connect(self._export)
        b2 = SketchButton("导入配置", self.skin)
        b2.clicked.connect(self._import)
        row.addWidget(b1)
        row.addWidget(b2)
        row.addStretch(1)
        lay2.addLayout(row)
        self.body_lay.addWidget(card2)

        # 关于
        card3 = self._panel()
        lay3 = card3.layout()
        from . import __version__
        lay3.addWidget(SectionTitle(f"值日安排 V{__version__}", "班级值日管理 · 手册风", self.skin))
        hint = QLabel("数据保存在 %APPDATA%\\ClassDuty2，与 v1 独立，可共存。")
        hint.setFont(theme.font("yahei", 9.5))
        hint.setWordWrap(True)
        lay3.addWidget(hint)
        self.body_lay.addWidget(card3)

    def _export(self) -> None:
        from .data import export_path_default
        path, _ = QFileDialog.getSaveFileName(self, "导出配置", export_path_default(),
                                              "值日配置 (*.dutycfg *.json)")
        if path:
            ok, msg = self.store.export_to(path)
            self._toast("导出成功" if ok else f"导出失败：{msg}")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入配置", "",
                                              "值日配置 (*.dutycfg *.json)")
        if path:
            ok, msg = self.store.import_from(path)
            self._toast(msg)

    def _toast(self, text: str) -> None:
        lb = QLabel(text, self)
        lb.setFont(theme.font("yahei", 10.5))
        lb.setStyleSheet("QLabel { background: rgba(0,0,0,0.78); color: #fff;"
                         " border-radius: 6px; padding: 8px 14px; }")
        lb.adjustSize()
        lb.move((self.width() - lb.width()) // 2, self.height() - lb.height() - 24)
        lb.show()
        QTimer.singleShot(2200, lb.deleteLater)

    # ------------------------------------------------------------ 圆角面板
    def _panel(self) -> SkinPanel:
        skin = self.skin
        panel = SkinPanel(skin, padded=True, spacing=10)
        return panel

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        skin = self.skin
        # 背景：纸感底 + 轻微噪点
        base = skin.bg_a if skin.kind in ("paper", "sticky", "exercise", "kraft") else "#F1EEE4"
        p.fillRect(self.rect(), QColor("#F3F0E7"))
        p.fillRect(self.nav.geometry(), QColor("#E9E3D5") if skin.kind in
                   ("paper", "sticky", "exercise", "kraft") else QColor("#E7E4DA"))
        p.setPen(QPen(QColor(0, 0, 0, 26), 1))
        p.drawLine(self.nav.geometry().topRight(), self.nav.geometry().bottomRight())
        p.end()

    # ------------------------------------------------------------ 刷新
    def _on_store_changed(self) -> None:
        new_skin = theme.get(self.store.settings.get("skin", theme.DEFAULT_SKIN))
        if new_skin.key != self.skin.key:
            self.skin = new_skin
        self.set_page(self._page)

    def refresh_current(self) -> None:
        """把当前值日写进卡片；页面重建后必须调用一次"""
        for kind, card in list(getattr(self, "_cur_cards", [])):
            try:
                _lb, gname, names = card._labels
                g = (self.store.current_classroom() if kind == "classroom"
                     else self.store.current_cleaning())
                if not g:
                    gname.setText("")
                    names.setText("（未设置）")
                    continue
                gname.setText(g.get("name", ""))
                members = split_members(g.get("members", ""))
                names.setText("、".join(members) if members else "（未填写成员）")
            except RuntimeError:
                continue
        lb = getattr(self, "lb_elapsed", None)
        try:
            if lb is not None:
                lb.setText(f"距上次换组 {self.store.elapsed()}")
        except RuntimeError:
            pass

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh_current()
