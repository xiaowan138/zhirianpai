# -*- coding: utf-8 -*-
"""界面渲染自测：离屏创建窗口并截图，检查布局与手动换组交互"""
import datetime as dt
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QScrollArea  # noqa: E402

from app.data import Store, default_state, today_iso  # noqa: E402
from app.float_window import FloatWindow  # noqa: E402
from app.admin_window import AdminWindow  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "preview")
os.makedirs(OUT, exist_ok=True)

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name} {extra}")
        FAILED.append(name)


app = QApplication(sys.argv)

tmp = os.path.join(tempfile.gettempdir(), "ui_test_data.json")
if os.path.exists(tmp):
    os.remove(tmp)
store = Store(tmp)
store.state = default_state()
store.state["class_name"] = "示例班"
store.state["groups"] = [
    {"id": "g0", "name": "第一组", "members": "同学A1、同学A2、同学A3"},
    {"id": "g1", "name": "第二组", "members": "同学B1、同学B2、同学B3"},
    {"id": "g2", "name": "第三组", "members": "同学C1、同学C2、同学C3"},
    {"id": "g3", "name": "第四组", "members": "同学D1、同学D2、同学D3"},
    {"id": "g4", "name": "第五组", "members": "同学E1、同学E2、同学E3"},
    {"id": "g5", "name": "第六组", "members": "同学F1、同学F2、同学F3"},
]
store.state["areas"] = [{"id": "a0", "name": "卫生区"}]
store.state["current"] = {"classroom": "g0", "cleaning": "g5"}
store.state["last_switch"] = (
    dt.datetime.now() - dt.timedelta(hours=2, minutes=15)).isoformat(timespec="seconds")
store.save()


def shot(widget, name, w, h, bg="#0d1020"):
    widget.resize(w, h)
    widget.show()
    for _ in range(6):
        app.processEvents()
    pm = widget.grab()
    canvas = QPixmap(pm.size())
    canvas.fill(QColor(bg))
    p = QPainter(canvas)
    p.drawPixmap(0, 0, pm)
    p.end()
    path = os.path.join(OUT, name)
    canvas.save(path, "PNG")
    print("saved", path, pm.size())


fw = FloatWindow(store)
shot(fw, "float_default.png", 344, 500)
fw.resize(300, 430)
shot(fw, "float_small.png", 300, 430)
fw.resize(470, 640)
shot(fw, "float_large.png", 470, 640)

check("悬浮窗没有明日预告", not any("明日" in lb.text() for lb in fw.findChildren(QLabel)))
check("悬浮窗显示距上次换组", "距上次换组" in fw.lb_last_switch.text(),
      fw.lb_last_switch.text())
check("悬浮窗时间包含 2 小时", "2 小时" in fw.lb_last_switch.text(),
      fw.lb_last_switch.text())

admin = AdminWindow(store)
admin.resize(780, 640)
shot(admin, "admin_today.png", 780, 640)
for i, nm in enumerate(["admin_groups.png", "admin_areas.png", "admin_preview.png", "admin_settings.png"], start=1):
    admin.tabs.setCurrentIndex(i)
    app.processEvents()
    if i == 4:
        sa = admin.tabs.widget(4).findChild(QScrollArea)
        if sa is not None:
            sa.verticalScrollBar().setValue(sa.verticalScrollBar().maximum())
            app.processEvents()
    shot(admin, nm, 780, 640)

print("== 手动换组交互 ==")
admin.tabs.setCurrentIndex(0)
admin.refresh_today()
plan = store.resolve()
check("当前教室=第一组", plan.classroom["name"] == "第一组", plan.classroom["name"])
check("当前清洁区=第六组", plan.areas[0][1]["name"] == "第六组", plan.areas[0][1]["name"])

i = admin.cb_classroom.findData("g2")
admin.cb_classroom.setCurrentIndex(i)
app.processEvents()
check("下拉框改教室即时生效", store.resolve().classroom["id"] == "g2",
      store.resolve().classroom["name"])
i = admin.cb_cleaning.findData("g1")
admin.cb_cleaning.setCurrentIndex(i)
app.processEvents()
check("下拉框改清洁区即时生效", store.resolve().areas[0][1]["id"] == "g1",
      store.resolve().areas[0][1]["name"])
check("手动改组后时间显示刚刚", "刚刚" in admin.lb_last_switch.text(),
      admin.lb_last_switch.text())

admin.btn_next.click()
app.processEvents()
plan = store.resolve()
check("换下一组：教室前进=第四组", plan.classroom["id"] == "g3", plan.classroom["name"])
check("换下一组：清洁区后退=第一组", plan.areas[0][1]["id"] == "g0",
      plan.areas[0][1]["name"])

store.state["last_switch"] = (
    dt.datetime.now() - dt.timedelta(hours=25)).isoformat(timespec="seconds")
admin.refresh_today()
check("距上次换组显示 1 天 1 小时", "1 天" in admin.lb_last_switch.text(),
      admin.lb_last_switch.text())

admin.tabs.setCurrentIndex(3)
app.processEvents()
check("换组顺序 14 步", admin.table.rowCount() == 14, admin.table.rowCount())
check("第一行是当前", admin.table.item(0, 0).text() == "当前",
      admin.table.item(0, 0).text())
check("当前行教室正确", admin.table.item(0, 1).text() == "第四组",
      admin.table.item(0, 1).text())
check("当前行清洁区正确", admin.table.item(0, 2).text() == "第一组",
      admin.table.item(0, 2).text())
check("下一行教室正确", admin.table.item(1, 1).text() == "第五组",
      admin.table.item(1, 1).text())
check("下一行清洁区正确", admin.table.item(1, 2).text() == "第六组",
      admin.table.item(1, 2).text())

print("== 只换单项 + 换组动画 ==")
admin.tabs.setCurrentIndex(0)
app.processEvents()
admin.btn_class_only.click()
app.processEvents()
plan = store.resolve()
check("只换教室：教室前进", plan.classroom["id"] == "g4", plan.classroom["name"])
check("只换教室：清洁区不动", plan.areas[0][1]["id"] == "g0",
      plan.areas[0][1]["name"])
check("换组动画已启动", fw._fade_anim is not None and fw.body.graphicsEffect() is not None)
QTest.qWait(350)
app.processEvents()
check("换组动画结束后清理", fw._fade_anim is None and fw.body.graphicsEffect() is None)
admin.btn_clean_only.click()
app.processEvents()
plan = store.resolve()
check("只换清洁区：清洁区后退", plan.areas[0][1]["id"] == "g5",
      plan.areas[0][1]["name"])
check("只换清洁区：教室不动", plan.classroom["id"] == "g4", plan.classroom["name"])

admin.tabs.setCurrentIndex(4)
app.processEvents()
check("默认不透明度 82%", admin.sl_opacity.value() == 82, admin.sl_opacity.value())
check("设置页已无密码按钮",
      not any("密码" in b.text() for b in admin.findChildren(QPushButton)))
check("设置页无安全面板", not any("安全" == lb.text() for lb in admin.findChildren(QLabel)))
was = bool(store.settings.get("always_on_top", True))
admin.ck_top.click()
app.processEvents()
check("置顶开关鼠标可切换", bool(store.settings.get("always_on_top")) != was)
was = bool(store.settings.get("show_members", True))
admin.ck_members.click()
app.processEvents()
check("显示姓名开关鼠标可切换", bool(store.settings.get("show_members")) != was)

print("== 小屏适配 ==")
admin.tabs.setCurrentIndex(0)
app.processEvents()
admin.resize(540, 400)
app.processEvents()
today_scroll = admin.tabs.widget(0).findChild(QScrollArea)
check("当前值日页可滚动", today_scroll is not None
      and today_scroll.verticalScrollBar().maximum() > 0)
shot(admin, "admin_today_small.png", 540, 400)
admin.tabs.setCurrentIndex(4)
app.processEvents()
admin.resize(540, 400)
app.processEvents()
settings_scroll = admin.tabs.widget(4).findChild(QScrollArea)
check("小屏设置页可滚动", settings_scroll is not None
      and settings_scroll.verticalScrollBar().maximum() > 0)
shot(admin, "admin_settings_small.png", 540, 400)

print("== 空白自适应 ==")
fw.resize(344, 500)
store.set_setting("show_members", False, notify=False)
fw.refresh()
app.processEvents()
check("隐藏姓名后高度自动收缩", fw.height() < 500, fw.height())
hidden_h = fw.height()
store.set_setting("show_members", True, notify=False)
fw.refresh()
app.processEvents()
check("显示姓名后高度恢复适配", fw.height() >= hidden_h, fw.height())

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("界面渲染与交互测试完成 ✓")
