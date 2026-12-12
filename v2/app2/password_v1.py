# -*- coding: utf-8 -*-
"""管理密码输入 / 设置对话框（触屏友好）"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

QSS = """
QDialog { background: #141830; }
QLabel { color: #eef2ff; font-size: 14px; }
QLabel#hint { color: #9aa6c8; font-size: 13px; }
QLabel#err { color: #ff9aa8; font-size: 13px; }
QLineEdit {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 9px; padding: 9px 12px;
    color: #eef2ff; font-size: 16px; min-height: 30px;
}
QLineEdit:focus { border: 1px solid #4f8cff; }
QCheckBox { color: #c9d4ea; font-size: 13px; spacing: 8px; min-height: 32px; }
QCheckBox::indicator {
    width: 20px; height: 20px; border-radius: 6px;
    border: 1px solid rgba(255,255,255,0.25);
    background: rgba(255,255,255,0.06);
}
QCheckBox::indicator:checked { background: #4f8cff; border-color: #4f8cff; }
QPushButton {
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 9px; padding: 8px 16px;
    color: #eef2ff; font-size: 14px; min-height: 30px;
}
QPushButton:hover { background: rgba(255,255,255,0.14); }
QPushButton#primary {
    background: #4f8cff; border: 1px solid #4f8cff;
    color: #ffffff; font-weight: 600;
}
QPushButton#primary:hover { background: #6b9dff; }
"""


class PasswordDialog(QDialog):
    """mode='ask' 输入密码；mode='set' 设置/修改密码"""

    def __init__(self, store, mode: str = "ask", title: str = "管理密码",
                 hint: str = "", parent=None, verify_current: bool = True):
        super().__init__(parent)
        self.store = store
        self.mode = mode
        self.result_password: Optional[str] = None
        self.setWindowTitle(title)
        self.setStyleSheet(QSS)
        self.setModal(True)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.setFixedWidth(400)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(10)

        head = QLabel(title)
        head.setStyleSheet("font-size: 18px; font-weight: 700;")
        lay.addWidget(head)
        if hint:
            lb = QLabel(hint)
            lb.setObjectName("hint")
            lb.setWordWrap(True)
            lay.addWidget(lb)

        self.ed_current: Optional[QLineEdit] = None
        if mode == "set" and store.password_set and verify_current:
            lay.addWidget(QLabel("当前密码"))
            self.ed_current = self._edit()
            lay.addWidget(self.ed_current)

        lay.addWidget(QLabel("新密码" if mode == "set" else "密码"))
        self.ed_password = self._edit()
        lay.addWidget(self.ed_password)

        self.ed_confirm: Optional[QLineEdit] = None
        if mode == "set":
            lay.addWidget(QLabel("再次输入新密码"))
            self.ed_confirm = self._edit()
            lay.addWidget(self.ed_confirm)

        self.ck_show = QCheckBox("显示密码")
        self.ck_show.toggled.connect(self._toggle_echo)
        lay.addWidget(self.ck_show)

        self.lb_err = QLabel("")
        self.lb_err.setObjectName("err")
        self.lb_err.setWordWrap(True)
        lay.addWidget(self.lb_err)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setMinimumHeight(44)
        cancel.clicked.connect(self.reject)
        ok = QPushButton("确定")
        ok.setObjectName("primary")
        ok.setMinimumHeight(44)
        ok.setDefault(True)
        ok.clicked.connect(self._accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

        if self.ed_current is not None:
            self.ed_current.setFocus()
        else:
            self.ed_password.setFocus()
        self._center()

    def _edit(self) -> QLineEdit:
        ed = QLineEdit()
        ed.setEchoMode(QLineEdit.Password)
        ed.setMaxLength(64)
        ed.returnPressed.connect(self._accept)
        return ed

    def _toggle_echo(self, on: bool):
        mode = QLineEdit.Normal if on else QLineEdit.Password
        for ed in (self.ed_current, self.ed_password, self.ed_confirm):
            if ed is not None:
                ed.setEchoMode(mode)

    def _error(self, text: str):
        self.lb_err.setText(text)

    def _accept(self):
        password = self.ed_password.text()
        if not password:
            self._error("请输入密码")
            return
        if self.mode == "set":
            if len(password) < 4:
                self._error("密码至少 4 位")
                return
            if self.ed_confirm is None or password != self.ed_confirm.text():
                self._error("两次输入的密码不一致")
                return
            if self.ed_current is not None and not self.store.verify_password(
                    self.ed_current.text()):
                self._error("当前密码不正确")
                return
            self.result_password = password
        else:
            if self.store.security_enabled and not self.store.verify_password(password):
                self._error("密码不正确，请重试")
                self.ed_password.selectAll()
                return
            self.result_password = password
        self.accept()

    def _center(self):
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        avail = scr.availableGeometry()
        self.adjustSize()
        self.move(avail.center() - self.rect().center())


def ask_password(parent, store, title="管理密码", hint="请输入管理密码",
                 attempts: int = 3) -> Optional[str]:
    """按用户设置的方式验证：手势密码走手势盘，否则走数字/文字密码

    连续失败 attempts 次后返回 None。
    """
    from . import gesture as gesture_mod

    use_gesture = bool(store.security.get("gesture")) and store.password_set
    for _ in range(max(1, attempts)):
        if use_gesture:
            seq = gesture_mod.ask_gesture(parent, store, hint)
            if seq is None:
                return None
            return seq
        dlg = PasswordDialog(store, mode="ask", title=title, hint=hint, parent=parent)
        if dlg.exec() != QDialog.Accepted:
            return None
        pwd = dlg.result_password or ""
        if store.verify_password(pwd):
            return pwd
    return None


def change_password(parent, store) -> bool:
    """设置或修改密码；成功返回 True"""
    gesture = bool(store.security.get("gesture")) and store.password_set
    if gesture and ask_password(parent, store, "切换为文字密码", "请先验证当前手势") is None:
        return False
    dlg = PasswordDialog(store, mode="set", title="设置管理密码",
                         hint="密码只保存在本机，请记住。忘记后需要手动编辑数据文件。",
                         parent=parent, verify_current=not gesture)
    if dlg.exec() != QDialog.Accepted:
        return False
    if not dlg.result_password:
        return False
    store.set_password(dlg.result_password)
    return True
