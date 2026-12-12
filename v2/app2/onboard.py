# -*- coding: utf-8 -*-
"""新手教程：第一次打开程序时的引导向导

设计上不做「欢迎使用 + 三个大图标」那种页面，而是一页解决一个实际问题：
先问班级有几组 → 填名单（可粘贴）→ 选是否要清洁区 → 完事。
用户点「完成」的时候，数据已经能用，悬浮窗立刻显示真实内容。

样式沿用深蓝玻璃 + 手绘描边，跟主界面一致。
"""
from __future__ import annotations

import re
from typing import List

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from .data import Store

QSS = """
QDialog { background: #161d30; }
QLabel { color: #eef2ff; font-size: 14px; background: transparent; }
QLabel#h1 { font-size: 21px; font-weight: 700; }
QLabel#hint { color: #9aa6c8; font-size: 13px; }
QLabel#step { color: #7f8db3; font-size: 12px; }
QLineEdit, QPlainTextEdit, QSpinBox, QComboBox {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 9px; padding: 8px 11px;
    color: #eef2ff; font-size: 15px;
}
QLineEdit:focus, QPlainTextEdit:focus { border: 1px solid #4f8cff; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView {
    background: #1c2438; color: #eef2ff;
    selection-background-color: #4f8cff; border: none;
}
QCheckBox { color: #c9d4ea; font-size: 14px; spacing: 9px; min-height: 34px; }
QCheckBox::indicator {
    width: 20px; height: 20px; border-radius: 6px;
    border: 1px solid rgba(255,255,255,0.25);
    background: rgba(255,255,255,0.06);
}
QCheckBox::indicator:checked { background: #4f8cff; border-color: #4f8cff; }
QPushButton {
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 9px; padding: 9px 20px;
    color: #eef2ff; font-size: 14px; min-height: 34px;
}
QPushButton:hover { background: rgba(255,255,255,0.14); }
QPushButton#primary { background: #4f8cff; border-color: #4f8cff; font-weight: 600; }
QPushButton:disabled { color: #6b7794; }
"""

PASTE_HINT = "张三、李四、王五\n也可以一行一个名字"


class StepDots(QWidget):
    """顶部步骤小圆点，手绘描边风格"""

    def __init__(self, count: int, parent=None) -> None:
        super().__init__(parent)
        self._count = max(1, count)
        self._cur = 0
        self.setFixedHeight(22)

    def set_current(self, i: int) -> None:
        self._cur = i
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        gap = 22
        total = (self._count - 1) * gap
        x0 = (self.width() - total) / 2
        y = self.height() / 2
        for i in range(self._count):
            cx = x0 + i * gap
            if i == self._cur:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#4f8cff"))
                p.drawEllipse(QRectF(cx - 5, y - 5, 10, 10))
            elif i < self._cur:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(79, 140, 255, 110))
                p.drawEllipse(QRectF(cx - 3.5, y - 3.5, 7, 7))
            else:
                p.setPen(QPen(QColor(255, 255, 255, 60), 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QRectF(cx - 4, y - 4, 8, 8))
        p.end()


def parse_names(text: str) -> List[str]:
    """把用户粘贴的名单拆干净：支持逗号、顿号、换行、空格、分号"""
    if not text:
        return []
    parts = re.split(r"[,，、;；\n\r\t/|]+|\s{2,}", text)
    out = []
    for p in parts:
        n = p.strip(" \u3000")
        if n and n not in out:
            out.append(n)
    return out


class OnboardWizard(QDialog):
    """四步向导：分组数 → 填名单 → 清洁区 → 完成"""

    finished_ok = Signal()

    def __init__(self, store: Store, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("快速设置")
        self.setStyleSheet(QSS)
        self.setModal(True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setMinimumSize(480, 395)
        self.resize(520, min(540, self.screen().availableGeometry().height() - 60))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(12)

        self.dots = StepDots(3)
        lay.addWidget(self.dots)

        self.lb_step = QLabel("")
        self.lb_step.setObjectName("step")
        lay.addWidget(self.lb_step)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._page_count())
        self.stack.addWidget(self._page_names())
        self.stack.addWidget(self._page_cleaning())
        lay.addWidget(self.stack, 1)

        self.lb_err = QLabel("")
        self.lb_err.setObjectName("hint")
        self.lb_err.setWordWrap(True)
        lay.addWidget(self.lb_err)

        brow = QHBoxLayout()
        brow.setSpacing(10)
        self.btn_skip = QPushButton("跳过")
        self.btn_skip.clicked.connect(self.reject)
        brow.addWidget(self.btn_skip)
        brow.addStretch(1)
        self.btn_back = QPushButton("上一步")
        self.btn_back.clicked.connect(self._back)
        brow.addWidget(self.btn_back)
        self.btn_next = QPushButton("下一步")
        self.btn_next.setObjectName("primary")
        self.btn_next.setDefault(True)
        self.btn_next.clicked.connect(self._next)
        brow.addWidget(self.btn_next)
        lay.addLayout(brow)

        self._refresh()
        self._center()

    # ------------------------------------------------------------ 页面
    def _page_count(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 6, 0, 0)
        v.setSpacing(10)
        t = QLabel("你们班分成几个小组？")
        t.setObjectName("h1")
        v.addWidget(t)
        h = QLabel("按平时扫地的小组数量填。之后在「小组管理」里随时能加、能删、能改名。")
        h.setObjectName("hint")
        h.setWordWrap(True)
        v.addWidget(h)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.sp_count = QSpinBox()
        self.sp_count.setRange(2, 20)
        self.sp_count.setValue(4)
        self.sp_count.setMinimumHeight(42)
        row.addWidget(self.sp_count)
        row.addWidget(QLabel("个小组"))
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)
        return w

    def _page_names(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 6, 0, 0)
        v.setSpacing(10)
        t = QLabel("把每个小组的成员填进来")
        t.setObjectName("h1")
        v.addWidget(t)
        h = QLabel("用「、」或换行分开名字都行，粘贴一长串也能自动拆开。\n"
                   "不确定先空着也可以，之后在「小组管理」里补。")
        h.setObjectName("hint")
        h.setWordWrap(True)
        v.addWidget(h)

        self.ed_names = QPlainTextEdit()
        self.ed_names.setPlaceholderText(PASTE_HINT)
        self.ed_names.setMinimumHeight(100)
        v.addWidget(self.ed_names, 1)

        self.lb_parsed = QLabel("")
        self.lb_parsed.setObjectName("hint")
        self.lb_parsed.setWordWrap(True)
        v.addWidget(self.lb_parsed)
        self.ed_names.textChanged.connect(self._update_parsed)
        return w

    def _page_cleaning(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 6, 0, 0)
        v.setSpacing(10)
        t = QLabel("选择值日范围")
        t.setObjectName("h1")
        v.addWidget(t)
        self.cb_scope = QComboBox()
        self.cb_scope.addItem("教室和清洁区", "both")
        self.cb_scope.addItem("只显示教室", "classroom")
        self.cb_scope.addItem("只显示清洁区", "cleaning")
        self.cb_scope.setAccessibleName("显示范围")
        self.cb_scope.setMinimumHeight(40)
        v.addWidget(self.cb_scope)

        self.ck_separate = QCheckBox("清洁区用另一套小组名单")
        self.ck_separate.setChecked(False)
        v.addWidget(self.ck_separate)

        self.cb_class = QComboBox()
        self.cb_class.addItem("教室：单组值日", "single")
        self.cb_class.addItem("教室：两组同时值日", "paired")
        self.cb_class.addItem("教室：单组值日，预览下一组", "current_next")
        self.cb_class.setMinimumHeight(40)
        v.addWidget(self.cb_class)
        self.ck_clean_pair = QCheckBox("清洁区两组同时值日")
        v.addWidget(self.ck_clean_pair)
        self.cb_scope.currentIndexChanged.connect(self._sync_scope)
        self._sync_scope()

        v.addStretch(1)
        return w

    def _sync_scope(self):
        scope = self.cb_scope.currentData()
        self.ck_separate.setEnabled(scope == "both")
        self.cb_class.setEnabled(scope != "cleaning")
        self.ck_clean_pair.setEnabled(scope != "classroom")

    # ------------------------------------------------------------ 流程
    def _refresh(self) -> None:
        i = self.stack.currentIndex()
        self.dots.set_current(i)
        self.lb_step.setText(f"第 {i + 1} 步 / 共 3 步")
        self.btn_back.setEnabled(i > 0)
        self.btn_next.setText("完成，开始用" if i == 2 else "下一步")
        self.lb_err.setText("")
        if i == 1:
            self._update_parsed()

    def _update_parsed(self) -> None:
        names = parse_names(self.ed_names.toPlainText())
        if not names:
            self.lb_parsed.setText("还没填名字（可以空着）")
        else:
            preview = "、".join(names[:12])
            more = f" 等 {len(names)} 人" if len(names) > 12 else f"（共 {len(names)} 人）"
            self.lb_parsed.setText(f"识别到：{preview}{more}")

    def _back(self) -> None:
        if self.stack.currentIndex() > 0:
            self.stack.setCurrentIndex(self.stack.currentIndex() - 1)
            self._refresh()

    def _next(self) -> None:
        i = self.stack.currentIndex()
        if i < 2:
            self.stack.setCurrentIndex(i + 1)
            self._refresh()
            return
        self._apply()

    def _apply(self) -> None:
        names = parse_names(self.ed_names.toPlainText())
        count = int(self.sp_count.value())
        replace = self.store.has_custom_roster
        if replace and QMessageBox.question(
            self, "替换已有名单", "应用此设置会替换已有的教室值日和清洁区名单。继续吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        try:
            scope = self.cb_scope.currentData()
            self.store.apply_quick_setup(
                group_count=count, replace_existing=replace,
                names=names,
                with_classroom=scope != "cleaning",
                with_cleaning=scope != "classroom",
                separate_cleaning=scope == "both" and self.ck_separate.isChecked(),
                dual=self.cb_class.currentData() == "current_next",
                classroom_paired=self.cb_class.currentData() == "paired",
                cleaning_paired=self.ck_clean_pair.isChecked(),
            )
        except Exception as e:
            self.lb_err.setText(f"保存失败：{e}")
            return
        self.finished_ok.emit()
        self.accept()

    def _center(self):
        scr = self.screen()
        if scr is None:
            return
        g = scr.availableGeometry()
        self.adjustSize()
        self.move(g.center() - self.rect().center())


def should_onboard(store: Store) -> bool:
    """首次运行才弹；用户点过跳过就不再打扰"""
    return not (store.settings.get("onboard_done", False) or store.has_custom_roster)
