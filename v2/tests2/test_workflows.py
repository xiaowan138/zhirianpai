"""V2 management pages, roster isolation, and read/write failures."""
import copy
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication
from app2.admin_v1 import AdminWindow
from app2.data import Store
from app2.float_v1 import FloatWindow

app = QApplication([])
with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, APPDATA=tmp, LOCALAPPDATA=tmp):
    broken = Path(tmp) / "broken.json"
    broken.write_text("{", encoding="utf-8")
    damaged = Store(str(broken))
    assert damaged.load_error and not damaged.save()
    assert broken.read_text(encoding="utf-8") == "{"
    store = Store()
    admin = AdminWindow(store)
    window = FloatWindow(store)
    admin.lock_changed.connect(window.set_click_through)
    admin.setAttribute(Qt.WA_DontShowOnScreen)
    admin.show()
    for i in range(admin.tabs.count()):
        admin.tabs.setCurrentIndex(i)
        app.processEvents()
    admin._edit_area_name("测试区域")
    assert store.cleaning_area["name"] == "测试区域"
    admin.ck_float_lock.click()
    assert store.float_switch_locked
    admin.ck_through.click()
    assert store.settings["click_through"] and window.windowFlags() & Qt.WindowTransparentForInput
    admin.ck_through.click()
    admin.ck_top.click()
    assert window.windowFlags() & Qt.WindowStaysOnTopHint
    admin.cb_scope.setCurrentIndex(admin.cb_scope.findData("classroom"))
    assert not store.show_cleaning
    admin.cb_scope.setCurrentIndex(admin.cb_scope.findData("both"))
    admin.cb_cleaning_direction.setCurrentIndex(admin.cb_cleaning_direction.findData("reverse"))
    admin.refresh_preview()
    # 清洁区倒序时只改展示顺序：实际轮换仍从第3组开始，界面按值日顺序显示为第1组
    assert admin.table.rowCount() == 14 and admin.table.item(1, 2).text() == "第1组"
    assert store.advance()
    assert store.current_cleaning()["id"] == "g3"
    admin.refresh_history()
    # 历史记录仍保留内部倒序名称（数据不变）
    assert admin.history_table.item(0, 3).text() == "第1组 → 第3组"
    admin.cb_group_mode.setCurrentIndex(admin.cb_group_mode.findData("separate"))
    original = copy.deepcopy(store.groups)
    admin._edit_group("g3", "cleaning", name="清洁队", members="测试乙")
    assert store.current_cleaning()["name"] == "清洁队"
    admin._add_group("cleaning")
    assert len(store.cleaning_groups) == 4
    gid = store.cleaning_groups[-1]["id"]
    admin._move_group(gid, "cleaning", -1)
    assert store.cleaning_groups[-2]["id"] == gid
    store.remove_group(gid, "cleaning")
    assert store.groups == original and len(store.cleaning_groups) == 3
    admin.section.button(4).click()
    admin.ed_ai_endpoint.setText("https://example.com/v1")
    admin.ed_ai_model.setText("online-test")
    admin._save_ai_fields()
    admin.cb_ai_provider.setCurrentIndex(1)
    assert not admin.ed_ai_endpoint.text() and admin.btn_models.isVisible()
    admin.ed_ai_model.setText("local-test")
    admin._save_ai_fields()
    admin.cb_ai_provider.setCurrentIndex(0)
    assert admin.ed_ai_model.text() == "online-test" and admin.ed_ai_key.isVisible()
    admin.cb_ai_provider.setCurrentIndex(1)
    assert admin.ed_ai_model.text() == "local-test" and not admin.ed_ai_key.isVisible()
    original = copy.deepcopy(store.state)
    assert not store.import_from(str(broken))[0] and store.state == original
    assert Store().current_cleaning()["name"] == "清洁队"
    window.deleteLater()
    admin.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
print("管理页、名单隔离、换组预览、记录、模型切换和损坏数据保护通过")
