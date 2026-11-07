# -*- coding: utf-8 -*-
"""管理主界面：当前值日、小组管理、清洁区、换组顺序、设置"""
from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSlider,
    QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import autostart
from .data import Store, app_dir, data_path, split_members, today_iso
from .theme import C
from .touch import enable_touch_scroll

QSS = f"""
#adminRoot {{ background: #141830; }}
QLabel {{ color: {C['text']}; background: transparent; }}
QLabel#hint {{ color: {C['sub']}; font-size: 13px; }}
QLabel#h1 {{ font-size: 20px; font-weight: 700; color: {C['text']}; }}
QLabel#sec {{ font-size: 14px; font-weight: 600; color: {C['text']}; }}
QTabWidget::pane {{
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 12px;
    background: #1a2040;
    margin-top: 6px;
}}
QTabBar::tab {{
    background: transparent; color: {C['sub']};
    padding: 9px 16px; min-height: 24px;
    border-radius: 9px; margin-right: 4px; font-size: 14px;
}}
QTabBar::tab:selected {{ background: rgba(79,140,255,0.20); color: {C['text']}; }}
QTabBar::tab:hover {{ background: rgba(255,255,255,0.06); }}
QLineEdit, QComboBox {{
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 8px; padding: 7px 10px;
    color: {C['text']}; min-height: 24px; font-size: 14px;
}}
QLineEdit:focus, QComboBox:focus {{ border: 1px solid {C['accent']}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{
    background: #1e2444; border: 1px solid rgba(255,255,255,0.12);
    selection-background-color: rgba(79,140,255,0.35);
    color: {C['text']}; outline: none; padding: 4px;
}}
QComboBox QAbstractItemView::item {{ min-height: 34px; padding: 4px 8px; }}
QPushButton {{
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 9px; padding: 8px 16px;
    color: {C['text']}; font-size: 14px; min-height: 26px;
}}
QPushButton:hover {{ background: rgba(255,255,255,0.14); }}
QPushButton:pressed {{ background: rgba(79,140,255,0.35); }}
QPushButton#primary {{
    background: {C['accent']}; border: 1px solid {C['accent']};
    color: #ffffff; font-weight: 600;
}}
QPushButton#primary:hover {{ background: #6b9dff; }}
QPushButton#danger {{ color: #ffb3bd; }}
QPushButton#tiny {{ padding: 4px 10px; min-height: 22px; font-size: 13px; }}
QCheckBox {{ color: {C['text']}; font-size: 14px; spacing: 10px; min-height: 32px; }}
QCheckBox::indicator {{
    width: 22px; height: 22px; border-radius: 6px;
    border: 1px solid rgba(255,255,255,0.25);
    background: rgba(255,255,255,0.06);
}}
QCheckBox::indicator:checked {{ background: {C['accent']}; border-color: {C['accent']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.18); border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QTableWidget {{
    background: transparent; border: none;
    gridline-color: rgba(255,255,255,0.06); color: {C['text']};
}}
QTableWidget::item {{ padding: 4px 8px; }}
QHeaderView {{ background: #1e2444; }}
QHeaderView::section {{
    background: #1e2444; color: {C['sub']};
    border: none;
    border-right: 1px solid rgba(255,255,255,0.06);
    border-bottom: 1px solid rgba(255,255,255,0.06);
    padding: 8px; font-size: 13px;
}}
QTableCornerButton::section {{
    background: #1e2444; border: none;
    border-right: 1px solid rgba(255,255,255,0.06);
    border-bottom: 1px solid rgba(255,255,255,0.06);
}}
QSlider::groove:horizontal {{ height: 6px; background: rgba(255,255,255,0.12); border-radius: 3px; }}
QSlider::handle:horizontal {{
    width: 22px; height: 22px; margin: -8px 0;
    border-radius: 11px; background: {C['accent']};
}}
QSlider::sub-page:horizontal {{ background: {C['accent']}; border-radius: 3px; }}
QFrame#panel {{
    background: rgba(255,255,255,0.045);
    border: 1px solid rgba(255,255,255,0.07);
    border-radius: 12px;
}}
QFrame#row {{
    background: rgba(255,255,255,0.05);
    border: 1px solid rgba(255,255,255,0.06);
    border-radius: 10px;
}}
"""


class AdminWindow(QWidget):
    data_changed = Signal()
    reset_float = Signal()

    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.setObjectName("adminRoot")
        self.setWindowTitle("值日管理 · 设置")
        self.setStyleSheet(QSS)
        self._loading = False

        scr = QGuiApplication.primaryScreen()
        avail = scr.availableGeometry() if scr else None
        if avail is not None:
            w = max(540, min(760, avail.width() - 60))
            h = max(400, min(620, avail.height() - 90))
            self.resize(w, h)
            self.setMinimumSize(min(540, w), min(400, h))
            self.move(avail.center() - self.rect().center())
        else:
            self.resize(760, 620)
            self.setMinimumSize(540, 400)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        head = QHBoxLayout()
        lb = QLabel("值日安排管理")
        lb.setObjectName("h1")
        head.addWidget(lb)
        head.addStretch(1)
        lb_tip = QLabel("自动轮换已关闭，点「换下一组」后手动推进")
        lb_tip.setObjectName("hint")
        head.addWidget(lb_tip)
        root.addLayout(head)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._page_today(), "当前值日")
        self.tabs.addTab(self._page_groups(), "小组管理")
        self.tabs.addTab(self._page_areas(), "清洁区")
        self.tabs.addTab(self._page_preview(), "换组顺序")
        self.tabs.addTab(self._page_settings(), "设置")
        self.tabs.currentChanged.connect(self._on_tab)
        root.addWidget(self.tabs, 1)

        self._clock = QTimer(self)
        self._clock.setInterval(30_000)
        self._clock.timeout.connect(self._tick_last_switch)
        self._clock.start()

    # ================================================================ 通用
    def _panel(self) -> QFrame:
        f = QFrame()
        f.setObjectName("panel")
        return f

    def _notify(self):
        self.store.save()
        self.data_changed.emit()

    def _on_tab(self, idx: int):
        if idx == 0:
            self.refresh_today()
        elif idx == 1:
            self.refresh_groups()
        elif idx == 2:
            self.refresh_areas()
        elif idx == 3:
            self.refresh_preview()
        elif idx == 4:
            self.refresh_settings()

    def showEvent(self, e):
        super().showEvent(e)
        self._on_tab(self.tabs.currentIndex())

    def closeEvent(self, e):
        e.ignore()
        self.hide()

    def _tick_last_switch(self):
        if hasattr(self, "lb_last_switch"):
            self.lb_last_switch.setText("距上次换组：" + self.store.last_switch_text)

    # ================================================================ 当前值日
    def _page_today(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        self.lb_today_head = QLabel("当前值日")
        self.lb_today_head.setObjectName("sec")
        lay.addWidget(self.lb_today_head)

        # 教室值日
        p1 = self._panel()
        g1 = QGridLayout(p1)
        g1.setContentsMargins(16, 14, 16, 14)
        g1.setHorizontalSpacing(12)
        g1.setVerticalSpacing(8)
        t1 = QLabel("教室值日生")
        t1.setObjectName("sec")
        g1.addWidget(t1, 0, 0, 1, 2)
        self.cb_classroom = QComboBox()
        self.cb_classroom.setMinimumHeight(44)
        self.cb_classroom.currentIndexChanged.connect(self._on_classroom_changed)
        g1.addWidget(self.cb_classroom, 1, 0, 1, 2)
        self.lb_classroom_members = QLabel("")
        self.lb_classroom_members.setObjectName("hint")
        self.lb_classroom_members.setWordWrap(True)
        g1.addWidget(self.lb_classroom_members, 2, 0, 1, 2)
        lay.addWidget(p1)

        # 清洁区
        p2 = self._panel()
        v2 = QVBoxLayout(p2)
        v2.setContentsMargins(16, 14, 16, 14)
        v2.setSpacing(8)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        t2 = QLabel("清洁区负责小组")
        t2.setObjectName("sec")
        row2.addWidget(t2)
        self.lb_cleaning_area = QLabel("清洁区")
        self.lb_cleaning_area.setObjectName("hint")
        row2.addWidget(self.lb_cleaning_area)
        row2.addStretch(1)
        v2.addLayout(row2)
        self.cb_cleaning = QComboBox()
        self.cb_cleaning.setMinimumHeight(44)
        self.cb_cleaning.currentIndexChanged.connect(self._on_cleaning_changed)
        v2.addWidget(self.cb_cleaning)
        self.lb_cleaning_members = QLabel("")
        self.lb_cleaning_members.setObjectName("hint")
        self.lb_cleaning_members.setWordWrap(True)
        v2.addWidget(self.lb_cleaning_members)
        lay.addWidget(p2)

        # 手动换组
        p3 = self._panel()
        v3 = QVBoxLayout(p3)
        v3.setContentsMargins(16, 14, 16, 14)
        v3.setSpacing(8)
        self.lb_last_switch = QLabel("距上次换组：")
        self.lb_last_switch.setObjectName("hint")
        self.lb_last_switch.setWordWrap(True)
        v3.addWidget(self.lb_last_switch)
        self.btn_next = QPushButton("换下一组")
        self.btn_next.setObjectName("primary")
        self.btn_next.setMinimumHeight(48)
        self.btn_next.setAutoRepeat(False)
        self.btn_next.setToolTip("教室按小组列表前进一组，清洁区按倒序后退一组；不点就一直保持当前值日组")
        self.btn_next.clicked.connect(self._advance)
        v3.addWidget(self.btn_next)

        only_row = QHBoxLayout()
        only_row.setSpacing(8)
        self.btn_class_only = QPushButton("只换教室")
        self.btn_class_only.setMinimumHeight(42)
        self.btn_class_only.setAutoRepeat(False)
        self.btn_class_only.setToolTip("只让教室值日前进一组，清洁区保持不动")
        self.btn_class_only.clicked.connect(lambda: self._advance_kind("classroom"))
        self.btn_clean_only = QPushButton("只换清洁区")
        self.btn_clean_only.setMinimumHeight(42)
        self.btn_clean_only.setAutoRepeat(False)
        self.btn_clean_only.setToolTip("只让清洁区倒序后退一组，教室保持不动")
        self.btn_clean_only.clicked.connect(lambda: self._advance_kind("cleaning"))
        only_row.addWidget(self.btn_class_only)
        only_row.addWidget(self.btn_clean_only)
        v3.addLayout(only_row)

        lb_hint = QLabel("不点「换下一组」就一直保持这组值日；下拉框可以直接改当前值日组。"
                         "「只换教室 / 只换清洁区」只改其中一项，另一项保持不动。")
        lb_hint.setObjectName("hint")
        lb_hint.setWordWrap(True)
        v3.addWidget(lb_hint)
        lay.addWidget(p3)
        lay.addStretch(1)

        scroll.setWidget(host)
        enable_touch_scroll(scroll)
        outer.addWidget(scroll)
        return page

    def _on_classroom_changed(self, _idx):
        if self._loading:
            return
        self.store.set_current_classroom(self.cb_classroom.currentData())
        self._update_classroom_members()
        self._tick_last_switch()
        self.data_changed.emit()

    def _on_cleaning_changed(self, _idx):
        if self._loading:
            return
        self.store.set_current_cleaning(self.cb_cleaning.currentData())
        self._update_cleaning_members()
        self._tick_last_switch()
        self.data_changed.emit()

    def _update_classroom_members(self):
        g = self.store.group_by_id(self.cb_classroom.currentData())
        if not g:
            self.lb_classroom_members.setText("")
            return
        ms = split_members(g.get("members", ""))
        self.lb_classroom_members.setText("成员：" + ("、".join(ms) if ms else "（未填写）"))

    def _update_cleaning_members(self):
        g = self.store.group_by_id(self.cb_cleaning.currentData())
        if not g:
            self.lb_cleaning_members.setText("")
            return
        ms = split_members(g.get("members", ""))
        self.lb_cleaning_members.setText("成员：" + ("、".join(ms) if ms else "（未填写）"))

    def _advance(self):
        self._advance_kind("both")

    def _advance_kind(self, kind: str):
        if not self.store.groups:
            return
        if not self.store.advance(kind):
            return
        self.refresh_today()
        button = {
            "both": self.btn_next,
            "classroom": self.btn_class_only,
            "cleaning": self.btn_clean_only,
        }[kind]
        # 短暂禁用，触屏重复事件/误触不会连跳
        button.setEnabled(False)
        QTimer.singleShot(700, lambda b=button: b.setEnabled(bool(self.store.groups)))
        self.data_changed.emit()

    def refresh_today(self):
        self._loading = True
        try:
            plan = self.store.resolve()
            self.lb_today_head.setText(f"当前值日 · {plan.date_cn} {plan.weekday_cn}")

            self.cb_classroom.blockSignals(True)
            self.cb_classroom.clear()
            if not self.store.groups:
                self.cb_classroom.addItem("请先在「小组管理」中添加小组", None)
            for g in self.store.groups:
                self.cb_classroom.addItem(g.get("name", ""), g.get("id"))
            if plan.classroom:
                i = self.cb_classroom.findData(plan.classroom.get("id"))
                if i >= 0:
                    self.cb_classroom.setCurrentIndex(i)
            self.cb_classroom.blockSignals(False)
            self._update_classroom_members()

            area = self.store.cleaning_area
            self.lb_cleaning_area.setText("名称：" + (area.get("name") or "清洁区"))
            self.cb_cleaning.blockSignals(True)
            self.cb_cleaning.clear()
            if not self.store.groups:
                self.cb_cleaning.addItem("请先在「小组管理」中添加小组", None)
            for g in self.store.groups:
                self.cb_cleaning.addItem(g.get("name", ""), g.get("id"))
            current = plan.areas[0][1] if plan.areas else None
            if current:
                i = self.cb_cleaning.findData(current.get("id"))
                if i >= 0:
                    self.cb_cleaning.setCurrentIndex(i)
            self.cb_cleaning.blockSignals(False)
            self._update_cleaning_members()

            self.lb_last_switch.setText("距上次换组：" + self.store.last_switch_text)
            has_groups = bool(self.store.groups)
            self.btn_next.setEnabled(has_groups)
            self.btn_class_only.setEnabled(has_groups)
            self.btn_clean_only.setEnabled(has_groups)
        finally:
            self._loading = False

    # ================================================================ 小组管理
    def _page_groups(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        hint = QLabel("成员用顿号或逗号分隔，例如：张三、李四、王五。"
                      "换组时教室按列表正序、清洁区按列表倒序，可用 ↑↓ 调整顺序。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.groups_scroll = QScrollArea()
        self.groups_scroll.setWidgetResizable(True)
        self.groups_host = QWidget()
        self.groups_lay = QVBoxLayout(self.groups_host)
        self.groups_lay.setContentsMargins(0, 0, 6, 0)
        self.groups_lay.setSpacing(8)
        self.groups_lay.addStretch(1)
        self.groups_scroll.setWidget(self.groups_host)
        enable_touch_scroll(self.groups_scroll)
        lay.addWidget(self.groups_scroll, 1)

        add = QPushButton("＋ 添加小组")
        add.setObjectName("primary")
        add.setMinimumHeight(42)
        add.clicked.connect(self._add_group)
        lay.addWidget(add)
        return page

    def refresh_groups(self):
        while self.groups_lay.count() > 1:
            it = self.groups_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        for g in self.store.groups:
            row = QFrame()
            row.setObjectName("row")
            h = QHBoxLayout(row)
            h.setContentsMargins(10, 8, 10, 8)
            h.setSpacing(8)

            name = QLineEdit(g.get("name", ""))
            name.setPlaceholderText("组名")
            name.setFixedWidth(120)
            name.textEdited.connect(lambda t, gid=g["id"]: self._edit_group(gid, name=t))

            mem = QLineEdit(g.get("members", ""))
            mem.setPlaceholderText("成员：张三、李四、王五")
            mem.textEdited.connect(lambda t, gid=g["id"]: self._edit_group(gid, members=t))

            up = QPushButton("↑")
            up.setObjectName("tiny")
            up.setFixedWidth(38)
            up.clicked.connect(lambda _=False, gid=g["id"]: self._move_group(gid, -1))
            down = QPushButton("↓")
            down.setObjectName("tiny")
            down.setFixedWidth(38)
            down.clicked.connect(lambda _=False, gid=g["id"]: self._move_group(gid, 1))
            dele = QPushButton("删除")
            dele.setObjectName("danger")
            dele.setFixedWidth(58)
            dele.clicked.connect(lambda _=False, gid=g["id"]: self._del_group(gid))

            h.addWidget(name)
            h.addWidget(mem, 1)
            h.addWidget(up)
            h.addWidget(down)
            h.addWidget(dele)
            self.groups_lay.insertWidget(self.groups_lay.count() - 1, row)

        if not self.store.groups:
            lb = QLabel("还没有小组，点下面的按钮添加")
            lb.setObjectName("hint")
            self.groups_lay.insertWidget(0, lb)

    def _edit_group(self, gid: str, name: Optional[str] = None, members: Optional[str] = None):
        g = self.store.group_by_id(gid)
        if not g:
            return
        if name is not None:
            g["name"] = name
        if members is not None:
            g["members"] = members
        self._notify()
        if self.tabs.currentIndex() == 0:
            self.refresh_today()

    def _add_group(self):
        self.store.add_group()
        self.refresh_groups()
        self.data_changed.emit()

    def _del_group(self, gid: str):
        g = self.store.group_by_id(gid)
        if not g:
            return
        r = QMessageBox.question(self, "删除小组",
                                 f"确定删除「{g.get('name','')}」吗？"
                                 "如果它正在值日，会自动换成其他小组。",
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        self.store.remove_group(gid)
        self.refresh_groups()
        self.data_changed.emit()

    def _move_group(self, gid: str, delta: int):
        self.store.move_group(gid, delta)
        self.refresh_groups()
        self.data_changed.emit()

    # ================================================================ 清洁区
    def _page_areas(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)

        p = self._panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        t = QLabel("清洁区设置")
        t.setObjectName("sec")
        v.addWidget(t)

        hint = QLabel("本班只有一个清洁区，只需要填写名称。"
                      "每天由 1 个小组负责，换组时按小组列表从后往前倒序后退。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        v.addWidget(hint)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(QLabel("清洁区名称"))
        self.ed_area_name = QLineEdit()
        self.ed_area_name.setPlaceholderText("如：卫生区")
        self.ed_area_name.textEdited.connect(self._edit_area_name)
        row.addWidget(self.ed_area_name, 1)
        v.addLayout(row)

        lb_note = QLabel("悬浮窗统一显示「清洁区」标题，只展示负责小组的成员姓名。")
        lb_note.setObjectName("hint")
        lb_note.setWordWrap(True)
        v.addWidget(lb_note)
        lay.addWidget(p)
        lay.addStretch(1)
        return page

    def refresh_areas(self):
        name = self.store.cleaning_area.get("name") or "清洁区"
        if self.ed_area_name.text() != name:
            self.ed_area_name.setText(name)

    def _edit_area_name(self, text: str):
        if self._loading:
            return
        self.store.update_area(self.store.cleaning_area["id"], text)
        self.data_changed.emit()

    # ================================================================ 换组顺序
    def _page_preview(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        hint = QLabel("从当前值日组开始，接下来 14 次手动换组的顺序；不点「换下一组」就会一直保持当前组。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(38)
        enable_touch_scroll(self.table)
        lay.addWidget(self.table, 1)
        return page

    def refresh_preview(self):
        steps = self.store.next_steps(14)
        name = self.store.cleaning_area.get("name") or "清洁区"
        cols = ["步骤", "教室值日", name]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.setRowCount(len(steps))
        for r, (classroom, cleaning) in enumerate(steps):
            label = "当前" if r == 0 else f"换 {r} 次"
            item = QTableWidgetItem(label)
            if r == 0:
                item.setForeground(QColor(C["accent"]))
            self.table.setItem(r, 0, item)
            self.table.setItem(r, 1, QTableWidgetItem(classroom.get("name", "—")))
            self.table.setItem(r, 2, QTableWidgetItem(cleaning.get("name", "—")))

    # ================================================================ 设置
    def _page_settings(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(14)

        # 基本
        p = self._panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        t = QLabel("班级")
        t.setObjectName("sec")
        v.addWidget(t)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(QLabel("班级名称"))
        self.ed_class = QLineEdit()
        self.ed_class.setPlaceholderText("如：五年级二班")
        self.ed_class.textEdited.connect(self._save_class_name)
        row.addWidget(self.ed_class, 1)
        v.addLayout(row)
        lay.addWidget(p)

        # 悬浮窗
        p2 = self._panel()
        v2 = QVBoxLayout(p2)
        v2.setContentsMargins(16, 14, 16, 14)
        v2.setSpacing(10)
        t2 = QLabel("悬浮窗")
        t2.setObjectName("sec")
        v2.addWidget(t2)

        self.ck_top = QCheckBox("悬浮窗总在最前面（置顶）")
        self.ck_top.toggled.connect(self._toggle_top)
        v2.addWidget(self.ck_top)

        self.ck_members = QCheckBox("在悬浮窗显示成员姓名（关闭后只显示「姓名已隐藏」）")
        self.ck_members.toggled.connect(self._toggle_members)
        v2.addWidget(self.ck_members)

        orow = QHBoxLayout()
        orow.setSpacing(10)
        orow.addWidget(QLabel("背景不透明度"))
        self.sl_opacity = QSlider(Qt.Horizontal)
        self.sl_opacity.setRange(30, 100)
        self.sl_opacity.setMinimumHeight(32)
        self.sl_opacity.valueChanged.connect(self._change_opacity)
        orow.addWidget(self.sl_opacity, 1)
        self.lb_opacity = QLabel("82%")
        self.lb_opacity.setMinimumWidth(48)
        orow.addWidget(self.lb_opacity)
        v2.addLayout(orow)

        brow = QHBoxLayout()
        b1 = QPushButton("把悬浮窗移回屏幕右上角")
        b1.clicked.connect(self._reset_float_pos)
        brow.addWidget(b1)
        brow.addStretch(1)
        v2.addLayout(brow)
        lay.addWidget(p2)

        # 开机自启
        p3 = self._panel()
        v3 = QVBoxLayout(p3)
        v3.setContentsMargins(16, 14, 16, 14)
        v3.setSpacing(10)
        t3 = QLabel("启动与运行")
        t3.setObjectName("sec")
        v3.addWidget(t3)
        self.ck_auto = QCheckBox("开机自动启动（登录后自动显示悬浮窗）")
        self.ck_auto.toggled.connect(self._toggle_autostart)
        v3.addWidget(self.ck_auto)
        lb_auto = QLabel("写入当前用户的开机启动项，无需管理员权限。")
        lb_auto.setObjectName("hint")
        v3.addWidget(lb_auto)
        lay.addWidget(p3)

        # 数据
        p5 = self._panel()
        v5 = QVBoxLayout(p5)
        v5.setContentsMargins(16, 14, 16, 14)
        v5.setSpacing(10)
        t5 = QLabel("数据")
        t5.setObjectName("sec")
        v5.addWidget(t5)
        self.lb_datapath = QLabel("")
        self.lb_datapath.setObjectName("hint")
        self.lb_datapath.setWordWrap(True)
        v5.addWidget(self.lb_datapath)

        lb_migrate = QLabel("换电脑 / 换班级：在旧电脑点「导出数据」存成文件，"
                            "在新电脑点「导入数据」选中它即可，小组、清洁区名称和当前值日组全部还原。")
        lb_migrate.setObjectName("hint")
        lb_migrate.setWordWrap(True)
        v5.addWidget(lb_migrate)

        drow = QHBoxLayout()
        drow.setSpacing(8)
        b_exp = QPushButton("导出数据…")
        b_exp.setObjectName("primary")
        b_exp.setMinimumHeight(40)
        b_exp.clicked.connect(self._export_data)
        b_imp = QPushButton("导入数据…")
        b_imp.setMinimumHeight(40)
        b_imp.clicked.connect(self._import_data)
        drow.addWidget(b_exp)
        drow.addWidget(b_imp)
        v5.addLayout(drow)

        drow2 = QHBoxLayout()
        bo = QPushButton("打开数据目录")
        bo.clicked.connect(lambda: os.startfile(app_dir()))
        drow2.addWidget(bo)
        drow2.addStretch(1)
        v5.addLayout(drow2)
        lay.addWidget(p5)

        lay.addStretch(1)
        scroll.setWidget(host)
        enable_touch_scroll(scroll)
        outer.addWidget(scroll)
        return page

    def refresh_settings(self):
        self._loading = True
        try:
            s = self.store.settings
            self.ed_class.setText(self.store.class_name)
            self.ck_top.setChecked(bool(s.get("always_on_top", True)))
            self.ck_members.setChecked(bool(s.get("show_members", True)))
            val = int(float(s.get("opacity", 0.9)) * 100)
            self.sl_opacity.setValue(val)
            self.lb_opacity.setText(f"{val}%")
            self.ck_auto.setChecked(autostart.is_enabled())
            self.lb_datapath.setText("数据文件：" + data_path())
        finally:
            self._loading = False

    def _save_class_name(self):
        if self._loading:
            return
        self.store.state["class_name"] = self.ed_class.text().strip()
        self._notify()

    def _toggle_top(self, on: bool):
        if self._loading:
            return
        self.store.set_setting("always_on_top", on, notify=False)
        self.data_changed.emit()

    def _toggle_members(self, on: bool):
        if self._loading:
            return
        self.store.set_setting("show_members", on, notify=False)
        self.data_changed.emit()

    def _change_opacity(self, v: int):
        self.lb_opacity.setText(f"{v}%")
        if self._loading:
            return
        self.store.set_setting("opacity", v / 100.0, notify=False)
        self.data_changed.emit()

    def _toggle_autostart(self, on: bool):
        if self._loading:
            return
        if not autostart.set_enabled(on):
            QMessageBox.warning(self, "设置失败", "写入开机启动项失败，请手动创建快捷方式。")
            self.ck_auto.blockSignals(True)
            self.ck_auto.setChecked(not on)
            self.ck_auto.blockSignals(False)
            return
        self.store.set_setting("autostart", on, notify=False)
        self._notify()

    def _reset_float_pos(self):
        self.store.set_setting("geometry", None, notify=False)
        self.reset_float.emit()

    # ---------------------------------------------------------------- 导入 / 导出
    def _export_data(self):
        default_name = f"值日数据_{self.store.class_name}_{today_iso()}.json"
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        start = os.path.join(desktop, default_name) if os.path.isdir(desktop) \
            else os.path.join(app_dir(), default_name)
        path, _ = QFileDialog.getSaveFileName(self, "导出值日数据", start,
                                              "JSON 数据文件 (*.json)")
        if not path:
            return
        if not path.lower().endswith(".json"):
            path += ".json"
        ok, msg = self.store.export_to(path)
        if ok:
            QMessageBox.information(
                self, "导出成功",
                f"数据已保存到：\n{msg}\n\n把这个文件拷到别的电脑，用「导入数据」就能还原。")
        else:
            QMessageBox.warning(self, "导出失败", f"写入文件失败：\n{msg}")

    def _import_data(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择要导入的数据文件",
                                              app_dir(), "JSON 数据文件 (*.json)")
        if not path:
            return
        r = QMessageBox.question(
            self, "确认导入",
            "导入会覆盖当前的小组、清洁区和当前值日组。\n"
            "（原数据会自动备份一份，但仍建议先导出当前数据）\n\n确定继续吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return

        ok, msg = self.store.import_from(path)
        if not ok:
            QMessageBox.warning(self, "导入失败", msg)
            return

        self.refresh_all()
        self.data_changed.emit()
        self.reset_float.emit()
        QMessageBox.information(self, "导入成功", msg + "\n\n悬浮窗已按新数据刷新。")

    def refresh_all(self):
        """数据整体替换后刷新所有页面"""
        for fn in (self.refresh_today, self.refresh_groups, self.refresh_areas,
                   self.refresh_preview, self.refresh_settings):
            try:
                fn()
            except Exception:
                pass
