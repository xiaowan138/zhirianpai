# -*- coding: utf-8 -*-
"""触屏/鼠标拖动滚动自测"""
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QApplication, QCheckBox, QLabel, QLineEdit, QPushButton,  # noqa: E402
                               QScrollArea, QSlider, QVBoxLayout, QWidget)

from app.admin_window import AdminWindow  # noqa: E402
from app.data import Store, default_state  # noqa: E402
from app.float_window import FloatWindow  # noqa: E402
from app.touch import enable_touch_scroll  # noqa: E402

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name} {extra}")
        FAILED.append(name)


app = QApplication(sys.argv)
dev = QTest.createTouchDevice()


def drag(widget, start, end, steps=20):
    p = QPoint(*start)
    ev = QMouseEvent(QEvent.MouseButtonPress, QPointF(p), QPointF(widget.mapToGlobal(p)),
                     Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(widget, ev)
    for i in range(1, steps + 1):
        x = start[0] + (end[0] - start[0]) * i // steps
        y = start[1] + (end[1] - start[1]) * i // steps
        pp = QPoint(x, y)
        ev = QMouseEvent(QEvent.MouseMove, QPointF(pp), QPointF(widget.mapToGlobal(pp)),
                         Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        QApplication.sendEvent(widget, ev)
        app.processEvents()
    p = QPoint(*end)
    ev = QMouseEvent(QEvent.MouseButtonRelease, QPointF(p), QPointF(widget.mapToGlobal(p)),
                     Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    QApplication.sendEvent(widget, ev)
    for _ in range(8):
        app.processEvents()


def touch_drag(widget, start, end, steps=20):
    seq = QTest.touchEvent(widget, dev)
    seq.press(0, QPoint(*start)).commit()
    for i in range(1, steps + 1):
        x = start[0] + (end[0] - start[0]) * i // steps
        y = start[1] + (end[1] - start[1]) * i // steps
        seq = QTest.touchEvent(widget, dev)
        seq.move(0, QPoint(x, y)).commit(False)
        app.processEvents()
    seq = QTest.touchEvent(widget, dev)
    seq.release(0, QPoint(*end)).commit()
    for _ in range(12):
        app.processEvents()


def touch_tap(widget, pos):
    seq = QTest.touchEvent(widget, dev)
    seq.press(0, pos).commit()
    seq = QTest.touchEvent(widget, dev)
    seq.release(0, pos).commit()
    for _ in range(8):
        app.processEvents()


def tall_area(buttons=False):
    sa = QScrollArea()
    sa.resize(300, 200)
    host = QWidget()
    lay = QVBoxLayout(host)
    widgets = []
    for i in range(40):
        w = QPushButton(f"button {i}") if buttons else QLabel(f"row {i}")
        lay.addWidget(w)
        widgets.append(w)
    sa.setWidget(host)
    sa.setWidgetResizable(True)
    enable_touch_scroll(sa)
    sa.show()
    for _ in range(6):
        app.processEvents()
    return sa, host, widgets


print("== 1. 视口拖动 ==")
sa, host, _ = tall_area()
check("内容可滚动", sa.verticalScrollBar().maximum() > 0)
drag(sa.viewport(), (150, 180), (150, 40))
check("视口拖动后滚动", sa.verticalScrollBar().value() > 0,
      sa.verticalScrollBar().value())

print("== 2. 内容区拖动 ==")
sa2, host2, _ = tall_area()
drag(host2, (150, 180), (150, 40))
check("内容区拖动后滚动", sa2.verticalScrollBar().value() > 0,
      sa2.verticalScrollBar().value())

print("== 3. 手指落在文字上拖动 ==")
sa3, host3, labels3 = tall_area()
label = labels3[8]
QTest.mousePress(label, Qt.LeftButton, Qt.NoModifier, QPoint(20, 10))
for k in range(1, 25):
    QTest.mouseMove(label, QPoint(20, 10 - k * 5))
    app.processEvents()
QTest.mouseRelease(label, Qt.LeftButton, Qt.NoModifier, QPoint(20, -100))
for _ in range(8):
    app.processEvents()
check("从标签上拖动也能滚动", sa3.verticalScrollBar().value() > 0,
      sa3.verticalScrollBar().value())

print("== 4. 按钮不受影响 ==")
sa4, host4, buttons4 = tall_area(buttons=True)
clicks = []
for b in buttons4:
    b.clicked.connect(lambda _=False, btn=b: clicks.append(btn.text()))
button = buttons4[2]
QTest.mousePress(button, Qt.LeftButton, Qt.NoModifier, QPoint(20, 10))
for k in range(1, 20):
    QTest.mouseMove(button, QPoint(20, 10 - k * 6))
    app.processEvents()
QTest.mouseRelease(button, Qt.LeftButton, Qt.NoModifier, QPoint(20, -100))
for _ in range(8):
    app.processEvents()
check("在按钮上拖动不会滚动", sa4.verticalScrollBar().value() == 0)
QTest.mouseClick(buttons4[3], Qt.LeftButton)
check("普通点击仍然有效", clicks == ["button 3"], clicks)

print("== 5. 悬浮窗触屏滚动 ==")
path = os.path.join(tempfile.gettempdir(), "touch_float_test.json")
if os.path.exists(path):
    os.remove(path)
store = Store(path)
store.state = default_state()
members = "、".join(f"同学{i}" for i in range(30))
store.state["groups"] = [{"id": f"g{i}", "name": f"第{i+1}组", "members": members}
                         for i in range(6)]
store.state["areas"] = [{"id": "a0", "name": "卫生区"}]
store.state["current"] = {"classroom": "g0", "cleaning": "g5"}
fw = FloatWindow(store)
fw.resize(344, 340)
fw.show()
for _ in range(8):
    app.processEvents()
check("悬浮窗内容可滚动", fw.scroll.verticalScrollBar().maximum() > 0)
drag(fw.scroll.viewport(), (170, 300), (170, 100))
check("悬浮窗拖动后滚动", fw.scroll.verticalScrollBar().value() > 0,
      fw.scroll.verticalScrollBar().value())
fw.hide()

print("== 6. 管理界面各页触屏滚动 ==")
for i in range(6, 22):
    store.state["groups"].append({"id": f"g{i}", "name": f"第{i+1}组", "members": members})
admin = AdminWindow(store)
admin.resize(780, 640)
admin.show()
admin.raise_()
admin.activateWindow()
app.processEvents()

admin.tabs.setCurrentIndex(1)
for _ in range(6):
    app.processEvents()
check("小组列表可滚动", admin.groups_scroll.verticalScrollBar().maximum() > 0,
      admin.groups_scroll.verticalScrollBar().maximum())
drag(admin.groups_scroll.viewport(), (300, 500), (300, 200))
check("小组列表拖动后滚动", admin.groups_scroll.verticalScrollBar().value() > 0,
      admin.groups_scroll.verticalScrollBar().value())

admin.tabs.setCurrentIndex(3)
for _ in range(6):
    app.processEvents()
check("预览表格可滚动", admin.table.verticalScrollBar().maximum() > 0,
      admin.table.verticalScrollBar().maximum())
drag(admin.table.viewport(), (300, 500), (300, 200))
check("预览表格拖动后滚动", admin.table.verticalScrollBar().value() > 0,
      admin.table.verticalScrollBar().value())

admin.tabs.setCurrentIndex(4)
for _ in range(6):
    app.processEvents()
settings_scroll = admin.tabs.widget(4).findChild(QScrollArea)
check("设置页可滚动", settings_scroll is not None
      and settings_scroll.verticalScrollBar().maximum() > 0)
drag(settings_scroll.viewport(), (300, 500), (300, 200))
check("设置页拖动后滚动", settings_scroll.verticalScrollBar().value() > 0,
      settings_scroll.verticalScrollBar().value())

# 用户反馈：后台设置页的开关鼠标能点，手指点不动
settings_scroll.verticalScrollBar().setValue(0)
for _ in range(5):
    app.processEvents()
settings_vp = settings_scroll.viewport()
settings_scroller = getattr(settings_scroll, "_touch_scroller", None)
ck_pos = admin.ck_top.mapTo(settings_vp, admin.ck_top.rect().center())
hit = (settings_scroller._deep_child(settings_vp, QPointF(ck_pos))
       if settings_scroller is not None else None)
check("设置页开关能被触摸命中", hit is admin.ck_top,
      hit.__class__.__name__ if hit is not None else None)
check("设置页开关已接入触摸处理", settings_scroller is not None
      and settings_vp.testAttribute(Qt.WA_AcceptTouchEvents))

print("== 7. 原生触摸拖动与轻点 ==")
sa5 = QScrollArea()
sa5.resize(320, 240)
host5 = QWidget()
lay5 = QVBoxLayout(host5)
lay5.addWidget(QLabel("touch top"))
btn5 = QPushButton("touch button")
clicks5 = []
btn5.clicked.connect(lambda: clicks5.append(1))
lay5.addWidget(btn5)
edit5 = QLineEdit("touch edit")
lay5.addWidget(edit5)
chk5 = QCheckBox("touch check")
lay5.addWidget(chk5)
slider5 = QSlider(Qt.Horizontal)
slider5.setRange(0, 100)
slider5.setValue(0)
lay5.addWidget(slider5)
for i in range(40):
    lay5.addWidget(QLabel(f"touch row {i}"))
sa5.setWidget(host5)
sa5.setWidgetResizable(True)
enable_touch_scroll(sa5)
sa5.show()
for _ in range(8):
    app.processEvents()
vp5 = sa5.viewport()

touch_tap(vp5, btn5.mapTo(vp5, btn5.rect().center()))
check("触摸轻点按钮有效", clicks5 == [1], clicks5)

touch_tap(vp5, edit5.mapTo(vp5, edit5.rect().center()))
check("触摸轻点输入框可聚焦", edit5.hasFocus())

touch_tap(vp5, chk5.mapTo(vp5, chk5.rect().center()))
check("触摸轻点复选框有效", chk5.isChecked())

sl_pos = slider5.mapTo(vp5, QPoint(20, 10))
sl_end = slider5.mapTo(vp5, QPoint(slider5.width() - 20, 10))
touch_drag(vp5, (sl_pos.x(), sl_pos.y()), (sl_end.x(), sl_end.y()), steps=10)
check("触摸拖动滑块有效", slider5.value() > 0, slider5.value())
check("拖动滑块不会滚页", sa5.verticalScrollBar().value() == 0,
      sa5.verticalScrollBar().value())

sa5.verticalScrollBar().setValue(0)
clicks5.clear()
for _ in range(4):
    app.processEvents()
btn_pos = btn5.mapTo(vp5, btn5.rect().center())
touch_drag(vp5, (btn_pos.x(), btn_pos.y()), (btn_pos.x(), 5), steps=12)
check("在按钮上滑动会滚页", sa5.verticalScrollBar().value() > 0,
      sa5.verticalScrollBar().value())
check("在按钮上滑动不误点", clicks5 == [], clicks5)

print("== 8. 管理界面原生触摸滑动 ==")
admin.tabs.setCurrentIndex(1)
for _ in range(5):
    app.processEvents()
admin.groups_scroll.verticalScrollBar().setValue(0)
touch_drag(admin.groups_scroll.viewport(), (300, 500), (300, 200))
check("小组列表触摸滑动", admin.groups_scroll.verticalScrollBar().value() > 0,
      admin.groups_scroll.verticalScrollBar().value())

admin.tabs.setCurrentIndex(3)
for _ in range(5):
    app.processEvents()
admin.table.verticalScrollBar().setValue(0)
touch_drag(admin.table.viewport(), (300, 500), (300, 200))
check("预览表格触摸滑动", admin.table.verticalScrollBar().value() > 0,
      admin.table.verticalScrollBar().value())

admin.tabs.setCurrentIndex(4)
for _ in range(5):
    app.processEvents()
settings_scroll.verticalScrollBar().setValue(0)
touch_drag(settings_scroll.viewport(), (300, 500), (300, 200))
check("设置页触摸滑动", settings_scroll.verticalScrollBar().value() > 0,
      settings_scroll.verticalScrollBar().value())

print("== 9. 悬浮窗触摸处理已启用 ==")
check("悬浮窗触摸处理已启用",
      fw.scroll.viewport().testAttribute(Qt.WA_AcceptTouchEvents)
      and getattr(fw.scroll, "_touch_scroller", None) is not None)

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("触屏滚动测试全部通过 ✓")
