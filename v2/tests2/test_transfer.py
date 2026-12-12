"""Check transfer prompts under both owners, including long unbroken paths."""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt, QEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from app2.admin_v1 import AdminWindow
from app2.quickconfig import QuickConfigDialog
from app2.data import Store
from app2.transfer_dialog import TransferDialog

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, APPDATA=folder, LOCALAPPDATA=folder):
    store = Store()
    admin = AdminWindow(store)
    quick = QuickConfigDialog(store, admin)
    for owner, mode in ((admin, "roster"), (quick, "preset"), (admin, "result")):
        message = "导入文件：<示例>&班级\n" + ("D:\\班级资料\\" + "a" * 155 + ".json")
        dialog = TransferDialog(owner, "确认导入", message, mode)
        dialog.setAttribute(Qt.WA_DontShowOnScreen)
        dialog.show()
        app.processEvents()
        assert dialog.body.toPlainText() == message
        assert dialog.body.horizontalScrollBar().maximum() == 0
        assert dialog.body.verticalScrollBar().maximum() == 0
        palette = dialog.body.palette()
        assert palette.color(QPalette.Text).lightness() > 210
        assert palette.color(QPalette.Base).lightness() < 70
        for btn in dialog.buttons.values():
            assert btn.width() > btn.fontMetrics().horizontalAdvance(btn.text()) + 8
        if mode != "result":
            QTest.keyClick(dialog, Qt.Key_Return)
            assert dialog.result() == TransferDialog.CANCEL
        dialog.close()
        dialog.deleteLater()
    quick.deleteLater()
    admin.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
print("中文导入提示、颜色对比、长路径换行、回车默认取消通过")
