"""仅网页换组：远程设置、本机锁定、自动换组暂停与网页换组放行。"""
import copy
import datetime as dt
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from app2.admin_v1 import AdminWindow
from app2.auto_switch import AutoSwitchService
from app2.data import Store
from app2.float_v1 import FloatWindow
from app2.portal import Portal, configure, preferences, snapshot

ROOT = Path(__file__).resolve().parents[2]
app = QApplication([])
with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, APPDATA=work, LOCALAPPDATA=work):
    # 默认关闭，旧数据缺项也回退 False
    store = Store(str(Path(work) / "main.json"))
    assert store.settings["web_only_switch"] is False and store.web_only_switch is False
    assert "web_only_switch" in preferences() and preferences()["web_only_switch"] is None

    # 远程设置可开关并持久化
    assert configure(store, {"web_only_switch": True})
    assert store.web_only_switch is True
    assert store.save()
    assert Store(store.path).web_only_switch is True
    assert configure(store, {"web_only_switch": "true"}) is False
    assert configure(store, {"web_only_switch": 1}) is False

    # 锁定后本机 advance / set_current 均无效，网页 advance_from_web 仍有效
    before = copy.deepcopy(store.state["current"])
    assert store.advance("both") is False
    assert store.advance("classroom") is False
    assert store.advance("cleaning") is False
    assert store.state["current"] == before
    target = store.groups[1]["id"]
    store.set_current("classroom", target)
    assert store.current_classroom()["id"] != target
    store.set_current_classroom(target)
    store.set_current_cleaning(target)
    assert store.state["current"] == before
    store._advance_lock = 0
    assert store.advance_from_web("both") is True
    assert store.state["current"] != before

    # Portal：网页换组命令放行；网页设置可解除/开启锁定
    p = Portal(store, lambda: None)
    def cmd(op, value, n, **extra):
        item = dict(id=str(n) * 64, op=op, value=value, expires=time.time() + 90,
                    rev=snapshot(store, p.policy)["rev"])
        item.update(extra)
        return item
    store._advance_lock = 0
    old = copy.deepcopy(store.state["current"])
    assert p.apply(cmd("advance", "both", 1)) is True
    assert store.state["current"] != old
    snap = snapshot(store, p.policy)
    assert snap["options"]["web_only_switch"] is True
    assert p.apply(cmd("preferences", "", 2, changes={"web_only_switch": False})) is True
    assert store.web_only_switch is False
    assert snapshot(store, p.policy)["options"]["web_only_switch"] is False
    assert p.apply(cmd("preferences", "", 3, changes={"web_only_switch": True})) is True
    assert store.web_only_switch is True

    # 自动换组在仅网页换组期间暂停；关闭后按原配置恢复，不丢配置
    auto_store = Store(str(Path(work) / "auto.json"))
    svc = AutoSwitchService(auto_store, path=Path(work) / "auto_switch.json", autostart=False)
    assert svc.set_time("07:30")[0]
    assert svc.set_weekdays_only(False) is None
    svc.set_enabled(True)
    monday = dt.datetime(2026, 12, 28, 7, 30, 10)
    assert svc.should_fire(monday)[0] is True
    configure(auto_store, {"web_only_switch": True})
    ok, reason = svc.should_fire(monday)
    assert ok is False and "仅网页换组" in reason, (ok, reason)
    assert svc.next_run(monday) is None
    assert "暂停" in svc.hint_text()
    auto_before = copy.deepcopy(auto_store.state["current"])
    assert svc.check(monday) is False
    assert auto_store.state["current"] == auto_before and not svc.config["last_fired"]
    configure(auto_store, {"web_only_switch": False})
    assert svc.should_fire(monday)[0] is True
    assert svc.next_run(monday) is not None

    # 管理窗：按钮与下拉禁用，显示常驻提示；解除后恢复
    ui_store = Store(str(Path(work) / "ui.json"))
    admin = AdminWindow(ui_store)
    admin.setAttribute(Qt.WA_DontShowOnScreen)
    admin.show()
    app.processEvents()
    admin.tabs.setCurrentIndex(0)
    admin.refresh_today()
    assert admin.btn_next.isEnabled() and admin.cb_classroom.isEnabled()
    ui_store._advance_lock = 0
    before_ui = copy.deepcopy(ui_store.state["current"])
    admin.btn_next.click()
    assert ui_store.state["current"] != before_ui
    configure(ui_store, {"web_only_switch": True})
    admin.refresh_today()
    assert not admin.btn_next.isEnabled()
    assert not admin.btn_class_only.isEnabled()
    assert not admin.btn_clean_only.isEnabled()
    assert not admin.cb_classroom.isEnabled() and not admin.cb_cleaning.isEnabled()
    assert admin.lb_web_only_banner.isVisible()
    assert "仅网页换组" in admin.lb_web_only_banner.text()
    assert "仅网页换组" in admin.lb_today_hint.text()
    assert "仅网页换组" in admin.lb_today_head.text()
    assert not admin._advance_buttons_enabled("both")
    locked_state = copy.deepcopy(ui_store.state["current"])
    admin.btn_next.click()
    admin.cb_classroom.setCurrentIndex((admin.cb_classroom.currentIndex() + 1) % max(1, admin.cb_classroom.count()))
    assert ui_store.state["current"] == locked_state
    configure(ui_store, {"web_only_switch": False})
    admin.refresh_today()
    assert admin.btn_next.isEnabled() and admin.cb_classroom.isEnabled()
    assert not admin.lb_web_only_banner.isVisible()

    # 悬浮窗：点按/快捷面板/选组均被阻止并提示；解除后恢复
    f_store = Store(str(Path(work) / "float.json"))
    window = FloatWindow(f_store)
    configure(f_store, {"web_only_switch": True})
    window.refresh()
    assert window._web_only_locked()
    assert "仅网页换组" in window.lb_last_switch.text()
    float_before = copy.deepcopy(f_store.state["current"])
    f_store._advance_lock = 0
    window._advance()
    assert f_store.state["current"] == float_before
    window._quick_switch("classroom")
    assert getattr(window, "_quick_popup", None) is None
    other = f_store.groups[1]["id"]
    window._pick_group("classroom", other)
    assert f_store.current_classroom()["id"] != other
    configure(f_store, {"web_only_switch": False})
    window.refresh()
    assert not window._web_only_locked()
    assert "仅网页换组" not in window.lb_last_switch.text()
    f_store._advance_lock = 0
    before_free = copy.deepcopy(f_store.state["current"])
    window._advance()
    assert f_store.state["current"] != before_free

    # 网站校验与选项标签已包含新键（PHP/JS 静态一致性）
    devices_php = (ROOT / "website" / "devices.php").read_text(encoding="utf-8")
    site_js = (ROOT / "website" / "public" / "site-2053.js").read_text(encoding="utf-8")
    assert "web_only_switch" in devices_php
    assert "web_only_switch" in site_js and "仅网页换组" in site_js

print("web-only switch and auto-switch pause passed")
