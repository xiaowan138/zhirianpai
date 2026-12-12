# -*- coding: utf-8 -*-
"""V2 界面自测（v1 界面实现）：悬浮窗缩放 / 触摸命中 / 最小尺寸

运行：python v2/tests2/test_ui.py
产物：v2/preview2/ui_*.png
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile

# 不要用 offscreen 平台：它在本机拿不到系统字体，中文会渲染成方块
if os.environ.get("QT_QPA_PLATFORM", "") == "offscreen":
    os.environ.pop("QT_QPA_PLATFORM")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app2 import float_v1 as F  # noqa: E402
from app2.admin_v1 import AdminWindow  # noqa: E402
from app2.data import Store, default_state  # noqa: E402
from app2.touch import TouchTapForwarder  # noqa: E402

OUT = os.environ.get("CLASS_DUTY2_TEST_OUTPUT", os.path.join(ROOT, "preview2"))
os.makedirs(OUT, exist_ok=True)

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name} {extra}")
        FAILED.append(name)


app = QApplication(sys.argv[:1])
forwarder = TouchTapForwarder(app)
app._touch_forwarder = forwarder

work = tempfile.TemporaryDirectory(prefix="classduty2-ui-")
tmp = os.path.join(work.name, "data.json")
store = Store(tmp)
store.state = default_state()
store.state["groups"] = [
    {"id": "g1", "name": "第1组", "members": "张一鸣、李思远、王雨欣"},
    {"id": "g2", "name": "第2组", "members": "赵天成、陈嘉禾、周子涵"},
    {"id": "g3", "name": "第3组", "members": "吴雨桐、林清和、孙一诺"},
    {"id": "g4", "name": "第4组", "members": "郑雅涵、马小满、徐知远"},
]
store.state["q_groups"] = [dict(g) for g in store.state["groups"]]
store.state["current"] = {"classroom": "g1", "cleaning": "g1"}
store.state["last_switch"] = (dt.datetime.now() - dt.timedelta(hours=2, minutes=14)
                              ).isoformat(timespec="seconds")
store.save()

print("== 悬浮窗基本渲染 ==")
fw = F.FloatWindow(store)
fw.show()
app.processEvents()
check("窗口可见", fw.isVisible())
check("标题存在", "值日" in fw.lb_title.text(), fw.lb_title.text())

print("== 缩放：能缩到最小尺寸 ==")
check("最小尺寸 172x160", (F.MIN_W, F.MIN_H) == (172, 160), (F.MIN_W, F.MIN_H))
fw.resize(172, 160)
app.processEvents()
app.processEvents()
check("缩到 172 宽", fw.width() == 172, fw.width())
check("高度没被布局撑大", fw.height() <= 210, fw.height())
check("字号缩到 0.60", abs(fw._scale - F.MIN_SCALE) < 0.01, fw._scale)
check("按钮热区 ≥34", fw.btn_menu.width() >= 34, fw.btn_menu.width())
fw.grab().save(os.path.join(OUT, "ui_float_min.png"))

print("== 缩放：大尺寸可放大 ==")
fw.resize(500, 620)
app.processEvents()
check("能放大到 500", fw.width() == 500, fw.width())
check("字号放大", fw._scale > 1.3, fw._scale)
fw.grab().save(os.path.join(OUT, "ui_float_large.png"))

print("== 触摸命中：⋯ 按钮 ==")
c = fw.btn_menu.mapToGlobal(fw.btn_menu.rect().center())
hit = forwarder._deep_child(fw, QPointF(float(c.x()), float(c.y())))
check("手指落在 ⋯ 上是按钮", hit is fw.btn_menu, type(hit).__name__)
check("按钮不带拖动角色", forwarder._find_role(hit)[1] == "", forwarder._find_role(hit))
check("标题栏空白仍是拖动区", forwarder._find_role(fw.bar)[1] == "move")

print("== 触摸命中：卡片 ==")
c2 = fw.card_today.mapToGlobal(fw.card_today.rect().center())
hit2 = forwarder._deep_child(fw, QPointF(float(c2.x()), float(c2.y())))
check("手指落在卡片上是卡片", hit2 is fw.card_today, type(hit2).__name__)
check("卡片可触摸点击", hasattr(hit2, "touch_click"))

print("== 管理界面 ==")
admin = AdminWindow(store)
admin.resize(900, 680)
admin.show()
app.processEvents()
admin.grab().save(os.path.join(OUT, "ui_admin.png"))
check("管理界面可见", admin.isVisible())

print("== 穿透锁定 ==")
from PySide6.QtCore import Qt  # noqa: E402

fw._entrance_done = True
check("默认不穿透",
      not bool(fw.windowFlags() & Qt.WindowTransparentForInput),
      fw.windowFlags())
fw.set_click_through(True)
app.processEvents()
check("开启后窗口标记穿透",
      bool(fw.windowFlags() & Qt.WindowTransparentForInput), fw.windowFlags())
check("开启后设置已保存", bool(store.settings.get("click_through")))
fw.set_click_through(False)
app.processEvents()
check("关闭后恢复可点击",
      not bool(fw.windowFlags() & Qt.WindowTransparentForInput), fw.windowFlags())
store.settings["click_through"] = True
fw.sync_click_through()
app.processEvents()
check("启动恢复穿透态",
      bool(fw.windowFlags() & Qt.WindowTransparentForInput), fw.windowFlags())
store.settings["click_through"] = False
fw.sync_click_through()
app.processEvents()

print("== 穿透锁定的解锁入口 ==")
from app2 import hotkey as HK  # noqa: E402
from app2.tray_fix import promote_own_icon  # noqa: E402

check("默认热键可读", HK.describe(HK.DEFAULT_HOTKEY) == "Ctrl+Alt+L",
      HK.describe(HK.DEFAULT_HOTKEY))
check("热键按键表含 L", "L" in HK.VK_CODES)
check("默认热键是 ctrl+alt+L", HK.DEFAULT_HOTKEY == ("ctrl", "alt", "L"),
      HK.DEFAULT_HOTKEY)
check("托盘常驻函数可调用", callable(promote_own_icon))

print("== 穿透入口联动 ==")
seen = []
fw.click_through_changed.connect(lambda on: seen.append(on))
fw.set_click_through(True)
app.processEvents()
check("穿透变化会发信号", seen == [True], seen)
fw.set_click_through(False)
app.processEvents()
check("管理界面有穿透开关", hasattr(admin, "ck_through"))
check("管理界面开关跟随设置",
      admin.ck_through.isChecked() == bool(store.settings.get("click_through")),
      admin.ck_through.isChecked())

print("== 双组设置 ==")
admin.tabs.setCurrentIndex(5)
for mode in ("side", "stack", "current_next", "single"):
    admin.cb_float_layout.setCurrentIndex(admin.cb_float_layout.findData(mode))
    app.processEvents()
    check(f"{mode} 卡片显隐", fw._dual_card.isVisible() == (mode != "single"))
    if mode == "current_next":
        check("下一组位于清洁区下面", fw.body.layout().indexOf(fw._dual_card) > fw.body.layout().indexOf(fw.area_box))
    if mode == "side":
        check("两张教室卡片并排", fw.card_today.geometry().left() < fw._dual_card.geometry().left())
admin.animation_boxes["anim_splash"].setChecked(False)
check("开机动画设置可保存", not store.settings["anim_splash"])

print("== 动画开关 ==")


def _fade_on() -> bool:
    fw._last_pair = ("probe", "probe")
    fw.refresh()
    on = fw._fade_anim is not None
    fw._clear_fade_effect()
    return on


store.settings.update({"anim_enabled": True, "anim_switch": True, "anim_low_power": False})
check("默认有换组动画", _fade_on())
store.settings["anim_switch"] = False
check("关闭换组动画后不再淡入", not _fade_on())
store.settings["anim_switch"] = True
store.settings["anim_enabled"] = False
check("总开关关闭后无动画", not _fade_on())
store.settings["anim_enabled"] = True
store.settings["anim_low_power"] = True
check("低性能模式下无动画", not _fade_on())
store.settings["anim_low_power"] = False
check("恢复设置后动画回来", _fade_on())
check("入场动画只在首次播放", fw._entrance_done)

print()
print(f"截图输出：{OUT}")
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("界面测试全部通过 ✓")
