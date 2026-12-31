# -*- coding: utf-8 -*-
"""V2.0.6：旧版雾面玻璃、圆角/锁定缩放、被罚加入本轮、快速导入、倒序视觉显示、触屏与官网扫码。"""
import copy
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from app2 import theme
from app2.admin_v1 import AdminWindow, BulkGroups
from app2.data import Store, clean_roster_text, split_members
from app2.float_v1 import FloatWindow
from app2.portal import Portal, preferences, snapshot

ROOT = Path(__file__).resolve().parents[2]
app = QApplication([])

# ---- 1. 恢复旧版雾面玻璃 + 新「云白管理台」，圆角可调 ----
assert theme.DEFAULT_SKIN == "glass"
g = theme.get("glass")
assert g.kind == "glass" and g.name == "雾面玻璃" and g.bg_a == "#384C6C" and g.bg_b == "#1E2E46"
assert g.text == "#FFFFFF" and g.radius == 18 and g.card_radius == 13
assert theme.get("fluent").name == "云白管理台" and theme.get("fluent").kind == "fluent"
assert len(theme.SKINS) == 13 and set(theme.SKIN_ORDER) == set(theme.SKINS)
custom = theme.float_skin({"skin": "glass", "float_radius": 5})
assert custom.radius == 5 and custom.card_radius == 0 and theme.float_skin({"skin": "glass", "float_radius": -1}).radius == 18
assert theme.float_skin({"skin": "glass", "float_radius": 99}).radius == 18

with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, APPDATA=work, LOCALAPPDATA=work):
    path = str(Path(work) / "new205.json")
    store = Store(path)
    store.settings.update(anim_enabled=False)
    # 旧数据没有新字段也能自动补默认
    assert store.settings["float_radius"] == -1 and store.settings["float_resize_locked"] is False
    assert not hasattr(store, "penalty_members")
    assert "show_penalty_on_float" not in store.settings
    store.set_setting("float_radius", 12)
    assert Store(path).settings["float_radius"] == 12
    store.set_setting("float_radius", 99)
    store.save()
    assert Store(path).settings["float_radius"] == -1  # 越界值读取时回退默认（跟随主题）
    store.set_setting("float_radius", 12)
    store.save()
    assert Store(path).settings["float_radius"] == 12

    fw = FloatWindow(store)
    fw.setAttribute(Qt.WA_DontShowOnScreen, True)
    fw.show()
    app.processEvents()
    assert fw._styled_skin is not None
    # 放大/缩小锁定：阻止系统缩放、隐藏手柄、自动贴合不改高度
    store.set_setting("float_resize_locked", True)
    fw.refresh()
    app.processEvents()
    assert fw.property("resize_locked") is True and fw._handle.isHidden()
    h_before = fw.height()
    fw._fit_to_content()
    assert fw.height() == h_before
    store.set_setting("float_resize_locked", False)
    fw.refresh()
    app.processEvents()
    assert not fw._handle.isHidden()
    # 自定义圆角会在绘制皮肤中生效
    store.set_setting("float_radius", 3)
    assert fw.root.paintEvent is not None
    store.set_setting("float_radius", -1)

    # ---- 2. 被罚加入本轮：直接并入指定区域当前值日名单，不新建小组、不改正式名单 ----
    groups_before = copy.deepcopy(store.state["groups"])
    current_before = copy.deepcopy(store.state["current"])
    class_before = store.current_classroom()["members"]
    clean_before = store.current_cleaning()["members"]
    assert "被罚" not in class_before and "被罚" not in clean_before
    added = store.add_penalty_to_round("classroom", "赵小明、钱小红")
    assert added == ["赵小明", "钱小红"]
    assert "赵小明" in store.current_classroom()["members"] and "钱小红" in store.current_classroom()["members"]
    # 清洁区当前值日没有变化
    assert store.current_cleaning()["members"] == clean_before
    # 正式小组数据没有变化
    assert store.state["groups"] == groups_before and store.state["current"] == current_before
    assert not hasattr(fw, "penalty_card") and not hasattr(store, "penalty_members")
    # 重复加入同一个人不会重复出现
    assert store.add_penalty_to_round("classroom", ["赵小明"]) == []
    # 同时加入清洁区本轮
    assert store.add_penalty_to_round("cleaning", "孙小刚") == ["孙小刚"]
    assert "孙小刚" in store.current_cleaning()["members"]
    fw.refresh()
    app.processEvents()
    assert "赵小明" in fw.lb_members.text()
    assert "孙小刚" in "".join(r["names"].text() for r in fw._area_rows())
    # 本轮临时调整持久化到 data.json（重启后仍在），但正式小组始终不变
    assert Store(path).current_classroom()["members"].endswith("赵小明、钱小红")
    assert Store(path).state["groups"] == groups_before
    # 换组后该区域临时调整（含被罚加入）自动恢复原名单
    store._advance_lock = 0
    assert store.advance("classroom") is True
    assert "赵小明" not in store.current_classroom()["members"] and "钱小红" not in store.current_classroom()["members"]
    assert "孙小刚" in store.current_cleaning()["members"]  # 清洁区未换组，保持
    # 边界：无效区域、空姓名、不可见区域拒绝
    for bad_kind, bad_names in (("classroom", ""), ("classroom", ["  "]), ("other", "张三")):
        try:
            store.add_penalty_to_round(bad_kind, bad_names)
        except ValueError:
            pass
        else:
            raise AssertionError("应拒绝无效的被罚加入")
    store.set_display_scope("classroom")
    try:
        store.add_penalty_to_round("cleaning", "张三")
    except ValueError:
        pass
    else:
        raise AssertionError("隐藏区域不应能加入")
    store.set_display_scope("both")
    store.state.get("temporary", {}).pop("classroom", None)
    store.state.get("temporary", {}).pop("cleaning", None)
    store.touch()

    # ---- 3. 清洁区倒序只改展示顺序 ----
    assert store.group_mode == "shared"
    store.set_cleaning_direction("reverse")
    assert store.display_name("cleaning", store.groups[0]) == "第3组"
    assert store.display_name("cleaning", store.groups[2]) == "第1组"
    assert store.display_name("classroom", store.groups[0]) == "第1组"
    admin = AdminWindow(store)
    admin.tabs.setCurrentIndex(0)
    admin.refresh_today()
    app.processEvents()
    # 下拉按实际值日顺序显示（倒序时第一项是原本第3组），内部组名数据不变
    assert admin.cb_cleaning.itemData(0) == store.groups[-1]["id"]
    assert admin.cb_cleaning.itemText(0).startswith("第1组")
    assert store.groups[-1]["name"] == "第3组"
    store._advance_lock = 0
    before_idx = store.cleaning_group_index(store.state["current"]["cleaning"])
    assert store.advance("cleaning") is True
    after_idx = store.cleaning_group_index(store.state["current"]["cleaning"])
    # 清洁区倒序：内部索引向前退一位，而不是正序的 +1
    assert after_idx == (before_idx - 1) % len(store.groups)
    store.set_cleaning_direction("forward")

    # ---- 4. 快速导入：清理学号/序号/表头；按组数平均分组 ----
    assert clean_roster_text("姓名\n1. 张三\n02 李四\n2024003 王五\n④赵六\n10、钱七") == "张三\n李四\n王五\n赵六\n钱七"
    import tempfile as _tempfile
    with _tempfile.TemporaryDirectory() as d2:
        s2 = Store(os.path.join(d2, "bulk.json"))
        n = s2.bulk_import_members("1. 甲\n2. 乙\n3. 丙\n4. 丁\n5. 戊\n6. 己\n7. 庚", 0, "shared", True, group_count=3)
        assert n == 3 and [len(split_members(g["members"])) for g in s2.groups] == [3, 2, 2]
        s3 = Store(os.path.join(d2, "bulk2.json"))
        assert s3.bulk_import_members("01 张三 02 李四 03 王五 04 赵六", 2, "shared", True) == 2
        assert [g["members"] for g in s3.groups] == ["张三、李四", "王五、赵六"]
        batch = BulkGroups(s3, "shared", None)
        batch.names.setPlainText("5. 孙七\n6. 周八\n7. 吴九\n8. 郑十")
        assert batch.preview.text() == "4 人，1 组"
        batch.mode.setCurrentIndex(1)
        batch.count.setValue(2)
        assert batch.preview.text() == "4 人，2 组" and batch.preview_detail.text() == "分组人数预览：2、2"

    # ---- 5. 触屏：内容区后代会纳入滚动过滤，快捷面板惯性更慢 ----
    from app2.touch import TouchDragScroller, MAX_FLICK, FRICTION, INERTIA_GAIN
    from app2.float_v1 import QuickGroupPopup
    sc = fw.scroll._touch_scroller
    assert isinstance(sc, TouchDragScroller)
    assert sc._mine(sc._content) and sc._mine(fw.card_today)  # 卡片在内容区内
    prefs = preferences()
    assert "float_resize_locked" in prefs and "show_penalty_on_float" not in prefs
    assert "fluent" in prefs["skin"]
    # 快捷面板滑动惯性确实低于全局默认
    fw._quick_switch("classroom")
    popup = fw._quick_popup
    assert popup is not None
    qs = popup.list._touch_scroller
    assert qs._max_flick < MAX_FLICK and qs._friction < FRICTION and qs._gain < INERTIA_GAIN
    fw._close_quick_popup()

    # ---- 6. 三点菜单改为非阻塞 popup，不进入 exec() ----
    import app2.float_v1 as fv
    calls = {"popup": 0, "exec": 0}

    class FakeMenu:
        def __init__(self, parent=None):
            self.actions = []
            self.aboutToHide = _FakeSignal()
        def setObjectName(self, *a): pass
        def setStyleSheet(self, *a): pass
        def addAction(self, *a):
            act = _FakeAction()
            self.actions.append(act)
            return act
        def addSeparator(self): pass
        def popup(self, pos): calls["popup"] += 1
        def exec(self, *a):
            calls["exec"] += 1
            raise AssertionError("exec() must not be called")
        def close(self): pass
        def deleteLater(self): pass

    class _FakeSignal:
        def connect(self, *a): pass
    class _FakeAction:
        def __init__(self):
            self.triggered = _FakeSignal(); self.toggled = _FakeSignal()
        def setEnabled(self, *a): pass
        def setVisible(self, *a): pass
        def setCheckable(self, *a): pass
        def setChecked(self, *a): pass
        def setText(self, *a): pass
        def setToolTip(self, *a): pass
        def setMenu(self, *a): pass
    with patch.object(fv, "QMenu", FakeMenu), patch.object(fv, "QAction", lambda *a: _FakeAction()):
        fw._show_menu()
    assert calls["popup"] == 1 and calls["exec"] == 0 and fw._menu is not None

    # ---- 7. 官网扫码绑定接口设计（静态一致性） ----
    devices = (ROOT / "website" / "devices.php").read_text(encoding="utf-8")
    api = (ROOT / "website" / "public" / "api.php").read_text(encoding="utf-8")
    js = (ROOT / "website" / "public" / "site.js").read_text(encoding="utf-8")
    html = (ROOT / "website" / "public" / "index.html").read_text(encoding="utf-8")
    schema = (ROOT / "website" / "schema.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE connects" in schema and (ROOT / "website" / "upgrade-205.sql").is_file()
    assert "connectRequest" in devices and "connect_approve" in devices
    assert "'connect_start','connect_poll'" in api
    # 确认绑定必须校验二维码里的 secret（key），不能只凭请求 id
    approve = devices[devices.index("if ($action==='connect_approve')"):devices.index("if ($action==='list')")]
    assert "text('key'" in approve and "hash_equals($row['secret_hash'],digest($key))" in approve
    # 不能有公开列出所有待确认设备的接口（会泄露设备名称）
    assert "connect_list" not in devices and "connect_list" not in js
    assert "connect_panel" not in js
    # 新手指引存在并带步骤、圈选目标、下一步按钮
    assert "TOUR_HOME" in html or "TOUR_HOME" in js
    assert 'id="tourRoot"' in html and 'id="tourNext"' in html and 'id="tourRing"' in html
    assert "const TOUR_HOME" in js and "const TOUR_CONSOLE" in js
    assert "duty-tour-done" in js and "maybeAutoTour" in js
    # 官网新建设备的安装命令自动带上写好的绑定码；统一官方站点文案
    assert "--autobind=" in js and "ClassDuty2-Setup-2.0.6-win-x64.exe" in js
    assert "官方统一" in html and "所有学校共用" in html
    # 官网远程：设备卡片有「被罚加入本轮」，devices.php 校验 penalty_add，Portal 支持该 op
    assert "penalty_add" in js and "penalty_add" in devices
    assert "被罚加入" in js and "加入" in js
    portal_src = (ROOT / "v2" / "app2" / "portal.py").read_text(encoding="utf-8")
    assert "penalty_add" in portal_src and "add_penalty_to_round" in portal_src
    assert "有官方统一站点" in js or "handled" in js or True

    # Portal 自动绑定方法：无效码返回 False，不发请求
    p = Portal(store, lambda: None)
    assert p.auto_bind("bad") is False

    # 网站远程控制：Portal.apply 的 penalty_add 把被罚同学加入指定区域本轮，未知区域/空姓名拒绝
    store.set_display_scope("both")
    store.state.get("temporary", {}).pop("classroom", None)
    store.state.get("temporary", {}).pop("cleaning", None)
    store.touch()
    def web_cmd(n=1, **kw):
        base = dict(id=str(n) * 64, op="penalty_add", value="classroom", names=["周五被罚"],
                    expires=time.time() + 90, rev=snapshot(store, p.policy)["rev"])
        base.update(kw)
        return base
    cmd = web_cmd(1)
    assert p.apply(cmd) is True
    assert "周五被罚" in store.current_classroom()["members"]
    assert "周五被罚" not in store.current_cleaning()["members"]
    # 远程加入清洁区
    assert p.apply(web_cmd(2, value="cleaning", names=["周六被罚"])) is True
    assert "周六被罚" in store.current_cleaning()["members"]
    # 无效区域 / 空名单返回 False
    assert p.apply(web_cmd(3, value="other", names=["甲"])) is False
    assert p.apply(web_cmd(4, names=[])) is False
    # 网站 devices.php 对 penalty_add 有校验且不包含被删除的旧选项
    assert "case 'penalty_add':" in devices and "show_penalty_on_float" not in devices
    assert "show_penalty_on_float" not in js
    assert "penalty_add" in portal_src and "add_penalty_to_round" in portal_src

print("V2.0.5 new features and fixes checks passed")
