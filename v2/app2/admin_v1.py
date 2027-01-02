# -*- coding: utf-8 -*-
"""管理主界面：当前值日、小组管理、清洁区、换组顺序、设置"""
from __future__ import annotations

import datetime as _dt
import json
import logging
import os
import re
import uuid
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal, QRectF
from PySide6.QtGui import QColor, QGuiApplication, QPixmap, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QApplication, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea, QSlider,
    QStackedWidget, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
    QDialog, QPlainTextEdit, QSpinBox, QButtonGroup,
)

from . import autostart
from . import update
from . import theme
from . import BUILD_TAG, EDITION_LABEL, __version__
from .data import (Store, app_dir, data_path, elapsed_since, parse_datetime,
                   split_members, today_iso)
from .password_v1 import ask_password, change_password
from .theme_v1 import C
from .transfer_dialog import TransferDialog, prompt
from .touch import enable_touch_scroll

QSS = f"""
/* 方案 A · Fluent 管理台：中性灰画布、白色卡片、系统蓝主操作 */
#adminRoot {{ background: {C['bg']}; }}
QDialog#bulk {{ background: {C['surface']}; }}
QWidget#settingsPage {{ background: transparent; }}

/* 顶部标题区 / 设置子导航条 */
QFrame#topBar {{
    background: {C['surface']};
    border: 1px solid {C['line']};
    border-radius: 8px;
}}
QLabel#brandMark {{
    background: {C['accent']};
    color: #ffffff;
    border-radius: 6px;
    font-size: 15px;
    font-weight: 700;
}}
QLabel#versionTag {{
    color: {C['sub']};
    background: {C['surface3']};
    border: 1px solid {C['line']};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 12px;
}}
QFrame#settingsTabs {{
    background: {C['surface']};
    border: 1px solid {C['line']};
    border-radius: 6px;
}}
QPushButton#category {{
    padding: 4px 6px;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    background: transparent;
    color: {C['sub']};
    min-height: 32px;
    font-size: 13px;
}}
QPushButton#category:hover {{
    background: {C['surface3']};
    color: {C['text']};
}}
QPushButton#category:checked {{
    background: transparent;
    border-bottom: 2px solid {C['accent']};
    color: {C['accent_ink']};
    font-weight: 600;
}}
QPushButton#category:focus {{ border: 1px solid {C['accent']}; border-radius: 4px; }}
QWidget#settingsPage QLabel#sec {{ font-size: 14px; color: {C['text']}; }}
QWidget#settingsPage QLabel#hint {{ color: {C['sub']}; }}
QWidget#settingsPage QCheckBox {{ min-height: 34px; }}
QWidget#settingsPage QComboBox:disabled {{ color: #9a9a9a; background: {C['surface3']}; }}

/* 文字层级 */
QLabel {{ color: {C['text']}; background: transparent; }}
QLabel#hint {{ color: {C['sub']}; font-size: 13px; }}
QLabel#h1 {{ font-size: 18px; font-weight: 600; color: {C['text']}; }}
QLabel#pageTitle {{ font-size: 18px; font-weight: 600; color: {C['text']}; }}
QLabel#sec {{ font-size: 14px; font-weight: 600; color: {C['text']}; }}
QLabel#notice {{
    background: {C['warn_soft']};
    border: 1px solid #F0D58C;
    border-left: 3px solid #C98A00;
    border-radius: 4px;
    color: #5C4300;
    padding: 9px 11px;
    font-size: 13px;
}}
QLabel#autoBanner {{
    background: {C['accent_soft']};
    border: 1px solid #C7E0F4;
    border-left: 3px solid {C['accent']};
    border-radius: 6px;
    color: {C['accent_ink']};
    padding: 10px 12px;
    font-size: 13px;
    font-weight: 600;
}}
QLabel#webBanner {{
    background: {C['warn_soft']};
    border: 1px solid #F0D58C;
    border-left: 3px solid #C98A00;
    border-radius: 6px;
    color: #5C4300;
    padding: 10px 12px;
    font-size: 13px;
    font-weight: 600;
}}

/* 左侧导航（SideNav 的 QListWidget） */
QListWidget#sideNav {{
    background: {C['surface']};
    border: 1px solid {C['line']};
    border-radius: 8px;
    padding: 8px 6px;
    outline: none;
    font-size: 14px;
}}
QListWidget#sideNav::item {{
    color: #424242;
    padding: 8px 12px;
    margin: 2px 0;
    border-radius: 4px;
    border-left: 3px solid transparent;
    min-height: 24px;
}}
QListWidget#sideNav::item:hover {{ background: {C['surface3']}; }}
QListWidget#sideNav::item:selected {{
    background: {C['accent_soft']};
    color: {C['accent_ink']};
    border-left: 3px solid {C['accent']};
    font-weight: 600;
}}
QListWidget#sideNav::item:selected:hover {{ background: #E4EFFA; }}

/* 页签（小组管理里的分开名单页签） */
QTabWidget::pane {{
    border: 1px solid {C['line']};
    border-radius: 6px;
    background: {C['surface']};
    margin-top: 6px;
}}
QTabBar::tab {{
    background: transparent;
    color: {C['sub']};
    padding: 7px 14px;
    min-height: 22px;
    border-radius: 4px;
    margin-right: 4px;
    font-size: 13px;
}}
QTabBar::tab:selected {{ background: {C['accent_soft']}; color: {C['accent_ink']}; font-weight: 600; }}
QTabBar::tab:hover {{ background: {C['surface3']}; }}

/* 输入控件：白底、细边、4px 克制圆角 */
QLineEdit, QComboBox, QPlainTextEdit, QSpinBox {{
    background: {C['surface']};
    border: 1px solid #D1D1D1;
    border-radius: 4px;
    padding: 6px 10px;
    color: {C['text']};
    min-height: 24px;
    font-size: 14px;
    selection-background-color: {C['accent']};
    selection-color: #ffffff;
}}
QLineEdit:hover, QComboBox:hover, QPlainTextEdit:hover {{ border-color: #A6A6A6; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QSpinBox:focus {{ border: 1px solid {C['accent']}; }}
QLineEdit:disabled, QComboBox:disabled, QPlainTextEdit:disabled, QSpinBox:disabled {{
    color: #9A9A9A;
    background: {C['surface3']};
    border-color: {C['line']};
}}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox QAbstractItemView {{
    background: {C['surface']};
    border: 1px solid #D1D1D1;
    selection-background-color: {C['accent_soft']};
    selection-color: {C['accent_ink']};
    color: {C['text']};
    outline: none;
    padding: 4px;
}}
QComboBox QAbstractItemView::item {{ min-height: 40px; padding: 6px 10px; }}

/* 按钮：次要操作白底细边，主操作系统蓝 */
QPushButton {{
    background: {C['surface']};
    border: 1px solid {C['line_strong']};
    border-radius: 4px;
    padding: 6px 14px;
    color: #242424;
    font-size: 13px;
    min-height: 26px;
}}
QPushButton:hover {{ background: {C['surface3']}; border-color: #B3B3B3; }}
QPushButton:pressed {{ background: #EBEBEB; }}
QPushButton:focus {{ border: 1px solid {C['accent']}; }}
QPushButton:disabled {{ color: #A0A0A0; background: {C['surface3']}; border-color: #E0E0E0; }}
QPushButton#primary {{
    background: {C['accent']};
    border: 1px solid {C['accent']};
    color: #ffffff;
    font-weight: 600;
}}
QPushButton#primary:hover {{ background: {C['accent_hover']}; border-color: {C['accent_hover']}; }}
QPushButton#primary:pressed {{ background: {C['accent_pressed']}; border-color: {C['accent_pressed']}; }}
QPushButton#primary:disabled {{ background: #B8D4EC; border-color: #B8D4EC; color: #ffffff; }}
QPushButton#danger {{
    color: {C['danger']};
    background: {C['surface']};
    border-color: #E5C4C0;
    padding: 4px 6px;
    min-height: 26px;
}}
QPushButton#danger:hover {{ background: {C['danger_soft']}; border-color: #D99A94; }}
QPushButton#danger:disabled {{ color: #C9A6A2; background: {C['surface2']}; border-color: #E9E0DF; }}
QPushButton#tiny {{ padding: 2px 4px; min-height: 28px; font-size: 15px; }}

QCheckBox {{ color: {C['text']}; font-size: 14px; spacing: 8px; min-height: 32px; }}
QCheckBox:disabled {{ color: #9A9A9A; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C8C8C8; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: #A6A6A6; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #C8C8C8; border-radius: 3px; min-width: 28px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}

/* 表格：白底、克制的分隔线和表头 */
QTableWidget {{
    background: {C['surface']};
    border: 1px solid {C['line']};
    border-radius: 6px;
    gridline-color: #EDEDED;
    color: {C['text']};
    alternate-background-color: {C['surface2']};
}}
QTableWidget::item {{ padding: 4px 8px; }}
QTableWidget::item:selected {{ background: {C['accent_soft']}; color: {C['accent_ink']}; }}
QHeaderView {{ background: {C['surface2']}; }}
QHeaderView::section {{
    background: {C['surface2']};
    color: {C['sub']};
    border: none;
    border-right: 1px solid #EDEDED;
    border-bottom: 1px solid {C['line']};
    padding: 8px;
    font-size: 13px;
    font-weight: 600;
}}
QTableCornerButton::section {{
    background: {C['surface2']};
    border: none;
    border-right: 1px solid #EDEDED;
    border-bottom: 1px solid {C['line']};
}}

QSlider::groove:horizontal {{ height: 4px; background: #E0E0E0; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 16px; height: 16px; margin: -6px 0;
    border-radius: 8px; background: {C['accent']}; border: 2px solid #ffffff;
}}
QSlider::sub-page:horizontal {{ background: {C['accent']}; border-radius: 2px; }}

/* 内容卡片：白底细边，取代旧的深蓝透明面板 */
QFrame#panel {{
    background: {C['surface']};
    border: 1px solid {C['line']};
    border-radius: 8px;
}}
QFrame#row {{
    background: {C['surface2']};
    border: 1px solid #E6E6E6;
    border-radius: 6px;
}}
"""


class SkinSample(QPushButton):
    """Draw the same paper, chalk and glass surfaces used on the desktop."""
    def __init__(self, skin):
        super().__init__()
        self.skin = skin
        self.setAccessibleName(skin.name)
        self.setToolTip(skin.name)
        self.setCheckable(True)
        self.setMinimumSize(110, 89)
        self.setStyleSheet("min-height: 89px; padding: 0; border: none;")
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        s = self.skin
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.Antialiasing)
            box = QRectF(self.rect()).adjusted(4, 4, -4, -4)
            theme.paint_panel(painter, box, s)
            painter.setFont(theme.font(s.title_font, 10, True))
            painter.setPen(QColor(s.text))
            painter.drawText(box.adjusted(10, 4, -5, -42), Qt.AlignVCenter | Qt.AlignLeft, s.name)
            card = box.adjusted(8, 35, -8, -8)
            theme.paint_card(painter, card, s)
            painter.setPen(QColor(s.text))
            painter.setFont(theme.font(s.name_font, 11, True))
            painter.drawText(card, Qt.AlignCenter, "今日值日")
            if self.isChecked() or self.hasFocus() or self.underMouse():
                ring = QColor(s.accent if self.isChecked() else s.sub)
                if not self.isChecked():
                    ring.setAlpha(150)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(ring, 3 if self.isChecked() else 1))
                painter.drawRoundedRect(box.adjusted(-2, -2, 2, 2), 6, 6)


class SideNav(QWidget):
    """左侧导航：横向文字按钮 + 页面堆栈（兼容原 QTabWidget 的部分接口）"""

    currentChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        self.list = QListWidget()
        self.list.setObjectName("sideNav")
        self.list.setFixedWidth(152)
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setSpacing(0)
        lay.addWidget(self.list)

        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.list.currentRowChanged.connect(self._changed)

    def _changed(self, row: int):
        if row < 0:
            return
        self.stack.setCurrentIndex(row)
        self.currentChanged.emit(row)

    def addTab(self, widget: QWidget, title: str) -> int:
        self.list.addItem(title)
        self.stack.addWidget(widget)
        if self.list.count() == 1:
            self.setCurrentIndex(0)
        return self.list.count() - 1

    def setCurrentIndex(self, index: int):
        if 0 <= index < self.list.count():
            self.list.setCurrentRow(index)

    def currentIndex(self) -> int:
        return self.list.currentRow()

    def widget(self, index: int) -> QWidget:
        return self.stack.widget(index)

    def count(self) -> int:
        return self.list.count()

    def tabText(self, index: int) -> str:
        item = self.list.item(index)
        return item.text() if item is not None else ""


class BulkGroups(QDialog):
    def __init__(self, store, target, parent):
        super().__init__(parent)
        self.store = store
        self.target = target
        self.setObjectName("bulk")
        self.setWindowTitle("批量分组")
        self.resize(540, 520)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        tip = QLabel("把名单整段粘贴进来：一行一个名字、用空格/顿号/逗号分隔都行；"
                     "带学号或序号（如「1. 张三」「2024003 李四」）会自动去掉。")
        tip.setObjectName("hint")
        tip.setWordWrap(True)
        layout.addWidget(tip)
        self.names = QPlainTextEdit()
        self.names.setPlaceholderText("在这里按 Ctrl+V 粘贴名单，例如：\n1. 张三\n2. 李四\n3. 王五")
        layout.addWidget(self.names, 1)
        tools = QHBoxLayout()
        self.btn_paste = QPushButton("从剪贴板粘贴")
        self.btn_paste.clicked.connect(self._paste_clipboard)
        tools.addWidget(self.btn_paste)
        self.btn_clean = QPushButton("清理学号/序号")
        self.btn_clean.clicked.connect(self._clean_text)
        tools.addWidget(self.btn_clean)
        self.btn_clear = QPushButton("清空")
        self.btn_clear.clicked.connect(lambda: self.names.setPlainText(""))
        tools.addWidget(self.btn_clear)
        tools.addStretch(1)
        layout.addLayout(tools)
        self.mode = QComboBox()
        self.mode.addItem("按每组人数分（N 人一组）", "per")
        self.mode.addItem("按小组数量分（尽量平均）", "count")
        self.mode.setMinimumHeight(38)
        layout.addWidget(self.mode)
        row = QHBoxLayout()
        self.count = QSpinBox()
        self.count.setRange(0, 99)
        self.count.setSpecialValueText("每行一组")
        self.count.setSuffix(" 人一组")
        self.count.setValue(4)
        self.count.setMinimumWidth(145)
        row.addWidget(self.count)
        self.preview = QLabel()
        row.addWidget(self.preview, 1)
        layout.addLayout(row)
        self.preview_detail = QLabel("")
        self.preview_detail.setObjectName("hint")
        self.preview_detail.setWordWrap(True)
        layout.addWidget(self.preview_detail)
        self.replace = QCheckBox("替换现有小组")
        layout.addWidget(self.replace)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        self.apply = QPushButton("添加小组")
        self.apply.setObjectName("primary")
        self.apply.clicked.connect(self._apply)
        buttons.addWidget(self.apply)
        layout.addLayout(buttons)
        self.names.textChanged.connect(self._preview)
        self.count.valueChanged.connect(self._preview)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.replace.toggled.connect(self._preview)
        self._mode_changed()
        self._preview()

    def _paste_clipboard(self):
        text = ""
        try:
            text = QApplication.clipboard().text() or ""
        except Exception:
            text = ""
        if not text.strip():
            QMessageBox.information(self, "剪贴板为空", "请先在表格或文档里复制一列名单，再点这里。")
            return
        self.names.setPlainText(text)
        self.names.setFocus()

    def _clean_text(self):
        from .data import clean_roster_text
        cleaned = clean_roster_text(self.names.toPlainText())
        if cleaned != self.names.toPlainText():
            self.names.setPlainText(cleaned)
        else:
            QMessageBox.information(self, "已经是干净名单", "没有发现学号、序号或表头需要清理。")

    def _mode_changed(self):
        by_count = self.mode.currentData() == "count"
        self.count.setRange(1 if by_count else 0, 99)
        self.count.setSpecialValueText("" if by_count else "每行一组")
        self.count.setSuffix(" 组" if by_count else " 人一组")
        if by_count and self.count.value() <= 1:
            self.count.setValue(4)
        self._preview()

    def _cleaned_names(self):
        from .data import clean_roster_text
        text = clean_roster_text(self.names.toPlainText())
        lines = [ln for ln in text.replace("；", "\n").splitlines() if ln.strip()]
        pool = []
        for ln in lines:
            pool.extend(split_members(ln))
        return lines, pool

    def _groups_preview(self):
        lines, pool = self._cleaned_names()
        by_count = self.mode.currentData() == "count"
        n = self.count.value()
        if by_count:
            count = max(1, min(n, len(pool))) if pool else 0
            if count:
                base, extra = divmod(len(pool), count)
                sizes = [base + (1 if i < extra else 0) for i in range(count)]
            else:
                sizes = []
            return count, sizes
        if n <= 0:
            sizes = [len(split_members(ln)) for ln in lines if split_members(ln)]
            return len(sizes), sizes
        sizes = []
        for i in range(0, len(pool), n):
            sizes.append(len(pool[i:i + n]))
        return len(sizes), sizes

    def _preview(self):
        lines, pool = self._cleaned_names()
        total = len(pool)
        groups, sizes = self._groups_preview()
        self.preview.setText(f"{total} 人，{groups} 组")
        if sizes:
            shown = "、".join(str(s) for s in sizes[:12])
            more = f" …共 {len(sizes)} 组" if len(sizes) > 12 else ""
            self.preview_detail.setText(f"分组人数预览：{shown}{more}")
        else:
            self.preview_detail.setText("")
        self.apply.setEnabled(bool(total))
        self.apply.setText("替换小组" if self.replace.isChecked() else "添加小组")

    def _apply(self):
        replace = self.replace.isChecked()
        if replace and QMessageBox.question(
                self, "替换小组", "确认替换当前名单的全部小组？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        try:
            from .data import clean_roster_text
            text = clean_roster_text(self.names.toPlainText())
            if self.mode.currentData() == "count":
                made = self.store.bulk_import_members(text, 0, self.target, replace,
                                                      group_count=self.count.value())
            else:
                made = self.store.bulk_import_members(text, self.count.value(),
                                                      self.target, replace)
        except OSError as exc:
            QMessageBox.warning(self, "分组失败", str(exc))
            return
        if made:
            self.accept()


class GroupListEditor(QWidget):
    """一组小组名单的编辑区；共用模式用 shared，分开模式用 classroom/cleaning"""

    HINTS = {
        "shared": "共用名单：教室和清洁区使用同一批小组；教室正序，清洁区方向可在设置里切换。",
        "classroom": "教室小组：按列表正序轮换。",
        "cleaning": "清洁区小组：按列表正序轮换。",
    }

    def __init__(self, admin, target: str):
        super().__init__(admin)
        self.admin = admin
        self.target = target
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        # 说明统一由 _page_groups 的 lb_groups_mode 按共用/分开模式动态显示，
        # 这里不再重复放一份静态说明（HINTS 保留给旧调用方/文档引用）。
        self.board = QPushButton("拖拽分组…　／　也可直接在下方手填")
        self.board.clicked.connect(self.open_board)
        lay.addWidget(self.board)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.host = QWidget()
        self.rows = QVBoxLayout(self.host)
        self.rows.setContentsMargins(0, 0, 6, 0)
        self.rows.setSpacing(8)
        self.rows.addStretch(1)
        self.scroll.setWidget(self.host)
        enable_touch_scroll(self.scroll)
        lay.addWidget(self.scroll, 1)

        add = QPushButton("＋ 添加小组")
        add.setObjectName("primary")
        add.setMinimumHeight(42)
        add.clicked.connect(lambda: self.admin._add_group(self.target))
        actions = QHBoxLayout()
        actions.addWidget(add)
        batch = QPushButton("批量分组…")
        batch.clicked.connect(self._bulk)
        actions.addWidget(batch)
        paste_btn = QPushButton("一键粘贴名单")
        paste_btn.setToolTip("把剪贴板里的一列姓名直接粘贴并自动分组")
        paste_btn.clicked.connect(self.quick_paste)
        actions.addWidget(paste_btn)
        quick = QPushButton("快速配置…")
        quick.clicked.connect(self.admin._open_quick_config)
        actions.addWidget(quick)
        lay.addLayout(actions)

    def open_board(self):
        from .board import RosterBoard
        dialog = RosterBoard(self.admin.store, self.target, self.admin)
        if dialog.exec():
            self.admin.refresh_groups()
        dialog.deleteLater()

    def _bulk(self):
        dialog = BulkGroups(self.admin.store, self.target, self.admin)
        if dialog.exec():
            self.admin.refresh_groups()
        dialog.deleteLater()

    def quick_paste(self):
        """老师复制一列姓名后一键导入：打开批量分组并自动填入剪贴板内容。"""
        from PySide6.QtWidgets import QApplication
        text = ""
        try:
            text = QApplication.clipboard().text() or ""
        except Exception:
            text = ""
        dialog = BulkGroups(self.admin.store, self.target, self.admin)
        if text.strip():
            dialog.names.setPlainText(text)
            dialog.names.setFocus()
        else:
            QMessageBox.information(self.admin, "剪贴板为空",
                                    "请先在表格或文档里复制姓名列表，再点「一键粘贴名单」。\n"
                                    "也可以在打开的窗口里手动粘贴。")
        if dialog.exec():
            self.admin.refresh_groups()
        dialog.deleteLater()

    def refresh(self):
        while self.rows.count() > 1:
            it = self.rows.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

        groups = self.admin.store.groups_for_editor(self.target)
        for index, g in enumerate(groups):
            row = QFrame()
            row.setObjectName("row")
            h = QHBoxLayout(row)
            h.setContentsMargins(10, 8, 10, 8)
            h.setSpacing(8)

            name = QLineEdit(g.get("name", ""))
            name.setPlaceholderText("组名")
            name.setFixedWidth(120)
            name.textEdited.connect(
                lambda t, gid=g["id"]: self.admin._edit_group(gid, self.target, name=t))

            mem = QLineEdit(g.get("members", ""))
            mem.setPlaceholderText("成员：张三、李四、王五")
            mem.textEdited.connect(
                lambda t, gid=g["id"]: self.admin._edit_group(gid, self.target, members=t))

            up = QPushButton("↑")
            up.setObjectName("tiny")
            up.setFixedWidth(38)
            up.clicked.connect(
                lambda _=False, gid=g["id"]: self.admin._move_group(gid, self.target, -1))
            down = QPushButton("↓")
            down.setObjectName("tiny")
            down.setFixedWidth(38)
            down.clicked.connect(
                lambda _=False, gid=g["id"]: self.admin._move_group(gid, self.target, 1))
            dele = QPushButton("删除")
            dele.setObjectName("danger")
            dele.setFixedWidth(58)
            up.setEnabled(index > 0)
            down.setEnabled(index + 1 < len(groups))
            dele.setEnabled(len(groups) > 1)
            up.setToolTip("上移小组")
            down.setToolTip("下移小组")
            dele.clicked.connect(
                lambda _=False, gid=g["id"]: self.admin._del_group(gid, self.target))

            h.addWidget(name)
            h.addWidget(mem, 1)
            h.addWidget(up)
            h.addWidget(down)
            h.addWidget(dele)
            self.rows.insertWidget(self.rows.count() - 1, row)

        if not groups:
            lb = QLabel("还没有小组，点下面的按钮添加")
            lb.setObjectName("hint")
            self.rows.insertWidget(0, lb)


class AdminWindow(QWidget):
    data_changed = Signal()
    reset_float = Signal()
    lock_changed = Signal(bool)
    remind_changed = Signal()

    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.setObjectName("adminRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowTitle("值日管理 · 设置")
        self.setStyleSheet(QSS)
        self._loading = False
        self._auto_switch_confirmed = False
        self._auto_service_obj = None

        scr = QGuiApplication.primaryScreen()
        avail = scr.availableGeometry() if scr else None
        if avail is not None:
            w = min(760, max(420, avail.width() - 40))
            h = min(620, max(340, avail.height() - 70))
            self.resize(w, h)
            self.setMinimumSize(min(640, w), min(340, h))
            self.move(avail.center() - self.rect().center())
        else:
            self.resize(760, 620)
            self.setMinimumSize(640, 340)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        top_bar = QFrame()
        top_bar.setObjectName("topBar")
        head = QHBoxLayout(top_bar)
        head.setContentsMargins(14, 10, 14, 10)
        head.setSpacing(10)
        mark = QLabel("值")
        mark.setObjectName("brandMark")
        mark.setFixedSize(32, 32)
        mark.setAlignment(Qt.AlignCenter)
        head.addWidget(mark)
        title_box = QVBoxLayout()
        title_box.setContentsMargins(0, 0, 0, 0)
        title_box.setSpacing(1)
        lb = QLabel("值日安排管理")
        lb.setObjectName("h1")
        title_box.addWidget(lb)
        lb_sub = QLabel("当前值日、小组名单与提醒设置")
        lb_sub.setObjectName("hint")
        title_box.addWidget(lb_sub)
        head.addLayout(title_box)
        head.addStretch(1)
        self.lb_tip = QLabel(f"值日安排 V{__version__} {EDITION_LABEL} · {BUILD_TAG}")
        self.lb_tip.setObjectName("versionTag")
        head.addWidget(self.lb_tip)
        root.addWidget(top_bar)

        self.tabs = SideNav()
        self.tabs.setObjectName("mainNav")
        self.tabs.addTab(self._page_today(), "当前值日")
        self.tabs.addTab(self._page_groups(), "小组管理")
        self.tabs.addTab(self._page_areas(), "清洁区")
        self.tabs.addTab(self._page_preview(), "换组顺序")
        self.tabs.addTab(self._page_history(), "更换记录")
        self.tabs.addTab(self._page_settings(), "设置")
        self.tabs.currentChanged.connect(self._on_tab)
        root.addWidget(self.tabs, 1)

        # 下拉选组在触屏上支持手指上下滑动
        for combo in self.findChildren(QComboBox):
            combo.setMaxVisibleItems(8)
            combo.view().setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
            enable_touch_scroll(combo.view())

        self._clock = QTimer(self)
        self._clock.setInterval(30_000)
        self._clock.timeout.connect(self._tick_last_switch)
        self.store.changed.connect(self._sync_today)
        self._refresh_auto_switch_ui()

    def _sync_today(self):
        if self.isVisible() and self.tabs.currentIndex() == 0 and not self._loading:
            self.refresh_today()

    # ================================================================ 通用
    def _panel(self) -> QFrame:
        f = QFrame()
        f.setObjectName("panel")
        return f

    def _notify(self):
        self.store.touch()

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
            self.refresh_history()
        elif idx == 5:
            self.refresh_settings()

    def showEvent(self, e):
        super().showEvent(e)
        self._clock.start()
        self._on_tab(self.tabs.currentIndex())

    def hideEvent(self, e):
        self._clock.stop()
        super().hideEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "lb_tip"):
            self.lb_tip.setVisible(self.width() >= 640)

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
        self.lb_today_head.setObjectName("pageTitle")
        lay.addWidget(self.lb_today_head)

        # 自动换组常驻提示条：开启时显示在“当前值日”顶部，关闭时隐藏
        self.lb_auto_switch_banner = QLabel("")
        self.lb_auto_switch_banner.setObjectName("autoBanner")
        self.lb_auto_switch_banner.setWordWrap(True)
        self.lb_auto_switch_banner.setVisible(False)
        self.lb_auto_switch_banner.setAccessibleName("自动换组状态")
        self.lb_auto_switch = self.lb_auto_switch_banner  # 兼容别名
        lay.addWidget(self.lb_auto_switch_banner)

        # 仅网页换组：由网站在线设置控制，本机只读提示
        self.lb_web_only_banner = QLabel("")
        self.lb_web_only_banner.setObjectName("webBanner")
        self.lb_web_only_banner.setWordWrap(True)
        self.lb_web_only_banner.setVisible(False)
        self.lb_web_only_banner.setAccessibleName("仅网页换组状态")
        lay.addWidget(self.lb_web_only_banner)

        # 教室值日
        p1 = self._panel()
        self.panel_classroom = p1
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
        self.panel_cleaning = p2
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
        self.btn_next.setToolTip("教室按教室小组列表前进一组；清洁区按当前方向前进/后退；不点就一直保持当前值日组")
        self.btn_next.clicked.connect(self._advance)
        v3.addWidget(self.btn_next)

        only_row = QHBoxLayout()
        only_row.setSpacing(8)
        self.btn_class_only = QPushButton("只换教室")
        self.btn_class_only.setMinimumHeight(42)
        self.btn_class_only.setAutoRepeat(False)
        self.btn_class_only.setToolTip("教室值日换到下一轮，清洁区保持不动")
        self.btn_class_only.clicked.connect(lambda: self._advance_kind("classroom"))
        self.btn_clean_only = QPushButton("只换清洁区")
        self.btn_clean_only.setMinimumHeight(42)
        self.btn_clean_only.setAutoRepeat(False)
        self.btn_clean_only.setToolTip("清洁区换到下一轮，教室保持不动")
        self.btn_clean_only.clicked.connect(lambda: self._advance_kind("cleaning"))
        only_row.addWidget(self.btn_class_only)
        only_row.addWidget(self.btn_clean_only)
        v3.addLayout(only_row)
        self.adjust_button = QPushButton("临时换人 / 增减成员")
        self.adjust_button.clicked.connect(self._adjust_round)
        v3.addWidget(self.adjust_button)
        self.btn_copy_today = QPushButton("复制今日值日名单")
        self.btn_copy_today.setMinimumHeight(40)
        self.btn_copy_today.setToolTip("把当前教室、清洁区和被罚小组的成员复制到剪贴板，方便发到班级群")
        self.btn_copy_today.clicked.connect(self._copy_today_text)
        v3.addWidget(self.btn_copy_today)

        self.lb_today_hint = QLabel(
            "不点「换下一组」就一直保持这组值日；下拉框可直接改当前值日组，触屏可上下滑动选组。"
            "「只换教室 / 只换清洁区」只改其中一项，另一项保持不动。")
        self.lb_today_hint.setObjectName("hint")
        self.lb_today_hint.setWordWrap(True)
        v3.addWidget(self.lb_today_hint)
        lay.addWidget(p3)

        # 被罚：可加入教室/清洁区本轮，也可单独新建被罚小组（不参与正式轮换）。
        pp = self._panel()
        vp = QVBoxLayout(pp)
        vp.setContentsMargins(16, 14, 16, 14)
        vp.setSpacing(8)
        tp = QLabel("被罚同学")
        tp.setObjectName("sec")
        vp.addWidget(tp)
        self.lb_penalty_summary = QLabel("暂无被罚同学。选择后会加入到教室或清洁区当前本轮值日名单，不修改正式名单。")
        self.lb_penalty_summary.setObjectName("hint")
        self.lb_penalty_summary.setWordWrap(True)
        vp.addWidget(self.lb_penalty_summary)
        prow = QHBoxLayout()
        prow.setSpacing(8)
        self.btn_penalty_pick = QPushButton("选择被罚同学…")
        self.btn_penalty_pick.setMinimumHeight(40)
        self.btn_penalty_pick.setToolTip("选好被罚同学后，可直接切到教室值日或清洁区值日（被罚同学就是当前值日，不另显示被罚小组），也可加入本轮或单独保存为被罚小组")
        self.btn_penalty_pick.clicked.connect(lambda: self._choose_penalty())
        self.btn_penalty_edit = QPushButton("编辑被罚小组…")
        self.btn_penalty_edit.setMinimumHeight(40)
        self.btn_penalty_edit.setToolTip("修改被罚小组的名称或成员：移出个别同学、纠正错名、加入新同学")
        self.btn_penalty_edit.clicked.connect(self._edit_penalty_group)
        prow.addWidget(self.btn_penalty_pick)
        prow.addWidget(self.btn_penalty_edit)
        prow.addStretch(1)
        vp.addLayout(prow)
        prow2 = QHBoxLayout()
        prow2.setSpacing(8)
        self.btn_penalty_clear = QPushButton("恢复本轮原名单")
        self.btn_penalty_clear.setMinimumHeight(40)
        self.btn_penalty_clear.setToolTip("只撤销教室/清洁区本轮的临时调整（含被罚加入），不会删除独立的被罚小组")
        self.btn_penalty_clear.clicked.connect(self._clear_penalty)
        self.btn_penalty_remove = QPushButton("删除被罚小组")
        self.btn_penalty_remove.setMinimumHeight(40)
        self.btn_penalty_remove.setToolTip("只删除独立的被罚小组，不影响本轮临时调整")
        self.btn_penalty_remove.clicked.connect(self._delete_penalty_group)
        prow2.addWidget(self.btn_penalty_clear)
        prow2.addWidget(self.btn_penalty_remove)
        prow2.addStretch(1)
        vp.addLayout(prow2)
        # 一键切换：让被罚小组成员成为教室值日 / 清洁区的当前值日（标题仍是教室值日/清洁区）。
        duty_row = QHBoxLayout()
        duty_row.setSpacing(8)
        self.btn_penalty_duty_class = QPushButton("教室值日切到被罚小组")
        self.btn_penalty_duty_class.setMinimumHeight(40)
        self.btn_penalty_duty_class.setToolTip("把被罚同学直接切为教室值日：悬浮窗的「教室值日」显示他们，不再单独显示被罚小组；换组后恢复")
        self.btn_penalty_duty_class.clicked.connect(lambda: self._toggle_penalty_duty("classroom"))
        self.btn_penalty_duty_clean = QPushButton("清洁区值日切到被罚小组")
        self.btn_penalty_duty_clean.setMinimumHeight(40)
        self.btn_penalty_duty_clean.setToolTip("把被罚同学直接切为清洁区值日：悬浮窗的「清洁区」显示他们，不再单独显示被罚小组；换组后恢复")
        self.btn_penalty_duty_clean.clicked.connect(lambda: self._toggle_penalty_duty("cleaning"))
        duty_row.addWidget(self.btn_penalty_duty_class)
        duty_row.addWidget(self.btn_penalty_duty_clean)
        duty_row.addStretch(1)
        vp.addLayout(duty_row)
        undo_row = QHBoxLayout()
        undo_row.setSpacing(8)
        self.btn_penalty_undo = QPushButton("撤销上一次被罚操作")
        self.btn_penalty_undo.setMinimumHeight(40)
        self.btn_penalty_undo.setToolTip("撤销最近一次被罚相关操作（加入本轮/切为值日/编辑/删除/恢复），恢复到操作前的状态")
        self.btn_penalty_undo.clicked.connect(self._undo_penalty)
        undo_row.addWidget(self.btn_penalty_undo)
        undo_row.addStretch(1)
        vp.addLayout(undo_row)
        lay.addWidget(pp)
        lay.addStretch(1)

        scroll.setWidget(host)
        enable_touch_scroll(scroll)
        outer.addWidget(scroll)
        return page

    def _on_classroom_changed(self, _idx):
        if self._loading:
            return
        if self._web_only_locked():
            self.refresh_today()
            return
        self.store.set_current_classroom(self.cb_classroom.currentData())
        self._update_classroom_members()
        self._tick_last_switch()
        self.data_changed.emit()

    def _on_cleaning_changed(self, _idx):
        if self._loading:
            return
        if self._web_only_locked():
            self.refresh_today()
            return
        self.store.set_current_cleaning(self.cb_cleaning.currentData())
        self._update_cleaning_members()
        self._tick_last_switch()
        self.data_changed.emit()

    def _adjust_round(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("本轮临时调整")
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.resize(440, 330)
        layout = QVBoxLayout(dlg)
        choices = QComboBox()
        layout.addWidget(choices)
        for kind, label in (("classroom", "教室"), ("cleaning", "清洁区")):
            for group in self.store.duty_at(kind):
                choices.addItem(f"{label}  ·  {self.store.display_name(kind, group)}", (kind, group['id']))
        layout.addWidget(QLabel("直接替换、添加或删除姓名，换行或顿号分隔。\n只改所选小组，本区域换组后恢复。"))
        edit = QPlainTextEdit()
        layout.addWidget(edit)
        count = QLabel()
        layout.addWidget(count)
        edit.textChanged.connect(lambda: count.setText(f"本轮共 {len(split_members(edit.toPlainText()))} 人"))
        def select():
            kind, gid = choices.currentData()
            group = self.store.group_by_id(gid, kind)
            if group:
                edit.setPlainText("\n".join(split_members(self.store.effective(kind, group)['members'])))
        choices.currentIndexChanged.connect(select)
        select()
        def apply(restore):
            try:
                self.store.adjust_round(*choices.currentData(), None if restore else edit.toPlainText())
            except ValueError as exc:
                QMessageBox.warning(dlg, "未更改", str(exc))
                return
            dlg.accept()
        row = QHBoxLayout()
        for label, restore in (("恢复原名单", True), ("应用到本轮", False)):
            button = QPushButton(label)
            button.clicked.connect(lambda _, value=restore: apply(value))
            row.addWidget(button)
        layout.addLayout(row)
        dlg.exec()

    # ---------------------------------------------------------------- 被罚
    def _sync_penalty_ui(self):
        pg = self.store.penalty_group
        duty = self.store.penalty_duty_kind()
        duty_label = {"classroom": "教室值日", "cleaning": "清洁区值日"}.get(duty, "")
        pg_name = (pg or {}).get("name") or "被罚小组"
        pg_members = "、".join(split_members((pg or {}).get("members", "")))
        if hasattr(self, "lb_penalty_summary"):
            if duty and pg:
                text = (f"当前被罚值日：{duty_label} ← {pg_name}（{pg_members}）。"
                        f"被罚同学现在就是{duty_label}，不再单独显示被罚小组；"
                        "可用「编辑被罚小组…」修改名单，或点「恢复…原小组」回到正常值日。")
            elif pg:
                text = (f"当前被罚小组：{pg_name}（{pg_members}），单独显示在悬浮窗和管理页。"
                        "点下方「教室值日切到被罚小组」或「清洁区值日切到被罚小组」，"
                        "它就直接成为该区域值日，不再单独显示。")
            else:
                text = ("选好被罚同学后，可直接切到教室值日或清洁区值日（被罚同学就是当前值日，"
                        "不另外显示被罚小组）；也可以加入本轮值日，或单独保存为被罚小组。"
                        "被罚小组同一时间只会显示在一处。")
            self.lb_penalty_summary.setText(text)
        has_group = bool(pg)
        has_temp = any(self.store.state.get("temporary", {}).get(k) for k in ("classroom", "cleaning")) or bool(duty)
        for name in ("btn_penalty_edit", "btn_penalty_remove"):
            button = getattr(self, name, None)
            if button is not None:
                button.setVisible(has_group)
                button.setEnabled(has_group)
        web_only = self._web_only_locked()
        for kind, btn_name, label in (("classroom", "btn_penalty_duty_class", "教室值日"),
                                      ("cleaning", "btn_penalty_duty_clean", "清洁区值日")):
            button = getattr(self, btn_name, None)
            if button is None:
                continue
            visible = kind in self.store.visible_kinds
            active = self.store.penalty_duty_active(kind)
            button.setVisible(visible)
            button.setEnabled(visible and not web_only)
            button.setText(("恢复" + label + "原小组") if active else (label + "切到被罚小组"))
            if web_only:
                tip = "仅网页换组已开启：请在网页控制台操作"
            elif active:
                tip = "点击恢复" + label + "正常值日（下次换组也会自动恢复）"
            elif not has_group:
                tip = "点击后选择被罚同学，直接切为" + label + "（被罚小组不再单独显示）"
            else:
                tip = "把被罚小组切为" + label + "：悬浮窗与官网的「" + label + "」直接显示被罚同学，不再单独显示被罚小组"
            button.setToolTip(tip)
        if hasattr(self, "btn_penalty_clear"):
            self.btn_penalty_clear.setEnabled(has_temp)
            self.btn_penalty_clear.setText("恢复本轮原名单")
        undo = getattr(self, "btn_penalty_undo", None)
        if undo is not None:
            can = self.store.penalty_undo_available()
            undo.setEnabled(can and not web_only)
            undo.setText(("撤销：" + self.store.penalty_undo_label()) if can else "撤销上一次被罚操作")
            undo.setToolTip(("撤销最近一次被罚操作「" + self.store.penalty_undo_label() + "」，恢复到操作前的状态") if can
                            else "还没有可撤销的被罚操作")

    def _undo_penalty(self):
        """撤销最近一次被罚相关操作，恢复到操作前状态。"""
        if self._web_only_locked():
            QMessageBox.information(self, "仅网页换组", "当前已开启「仅网页换组」，请在官网控制台操作。")
            return
        if not self.store.penalty_undo_available():
            QMessageBox.information(self, "没有可撤销的操作", "还没有可撤销的被罚操作。")
            return
        label = self.store.penalty_undo_label()
        if not self.store.undo_last_penalty():
            QMessageBox.information(self, "无法撤销", "没有可撤销的被罚操作。")
            return
        self._after_penalty_change()

    def _choose_penalty(self, preset_kind: str = ""):
        """选择被罚同学：可直接切到教室/清洁区值日，也可加入本轮或保存为被罚小组。

        preset_kind 为 classroom / cleaning 时，默认选中「切为…值日」。
        """
        dlg = QDialog(self)
        dlg.setWindowTitle("选择被罚同学")
        dlg.setObjectName("penaltyDialog")
        dlg.resize(500, 680)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        has_existing_group = bool(self.store.penalty_group)
        intro = QLabel("勾选被罚的同学（可多选，也可手动填写名单里没有的名字），再选择去处：\n"
                       "· 切为教室值日 / 切为清洁区值日：被罚同学直接成为该区域当前值日，"
                       "悬浮窗只显示「教室值日」或「清洁区值日」，不再单独显示被罚小组；\n"
                       "· 加入本轮：追加到当前值日名单里；\n"
                       "· 保存为被罚小组：先单独存着，之后可一键切到教室或清洁区值日。")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        layout.addWidget(intro)

        row1 = QHBoxLayout()
        row1.setSpacing(14)
        ck_duty_class = QCheckBox("切为教室值日")
        ck_duty_clean = QCheckBox("切为清洁区值日")
        ck_duty_class.setToolTip("被罚同学就是教室值日（悬浮窗「教室值日」显示他们），不再多显示被罚小组")
        ck_duty_clean.setToolTip("被罚同学就是清洁区值日（悬浮窗「清洁区」显示他们），不再多显示被罚小组")
        ck_duty_class.setEnabled(bool(self.store.show_classroom))
        ck_duty_clean.setEnabled(bool(self.store.show_cleaning))
        ck_duty_class.setChecked(preset_kind == "classroom" or (not preset_kind and not has_existing_group))
        ck_duty_clean.setChecked(preset_kind == "cleaning")
        row1.addWidget(ck_duty_class)
        row1.addWidget(ck_duty_clean)
        row1.addStretch(1)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(14)
        ck_class = QCheckBox("加入教室本轮值日")
        ck_clean = QCheckBox("加入清洁区本轮值日")
        ck_group = QCheckBox("保存为被罚小组（不切换）")
        ck_class.setEnabled(bool(self.store.show_classroom))
        ck_clean.setEnabled(bool(self.store.show_cleaning))
        ck_group.setChecked(False)
        row2.addWidget(ck_class)
        row2.addWidget(ck_clean)
        row2.addWidget(ck_group)
        row2.addStretch(1)
        layout.addLayout(row2)

        def exclusive_duty(source, other):
            def _sync(checked):
                if checked:
                    other.blockSignals(True)
                    other.setChecked(False)
                    other.blockSignals(False)
            source.toggled.connect(_sync)
        exclusive_duty(ck_duty_class, ck_duty_clean)
        exclusive_duty(ck_duty_clean, ck_duty_class)

        search = QLineEdit()
        search.setPlaceholderText("搜索姓名…")
        search.setMinimumHeight(36)
        layout.addWidget(search)

        seen, names = set(), []
        for pool in (self.store.groups, self.store.state.get("q_groups") or []):
            for g in pool:
                for n in split_members(g.get("members", "")):
                    if n not in seen:
                        seen.add(n)
                        names.append(n)
        listw = QListWidget()
        listw.setObjectName("penaltyList")
        listw.setStyleSheet("QListWidget{font-size:14px} QListWidget::item{min-height:34px;padding:4px 6px}")
        for n in names:
            it = QListWidgetItem(n)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            listw.addItem(it)
        enable_touch_scroll(listw)
        layout.addWidget(listw, 1)

        def filter_items(text):
            key = text.strip().lower()
            for i in range(listw.count()):
                it = listw.item(i)
                it.setHidden(bool(key) and key not in it.text().lower())
        search.textChanged.connect(filter_items)

        group_name_row_wrap = QWidget()
        group_name_row = QHBoxLayout(group_name_row_wrap)
        group_name_row.setContentsMargins(0, 0, 0, 0)
        group_name_row.addWidget(QLabel("被罚小组名称："))
        ed_group_name = QLineEdit()
        ed_group_name.setPlaceholderText("被罚小组")
        ed_group_name.setMaxLength(30)
        existing_pg = self.store.state.get("penalty_group") or {}
        if existing_pg.get("name"):
            ed_group_name.setText(existing_pg["name"])
        group_name_row.addWidget(ed_group_name, 1)
        group_name_row_wrap.setVisible(False)
        layout.addWidget(group_name_row_wrap)
        ck_group.toggled.connect(group_name_row_wrap.setVisible)

        layout.addWidget(QLabel("名单里没有的名字（用顿号、空格或换行分隔，可留空）："))
        extra = QPlainTextEdit()
        extra.setPlaceholderText("例如：外班借读生、值日班长")
        extra.setFixedHeight(56)
        layout.addWidget(extra)

        info = QLabel("")
        info.setObjectName("hint")
        info.setWordWrap(True)
        layout.addWidget(info)

        def apply():
            picked = []
            for i in range(listw.count()):
                it = listw.item(i)
                if it.checkState() == Qt.Checked:
                    picked.append(it.text())
            picked.extend(split_members(extra.toPlainText()))
            picked = self.store._norm_penalty(picked)
            if not picked:
                QMessageBox.information(dlg, "请选择被罚同学", "请先勾选或填写至少一位被罚同学。")
                return
            targets = []
            if ck_duty_class.isChecked():
                targets.append(("duty_classroom", "教室值日"))
            if ck_duty_clean.isChecked():
                targets.append(("duty_cleaning", "清洁区值日"))
            if ck_class.isChecked():
                targets.append(("classroom", "教室本轮"))
            if ck_clean.isChecked():
                targets.append(("cleaning", "清洁区本轮"))
            if ck_group.isChecked():
                targets.append(("group", "被罚小组"))
            if not targets:
                QMessageBox.information(dlg, "请选择去处",
                                        "请至少勾选一个去处：切为教室值日、切为清洁区值日、加入本轮，或保存为被罚小组。")
                return
            duty_targets = [k for k, _ in targets if k.startswith("duty_")]
            if len(duty_targets) > 1:
                QMessageBox.information(dlg, "只能切一处", "同一时间被罚小组只能作为教室值日或清洁区值日中的一处。")
                return
            done = []
            note = "换组或点「恢复…原小组」后回到正常值日。"
            for kind, label in targets:
                try:
                    if kind == "duty_classroom":
                        self.store.set_penalty_duty("classroom", picked)
                        done.append(f"已切为教室值日（{len(picked)} 人）")
                    elif kind == "duty_cleaning":
                        self.store.set_penalty_duty("cleaning", picked)
                        done.append(f"已切为清洁区值日（{len(picked)} 人）")
                    elif kind == "group":
                        gname = (ed_group_name.text().strip() or "被罚小组")[:30]
                        self.store.set_penalty_group_name(gname)
                        added = self.store.add_penalty_to_group(picked)
                        if added:
                            done.append(f"被罚小组 +{len(added)} 人")
                        if not self.store.penalty_duty_kind():
                            note = "被罚小组会单独显示在悬浮窗与管理页；点「教室值日切到被罚小组」或「清洁区值日切到被罚小组」可直接成为该区域值日。"
                    else:
                        added = self.store.add_penalty_to_round(kind, picked)
                        if added:
                            done.append(f"{label} +{len(added)} 人")
                except ValueError as exc:
                    QMessageBox.warning(dlg, "未处理", str(exc))
                    return
            if not done:
                QMessageBox.information(dlg, "没有变化", "所选同学已经在对应名单里了。")
                return
            info.setText("已处理：" + "；".join(done))
            self._after_penalty_change()
            QMessageBox.information(dlg, "已处理",
                                    "、".join(picked) + "\n已完成：" + "；".join(done) +
                                    "\n\n" + note)
            dlg.accept()

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(dlg.reject)
        row.addWidget(cancel)
        ok = QPushButton("确定")
        ok.setObjectName("primary")
        ok.clicked.connect(apply)
        row.addWidget(ok)
        layout.addLayout(row)
        dlg.exec()
        dlg.deleteLater()

    def _clear_penalty(self):
        """恢复教室与清洁区当前这一轮的原名单（撤销临时调整/被罚加入）。"""
        kinds = [k for k in ("classroom", "cleaning")
                 if self.store.state.get("temporary", {}).get(k) or self.store.penalty_duty_active(k)]
        if not kinds:
            QMessageBox.information(self, "无需恢复", "当前没有本轮的临时调整、被罚加入或被罚值日。")
            return
        names = "、".join("教室" if k == "classroom" else "清洁区" for k in kinds)
        if QMessageBox.question(
                self, "恢复本轮原名单",
                f"确定恢复{names}本轮的正常值日吗？\n会撤销本轮的临时调整、被罚加入与被罚值日；正式小组名单和独立的被罚小组都不会改动。",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        for k in kinds:
            self.store.state.get("temporary", {}).pop(k, None)
            self.store._drop_penalty_duty(k)
        self.store.touch()
        self._after_penalty_change()

    def _toggle_penalty_duty(self, kind: str):
        """把被罚小组切为教室值日/清洁区值日；再点恢复；还没有被罚小组时先选人。"""
        label = "教室值日" if kind == "classroom" else "清洁区值日"
        if self._web_only_locked():
            QMessageBox.information(self, "仅网页换组",
                                    "当前已开启「仅网页换组」，请在官网控制台切换" + label + "。")
            return
        if not self.store.penalty_group:
            # 还没有被罚名单：直接打开选择器并预选「切为…值日」，不用先新建
            self._choose_penalty(kind)
            return
        try:
            if self.store.penalty_duty_active(kind):
                self.store.revert_penalty_duty(kind)
            else:
                self.store.apply_penalty_group_to(kind)
        except ValueError as exc:
            QMessageBox.information(self, "无法切换", str(exc))
            return
        self._after_penalty_change()

    def _after_penalty_change(self):
        self._sync_penalty_ui()
        self.refresh_today()
        self.data_changed.emit()

    def _delete_penalty_group(self):
        """单独删除独立的被罚小组，不改动本轮临时调整。"""
        pg = self.store.penalty_group
        if not pg:
            QMessageBox.information(self, "无需删除", "当前没有被罚小组。")
            return
        name = pg.get("name") or "被罚小组"
        members = "、".join(split_members(pg.get("members", "")))
        if QMessageBox.question(
                self, "删除被罚小组",
                f"确定删除被罚小组「{name}」吗？\n成员：{members or '未填写姓名'}\n\n本轮临时调整不会受影响。",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.store.remove_penalty_group()
        self._after_penalty_change()

    def _edit_penalty_group(self):
        """编辑独立的被罚小组：改名、移出个别成员、纠正错名、加入新成员。"""
        pg = self.store.penalty_group
        if not pg:
            QMessageBox.information(self, "没有可编辑的被罚小组",
                                    "请先用「选择被罚同学…」并勾选「新建被罚小组」。")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("编辑被罚小组")
        dlg.setObjectName("penaltyEditDialog")
        dlg.resize(470, 430)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)
        intro = QLabel("修改被罚小组的名称和成员。成员用换行、顿号或空格分隔；删掉某个名字保存即可移出该同学，"
                       "也可以在这里纠正错名或加入新同学。不会影响正式小组和本轮值日名单。")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        layout.addWidget(intro)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("小组名称："))
        ed_name = QLineEdit()
        ed_name.setPlaceholderText("被罚小组")
        ed_name.setMaxLength(30)
        ed_name.setText(pg.get("name") or "被罚小组")
        name_row.addWidget(ed_name, 1)
        layout.addLayout(name_row)

        layout.addWidget(QLabel("成员名单："))
        mem = QPlainTextEdit()
        mem.setObjectName("penaltyMembersEdit")
        mem.setPlainText("\n".join(split_members(pg.get("members", ""))))
        mem.setPlaceholderText("一行一个姓名；留空保存将删除被罚小组")
        mem.setMinimumHeight(160)
        layout.addWidget(mem, 1)

        count = QLabel(f"当前 {len(split_members(pg.get('members', '')))} 人")
        count.setObjectName("hint")
        layout.addWidget(count)

        def update_count():
            count.setText(f"当前 {len(self.store._norm_penalty(mem.toPlainText()))} 人")
        mem.textChanged.connect(update_count)

        def save():
            cleaned = [n for n in self.store._norm_penalty(mem.toPlainText()) if "<" not in n and ">" not in n]
            if not cleaned:
                if QMessageBox.question(
                        dlg, "删除被罚小组",
                        "成员为空，保存后将删除整个被罚小组。确定吗？",
                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                self.store.remove_penalty_group()
                dlg.accept()
                self._after_penalty_change()
                return
            gname = (ed_name.text().strip() or "被罚小组")[:30]
            self.store.set_penalty_group_name(gname)
            self.store.set_penalty_group(cleaned)
            dlg.accept()
            self._after_penalty_change()

        def delete_group():
            if QMessageBox.question(
                    dlg, "删除被罚小组",
                    "确定删除整个被罚小组吗？本轮临时调整不会受影响。",
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                return
            self.store.remove_penalty_group()
            dlg.accept()
            self._after_penalty_change()

        row = QHBoxLayout()
        btn_del = QPushButton("删除被罚小组")
        btn_del.clicked.connect(delete_group)
        row.addWidget(btn_del)
        row.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(dlg.reject)
        row.addWidget(cancel)
        ok = QPushButton("保存")
        ok.setObjectName("primary")
        ok.clicked.connect(save)
        row.addWidget(ok)
        layout.addLayout(row)
        dlg.exec()
        dlg.deleteLater()

    def _copy_today_text(self):
        """复制今日值日文字，方便老师发到班级群或贴在黑板上。"""
        plan = self.store.resolve()
        lines = [f"值日安排 · {plan.date_cn} {plan.weekday_cn}"]
        if self.store.show_classroom:
            for g in self.store.classroom_at():
                ms = "、".join(split_members(g.get("members", ""))) or "未填写姓名"
                gname = (self.store.penalty_group or {}).get("name", "被罚小组") if g.get("penalty") else g.get("name", "")
                lines.append(f"教室值日（{gname}）：{ms}")
        if self.store.show_cleaning:
            area_name = (self.store.cleaning_area or {}).get("name") or "清洁区"
            for g in self.store.duty_at("cleaning"):
                ms = "、".join(split_members(g.get("members", ""))) or "未填写姓名"
                gname = (self.store.penalty_group or {}).get("name", "被罚小组") if g.get("penalty") else g.get("name", "")
                lines.append(f"{area_name}（{gname}）：{ms}")
        pg = self.store.penalty_group
        if pg:
            ms = "、".join(split_members(pg.get("members", ""))) or "未填写姓名"
            lines.append(f"{pg.get('name') or '被罚小组'}：{ms}")
        text = "\n".join(lines)
        try:
            QApplication.clipboard().setText(text)
            self.btn_copy_today.setText("已复制 ✓")
            QTimer.singleShot(1600, lambda: self.btn_copy_today.setText("复制今日值日名单"))
        except Exception:
            pass
        return text

    def _update_classroom_members(self):
        g = self.store.current_classroom()
        if not g:
            self.lb_classroom_members.setText("")
            return
        ms = split_members(g.get("members", ""))
        if self.store.paired:
            self.lb_classroom_members.setText("\n".join(
                f"{self._effective_group_name('classroom', group)}    {group['members'] or '未填写姓名'}"
                for group in self.store.classroom_at()))
            return
        self.lb_classroom_members.setText("成员：" + ("、".join(ms) if ms else "（未填写）"))

    def _update_cleaning_members(self):
        if self.store.show_cleaning and self.store.group_count("cleaning") == 2:
            self.lb_cleaning_members.setText("\n".join(
                f"{self.store.display_name('cleaning', group)}    {group['members'] or '未填写姓名'}"
                for group in self.store.duty_at("cleaning")))
            return
        target = "cleaning" if self.store.group_mode == "separate" else "classroom"
        g = self.store.current_cleaning()
        if not g:
            self.lb_cleaning_members.setText("")
            return
        ms = split_members(g.get("members", ""))
        self.lb_cleaning_members.setText("成员：" + ("、".join(ms) if ms else "（未填写）"))

    def _effective_group_name(self, kind: str, group) -> str:
        """展示用组名：被罚小组接管时显示被罚小组名称，否则用小组名。"""
        if group and group.get("penalty"):
            pg = self.store.penalty_group or {}
            return pg.get("name") or "被罚小组"
        return self.store.display_name(kind, group)

    def _group_text(self, group, kind: str = "classroom") -> str:
        ms = split_members(group.get("members", ""))
        detail = "、".join(ms) if ms else "未填写姓名"
        name = self._effective_group_name(kind, group)
        return f"{name}  ·  {detail}"

    def _advance(self):
        self._advance_kind("both")

    def _web_only_locked(self) -> bool:
        return bool(self.store.settings.get("web_only_switch", False))

    def _advance_kind(self, kind: str):
        if self._web_only_locked():
            self.refresh_today()
            QMessageBox.information(
                self, "仅网页换组",
                "当前已开启「仅网页换组」。\n请在网页控制台的设备卡片中换组；关闭网页端该设置后恢复本机切换。")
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
        QTimer.singleShot(700, lambda b=button: b.setEnabled(self._advance_buttons_enabled(kind)))
        self.data_changed.emit()

    def _advance_buttons_enabled(self, kind: str) -> bool:
        if self._web_only_locked():
            return False
        return any(self.store.groups_for(pool) for pool in self.store.visible_kinds
                   if kind in ("both", pool))

    def refresh_today(self):
        self._loading = True
        try:
            plan = self.store.resolve()
            mode = "共用名单" if self.store.group_mode == "shared" else "分开名单"
            show_cleaning = self.store.show_cleaning
            both = self.store.display_scope == "both"
            extra = "" if both else (" · 仅清洁区" if show_cleaning else " · 仅教室")
            if self.store.penalty_duty_kinds():
                extra += " · 被罚值日中"
            if any(g.get("temporary") and not g.get("penalty")
                   for k in self.store.visible_kinds for g in self.store.duty_at(k)):
                extra += " · 临时调整中"
            web_only = self._web_only_locked()
            if web_only:
                extra += " · 仅网页换组"
            self.lb_today_head.setText(
                f"当前值日 · {plan.date_cn} {plan.weekday_cn} · {mode}{extra}")
            banner = getattr(self, "lb_web_only_banner", None)
            if banner is not None:
                banner.setVisible(web_only)
                if web_only:
                    banner.setText(
                        "仅网页换组已开启：本机按钮、下拉选组、悬浮窗与托盘换组已锁定，自动换组同时暂停。"
                        "请在网页控制台换组；关闭网页端该设置后恢复。")
            self.panel_classroom.setVisible(self.store.show_classroom)
            self.panel_cleaning.setVisible(show_cleaning)
            self.btn_clean_only.setVisible(both)
            self.btn_class_only.setVisible(both)
            self.btn_next.setToolTip(
                "仅网页换组已开启，请在网页控制台切换" if web_only
                else "按所选值日范围轮换，隐藏的排班保持不变")
            if web_only:
                self.lb_today_hint.setText(
                    "仅网页换组已开启：请在网页控制台切换当前小组；本机手动换组与自动换组已暂停。")
            else:
                self.lb_today_hint.setText(
                    "不点「换下一组」就一直保持这组值日；下拉框可直接改当前值日组，触屏可上下滑动选组。"
                    "「只换教室 / 只换清洁区」只改其中一项，另一项保持不动。"
                    if both else ("仅轮换清洁区，教室排班已保留。" if show_cleaning else
                                  "仅轮换教室，清洁区排班已保留。"))

            class_groups = self.store.groups_for("classroom")
            clean_groups = self.store.groups_for("cleaning")
            self.cb_classroom.blockSignals(True)
            self.cb_classroom.clear()
            if not class_groups:
                self.cb_classroom.addItem("请先在「小组管理」中添加小组", None)
            for g in class_groups:
                self.cb_classroom.addItem(self._group_text(self.store.effective("classroom", g), "classroom"), g.get("id"))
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
            if not clean_groups:
                self.cb_cleaning.addItem("请先在「小组管理」中添加小组", None)
            # 共用名单 + 清洁区倒序：下拉列表按实际值日顺序排列（视觉上仍是第1组→第N组），
            # 内部数据与轮换方向保持倒序不变。
            ordered_clean = list(reversed(clean_groups)) if (
                self.store.group_mode == "shared" and self.store.cleaning_direction == "reverse") else clean_groups
            for g in ordered_clean:
                self.cb_cleaning.addItem(self._group_text(self.store.effective("cleaning", g), "cleaning"), g.get("id"))
            current = plan.areas[0][1] if plan.areas else None
            if current:
                i = self.cb_cleaning.findData(current.get("id"))
                if i >= 0:
                    self.cb_cleaning.setCurrentIndex(i)
            self.cb_cleaning.blockSignals(False)
            self._update_cleaning_members()

            self.lb_last_switch.setText("距上次换组：" + self.store.last_switch_text)
            self.cb_classroom.setEnabled(not web_only and bool(class_groups))
            self.cb_cleaning.setEnabled(not web_only and bool(clean_groups))
            self.btn_next.setEnabled(self._advance_buttons_enabled("both"))
            self.btn_class_only.setEnabled(self._advance_buttons_enabled("classroom"))
            self.btn_clean_only.setEnabled(self._advance_buttons_enabled("cleaning"))
        finally:
            self._loading = False
        self._refresh_auto_switch_banner()
        self._sync_penalty_ui()

    # ================================================================ 小组管理
    def _page_groups(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(8)

        title = QLabel("小组管理")
        title.setObjectName("pageTitle")
        outer.addWidget(title)

        p = self._panel()
        lay = QVBoxLayout(p)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        outer.addWidget(p, 1)

        self.lb_groups_mode = QLabel("")
        self.lb_groups_mode.setObjectName("hint")
        self.lb_groups_mode.setWordWrap(True)
        lay.addWidget(self.lb_groups_mode)

        self.groups_shared_editor = GroupListEditor(self, "shared")
        self.groups_class_editor = GroupListEditor(self, "classroom")
        self.groups_clean_editor = GroupListEditor(self, "cleaning")

        self.groups_separate_tabs = QTabWidget()
        self.groups_separate_tabs.addTab(self.groups_class_editor, "教室小组")
        self.groups_separate_tabs.addTab(self.groups_clean_editor, "清洁区小组")

        self.groups_stack = QStackedWidget()
        self.groups_stack.addWidget(self.groups_shared_editor)
        self.groups_stack.addWidget(self.groups_separate_tabs)
        lay.addWidget(self.groups_stack, 1)

        # 兼容旧自测脚本：默认共用模式下的小组滚动区
        self.groups_scroll = self.groups_shared_editor.scroll
        return page

    def refresh_groups(self):
        if self.store.group_mode == "shared":
            self.lb_groups_mode.setText(
                "共用一份名单：教室和清洁区使用同一批小组；教室正序，"
                "清洁区方向在「设置」里调整。成员用顿号或逗号分隔。")
            self.groups_stack.setCurrentWidget(self.groups_shared_editor)
            self.groups_shared_editor.refresh()
        else:
            self.lb_groups_mode.setText(
                "分开两套名单：教室和清洁区各自维护组员与顺序，"
                "两套都按正序轮换。成员用顿号或逗号分隔。")
            self.groups_stack.setCurrentWidget(self.groups_separate_tabs)
            self.groups_class_editor.refresh()
            self.groups_clean_editor.refresh()

    def _edit_group(self, gid: str, target: str = "shared",
                    name: Optional[str] = None, members: Optional[str] = None):
        g = self.store.group_by_id(gid, "cleaning" if target == "cleaning" else "shared")
        if not g:
            return
        if name is not None:
            g["name"] = name
        if members is not None:
            g["members"] = members
        self._notify()
        if self.tabs.currentIndex() == 0:
            self.refresh_today()

    def _add_group(self, target: str = "shared"):
        self.store.add_group(target)
        self.refresh_groups()
        self.data_changed.emit()

    def _del_group(self, gid: str, target: str = "shared"):
        g = self.store.group_by_id(gid, "cleaning" if target == "cleaning" else "shared")
        if not g:
            return
        r = QMessageBox.question(self, "删除小组",
                                 f"确定删除「{g.get('name','')}」吗？"
                                 "如果它正在值日，会自动换成其他小组。",
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            return
        self.store.remove_group(gid, target)
        self.refresh_groups()
        self.data_changed.emit()

    def _move_group(self, gid: str, target: str, delta: int):
        self.store.move_group(gid, target, delta)
        self.refresh_groups()
        self.data_changed.emit()

    # ================================================================ 清洁区
    def _page_areas(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)

        title = QLabel("清洁区")
        title.setObjectName("pageTitle")
        lay.addWidget(title)

        p = self._panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        t = QLabel("清洁区设置")
        t.setObjectName("sec")
        v.addWidget(t)

        hint = QLabel("清洁区每轮可安排一组或两组。共用名单支持正序和倒序，独立名单按正序轮换。")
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
        self.lb_area_disabled = QLabel("当前仅显示教室值日。")
        self.lb_area_disabled.setObjectName("hint")
        self.lb_area_disabled.setWordWrap(True)
        v.addWidget(self.lb_area_disabled)
        lay.addWidget(p)
        lay.addStretch(1)
        return page

    def refresh_areas(self):
        name = self.store.cleaning_area.get("name") or "清洁区"
        if self.ed_area_name.text() != name:
            self.ed_area_name.setText(name)
        self.lb_area_disabled.setVisible(not self.store.show_cleaning)

    def _edit_area_name(self, text: str):
        if self._loading or text.strip() == self.store.cleaning_area["name"]:
            return
        self.store.set_area_name(text)
        self.data_changed.emit()

    # ================================================================ 换组顺序
    def _page_preview(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        title = QLabel("换组顺序")
        title.setObjectName("pageTitle")
        lay.addWidget(title)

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
        name = self.store.cleaning_area.get("name") or "清洁区"
        pools = self.store.visible_kinds
        cols = ["步骤"] + ["教室值日" if pool == "classroom" else name for pool in pools]
        self.table.setColumnCount(len(cols))
        self.table.setHorizontalHeaderLabels(cols)
        self.table.setRowCount(14)
        for r in range(14):
            label = "当前" if r == 0 else f"换 {r} 次"
            item = QTableWidgetItem(label)
            if r == 0:
                item.setForeground(QColor(C["accent"]))
            self.table.setItem(r, 0, item)
            for col, pool in enumerate(pools, 1):
                names = "、".join(self.store.display_name(pool, g) for g in self.store.duty_at(pool, r))
                self.table.setItem(r, col, QTableWidgetItem(names or "—"))

    # ================================================================ 更换记录
    KIND_LABELS = {
        "both": "换下一组",
        "classroom": "只换教室",
        "cleaning": "只换清洁区",
        "manual_classroom": "手动选教室",
        "manual_cleaning": "手动选清洁区",
        "delete_fix": "删除小组后自动调整",
        "undo": "撤销上一次换组",
    }

    @staticmethod
    def _history_time(at: str) -> str:
        dt = parse_datetime(at)
        if dt is None:
            return at
        if dt.date() == _dt.date.today():
            return dt.strftime("今天 %H:%M")
        return dt.strftime("%m-%d %H:%M")

    @staticmethod
    def _history_change(item) -> str:
        if not isinstance(item, dict):
            return "—"
        from_item = item.get("from")
        to_item = item.get("to")
        if from_item is None and to_item is None:
            return "—"
        old = (from_item or {}).get("name") or "—"
        new = (to_item or {}).get("name") or "—"
        if old == new:
            return new
        return f"{old} → {new}"

    def _page_history(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        title = QLabel("更换记录")
        title.setObjectName("pageTitle")
        lay.addWidget(title)

        p = self._panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(6)
        self.lb_history_summary = QLabel("暂无更换记录")
        self.lb_history_summary.setObjectName("sec")
        self.lb_history_summary.setWordWrap(True)
        v.addWidget(self.lb_history_summary)
        self.lb_history_detail = QLabel("")
        self.lb_history_detail.setObjectName("hint")
        self.lb_history_detail.setWordWrap(True)
        v.addWidget(self.lb_history_detail)
        lay.addWidget(p)

        undo_row = QHBoxLayout()
        undo_row.addStretch(1)
        self.btn_undo_switch = QPushButton("撤销上一次换组")
        self.btn_undo_switch.setMinimumHeight(40)
        self.btn_undo_switch.setToolTip("恢复到最近一次换组/选组之前的小组；只改当前值日，不改正式名单")
        self.btn_undo_switch.clicked.connect(self._undo_switch)
        undo_row.addWidget(self.btn_undo_switch)
        lay.addLayout(undo_row)

        hint = QLabel("记录每次换组、只换单项和手动选组；最多保留最近 200 条。")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        self.history_table = QTableWidget()
        self.history_table.setColumnCount(4)
        self.history_table.verticalHeader().setVisible(False)
        self.history_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.history_table.setSelectionMode(QTableWidget.NoSelection)
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.history_table.verticalHeader().setDefaultSectionSize(40)
        enable_touch_scroll(self.history_table)
        lay.addWidget(self.history_table, 1)
        return page

    def _undo_switch(self):
        """撤销最近一次换组：恢复到之前的小组。"""
        hist = self.store.history
        if not hist:
            QMessageBox.information(self, "无可撤销", "还没有换组记录，不需要撤销。")
            return
        last = hist[0]
        if not last.get("before_ids"):
            QMessageBox.information(self, "无法撤销", "这条记录来自旧版本，没有保存换组前的小组信息。")
            return
        label = self.KIND_LABELS.get(last.get("kind", ""), last.get("kind", ""))
        if QMessageBox.question(
                self, "撤销上一次换组",
                f"确定撤销「{label}」，恢复到之前的小组吗？\n只修改当前值日，不改动正式名单。",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        if not self.store.undo_last_switch():
            QMessageBox.information(self, "无法撤销", "当前为仅网页换组，或之前的小组已不存在。")
            return
        self.refresh_today()
        self.refresh_history()
        self.data_changed.emit()

    def refresh_history(self):
        hist = []
        for row in self.store.history:
            item = dict(row)
            for pool in ("classroom", "cleaning"):
                if pool not in item and pool + "_before" in item:
                    item[pool] = {"from": {"name": item.get(pool + "_before")},
                                  "to": {"name": item.get(pool + "_after")}}
            item.setdefault("kind", "换组")
            hist.append(item)
        pools = self.store.visible_kinds
        labels = {"classroom": "教室", "cleaning": "清洁区"}
        cols = ["时间", "操作"] + [labels[pool] for pool in pools]
        self.history_table.setColumnCount(len(cols))
        self.history_table.setHorizontalHeaderLabels(cols)

        if hasattr(self, "btn_undo_switch"):
            self.btn_undo_switch.setEnabled(bool(hist) and bool(hist[0].get("before_ids")))
        if not hist:
            self.lb_history_summary.setText("暂无更换记录")
            self.lb_history_detail.setText(
                "点「换下一组」「只换教室」或手动选组后，这里会显示上次换了什么。")
            self.history_table.setRowCount(0)
            return

        last = hist[0]
        label = self.KIND_LABELS.get(last.get("kind", ""), last.get("kind", ""))
        if last.get("source"):
            label += f"（{last.get('source')}）"
        when = self._history_time(last.get("at", ""))
        self.lb_history_summary.setText(
            f"上次更换：{when}（{elapsed_since(last.get('at', ''))}） · {label}")
        parts = [labels[pool] + " " + self._history_change(last.get(pool)) for pool in pools]
        self.lb_history_detail.setText(" · ".join(parts))

        self.history_table.setRowCount(len(hist))
        for r, item in enumerate(hist):
            label = self.KIND_LABELS.get(item.get("kind", ""), item.get("kind", ""))
            if item.get("source"):
                label += f"（{item.get('source')}）"
            values = [self._history_time(item.get("at", "")), label]
            values.extend(self._history_change(item.get(pool)) for pool in pools)
            for c, text in enumerate(values):
                cell = QTableWidgetItem(text)
                if r == 0:
                    cell.setForeground(QColor(C["accent"]))
                self.history_table.setItem(r, c, cell)

    # ================================================================ 设置
    def _page_settings(self) -> QWidget:
        page = QWidget()
        page.setObjectName("settingsPage")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(8)
        page_title = QLabel("设置")
        page_title.setObjectName("pageTitle")
        outer.addWidget(page_title)

        self.section = QButtonGroup(page)
        self.settings_stack = QStackedWidget()
        tabs_bar = QFrame()
        tabs_bar.setObjectName("settingsTabs")
        nav = QHBoxLayout(tabs_bar)
        nav.setContentsMargins(6, 4, 6, 0)
        nav.setSpacing(2)
        outer.addWidget(tabs_bar)
        outer.addWidget(self.settings_stack, 1)

        # 小组模式与方向
        p = self._panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(10)
        t = QLabel("小组与轮换")
        t.setObjectName("sec")
        v.addWidget(t)

        mrow = QHBoxLayout()
        mrow.setSpacing(10)
        mrow.addWidget(QLabel("小组名单"))
        self.cb_group_mode = QComboBox()
        self.cb_group_mode.addItem("共用一份名单（教室/清洁区一起）", "shared")
        self.cb_group_mode.addItem("分开两套名单（各自维护）", "separate")
        self.cb_group_mode.currentIndexChanged.connect(self._change_group_mode)
        mrow.addWidget(self.cb_group_mode, 1)
        v.addLayout(mrow)

        drow = QHBoxLayout()
        drow.setSpacing(10)
        drow.addWidget(QLabel("清洁区方向"))
        self.cb_cleaning_direction = QComboBox()
        self.cb_cleaning_direction.addItem("正序（1→N）", "forward")
        self.cb_cleaning_direction.addItem("倒序（N→1）", "reverse")
        self.cb_cleaning_direction.currentIndexChanged.connect(self._change_cleaning_direction)
        drow.addWidget(self.cb_cleaning_direction, 1)
        v.addLayout(drow)

        self.lb_group_mode_hint = QLabel("")
        self.lb_group_mode_hint.setObjectName("hint")
        self.lb_group_mode_hint.setWordWrap(True)
        v.addWidget(self.lb_group_mode_hint)

        # 悬浮窗
        p2 = self._panel()
        v2 = QVBoxLayout(p2)
        v2.setContentsMargins(16, 14, 16, 14)
        v2.setSpacing(10)
        t2 = QLabel("悬浮窗")
        t2.setObjectName("sec")
        v2.addWidget(t2)

        scope_row = QHBoxLayout()
        scope_row.addWidget(QLabel("显示范围"))
        self.cb_scope = QComboBox()
        self.cb_scope.setAccessibleName("显示范围")
        self.cb_scope.addItem("教室和清洁区", "both")
        self.cb_scope.addItem("只显示教室", "classroom")
        self.cb_scope.addItem("只显示清洁区", "cleaning")
        self.cb_scope.currentIndexChanged.connect(self._change_scope)
        scope_row.addWidget(self.cb_scope, 1)
        v2.addLayout(scope_row)

        self.ck_top = QCheckBox("悬浮窗总在最前面（置顶）")
        self.ck_top.toggled.connect(self._toggle_top)
        v2.addWidget(self.ck_top)

        self.ck_members = QCheckBox("显示成员姓名")
        self.ck_members.toggled.connect(self._toggle_members)
        v2.addWidget(self.ck_members)

        self.cb_float_layout = QComboBox()
        self.cb_float_layout.setMinimumHeight(38)
        for text, mode in (("只显示当前组", "single"), ("当前组与下一组并排", "side"),
                           ("当前组与下一组上下排列", "stack"),
                           ("下一组显示在清洁区下方", "current_next"),
                           ("两组同时值日，每次轮换两组", "paired")):
            self.cb_float_layout.addItem(text, mode)
        layout_row = QHBoxLayout()
        layout_row.addWidget(QLabel("教室值日显示"))
        layout_row.addWidget(self.cb_float_layout, 1)
        self.cb_float_layout.currentIndexChanged.connect(self._change_float_layout)
        v2.addLayout(layout_row)
        cleaning_row = QHBoxLayout()
        cleaning_row.addWidget(QLabel("清洁区值日显示"))
        self.cb_cleaning_layout = QComboBox()
        self.cb_cleaning_layout.setAccessibleName("清洁区值日显示")
        self.cb_cleaning_layout.addItem("只显示当前组", False)
        self.cb_cleaning_layout.addItem("两组同时值日，每次轮换两组", True)
        self.cb_cleaning_layout.currentIndexChanged.connect(
            lambda: self._float_option("cleaning_paired", self.cb_cleaning_layout.currentData()))
        cleaning_row.addWidget(self.cb_cleaning_layout, 1)
        v2.addLayout(cleaning_row)
        flags = QHBoxLayout()
        self.float_fields = {}
        for key, text in (("show_date", "日期"), ("show_weekday", "星期"), ("show_elapsed", "换组间隔")):
            box = QCheckBox(text)
            box.toggled.connect(lambda on, name=key: self._float_option(name, on))
            self.float_fields[key] = box
            flags.addWidget(box)
        v2.addLayout(flags)
        self.name_scale = QComboBox()
        for percent in (75, 90, 100, 110, 125, 150):
            self.name_scale.addItem(f"{percent}%", percent / 100)
        self.name_scale.currentIndexChanged.connect(
            lambda: self._float_option("float_scale", self.name_scale.currentData()))
        size_row = QHBoxLayout()
        size_row.addWidget(QLabel("姓名字号"))
        size_row.addWidget(self.name_scale, 1)
        v2.addLayout(size_row)

        # 悬浮窗圆角大小
        radius_row = QHBoxLayout()
        radius_row.setSpacing(10)
        radius_row.addWidget(QLabel("圆角大小"))
        self.sl_radius = QSlider(Qt.Horizontal)
        self.sl_radius.setRange(0, 40)
        self.sl_radius.setMinimumHeight(32)
        self.sl_radius.setTracking(False)
        self.sl_radius.setToolTip("拖动调整悬浮窗外框圆角；0 为直角，默认跟随主题")
        self.sl_radius.valueChanged.connect(self._change_float_radius)
        radius_row.addWidget(self.sl_radius, 1)
        self.lb_radius = QLabel("跟随主题")
        self.lb_radius.setMinimumWidth(68)
        radius_row.addWidget(self.lb_radius)
        self.btn_radius_default = QPushButton("默认")
        self.btn_radius_default.setFixedWidth(52)
        self.btn_radius_default.clicked.connect(self._reset_float_radius)
        radius_row.addWidget(self.btn_radius_default)
        v2.addLayout(radius_row)

        self.ck_resize_lock = QCheckBox("锁定悬浮窗放大缩小（只会保持当前尺寸，仍可移动）")
        self.ck_resize_lock.toggled.connect(lambda on: self._float_option("float_resize_locked", on))
        v2.addWidget(self.ck_resize_lock)

        self.ck_float_lock = QCheckBox("悬浮窗换组需要方向解锁（防止学生偷换）")
        self.ck_float_lock.toggled.connect(self._toggle_float_lock)
        v2.addWidget(self.ck_float_lock)
        lb_float_lock = QLabel("开启后，点悬浮窗卡片或菜单换组时需依次点 ↑ ↓ ← →；解锁 5 分钟内有效。")
        lb_float_lock.setObjectName("hint")
        lb_float_lock.setWordWrap(True)
        v2.addWidget(lb_float_lock)

        self.ck_position = QCheckBox("锁定位置（可点按，不可拖动）")
        self.ck_position.toggled.connect(lambda on: self._float_option("position_locked", on))
        v2.addWidget(self.ck_position)
        self.ck_through = QCheckBox("鼠标穿透（点击交给下层窗口）")
        self.ck_through.toggled.connect(self._toggle_click_through)
        v2.addWidget(self.ck_through)
        lb_through = QLabel("鼠标和触摸都将穿透。点托盘菜单关闭穿透，或按 Ctrl+Alt+L。")
        lb_through.setObjectName("hint")
        lb_through.setWordWrap(True)
        v2.addWidget(lb_through)

        orow = QHBoxLayout()
        orow.setSpacing(10)
        orow.addWidget(QLabel("背景不透明度"))
        self.sl_opacity = QSlider(Qt.Horizontal)
        self.sl_opacity.setRange(30, 100)
        self.sl_opacity.setMinimumHeight(32)
        self.sl_opacity.setTracking(False)
        self.sl_opacity.sliderMoved.connect(lambda value: self.lb_opacity.setText(f"{value}%"))
        self.sl_opacity.valueChanged.connect(self._change_opacity)
        orow.addWidget(self.sl_opacity, 1)
        self.lb_opacity = QLabel("65%")
        self.lb_opacity.setMinimumWidth(48)
        orow.addWidget(self.lb_opacity)

        brow = QHBoxLayout()
        b1 = QPushButton("把悬浮窗移回屏幕右上角")
        b1.clicked.connect(self._reset_float_pos)
        brow.addWidget(b1)
        brow.addStretch(1)
        v2.addLayout(brow)

        # 悬浮窗背景
        pbg = self._panel()
        vbg = QVBoxLayout(pbg)
        vbg.setContentsMargins(16, 14, 16, 14)
        vbg.setSpacing(10)
        tbg = QLabel("悬浮窗外观")
        tbg.setObjectName("sec")
        vbg.addWidget(tbg)
        self.skin_group = QButtonGroup(page)
        self.skin_buttons = {}
        self.skin_grid = QGridLayout()
        self.skin_grid.setSpacing(5)
        for i, key in enumerate(theme.SKIN_ORDER):
            sample = SkinSample(theme.get(key))
            self.skin_buttons[key] = sample
            self.skin_group.addButton(sample)
            self.skin_grid.addWidget(sample, i // 3, i % 3)
            sample.clicked.connect(lambda checked=False, k=key: self._select_skin(k))
        vbg.addLayout(self.skin_grid)
        vbg.addLayout(orow)
        self.lb_background = QLabel("默认背景（Fluent 云白）")
        self.lb_background.setObjectName("hint")
        self.lb_background.setWordWrap(True)
        vbg.addWidget(self.lb_background)
        bgrow = QHBoxLayout()
        bgrow.setSpacing(8)
        self.btn_bg_choose = QPushButton("选择本地 PNG…")
        self.btn_bg_choose.setMinimumHeight(40)
        self.btn_bg_choose.clicked.connect(self._choose_background)
        self.btn_bg_clear = QPushButton("移除图片")
        self.btn_bg_clear.setMinimumHeight(40)
        self.btn_bg_clear.clicked.connect(self._clear_background)
        bgrow.addWidget(self.btn_bg_choose)
        bgrow.addWidget(self.btn_bg_clear)
        bgrow.addStretch(1)
        vbg.addLayout(bgrow)
        lb_bg_hint = QLabel("选择外观即时生效。自定义背景会叠加所选主题的底色。")
        lb_bg_hint.setObjectName("hint")
        lb_bg_hint.setWordWrap(True)
        vbg.addWidget(lb_bg_hint)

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
        self.animation_boxes = {}
        for key, label in (
            ("anim_enabled", "启用动画"), ("anim_splash", "开机描边动画"),
            ("anim_entrance", "悬浮窗入场动画"), ("anim_switch", "换组淡入动画"),
            ("anim_low_power", "低性能模式（暂停动画）"),
        ):
            box = QCheckBox(label)
            box.setMinimumHeight(34)
            box.toggled.connect(lambda on, name=key: self._toggle_preference(name, on))
            self.animation_boxes[key] = box
            v3.addWidget(box)

        # 安全
        psec = self._panel()
        vsec = QVBoxLayout(psec)
        vsec.setContentsMargins(16, 14, 16, 14)
        vsec.setSpacing(10)
        tsec = QLabel("管理密码")
        tsec.setObjectName("sec")
        vsec.addWidget(tsec)
        self.ck_lock_admin = QCheckBox("打开管理界面需要密码（防止学生偷改小组）")
        self.ck_lock_admin.toggled.connect(self._toggle_lock_admin)
        vsec.addWidget(self.ck_lock_admin)
        self.lb_security = QLabel("")
        self.lb_security.setObjectName("hint")
        self.lb_security.setWordWrap(True)
        vsec.addWidget(self.lb_security)
        self.btn_password = QPushButton("设置管理密码")
        self.btn_password.setMinimumHeight(40)
        self.btn_password.clicked.connect(self._change_admin_password)
        vsec.addWidget(self.btn_password)

        self.ck_gesture = QCheckBox("使用手势密码（3x3 连线，触屏更好按）")
        self.ck_gesture.toggled.connect(self._toggle_gesture)
        vsec.addWidget(self.ck_gesture)
        lb_g = QLabel("打开后点下面的按钮画一遍手势（至少连 4 个点）；"
                      "之后打开管理界面只需画手势，不用输密码。")
        lb_g.setObjectName("hint")
        lb_g.setWordWrap(True)
        vsec.addWidget(lb_g)
        self.btn_gesture = QPushButton("设置手势密码")
        self.btn_gesture.setMinimumHeight(40)
        self.btn_gesture.clicked.connect(self._set_gesture)
        vsec.addWidget(self.btn_gesture)

        self.btn_quick = QPushButton("快速配置 / 一键导入配置…")
        self.btn_quick.setMinimumHeight(40)
        self.btn_quick.clicked.connect(self._open_quick_config)
        v.addWidget(self.btn_quick)
        wizard = QPushButton("打开新手配置向导…")
        wizard.setMinimumHeight(40)
        wizard.clicked.connect(self._open_onboard)
        v.addWidget(wizard)

        # ClassIsland 插件测试
        pci = self._panel()
        vci = QVBoxLayout(pci)
        vci.setContentsMargins(16, 14, 16, 14)
        vci.setSpacing(10)
        tci = QLabel("ClassIsland 插件（可选）")
        tci.setObjectName("sec")
        vci.addWidget(tci)
        lb_ci = QLabel("安装 ClassIsland 的「值日提醒 V2」插件，并在插件设置里选择提醒时间。"
                       "安装插件后，点下面的按钮会在 ClassIsland 里立即弹出一条测试提醒，"
                       "不需要等到设定时间。")
        lb_ci.setObjectName("hint")
        lb_ci.setWordWrap(True)
        vci.addWidget(lb_ci)
        self.ck_plugin = QCheckBox("ClassIsland 定时提醒")
        self.ck_plugin.setMinimumHeight(34)
        self.ck_plugin.toggled.connect(self._toggle_plugin)
        vci.addWidget(self.ck_plugin)
        self.btn_plugin_test = QPushButton("发送 ClassIsland 测试提醒")
        self.btn_plugin_test.setMinimumHeight(40)
        self.btn_plugin_test.clicked.connect(self._send_plugin_test)
        vci.addWidget(self.btn_plugin_test)
        self.lb_plugin_test = QLabel("")
        self.lb_plugin_test.setObjectName("hint")
        self.lb_plugin_test.setWordWrap(True)
        vci.addWidget(self.lb_plugin_test)

        # 本机提醒
        pr = self._panel()
        vr = QVBoxLayout(pr)
        vr.setContentsMargins(16, 14, 16, 14)
        vr.setSpacing(10)
        tr = QLabel("本机定时提醒")
        tr.setObjectName("sec")
        vr.addWidget(tr)

        self.ck_remind = QCheckBox("到点用托盘气泡提醒该换组了")
        self.ck_remind.toggled.connect(self._toggle_remind)
        vr.addWidget(self.ck_remind)

        rrow = QHBoxLayout()
        rrow.setSpacing(8)
        rrow.addWidget(QLabel("提醒时间"))
        self.ed_remind_times = QLineEdit("")
        self.ed_remind_times.setMinimumHeight(38)
        self.ed_remind_times.setPlaceholderText("例如 07:40、16:20（多个用逗号或换行分隔）")
        self.ed_remind_times.editingFinished.connect(self._save_remind_times)
        rrow.addWidget(self.ed_remind_times, 1)
        vr.addLayout(rrow)

        self.ck_remind_weekend = QCheckBox("周六、周日不提醒")
        self.ck_remind_weekend.toggled.connect(self._toggle_remind_weekend)
        vr.addWidget(self.ck_remind_weekend)

        srow = QHBoxLayout()
        srow.setSpacing(8)
        srow.addWidget(QLabel("静音时段"))
        self.ed_remind_silent = QLineEdit("")
        self.ed_remind_silent.setMinimumHeight(38)
        self.ed_remind_silent.setPlaceholderText("例如 12:00-13:30，留空表示不静音")
        self.ed_remind_silent.editingFinished.connect(self._save_remind_silent)
        srow.addWidget(self.ed_remind_silent, 1)
        vr.addLayout(srow)

        self.lb_remind_hint = QLabel("")
        self.lb_remind_hint.setObjectName("hint")
        self.lb_remind_hint.setWordWrap(True)
        vr.addWidget(self.lb_remind_hint)

        # 自动换组（默认关闭；只在本程序运行时生效）
        pauto = self._panel()
        vauto = QVBoxLayout(pauto)
        vauto.setContentsMargins(16, 14, 16, 14)
        vauto.setSpacing(10)
        tauto = QLabel("自动换组")
        tauto.setObjectName("sec")
        vauto.addWidget(tauto)

        self.lb_auto_switch_hint = QLabel(
            "自动换组只在本程序运行时生效；开启后将在设定时间换到下一组，"
            "错过不会补换；节假日请加入跳过日期。")
        self.lb_auto_switch_hint.setObjectName("notice")
        self.lb_auto_switch_hint.setWordWrap(True)
        vauto.addWidget(self.lb_auto_switch_hint)

        self.ck_auto_switch = QCheckBox("启用自动换组")
        self.ck_auto_switch.setAccessibleName("启用自动换组")
        self.ck_auto_switch.toggled.connect(self._toggle_auto_switch)
        vauto.addWidget(self.ck_auto_switch)

        trow = QHBoxLayout()
        trow.setSpacing(8)
        trow.addWidget(QLabel("换组时间"))
        self.ed_auto_switch_time = QLineEdit("07:30")
        self.ed_auto_switch_time.setMinimumHeight(38)
        self.ed_auto_switch_time.setMaximumWidth(150)
        self.ed_auto_switch_time.setPlaceholderText("HH:MM，如 07:30")
        self.ed_auto_switch_time.setAccessibleName("自动换组时间")
        self.ed_auto_switch_time.returnPressed.connect(self._save_auto_switch)
        trow.addWidget(self.ed_auto_switch_time)
        lb_time = QLabel("24 小时制 HH:MM")
        lb_time.setObjectName("hint")
        trow.addWidget(lb_time)
        trow.addStretch(1)
        vauto.addLayout(trow)

        self.ck_auto_switch_weekdays = QCheckBox("只在周一至周五自动换组")
        self.ck_auto_switch_weekdays.setAccessibleName("只在周一至周五自动换组")
        self.ck_auto_switch_weekdays.setChecked(True)
        vauto.addWidget(self.ck_auto_switch_weekdays)

        lb_skip = QLabel("跳过日期（可留空）")
        lb_skip.setObjectName("hint")
        vauto.addWidget(lb_skip)
        self.ed_auto_switch_skip = QPlainTextEdit()
        self.ed_auto_switch_skip.setPlaceholderText(
            "每行或用逗号、顿号分隔，格式 YYYY-MM-DD；这些日期不自动换组，适合节假日/调休")
        self.ed_auto_switch_skip.setFixedHeight(72)
        self.ed_auto_switch_skip.setAccessibleName("跳过日期")
        vauto.addWidget(self.ed_auto_switch_skip)

        self.lb_auto_switch_state = QLabel("")
        self.lb_auto_switch_state.setObjectName("hint")
        self.lb_auto_switch_state.setWordWrap(True)
        vauto.addWidget(self.lb_auto_switch_state)

        arow_btn = QHBoxLayout()
        arow_btn.addStretch(1)
        self.btn_auto_switch_save = QPushButton("保存自动换组设置")
        self.btn_auto_switch_save.setObjectName("primary")
        self.btn_auto_switch_save.setMinimumHeight(38)
        self.btn_auto_switch_save.clicked.connect(self._save_auto_switch)
        arow_btn.addWidget(self.btn_auto_switch_save)
        vauto.addLayout(arow_btn)

        # AI 助手
        pai = self._panel()
        vai = QVBoxLayout(pai)
        vai.setContentsMargins(16, 14, 16, 14)
        vai.setSpacing(10)
        tai = QLabel("AI 助手")
        tai.setObjectName("sec")
        vai.addWidget(tai)

        self.ck_ai = QCheckBox("启用 AI 助手（小值）")
        self.ck_ai.toggled.connect(self._toggle_ai)
        vai.addWidget(self.ck_ai)
        arow = QHBoxLayout()
        arow.setSpacing(8)
        arow.addWidget(QLabel("服务方式"))
        self.cb_ai_provider = QComboBox()
        self.cb_ai_provider.setMinimumHeight(38)
        self.cb_ai_provider.addItem("在线 API（OpenAI 兼容）", "openai")
        self.cb_ai_provider.addItem("本地模型（Ollama）", "ollama")
        self.cb_ai_provider.currentIndexChanged.connect(self._change_ai_provider)
        arow.addWidget(self.cb_ai_provider, 1)
        vai.addLayout(arow)

        erow = QHBoxLayout()
        erow.setSpacing(8)
        erow.addWidget(QLabel("接口地址"))
        self.ed_ai_endpoint = QLineEdit()
        self.ed_ai_endpoint.setMinimumHeight(38)
        self.ed_ai_endpoint.setPlaceholderText("如 https://api.deepseek.com/v1 或 http://127.0.0.1:11434")
        self.ed_ai_endpoint.editingFinished.connect(self._save_ai_fields)
        erow.addWidget(self.ed_ai_endpoint, 1)
        vai.addLayout(erow)

        mrow2 = QHBoxLayout()
        mrow2.setSpacing(8)
        mrow2.addWidget(QLabel("模型名"))
        self.ed_ai_model = QLineEdit()
        self.ed_ai_model.setMinimumHeight(38)
        self.ed_ai_model.setPlaceholderText("如 deepseek-chat、qwen2.5:3b")
        self.ed_ai_model.editingFinished.connect(self._save_ai_fields)
        mrow2.addWidget(self.ed_ai_model, 1)
        vai.addLayout(mrow2)

        krow = QHBoxLayout()
        krow.setSpacing(8)
        self.key_label = QLabel("API Key")
        krow.addWidget(self.key_label)
        self.ed_ai_key = QLineEdit()
        self.ed_ai_key.setMinimumHeight(38)
        self.ed_ai_key.setEchoMode(QLineEdit.Password)
        self.ed_ai_key.setPlaceholderText("本地模型可留空")
        self.ed_ai_key.editingFinished.connect(self._save_ai_fields)
        krow.addWidget(self.ed_ai_key, 1)
        vai.addLayout(krow)

        brow2 = QHBoxLayout()
        brow2.setSpacing(8)
        self.btn_models = QPushButton("魔搭模型下载…")
        self.btn_models.setMinimumHeight(40)
        self.btn_models.clicked.connect(self._models)
        brow2.addWidget(self.btn_models)
        self.btn_ai_test = QPushButton("打开小值")
        self.btn_ai_test.setMinimumHeight(40)
        self.btn_ai_test.clicked.connect(self._open_ai_preview)
        brow2.addWidget(self.btn_ai_test)
        brow2.addStretch(1)
        vai.addLayout(brow2)
        self.ck_search = QCheckBox("允许小值联网搜索（必应）")
        self.ck_search.toggled.connect(self._toggle_search)
        vai.addWidget(self.ck_search)

        self.lb_ai_state = QLabel("")
        self.lb_ai_state.setObjectName("hint")
        self.lb_ai_state.setWordWrap(True)
        vai.addWidget(self.lb_ai_state)

        # 更新
        pu = self._panel()
        vu = QVBoxLayout(pu)
        vu.setContentsMargins(16, 14, 16, 14)
        vu.setSpacing(10)
        tu = QLabel("版本更新")
        tu.setObjectName("sec")
        self.web_button = QPushButton("官网与远程管理（扫码绑定）…")
        self.web_button.clicked.connect(self._open_web_portal)
        vu.addWidget(self.web_button)
        vu.addWidget(tu)
        self.ck_update = QCheckBox("启动时及每 6 小时检查更新")
        self.ck_update.toggled.connect(self._toggle_update_check)
        vu.addWidget(self.ck_update)
        self.ck_auto_update = QCheckBox("发现新版时自动下载并重启安装")
        self.ck_auto_update.toggled.connect(self._toggle_update_auto)
        vu.addWidget(self.ck_auto_update)
        self.ck_mirrors = QCheckBox("下载更新时自动选择延迟最低的线路")
        self.ck_mirrors.toggled.connect(lambda on: self._toggle_preference("update_mirrors", on))
        vu.addWidget(self.ck_mirrors)
        from .update import MIRRORS
        mirror_hint = QLabel(f"对比 GitHub 和 {len(MIRRORS)} 条镜像线路，持续过慢或失败时自动换线。关闭后只用 GitHub。"
                             "所有安装包均按 GitHub 官方 SHA-256 校验。")
        mirror_hint.setToolTip("GitHub\n" + "\n".join(MIRRORS))
        mirror_hint.setObjectName("hint")
        mirror_hint.setWordWrap(True)
        vu.addWidget(mirror_hint)
        urow = QHBoxLayout()
        urow.setSpacing(8)
        self.btn_update = QPushButton("立即检查更新")
        self.btn_update.setMinimumHeight(40)
        self.btn_update.clicked.connect(self._check_update_now)
        urow.addWidget(self.btn_update)
        self.btn_open_release = QPushButton("打开发布页")
        self.btn_open_release.setMinimumHeight(40)
        self.btn_open_release.setEnabled(False)
        self.btn_open_release.clicked.connect(self._open_release_page)
        urow.addWidget(self.btn_open_release)
        urow.addStretch(1)
        vu.addLayout(urow)
        self.lb_update = QLabel("")
        self.lb_update.setObjectName("hint")
        self.lb_update.setWordWrap(True)
        vu.addWidget(self.lb_update)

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

        lb_migrate = QLabel("换电脑 / 重装程序：在旧电脑点「导出数据」存成文件，"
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
        sections = [("排班", (p, p5)), ("悬浮窗", (p2,)), ("外观", (pbg,)),
                    ("提醒", (pr, pci)), ("助手", (pai,)),
                    ("系统", (pu, p3, psec)), ("自动换组", (pauto,))]
        for index, (name, panels) in enumerate(sections):
            button = QPushButton(name)
            button.setObjectName("category")
            button.setCheckable(True)
            button.setChecked(index == 0)
            self.section.addButton(button, index)
            nav.addWidget(button, 1)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            host = QWidget()
            content = QVBoxLayout(host)
            content.setContentsMargins(0, 0, 5, 8)
            content.setSpacing(12)
            for panel in panels:
                content.addWidget(panel)
            content.addStretch(1)
            scroll.setWidget(host)
            enable_touch_scroll(scroll)
            self.settings_stack.addWidget(scroll)
        self.section.idClicked.connect(self.settings_stack.setCurrentIndex)
        return page

    def _open_web_portal(self):
        portal = getattr(self.store, "portal", None)
        if portal is None:
            QMessageBox.information(self, "官网连接", "官网连接组件尚未就绪，请重启程序后再试。")
            return
        portal.show_dialog(self)

    def _select_skin(self, key):
        if not self._loading:
            self.store.set_setting("skin", key)
            self._skin_status()

    def _skin_status(self):
        skin = theme.get(self.store.settings.get("skin"))
        self.skin_buttons[skin.key].setChecked(True)
        has_image = bool(self.store.settings.get("background_image")) and os.path.isfile(
            os.path.join(app_dir(), "background.png"))
        self.lb_background.setText(f"当前外观  {skin.name}" + ("  ·  已使用自定义背景" if has_image else ""))
        self.btn_bg_clear.setEnabled(has_image)

    def refresh_settings(self):
        self._loading = True
        try:
            s = self.store.settings
            self.cb_group_mode.blockSignals(True)
            self.cb_group_mode.setCurrentIndex(
                max(0, self.cb_group_mode.findData(self.store.group_mode)))
            self.cb_group_mode.blockSignals(False)
            self.cb_cleaning_direction.blockSignals(True)
            self.cb_cleaning_direction.setCurrentIndex(
                max(0, self.cb_cleaning_direction.findData(self.store.cleaning_direction)))
            self.cb_cleaning_direction.blockSignals(False)
            shared = self.store.group_mode == "shared"
            show_cleaning = self.store.show_cleaning
            self.cb_cleaning_direction.setEnabled(shared and show_cleaning)
            mode_hint = (
                "共用模式：教室和清洁区共用名单，清洁区方向可调。"
                if shared else
                "分开模式：教室、清洁区各自维护名单，两套都按正序轮换。两种模式各自保存名单。")
            if not show_cleaning:
                mode_hint += " 清洁区显示已关闭，换组时只换教室。"
            self.lb_group_mode_hint.setText(mode_hint)
            self.cb_scope.setCurrentIndex(self.cb_scope.findData(self.store.display_scope))
            self.cb_float_layout.setEnabled(self.store.show_classroom)
            self.cb_cleaning_layout.setEnabled(show_cleaning)
            self.cb_cleaning_layout.setCurrentIndex(int(bool(s.get("cleaning_paired", False))))
            self.ck_float_lock.setChecked(self.store.float_switch_locked)
            self.ck_lock_admin.setChecked(self.store.security_enabled)
            if self.store.security_enabled:
                self.lb_security.setText("管理界面已加锁：打开管理界面时需要输入密码。")
            elif self.store.password_set:
                self.lb_security.setText("已保存密码，但当前未启用。")
            else:
                self.lb_security.setText("尚未设置密码。")
            self.btn_password.setText("修改管理密码" if self.store.password_set else "设置管理密码")
            self._skin_status()
            self.ck_top.setChecked(bool(s.get("always_on_top", False)))
            self.ck_members.setChecked(bool(s.get("show_members", True)))
            for key, box in self.float_fields.items():
                box.setChecked(bool(s.get(key, True)))
            self.name_scale.setCurrentIndex(self.name_scale.findData(s.get("float_scale", 1.0)))
            self.ck_position.setChecked(bool(s.get("position_locked")))
            self.ck_through.setChecked(bool(s.get("click_through", False)))
            self.ck_remind.setChecked(bool(s.get("remind_native", False)))
            self.ck_remind_weekend.setChecked(bool(s.get("remind_skip_weekend", True)))
            self.ed_remind_times.setText(str(s.get("remind_times") or ""))
            self.ed_remind_silent.setText(str(s.get("remind_silent") or ""))
            self._refresh_remind_hint()
            val = int(float(s.get("opacity", 0.65)) * 100)
            self.sl_opacity.setValue(val)
            self.lb_opacity.setText(f"{val}%")
            radius = s.get("float_radius", -1)
            radius = radius if type(radius) is int and -1 <= radius <= 40 else -1
            self.sl_radius.blockSignals(True)
            self.sl_radius.setValue(18 if radius < 0 else radius)
            self.sl_radius.blockSignals(False)
            self.lb_radius.setText("跟随主题" if radius < 0 else f"{radius} px")
            self.ck_resize_lock.setChecked(bool(s.get("float_resize_locked", False)))
            self.ck_auto.setChecked(autostart.is_enabled())
            path = data_path()
            self.lb_datapath.setToolTip(path)
            self.lb_datapath.setText("数据文件：" + self.lb_datapath.fontMetrics().elidedText(
                path, Qt.ElideMiddle, 260))
            self.ck_update.setChecked(bool(s.get("update_check", True)))
            self.ck_auto_update.setChecked(bool(s.get("update_auto", False)))
            self.ck_auto_update.setEnabled(self.ck_update.isChecked())
            self.ck_mirrors.setChecked(bool(s.get("update_mirrors", True)))
            self.ck_plugin.setChecked(bool(s.get("remind_classisland", False)))
            mode = s.get("dual_mode", "current_next") if s.get("layout") == "dual" else "single"
            self.cb_float_layout.setCurrentIndex(max(0, self.cb_float_layout.findData(mode)))
            for key, box in self.animation_boxes.items():
                box.setChecked(bool(s.get(key, key != "anim_low_power")))
            self.ck_gesture.setChecked(bool(self.store.security.get("gesture")))
            self.ck_ai.setChecked(bool(s.get("ai_enabled", False)))
            idx = self.cb_ai_provider.findData(str(s.get("ai_provider") or "openai"))
            self.cb_ai_provider.setCurrentIndex(max(0, idx))
            self.ed_ai_endpoint.setText(str(s.get("ai_endpoint") or ""))
            self.ed_ai_model.setText(str(s.get("ai_model") or ""))
            self.ed_ai_key.setText(str(s.get("ai_key") or ""))
            self._refresh_ai_state()
        finally:
            self._loading = False
        self._refresh_auto_switch_ui()

    # ---------------------------------------------------------------- 自动换组
    def _auto_service(self, create: bool = False):
        """取 store.auto_switch 上的服务；只在用户主动操作时按需新建。"""
        svc = getattr(self.store, "auto_switch", None)
        if svc is None and create:
            try:
                from .auto_switch import AutoSwitchService
                svc = AutoSwitchService(self.store, parent=self)
            except Exception as exc:
                logging.exception("初始化自动换组服务失败")
                QMessageBox.warning(self, "自动换组不可用",
                                    f"无法初始化自动换组服务：\n{exc}")
                return None
            self.store.auto_switch = svc
        if svc is not None:
            self._bind_auto_service(svc)
        return svc

    def _bind_auto_service(self, svc) -> None:
        old = getattr(self, "_auto_service_obj", None)
        if old is svc:
            return
        if old is not None:
            try:
                old.changed.disconnect(self.refresh_auto_switch)
            except Exception:
                pass
        try:
            svc.changed.connect(self.refresh_auto_switch)
        except Exception:
            logging.exception("连接自动换组 changed 信号失败")
        self._auto_service_obj = svc

    def refresh_auto_switch(self, *_args) -> None:
        """服务配置变化 / 外部刷新入口：同步设置页控件与当前值日提示条。"""
        self._refresh_auto_switch_ui()
        # 自动换组成功后会写入 history[0]["source"]="自动"；如果正好打开着更换记录，
        # 立即重绘，让“（自动）”标签无需切换页签就能出现。
        try:
            if self.tabs.currentIndex() == 4:
                self.refresh_history()
        except Exception:
            pass

    def _refresh_auto_switch_ui(self) -> None:
        if not hasattr(self, "ck_auto_switch"):
            return
        svc = self._auto_service()
        prev = self._loading
        self._loading = True
        try:
            if svc is None:
                self.ck_auto_switch.setChecked(False)
                self.ed_auto_switch_time.setText("07:30")
                self.ck_auto_switch_weekdays.setChecked(True)
                self.ed_auto_switch_skip.setPlainText("")
                self.lb_auto_switch_state.setText(
                    "自动换组尚未启用（默认关闭）；首次开启或保存时会载入自动换组配置。")
            else:
                try:
                    enabled = bool(svc.enabled)
                    time_text = str(svc.time_text or "07:30")
                    weekdays = bool(svc.weekdays_only)
                    skip = list(svc.skip_dates or [])
                except Exception as exc:
                    self.lb_auto_switch_state.setText(f"读取自动换组配置失败：{exc}")
                else:
                    self.ck_auto_switch.setChecked(enabled)
                    self.ed_auto_switch_time.setText(time_text)
                    self.ck_auto_switch_weekdays.setChecked(weekdays)
                    self.ed_auto_switch_skip.setPlainText("\n".join(skip))
                    try:
                        state = svc.hint_text()
                    except Exception:
                        state = "自动换组已开启。" if enabled else "自动换组未开启（默认关闭）。"
                    if getattr(svc, "load_error", ""):
                        state = f"{svc.load_error}\n{state}"
                    self.lb_auto_switch_state.setText(state)
        finally:
            self._loading = prev
        self._refresh_auto_switch_banner()

    def _refresh_auto_switch_banner(self) -> None:
        banner = getattr(self, "lb_auto_switch_banner", None)
        if banner is None:
            return
        svc = getattr(self.store, "auto_switch", None)
        if svc is None:
            banner.setVisible(False)
            return
        try:
            if not bool(svc.enabled):
                banner.setVisible(False)
                return
            time_text = str(svc.time_text or "07:30")
            weekdays = bool(svc.weekdays_only)
            skip_n = len(svc.skip_dates or [])
        except Exception:
            banner.setVisible(False)
            return
        bits = []
        if weekdays:
            bits.append("仅工作日")
        if skip_n:
            bits.append(f"跳过 {skip_n} 天")
        suffix = f"（{'，'.join(bits)}）" if bits else ""
        paused = " · 仅网页换组期间暂停" if self._web_only_locked() else ""
        banner.setText(f"自动换组已开启：每天 {time_text}{suffix}{paused}")
        banner.setVisible(True)

    def _revert_auto_checkbox(self) -> None:
        svc = getattr(self.store, "auto_switch", None)
        actual = bool(getattr(svc, "enabled", False)) if svc is not None else False
        self.ck_auto_switch.blockSignals(True)
        try:
            self.ck_auto_switch.setChecked(actual)
        finally:
            self.ck_auto_switch.blockSignals(False)

    def _toggle_auto_switch(self, on: bool) -> None:
        if self._loading:
            return
        svc = self._auto_service(create=True)
        if svc is None:
            self._revert_auto_checkbox()
            return
        if on and not getattr(self, "_auto_switch_confirmed", False):
            answer = QMessageBox.question(
                self, "启用自动换组",
                "自动换组只在本程序运行时生效；开启后将在设定时间换到下一组，"
                "错过不会补换；节假日请加入跳过日期。\n\n"
                "该功能默认关闭。确定要开启自动换组吗？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                self._revert_auto_checkbox()
                return
            self._auto_switch_confirmed = True
        try:
            svc.set_enabled(bool(on))
        except Exception as exc:
            logging.exception("切换自动换组失败")
            self._revert_auto_checkbox()
            QMessageBox.warning(self, "自动换组设置失败",
                                f"无法保存自动换组设置：\n{exc}")
            self._refresh_auto_switch_ui()
            return
        if bool(svc.enabled) != bool(on):
            reason = getattr(svc, "save_error", "") or "无法保存自动换组配置"
            self._revert_auto_checkbox()
            QMessageBox.warning(self, "自动换组设置失败",
                                f"无法保存自动换组设置：\n{reason}")
        self._refresh_auto_switch_ui()

    def _save_auto_switch(self) -> None:
        if self._loading:
            return
        svc = self._auto_service(create=True)
        if svc is None:
            return
        time_text = self.ed_auto_switch_time.text().strip()
        weekdays = self.ck_auto_switch_weekdays.isChecked()
        skip_text = self.ed_auto_switch_skip.toPlainText()

        def fail(message: str) -> None:
            QMessageBox.warning(self, "自动换组设置失败",
                                f"保存自动换组设置失败：\n{message}")
            self._refresh_auto_switch_ui()

        try:
            ok, msg = svc.set_time(time_text)
        except Exception as exc:
            ok, msg = False, str(exc) or "保存失败"
        if not ok:
            fail(msg)
            return
        try:
            svc.set_weekdays_only(bool(weekdays))
        except Exception as exc:
            fail(str(exc) or "保存失败")
            return
        if bool(svc.weekdays_only) != bool(weekdays):
            fail(getattr(svc, "save_error", "") or "无法保存自动换组配置")
            return
        try:
            ok, msg = svc.set_skip_dates(skip_text)
        except Exception as exc:
            ok, msg = False, str(exc) or "保存失败"
        if not ok:
            fail(msg)
            return
        self._refresh_auto_switch_ui()
        self.lb_auto_switch_state.setText("已保存。" + self.lb_auto_switch_state.text())

    def _float_option(self, key, value):
        if not self._loading:
            self.store.set_setting(key, value)

    def _change_float_layout(self, _index):
        if self._loading:
            return
        mode = self.cb_float_layout.currentData()
        self.store.settings["layout"] = "single" if mode == "single" else "dual"
        if mode != "single":
            self.store.settings["dual_mode"] = mode
        self.store.touch()

    def _toggle_preference(self, key, on):
        if not self._loading:
            self.store.set_setting(key, on, notify=False)

    def _toggle_plugin(self, on):
        if not self._loading:
            self.store.set_setting("remind_classisland", on, notify=False)

    def _open_onboard(self):
        from .onboard import OnboardWizard
        if OnboardWizard(self.store, self).exec():
            self.refresh_all()

    def _change_scope(self, _index):
        if self._loading:
            return
        self.store.set_display_scope(self.cb_scope.currentData())
        self.refresh_settings()
        self.data_changed.emit()

    def _toggle_float_lock(self, on: bool):
        if self._loading:
            return
        self.store.set_float_switch_locked(on)
        self.data_changed.emit()

    def _toggle_click_through(self, on: bool):
        if self._loading:
            return
        self.lock_changed.emit(bool(on))

    # ---------------------------------------------------------------- 本机提醒
    def _refresh_remind_hint(self):
        from .remind import parse_times
        times = parse_times(str(self.store.settings.get("remind_times") or ""))
        if not self.store.settings.get("remind_native"):
            self.lb_remind_hint.setText("本机提醒已关闭；开启后到点会弹托盘气泡。")
            return
        if not times:
            self.lb_remind_hint.setText("还没填提醒时间，填了才会提醒。")
            return
        silent = str(self.store.settings.get("remind_silent") or "").strip()
        text = "每天提醒时间：" + "、".join(times)
        if silent:
            text += f"；静音时段 {silent} 内不提醒"
        if self.store.settings.get("remind_skip_weekend", True):
            text += "；周末不提醒"
        self.lb_remind_hint.setText(text + "。")

    def _toggle_remind(self, on: bool):
        if self._loading:
            return
        self.store.set_setting("remind_native", bool(on), notify=False)
        self._refresh_remind_hint()
        self.remind_changed.emit()

    def _toggle_remind_weekend(self, on: bool):
        if self._loading:
            return
        self.store.set_setting("remind_skip_weekend", bool(on), notify=False)
        self._refresh_remind_hint()
        self.remind_changed.emit()

    def _save_remind_times(self):
        if self._loading:
            return
        from .remind import parse_times
        raw = self.ed_remind_times.text().strip()
        old = str(self.store.settings.get("remind_times") or "")
        if any(not parse_times(part) for part in re.split(r"[\s、，,；;/|]+", raw) if part):
            self.ed_remind_times.setText(old)
            QMessageBox.warning(self, "时间格式不对", "请按 07:40 填写，多个时间用逗号分隔。")
            return
        times = parse_times(raw)
        text = "、".join(times)
        if text != raw.strip():
            self.ed_remind_times.setText(text)
        if text == old:
            return
        self.store.set_setting("remind_times", text, notify=False)
        self._refresh_remind_hint()
        self.remind_changed.emit()

    def _save_remind_silent(self):
        if self._loading:
            return
        raw = self.ed_remind_silent.text().strip()
        if raw:
            try:
                a, b = raw.replace("：", ":").replace("—", "-").split("-", 1)
                start, end = (_dt.time.fromisoformat(value.strip()) for value in (a, b))
                if start.tzinfo or end.tzinfo or start == end:
                    raise ValueError
                raw = f"{start:%H:%M}-{end:%H:%M}"
                self.ed_remind_silent.setText(raw)
            except Exception:
                self.ed_remind_silent.setText(self.store.settings.get("remind_silent") or "")
                QMessageBox.warning(self, "静音时段格式不对",
                                    "请填 12:00-13:30 这样的时间段，留空表示不静音。")
                return
        if raw == str(self.store.settings.get("remind_silent") or ""):
            return
        self.store.set_setting("remind_silent", raw, notify=False)
        self._refresh_remind_hint()
        self.remind_changed.emit()

    # ---------------------------------------------------------------- 版本更新
    def _toggle_update_check(self, on: bool):
        if self._loading:
            return
        self.store.set_setting("update_check", bool(on), notify=False)
        self.ck_auto_update.setEnabled(on)

    def _toggle_update_auto(self, on):
        if not self._loading:
            self.store.set_setting("update_auto", on, notify=False)

    def _check_update_now(self):
        from .update_dialog import ReleaseCheck
        self.btn_update.setEnabled(False)
        self.lb_update.setText("正在检查…")
        ReleaseCheck(self, self._update_result)

    def _update_result(self, has_new, info):
        from .update_dialog import UpdateDialog
        self.btn_update.setEnabled(True)
        self._update_info = info
        if info is None:
            self.lb_update.setText("暂时查不到新版本信息，请检查网络或稍后再试。")
            self.btn_open_release.setEnabled(True)
            return
        self.btn_open_release.setEnabled(True)
        if has_new:
            self.lb_update.setText(
                f"发现新版本 {info['version']}（当前 {__version__}）。")
            dlg = UpdateDialog(info, self, mirrors=self.store.settings.get("update_mirrors", True))
            dlg.exec()
            dlg.deleteLater()
        else:
            self.lb_update.setText(f"已是最新版本（{__version__}）。")

    def _open_release_page(self):
        import webbrowser
        info = getattr(self, "_update_info", None)
        url = info.get("url") if info else f"https://github.com/{update.REPO}/releases"
        try:
            webbrowser.open(url)
        except Exception:
            QMessageBox.information(self, "打开发布页", url)

    def _revert_lock_checkbox(self, on: bool):
        self.ck_lock_admin.blockSignals(True)
        self.ck_lock_admin.setChecked(not on)
        self.ck_lock_admin.blockSignals(False)

    def _toggle_lock_admin(self, on: bool):
        if self._loading:
            return
        if on:
            if not self.store.password_set and not change_password(self, self.store):
                self._revert_lock_checkbox(on)
                return
            if not self.store.set_security_enabled(True):
                QMessageBox.warning(self, "设置失败", "启用管理密码失败，请重试。")
                self._revert_lock_checkbox(on)
                return
        else:
            if self.store.security_enabled:
                pwd = ask_password(self, self.store, "关闭管理密码", "请输入当前密码")
                if pwd is None:
                    self._revert_lock_checkbox(on)
                    return
                if not self.store.set_security_enabled(False, pwd):
                    QMessageBox.warning(self, "关闭失败", "密码不正确，管理密码仍然开启。")
                    self._revert_lock_checkbox(on)
                    return
        self.refresh_settings()
        self._notify()

    def _change_admin_password(self):
        if not change_password(self, self.store):
            return
        if self.ck_lock_admin.isChecked():
            self.store.set_security_enabled(True)
        self.refresh_settings()
        self._notify()

    # ---------------------------------------------------------------- 手势密码
    def _toggle_gesture(self, on: bool):
        if self._loading:
            return
        if on:
            self._set_gesture()
            return
        change_password(self, self.store)
        self.refresh_settings()
        self._notify()

    def _set_gesture(self):
        from .gesture import set_gesture
        if self.store.security_enabled and ask_password(
            self, self.store, "切换手势密码", "请先验证当前密码或手势",
        ) is None:
            self.refresh_settings()
            return
        if not set_gesture(self, self.store):
            # 用户取消或两次不一致：把开关拨回真实状态
            self.refresh_settings()
            return
        self.store.set_security_enabled(True)
        self.refresh_settings()
        self._notify()

    # ---------------------------------------------------------------- AI 助手
    def _refresh_ai_state(self):
        s = self.store.settings
        prov = str(s.get("ai_provider") or "openai")
        ep = str(s.get("ai_endpoint") or "").strip()
        md = str(s.get("ai_model") or "").strip()
        key = str(s.get("ai_key") or "").strip()
        local = prov == "ollama"
        self.key_label.setVisible(not local)
        self.ed_ai_key.setVisible(not local)
        self.btn_models.setVisible(local)
        self.ck_search.setVisible(True)
        self.ck_search.setChecked(bool(s.get("ai_search", False)))
        self.ed_ai_endpoint.setPlaceholderText("http://127.0.0.1:11434" if local else "https://api.example.com/v1")
        self.ed_ai_model.setPlaceholderText("Ollama 模型名" if local else "API 模型名")
        self.btn_ai_test.setEnabled(bool(s.get("ai_enabled")))
        if not s.get("ai_enabled"):
            self.lb_ai_state.setText("小值已关闭。")
            return
        if prov == "ollama":
            if not md:
                self.lb_ai_state.setText("尚未选择本地模型。")
            else:
                self.lb_ai_state.setText("搜索时仅向必应提交问题。" if s.get("ai_search")
                                         else "本地问答，联网搜索已关闭。")
            return
        if not ep or not md:
            self.lb_ai_state.setText("在线模式：接口地址和模型名都要填才能用。"
                                     "例如地址 https://api.deepseek.com/v1、模型 deepseek-chat。")
        elif not key:
            self.lb_ai_state.setText("在线模式：还差 API Key，填好才能问问题。")
        else:
            self.lb_ai_state.setText(f"在线模式：{md}，已填 Key。")

    def _toggle_ai(self, on: bool):
        if self._loading:
            return
        self.store.set_setting("ai_enabled", bool(on))
        self._refresh_ai_state()

    def _change_ai_provider(self, _idx: int):
        if self._loading:
            return
        val = self.cb_ai_provider.currentData() or "openai"
        settings = self.store.settings
        old = "local" if settings.get("ai_provider") == "ollama" else "online"
        new = "local" if val == "ollama" else "online"
        for field, edit in (("endpoint", self.ed_ai_endpoint), ("model", self.ed_ai_model)):
            settings[f"ai_{old}_{field}"] = edit.text().strip()
            value = str(settings.get(f"ai_{new}_{field}") or "")
            settings[f"ai_{field}"] = value
            edit.setText(value)
        settings["ai_provider"] = val
        self.store.save()
        self._refresh_ai_state()

    def _toggle_search(self, on):
        if not self._loading:
            self.store.set_setting("ai_search", bool(on), notify=False)
            self._refresh_ai_state()

    def _models(self):
        from .model_dialog import ModelDialog
        self._save_ai_fields()
        dlg = ModelDialog(self.ed_ai_endpoint.text(), self)
        if dlg.exec() and dlg.selected:
            self.ed_ai_model.setText(dlg.selected)
            self._save_ai_fields()
        dlg.deleteLater()

    def _save_ai_fields(self):
        if self._loading:
            return
        changed = False
        for key, ed in (("ai_endpoint", self.ed_ai_endpoint),
                        ("ai_model", self.ed_ai_model),
                        ("ai_key", self.ed_ai_key)):
            val = ed.text().strip()
            if str(self.store.settings.get(key) or "") != val:
                self.store.settings[key] = val
                changed = True
        if changed:
            self.store.save()
        self._refresh_ai_state()

    def _open_ai_preview(self):
        from .ai_assistant import AssistantDialog
        self._save_ai_fields()
        dlg = AssistantDialog(self.store, self)
        dlg.exec()
        dlg.deleteLater()

    # ---------------------------------------------------------------- 快速配置
    def _open_quick_config(self):
        from .quickconfig import QuickConfigDialog
        dlg = QuickConfigDialog(self.store, self)
        dlg.exec()
        if dlg.changed:
            self.refresh_all()
            self.data_changed.emit()
            self.reset_float.emit()

    def _change_group_mode(self, _idx):
        if self._loading:
            return
        mode = self.cb_group_mode.currentData()
        if mode not in ("shared", "separate"):
            return
        self.store.set_group_mode(mode)
        self.refresh_settings()
        self.data_changed.emit()

    def _change_cleaning_direction(self, _idx):
        if self._loading:
            return
        direction = self.cb_cleaning_direction.currentData()
        if direction not in ("forward", "reverse"):
            return
        self.store.set_cleaning_direction(direction)
        self.data_changed.emit()

    def _choose_background(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择悬浮窗背景", os.path.expanduser("~"), "PNG 图片 (*.png)")
        if not path:
            return
        pm = QPixmap(path)
        if pm.isNull():
            QMessageBox.warning(self, "图片无效", "这个文件不是可用的 PNG 图片。")
            return
        dest = os.path.join(app_dir(), "background.png")
        try:
            if os.path.abspath(path) != os.path.abspath(dest):
                import shutil
                shutil.copyfile(path, dest)
        except Exception as e:
            QMessageBox.warning(self, "设置失败", f"复制图片失败：\n{e}")
            return
        self.store.set_setting("background_image", "background.png")
        self.refresh_settings()

    def _clear_background(self):
        self.store.set_setting("background_image", "")
        try:
            os.remove(os.path.join(app_dir(), "background.png"))
        except Exception:
            pass
        self.refresh_settings()

    def _toggle_top(self, on: bool):
        if self._loading:
            return
        self.store.set_setting("always_on_top", on)

    def _toggle_members(self, on: bool):
        if self._loading:
            return
        self.store.set_setting("show_members", on)

    def _change_opacity(self, v: int):
        self.lb_opacity.setText(f"{v}%")
        if self._loading:
            return
        self.store.set_setting("opacity", v / 100.0)

    def _change_float_radius(self, value: int):
        self.lb_radius.setText(f"{int(value)} px")
        if self._loading:
            return
        self.store.set_setting("float_radius", int(value))

    def _reset_float_radius(self):
        if self._loading:
            return
        self.store.set_setting("float_radius", -1)
        self._loading = True
        try:
            self.sl_radius.setValue(18)
            self.lb_radius.setText("跟随主题")
        finally:
            self._loading = False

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

    # ---------------------------------------------------------------- ClassIsland 测试
    def _send_plugin_test(self):
        path = os.path.join(app_dir(), "classisland_test.json")
        payload = {
            "id": uuid.uuid4().hex,
            "at": _dt.datetime.now().isoformat(timespec="seconds"),
        }
        try:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            os.replace(tmp, path)
        except Exception as e:
            QMessageBox.warning(self, "发送失败", f"写入测试请求失败：\n{e}")
            return
        self.lb_plugin_test.setText(
            "测试请求已发送。请在 5 秒内查看 ClassIsland 的测试提醒；"
            "如果没有反应，请确认插件已安装，并在 ClassIsland 提醒设置里启用了对应的提醒渠道。")

    # ---------------------------------------------------------------- 导入 / 导出
    def _export_data(self):
        default_name = f"值日数据_{today_iso()}.json"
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
            prompt(
                self, "导出成功",
                f"数据已保存到：\n{msg}\n\n把这个文件拷到别的电脑，用「导入数据」就能还原。")
        else:
            prompt(self, "导出失败", f"写入文件失败：\n{msg}")

    def _import_data(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择要导入的数据文件",
                                              app_dir(), "JSON 数据文件 (*.json)")
        if not path:
            return
        r = prompt(self, "确认导入值日数据",
                   f"所选文件：{os.path.basename(path)}\n\n"
                   "导入将替换现有小组、清洁区、当前排班和设置。"
                   "原有自定义名单会备份到数据目录。\n\n"
                   "管理密码和 AI 配置将保留。", "roster")
        if r != TransferDialog.REPLACE:
            return

        ok, msg = self.store.import_from(path)
        if not ok:
            prompt(self, "导入失败", msg)
            return

        self.refresh_all()
        self.data_changed.emit()
        self.reset_float.emit()
        prompt(self, "导入成功", msg + "\n悬浮窗已按新数据刷新。")

    def refresh_all(self):
        """数据整体替换后刷新所有页面"""
        for fn in (self.refresh_today, self.refresh_groups, self.refresh_areas,
                   self.refresh_preview, self.refresh_history, self.refresh_settings):
            fn()
