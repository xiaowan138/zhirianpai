"""Cross-page checks for the installed UI implementation."""
import copy
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton
from app2.admin_v1 import AdminWindow, BulkGroups
from app2.data import Store
from app2.float_v1 import FloatWindow
from app2.quickconfig import QuickConfigDialog, export_conf, import_conf
from app2.remind import ReminderService, in_silent_range
from app2.touch import TouchTapForwarder
from datetime import time


app = QApplication([])
errors = []
def record_error(kind, value, trace):
    errors.append((kind, value))
    sys.__excepthook__(kind, value, trace)


sys.excepthook = record_error
with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, APPDATA=tmp, LOCALAPPDATA=tmp):
    store = Store()
    store.settings.update(anim_enabled=False)
    admin = AdminWindow(store)
    fw = FloatWindow(store)
    for window in (admin, fw):
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
    admin.tabs.setCurrentIndex(5)
    admin.section.button(1).click()
    for field in admin.float_fields.values():
        field.setChecked(False)
    admin.ck_members.setChecked(False)
    admin.name_scale.setCurrentIndex(admin.name_scale.findData(1.25))
    admin.cb_float_layout.setCurrentIndex(admin.cb_float_layout.findData("stack"))
    QTest.qWait(100)
    assert not fw.lb_date.isVisible() and not fw.lb_last_switch.isVisible()
    assert fw.lb_members.font().pointSizeF() == fw._dual_names.font().pointSizeF()
    assert fw._dual_names.text() == fw.lb_members.text() == "姓名已隐藏"
    assert fw.scroll.verticalScrollBar().maximum() == 0, fw.scroll.verticalScrollBar().maximum()
    for kind in ("classroom", "cleaning"):
        fw._quick_switch(kind)
        assert "姓名已隐藏" in fw._quick_popup.list.item(0).text()
        fw._close_quick_popup()
    print("姓名、日期、字号及双组高度通过")

    batch = BulkGroups(store, "shared", admin)
    batch.names.setPlainText("甲 乙 丙 丁\n戊 己 庚 辛")
    batch.count.setValue(2)
    batch.replace.setChecked(True)
    assert batch.preview.text() == "8 人，4 组"
    with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
        batch.apply.click()
    assert len(store.groups) == 4 and store.groups[-1]["members"] == "庚、辛"
    admin.ck_members.setChecked(True)
    admin.cb_float_layout.setCurrentIndex(admin.cb_float_layout.findData("paired"))
    admin.tabs.setCurrentIndex(3)
    assert admin.table.item(1, 1).text() == "第3组、第4组"
    assert fw.lb_members.text() == "甲、乙" and fw._dual_names.text() == "丙、丁"
    assert store.advance("classroom")
    assert fw.lb_members.text() == "戊、己" and fw._dual_names.text() == "庚、辛"
    assert store.history[0]["classroom"]["to"]["name"] == "第3组、第4组"
    reminder = ReminderService(store)
    assert "第4组" in reminder.message() and "第3组" in reminder.message()
    print("批量分组、同时值日、轮换、预览、历史、提醒通过")

    admin.tabs.setCurrentIndex(5)
    admin.ed_remind_times.setText("07:30")
    admin._save_remind_times()
    with patch.object(QMessageBox, "warning") as warning:
        admin.ed_remind_times.setText("08:00,27:10")
        admin._save_remind_times()
        assert warning.called and store.settings["remind_times"] == "07:30"
        assert admin.ed_remind_times.text() == "07:30"
    assert in_silent_range("22：00—07：00", time(1, 30))
    config = str(Path(tmp) / "qa.dutyconf")
    assert export_conf(store, config)[0]
    store.groups[0]["members"] = "更改后的名单"
    store.save()
    before = copy.deepcopy(store.state)
    with patch.object(store, "save", return_value=False):
        assert not import_conf(store, config)[0]
        assert store.state == before
    assert import_conf(store, config)[0]
    backup = Path(store.path + ".before-import.json")
    saved = json.loads(backup.read_text(encoding="utf-8"))
    assert saved["groups"][0]["members"] == "更改后的名单"
    assert "security" not in saved and "ai_key" not in saved["settings"]
    assert Store().paired
    quick = QuickConfigDialog(store, admin)
    assert quick.minimumSizeHint().height() <= 480
    print("提醒校验、快速配置、落盘失败回退和备份通过")

    forwarder = TouchTapForwarder(app)
    test_button = QPushButton("测试")
    clicks = []
    test_button.clicked.connect(lambda: clicks.append(1))
    test_button.setDown(True)
    forwarder._active = True
    forwarder._target = test_button
    forwarder._cancel()
    assert not clicks and not test_button.isDown()
    app.removeEventFilter(forwarder)
    for widget in (quick, batch, test_button, fw, admin):
        widget.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not errors, errors
    print("触摸取消与事件回调通过")
