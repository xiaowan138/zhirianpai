"""Verify all three display scopes and independent classroom / cleaning rotations."""
import copy
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt, QEvent
from PySide6.QtWidgets import QApplication
from app2.admin_v1 import AdminWindow
from app2.ai_assistant import Assistant
from app2.data import Store
from app2.float_v1 import FloatWindow
from app2.onboard import OnboardWizard
from app2.quickconfig import export_conf, import_conf
from app2.remind import ReminderService


app = QApplication([])
app.setQuitOnLastWindowClosed(False)
with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, APPDATA=tmp, LOCALAPPDATA=tmp):
    store = Store()
    store.apply_quick_setup(5, ["甲", "乙", "丙", "丁", "戊"])
    store.settings.update(anim_enabled=False, ai_enabled=True)
    admin = AdminWindow(store)
    fw = FloatWindow(store)
    reminder = ReminderService(store)
    assistant = Assistant(store)
    for window in (admin, fw):
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
    admin.tabs.setCurrentIndex(5)
    admin.cb_float_layout.setCurrentIndex(admin.cb_float_layout.findData("paired"))
    admin.cb_cleaning_layout.setCurrentIndex(1)

    def choose(scope):
        admin.tabs.setCurrentIndex(5)
        admin.cb_scope.setCurrentIndex(admin.cb_scope.findData(scope))
        app.processEvents()
        assert store.display_scope == scope
        assert admin.cb_float_layout.isEnabled() == store.show_classroom
        assert admin.cb_cleaning_layout.isEnabled() == store.show_cleaning
        assert fw.card_today.isVisible() == store.show_classroom
        assert fw._dual_card.isVisible() == store.show_classroom
        assert fw.area_box.isVisible() == store.show_cleaning
        admin.tabs.setCurrentIndex(0)
        assert admin.panel_classroom.isVisible() == store.show_classroom
        assert admin.panel_cleaning.isVisible() == store.show_cleaning
        assert admin.btn_clean_only.isVisible() == (scope == "both")
        assert admin.btn_class_only.isVisible() == (scope == "both")
        assert Store().display_scope == scope

    choose("cleaning")
    assert [r["names"].text() for r in fw._area_rows()] == ["甲", "乙"]
    assert "教室" not in reminder.message() and "教室" not in assistant.greeting()
    assert "乙" in reminder.message() and store.resolve().classroom is None
    before = copy.deepcopy(store.state["current"])
    assert not store.advance("classroom")
    assert store.advance()
    assert store.state["current"]["classroom"] == before["classroom"]
    assert [r["names"].text() for r in fw._area_rows()] == ["丙", "丁"]
    admin.tabs.setCurrentIndex(3)
    assert admin.table.columnCount() == 2
    assert admin.table.item(1, 1).text() == "第5组、第1组"
    admin.tabs.setCurrentIndex(4)
    assert admin.history_table.columnCount() == 3
    assert admin.history_table.item(0, 2).text() == "第1组、第2组 → 第3组、第4组"
    assert "classroom" not in store.history[0]
    conf = str(Path(tmp) / "scope.dutyconf")
    assert export_conf(store, conf)[0]
    choose("classroom")
    assert "清洁区" not in reminder.message() and "清洁区" not in assistant.greeting()
    assert not fw._area_rows()
    previous = store.current_cleaning()["id"]
    store._advance_lock = 0
    assert store.advance()
    assert store.current_cleaning()["id"] == previous
    assert [g["members"] for g in store.classroom_at()] == ["丙", "丁"]
    choose("both")
    assert len(fw._area_rows()) == 2
    assert import_conf(store, conf, replace_groups=False)[0]
    assert store.display_scope == "cleaning" and store.group_count("cleaning") == 2
    store.set_cleaning_direction("reverse")
    store.set_current_cleaning(store.groups[0]["id"])
    assert [g["members"] for g in store.duty_at("cleaning")] == ["甲", "戊"]
    store._advance_lock = 0
    assert store.advance()
    assert [g["members"] for g in store.duty_at("cleaning")] == ["丁", "丙"]
    assert store.history[0]["cleaning"]["to"]["name"] == "第4组、第3组"
    store.set_group_mode("separate")
    store.state["q_groups"] = [{"id": f"q{i}", "name": f"区{i}", "members": str(i)}
                               for i in range(3)]
    store.set_current_cleaning("q2")
    assert [g["id"] for g in store.duty_at("cleaning")] == ["q2", "q0"]
    store.remove_group("q0", "cleaning")
    store.remove_group("q1", "cleaning")
    assert len(fw._area_rows()) == 1
    assert len(store.duty_at("cleaning")) == 1
    fresh = Store(str(Path(tmp) / "new.json"))
    wiz = OnboardWizard(fresh)
    wiz.cb_scope.setCurrentIndex(wiz.cb_scope.findData("cleaning"))
    wiz.ck_clean_pair.setChecked(True)
    wiz._apply()
    assert fresh.display_scope == "cleaning" and len(fresh.duty_at("cleaning")) == 2
    for widget in (wiz, admin, fw):
        widget.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
print("教室单独显示、清洁区单独显示、双组轮换、隐藏暂停、倒序、预览、记录和提醒通过")
