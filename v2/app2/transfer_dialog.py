"""Readable, keyboard-safe prompts for roster and preset transfers."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTextEdit, QVBoxLayout

from .theme_v1 import ui_font


class TransferDialog(QDialog):
    CANCEL, REPLACE, SETTINGS = range(3)

    def __init__(self, parent, title, message, mode="result"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setFont(ui_font(10))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setObjectName("transfer")
        self.setStyleSheet("""
            QDialog#transfer { background-color: #18212c; }
            QDialog#transfer QLabel#heading {
                background: transparent; color: #ffffff; font-size: 19px; font-weight: 600;
            }
            QDialog#transfer QTextEdit {
                background-color: #18212c; color: #ecf1f6; border: 0; padding: 0;
                font-size: 15px; selection-background-color: #1e60a0; selection-color: white;
            }
            QDialog#transfer QPushButton {
                background-color: #303e50; color: #ffffff; border: 1px solid #687a91;
                border-radius: 5px; padding: 0 14px; min-height: 40px; min-width: 54px;
                font-size: 14px; text-align: center;
            }
            QDialog#transfer QPushButton#confirm { background-color: #185fae; border-color: #4785c7; }
            QDialog#transfer QPushButton:hover { background-color: #425776; }
            QDialog#transfer QPushButton:focus { border: 2px solid #9bc9ff; }
        """)
        width = min(496, self.screen().availableGeometry().width() - 32)
        self.setFixedWidth(width)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 19, 22, 18)
        layout.setSpacing(13)
        heading = QLabel(title)
        heading.setObjectName("heading")
        heading.setTextFormat(Qt.PlainText)
        layout.addWidget(heading)
        self.body = QTextEdit()
        self.body.setReadOnly(True)
        self.body.setAcceptRichText(False)
        self.body.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body.setPlainText(message)
        self.body.setAccessibleName(title)
        layout.addWidget(self.body)
        self.body.ensurePolished()
        doc = self.body.document()
        doc.setDocumentMargin(0)
        doc.setTextWidth(width - 66)
        height = int(doc.size().height()) + 14
        self.body.setFixedHeight(max(56, min(height, self.screen().availableGeometry().height() // 2)))
        actions = QHBoxLayout()
        actions.setSpacing(10)
        actions.addStretch()
        layout.addLayout(actions)
        choices = [("确定", self.REPLACE)]
        if mode == "roster":
            choices = [("取消", self.CANCEL), ("导入并替换", self.REPLACE)]
        elif mode == "preset":
            choices = [("取消", self.CANCEL), ("仅导入设置", self.SETTINGS),
                       ("导入设置和名单", self.REPLACE)]
        self.buttons = {}
        for i, (text, result) in enumerate(choices):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.setDefault(i == 0)
            if result == self.REPLACE:
                button.setObjectName("confirm")
            button.clicked.connect(lambda checked=False, code=result: self.done(code))
            self.buttons[result] = button
            actions.addWidget(button)
        self.buttons[choices[0][1]].setFocus()
        self.adjustSize()

    def showEvent(self, event):
        super().showEvent(event)
        # Qt finishes resolving the platform font and viewport width on show.
        doc = self.body.document()
        doc.setTextWidth(self.body.viewport().width())
        needed = int(doc.size().height()) + 14
        maximum = self.screen().availableGeometry().height() // 2
        if needed > self.body.height():
            self.body.setFixedHeight(min(needed, maximum))
            self.adjustSize()


def prompt(parent, title, message, mode="result"):
    dialog = TransferDialog(parent, title, message, mode)
    try:
        return dialog.exec()
    finally:
        dialog.deleteLater()
