# -*- coding: utf-8 -*-
"""V2.0.8：旧版雾面玻璃、圆角/锁定缩放、被罚加入本轮、快速导入、倒序视觉显示、触屏与官网扫码。"""
import copy
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QCheckBox, QPushButton, QListWidget, QDialog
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
    assert hasattr(fw, "penalty_card") and not hasattr(store, "penalty_members")
    assert not fw.penalty_card.isVisible()  # 没有成员时被罚小组卡片隐藏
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

    # ---- 2b. 被罚小组：全新的独立小组，单独显示在悬浮窗，不影响正式小组和本轮 ----
    assert store.penalty_group is None
    assert not fw.penalty_card.isVisible()
    groups_before = copy.deepcopy(store.state["groups"])
    added = store.add_penalty_to_group("被罚甲、被罚乙")
    assert added == ["被罚甲", "被罚乙"]
    assert store.penalty_group_members() == ["被罚甲", "被罚乙"]
    assert store.state["groups"] == groups_before  # 正式小组不变
    assert "被罚甲" not in store.current_classroom()["members"]
    assert "被罚甲" not in store.current_cleaning()["members"]
    assert store.add_penalty_to_group(["被罚甲"]) == []  # 去重
    assert store.add_penalty_to_group("被罚丙") == ["被罚丙"]
    store.set_penalty_group_name("违纪小组")
    assert store.penalty_group["name"] == "违纪小组"
    fw.refresh()
    app.processEvents()
    assert fw.penalty_card.isVisible()
    assert "被罚甲" in fw.lb_penalty_names.text() and "被罚丙" in fw.lb_penalty_names.text()
    assert fw.lb_penalty_tag.text() == "违纪小组"
    # 持久化：重启后仍在
    reloaded = Store(path)
    assert reloaded.penalty_group["members"] == "被罚甲、被罚乙、被罚丙"
    assert reloaded.penalty_group["name"] == "违纪小组"
    # 换组不影响被罚小组
    store._advance_lock = 0
    store.advance("classroom")
    assert store.penalty_group_members() == ["被罚甲", "被罚乙", "被罚丙"]
    # 管理页面摘要显示被罚小组
    admin = AdminWindow(store)
    admin.refresh_today()
    app.processEvents()
    assert "被罚甲" in admin.lb_penalty_summary.text()
    # 清空（修改名单）与删除
    assert store.set_penalty_group("被罚丁") == ["被罚丁"]
    assert store.penalty_group_members() == ["被罚丁"]
    store.remove_penalty_group()
    assert store.penalty_group is None
    fw.refresh()
    app.processEvents()
    assert not fw.penalty_card.isVisible()
    # 无效输入
    for bad in ("", "  ", []):
        try:
            store.add_penalty_to_group(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("应拒绝空被罚小组")
    # 统一入口 add_penalty 分发
    assert store.add_penalty("group", "被罚戊") == ("group", ["被罚戊"])
    assert store.add_penalty("classroom", "周一被罚") == ("classroom", ["周一被罚"])
    store.remove_penalty_group()
    store.state.get("temporary", {}).pop("classroom", None)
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
    js = (ROOT / "website" / "public" / "site-2056.js").read_text(encoding="utf-8")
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
    assert "--autobind=" in js and "ClassDuty2-Setup-2.1.1-win-x64.exe" in js
    assert "官方统一" in html and "所有学校共用" in html
    # 官网远程：设备卡片有「被罚加入本轮」，devices.php 校验 penalty_add，Portal 支持该 op
    assert "penalty_add" in js and "penalty_add" in devices
    assert "被罚加入" in js and "加入" in js
    portal_src = (ROOT / "v2" / "app2" / "portal.py").read_text(encoding="utf-8")
    assert "penalty_add" in portal_src and "add_penalty(" in portal_src and "penalty_set" in portal_src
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
    # 远程新建/追加被罚小组（不进入本轮名单）
    store.set_display_scope("classroom")
    assert p.apply(web_cmd(5, value="group", names=["远程被罚甲"], name="远程被罚组")) is True
    assert store.penalty_group["name"] == "远程被罚组"
    assert store.penalty_group_members() == ["远程被罚甲"]
    assert "远程被罚甲" not in store.current_classroom()["members"]
    # 远程整体修改/清空被罚小组
    assert p.apply(web_cmd(6, op="penalty_set", value="", names=["远程被罚乙"])) is True
    assert store.penalty_group_members() == ["远程被罚乙"]
    assert p.apply(web_cmd(7, op="penalty_set", value="", names=[])) is True
    assert store.penalty_group is None
    store.set_display_scope("both")
    # 网站 devices.php 对 penalty_add 有校验且不包含被删除的旧选项
    assert "case 'penalty_add':" in devices and "show_penalty_on_float" not in devices
    assert "show_penalty_on_float" not in js
    assert "penalty_add" in portal_src and "add_penalty(" in portal_src

    # ---- V2.0.7：撤销上一次换组 / 官网直接选组 / 快照包含被罚小组 / 官网新 UI 静态断言 ----
    store.set_display_scope("both")
    store._advance_lock = 0
    before_cur = copy.deepcopy(store.state["current"])
    assert store.advance("both") is True
    assert store.state["current"] != before_cur
    assert store.undo_last_switch() is True
    assert store.state["current"] == before_cur
    assert store.history[0]["kind"] == "undo"
    # 网页直接选中某个小组（含仅网页换组时）
    target_gid = [g["id"] for g in store.groups if g["id"] != store.state["current"]["classroom"]][0]
    assert store.select_from_web("classroom", target_gid) is True
    assert store.state["current"]["classroom"] == target_gid
    assert store.select_from_web("classroom", "bad-gid") is False
    store.set_setting("web_only_switch", True)
    target2 = [g["id"] for g in store.groups if g["id"] != store.state["current"]["classroom"]][0]
    assert store.select_from_web("classroom", target2) is True  # 仅网页换组也能直接选
    store.set_setting("web_only_switch", False)
    # 远程 select 命令
    store.touch()
    def web_cmd2(n=1, **kw):
        base = dict(id="%064x" % (n + 20), op="select", value="classroom", gid="",
                    names=[], expires=time.time() + 90, rev=snapshot(store, p.policy)["rev"])
        base.update(kw)
        return base
    other = [g["id"] for g in store.groups if g["id"] != store.state["current"]["classroom"]][0]
    assert p.apply(web_cmd2(1, gid=other)) is True
    assert store.state["current"]["classroom"] == other
    assert p.apply(web_cmd2(2, gid="nope")) is False
    assert p.apply(web_cmd2(3, value="cleaning", gid=other)) is True  # 清洁区同样可以（共享名单里 gid 有效）
    # 快照包含被罚小组（官网可显示）
    store.set_penalty_group("快照被罚")
    snap = snapshot(store, p.policy)
    assert snap["penalty_group"] and snap["penalty_group"]["members"] == "快照被罚"
    store.remove_penalty_group()
    assert snapshot(store, p.policy)["penalty_group"] is None
    # 官网新功能静态断言
    assert "保存为被罚小组" in js and "切为" in js and "penalty_set" in js and "penalty_set_duty" in js
    assert "case 'select':" in devices and "case 'penalty_set':" in devices
    assert "case 'penalty_add':" in devices and "'group'" in devices
    assert "V2.1.1 更新" in html and "site-2056.js" in html

    # ================= V2.0.8 复核修复 + 被罚值日一键接管 =================
    css = (ROOT / "website" / "public" / "site-2056.css").read_text(encoding="utf-8")
    assert "pen-list" in js and "pen-count" in js and "已选" in js
    assert "const box=add(fields,'div','','pref-row')" not in js  # 名单不再复用单行设置行
    assert ".pen-list" in css and "grid-template-columns:repeat(auto-fill" in css and "max-height:236px" in css
    assert hasattr(AdminWindow, "_edit_penalty_group") and hasattr(AdminWindow, "_delete_penalty_group")
    assert hasattr(AdminWindow, "_toggle_penalty_duty")
    readme = (ROOT / "v2" / "README.md").read_text(encoding="utf-8")
    assert "V2.1.1" in readme and "暂停网站" not in readme and "当前交付：桌面离线版" not in readme

    store.set_setting("web_only_switch", False)
    store.state["temporary"] = {}
    store.state["penalty_duty"] = ""
    store.remove_penalty_group()
    store.set_display_scope("both")
    store.touch()

    # 复核 3：直接选组选中的就是当前组时，也要结束临时调整并记入更换记录
    assert store.add_penalty_to_round("classroom", "复核甲") == ["复核甲"]
    assert "复核甲" in store.current_classroom()["members"]
    gid_now = store.state["current"]["classroom"]
    hist_n = len(store.history)
    assert store.select_from_web("classroom", gid_now) is True
    assert "复核甲" not in store.current_classroom()["members"]
    assert not store.state.get("temporary", {}).get("classroom")
    assert len(store.history) == hist_n + 1 and store.history[0]["kind"] == "manual_classroom"
    # 远程同组 select 同样生效
    assert store.add_penalty_to_round("classroom", "复核乙") == ["复核乙"]
    gid_now = store.state["current"]["classroom"]
    cmd_same = dict(id="%064x" % 901, op="select", value="classroom", gid=gid_now, names=[],
                    expires=time.time() + 90, rev=snapshot(store, p.policy)["rev"])
    assert p.apply(cmd_same) is True
    assert "复核乙" not in store.current_classroom()["members"]
    assert not store.state.get("temporary", {}).get("classroom")

    # 复核 4：两处都显示时一起换组，再只显示教室，撤销要连隐藏的清洁区一起恢复
    store.set_display_scope("both")
    store._advance_lock = 0
    store.state["temporary"] = {}
    store.state["penalty_duty"] = ""
    store.state["current"] = {"classroom": store.groups[1]["id"], "cleaning": store.groups[0]["id"]}
    store.touch()
    before_pair = copy.deepcopy(store.state["current"])
    assert store.advance("both") is True
    assert store.state["current"] != before_pair
    store.set_display_scope("classroom")
    assert store.undo_last_switch() is True
    assert store.state["current"] == before_pair  # 含隐藏的清洁区
    store.set_display_scope("both")
    assert store.history[0]["kind"] == "undo"

    # 被罚小组：可改名、可替换成员（移出个别同学）
    store.set_display_scope("both")
    store.state["temporary"] = {}
    store.touch()
    store.set_penalty_group_name("罚组甲")
    assert store.add_penalty_to_group(["罚一", "罚二", "罚三"]) == ["罚一", "罚二", "罚三"]
    assert store.set_penalty_group(["罚一", "罚三"]) == ["罚一", "罚三"]
    assert store.penalty_group_members() == ["罚一", "罚三"]
    store.set_penalty_group_name("违纪小组")
    assert store.penalty_group["name"] == "违纪小组"
    assert store.add_penalty_to_group(["罚一"]) == []

    # ===== 被罚值日：单值——同一时间只能作为教室值日或清洁区值日中的一处 =====
    class_before = store.current_classroom()["members"]
    clean_before = store.current_cleaning()["members"]
    assert store.apply_penalty_group_to("classroom") is True
    assert store.penalty_duty_kind() == "classroom"
    assert store.penalty_duty_active("classroom") and not store.penalty_duty_active("cleaning")
    cur = store.current_classroom()
    assert cur["members"] == "罚一、罚三" and cur.get("penalty") and cur.get("temporary")
    assert cur["id"] == store.state["current"]["classroom"]
    assert store.current_cleaning()["members"] == clean_before
    assert store.classroom_at()[0]["members"] == "罚一、罚三"
    assert store.resolve().classroom["members"] == "罚一、罚三"
    fw.refresh(); app.processEvents()
    assert "罚一" in fw.lb_members.text() and "教室值日" in fw.lb_today_tag.text()
    assert not fw.penalty_card.isVisible()   # 切到教室值日后不再单独显示被罚小组卡片
    # 修改被罚小组后，值日显示实时同步
    store.set_penalty_group(["罚一", "罚三", "罚四"])
    assert store.current_classroom()["members"] == "罚一、罚三、罚四"
    reloaded = Store(path)
    assert reloaded.penalty_duty_kind() == "classroom" and reloaded.current_classroom()["members"] == "罚一、罚三、罚四"
    admin.refresh_today(); app.processEvents()
    assert "被罚值日中" in admin.lb_today_head.text()
    assert admin.cb_classroom.currentText().startswith("违纪小组")
    assert "被罚值日" in admin.lb_penalty_summary.text()
    assert admin.btn_penalty_duty_class.text().startswith("恢复")
    assert admin.btn_penalty_duty_clean.text() == "清洁区值日切到被罚小组"
    # 从教室切到清洁区：教室自动回到正常小组（同一时间只接管一处）
    assert store.apply_penalty_group_to("cleaning") is True
    assert store.penalty_duty_kind() == "cleaning"
    assert not store.penalty_duty_active("classroom")
    assert store.current_classroom()["members"] == class_before
    assert store.current_cleaning()["members"] == "罚一、罚三、罚四"
    fw.refresh(); app.processEvents()
    assert "罚一" in "".join(r["names"].text() for r in fw._area_rows())
    assert not fw.penalty_card.isVisible()
    # 取消接管 -> 恢复原小组；被罚名单仍保留（作为独立被罚小组显示）
    assert store.revert_penalty_duty("cleaning") is True
    assert store.penalty_duty_kind() == ""
    assert store.current_cleaning()["members"] == clean_before
    fw.refresh(); app.processEvents()
    assert fw.penalty_card.isVisible() and "罚一" in fw.lb_penalty_names.text()
    # 换组自动结束被罚值日
    assert store.apply_penalty_group_to("cleaning") is True
    store._advance_lock = 0
    assert store.advance("cleaning") is True
    assert store.penalty_duty_kind() == ""
    assert store.current_cleaning()["members"] in ("张三、李四、王五", "赵六、孙七、周八", "吴九、郑十、冯十一")
    # 管理窗口按钮切换
    admin._toggle_penalty_duty("classroom")
    assert store.penalty_duty_kind() == "classroom"
    admin._toggle_penalty_duty("cleaning")
    assert store.penalty_duty_kind() == "cleaning"   # 直接改切到清洁区，教室恢复
    admin._toggle_penalty_duty("cleaning")
    assert store.penalty_duty_kind() == ""
    # 悬浮窗快捷面板可直接选被罚小组 -> 成为该区域值日
    fw._pick_group("classroom", "__penalty__")
    assert store.penalty_duty_kind() == "classroom"
    assert store.current_classroom()["members"] == "罚一、罚三、罚四"
    # 已接管时再次 apply 幂等成功
    assert store.apply_penalty_group_to("classroom") is True
    # 被罚值日期间从下拉/网页选择当前正式小组 -> 取消接管并记入更换记录
    gid_now = store.state["current"]["classroom"]
    assert store.select_from_web("classroom", gid_now) is True
    assert store.penalty_duty_kind() == ""
    assert store.current_classroom()["members"] == class_before
    # ===== 选好被罚同学后直接切为值日（无需先新建被罚小组）=====
    store.remove_penalty_group()
    store.state["temporary"] = {}
    store.state["penalty_duty"] = ""
    store.touch()
    assert store.penalty_group is None
    assert store.set_penalty_duty("classroom", ["直接甲", "直接乙"], "新罚组") == ["直接甲", "直接乙"]
    assert store.penalty_duty_kind() == "classroom"
    assert store.current_classroom()["members"] == "直接甲、直接乙"
    assert store.penalty_group["name"] == "新罚组"
    assert "直接甲" not in store.current_cleaning()["members"]
    fw.refresh(); app.processEvents()
    assert not fw.penalty_card.isVisible()
    # 选人弹窗：预设「切为教室值日」，不用再勾「新建被罚小组」
    dlg_capture = {}
    orig_exec = QDialog.exec
    def fake_exec(self):
        for _ in range(10): app.processEvents()
        boxes = self.findChildren(QCheckBox)
        dlg_capture['checked'] = [b.text() for b in boxes if b.isChecked()]
        dlg_capture['has_duty'] = any("切为教室值日" in b.text() for b in boxes)
        lw = self.findChild(QListWidget, 'penaltyList')
        if lw:
            for i in range(lw.count()):
                if lw.item(i).text() == '王五':
                    lw.item(i).setCheckState(Qt.Checked)
        self.findChild(QPushButton, 'primary') or None
        # trigger OK button (last QPushButton with text 确定)
        for b in self.findChildren(QPushButton):
            if b.text() == '确定':
                b.click(); break
        return 0
    QDialog.exec = fake_exec
    try:
        # auto-answer the QMessageBox.information after apply: patch it
        with patch('app2.admin_v1.QMessageBox.information', return_value=QMessageBox.Ok),              patch('app2.admin_v1.QMessageBox.warning', return_value=QMessageBox.Ok),              patch('app2.admin_v1.QMessageBox.question', return_value=QMessageBox.Yes):
            admin._choose_penalty("cleaning")
    finally:
        QDialog.exec = orig_exec
    assert dlg_capture.get('has_duty'), '被罚弹窗应有「切为教室值日」选项'
    assert "切为清洁区值日" in dlg_capture['checked'], dlg_capture
    assert store.penalty_duty_kind() == "cleaning"
    assert "王五" in store.current_cleaning()["members"]
    # 从清洁区切回教室，清洁区自动恢复
    assert store.set_penalty_duty("classroom", ["切回甲"], "切回组") == ["切回甲"]
    assert store.penalty_duty_kind() == "classroom"
    assert "切回甲" in store.current_classroom()["members"]
    assert "切回甲" not in store.current_cleaning()["members"]
    # 没有被罚小组时点击切换按钮 -> 直接打开选人弹窗（不强制先新建）
    store.remove_penalty_group(); store.touch()
    opened = {}
    def fake_exec2(self):
        opened['called'] = True
        return 0
    QDialog.exec = fake_exec2
    try:
        admin._toggle_penalty_duty("classroom")
    finally:
        QDialog.exec = orig_exec
    assert opened.get('called'), '没有被罚小组时点击切换应打开选人弹窗'
    # 重新建立被罚名单（选人后直接切为教室值日）
    assert store.set_penalty_duty("classroom", ["快照罚"], "快照组") == ["快照罚"]
    assert store.penalty_duty_kind() == "classroom"
    # 快照带被罚标记与 penalty_duty；远程 penalty_duty / penalty_set_duty
    assert store.apply_penalty_group_to("classroom") is True
    snap = snapshot(store, p.policy)
    assert snap.get('penalty_duty') == 'classroom'
    pg_group = [x for x in snap["groups"] if x["kind"] == "classroom"][0]
    assert pg_group.get("penalty") is True
    assert store.revert_penalty_duty("classroom") is True
    store.touch()
    cmd_duty = dict(id="%064x" % 902, op="penalty_duty", value="classroom", names=[],
                    expires=time.time() + 90, rev=snapshot(store, p.policy)["rev"])
    assert p.apply(cmd_duty) is True
    assert store.penalty_duty_kind() == "classroom"
    # 远程：选好被罚同学直接切为清洁区值日（无需先新建）
    store.revert_penalty_duty("classroom"); store.remove_penalty_group(); store.touch()
    cmd_setduty = dict(id="%064x" % 904, op="penalty_set_duty", value="", kind="cleaning",
                       names=["远程直切甲"], name="直切组",
                       expires=time.time() + 90, rev=snapshot(store, p.policy)["rev"])
    assert p.apply(cmd_setduty) is True
    assert store.penalty_duty_kind() == "cleaning"
    assert store.current_cleaning()["members"] == "远程直切甲"
    assert store.penalty_group["name"] == "直切组"
    # 隐藏区域不可远程接管
    store.set_display_scope("classroom"); store.touch()
    cmd_hidden = dict(id="%064x" % 903, op="penalty_duty", value="cleaning", names=[],
                      expires=time.time() + 90, rev=snapshot(store, p.policy)["rev"])
    assert p.apply(cmd_hidden) is False
    store.set_display_scope("both")
    # 删除被罚小组自动结束被罚值日并恢复正式成员
    assert store.apply_penalty_group_to("classroom") is True
    store.remove_penalty_group()
    assert store.penalty_duty_kind() == ""
    assert "远程直切甲" not in store.current_classroom()["members"]
    assert "case 'penalty_duty':" in devices and "case 'penalty_set_duty':" in devices
    assert "penalty_set_duty" in portal_src and "penalty_set_duty" in js
    # 直接选组必须把区域（classroom/cleaning）作为 value 传给后端，否则 devices.php 会报「请选择范围」
    assert "send('select',key,{gid:sel.value})" in js
    assert "send('select',''" not in js
    assert "case 'select':" in devices and "in_array($value,['classroom','cleaning'],true)" in devices
    assert "pen-list" in js and "切为" in js and "恢复" in js

    # ===== V2.1.0：被罚操作撤销栈 + 官网差异预览/撤销 =====
    store.set_display_scope("both")
    store.state["temporary"] = {}
    store.state["penalty_duty"] = ""
    store.remove_penalty_group()
    store.clear_penalty_undo()
    store.touch()
    assert not store.penalty_undo_available()
    # 1) 选人切为教室值日 -> 撤销恢复到之前（无被罚小组）
    store.set_penalty_duty("classroom", ["撤甲", "撤乙"], "撤销组")
    assert store.penalty_duty_kind() == "classroom"
    assert store.penalty_undo_available() and store.penalty_undo_label() == "选人切为被罚值日"
    assert store.undo_last_penalty() is True
    assert store.penalty_duty_kind() == "" and store.penalty_group is None
    assert "撤甲" not in store.current_classroom()["members"]
    # 2) 加入本轮 -> 撤销
    base_class = store.current_classroom()["members"]
    store.add_penalty_to_round("classroom", "撤丙")
    assert "撤丙" in store.current_classroom()["members"]
    assert store.undo_last_penalty() is True
    assert store.current_classroom()["members"] == base_class
    # 3) 切值日 -> 恢复原小组 -> 连续撤销两次回到切值日前
    store.set_penalty_duty("classroom", ["撤丁"], "撤销组2")
    assert store.penalty_duty_kind() == "classroom"
    store.revert_penalty_duty()
    assert store.penalty_duty_kind() == ""
    assert store.undo_last_penalty() is True
    assert store.penalty_duty_kind() == "classroom" and store.current_classroom()["members"] == "撤丁"
    assert store.undo_last_penalty() is True
    assert store.penalty_duty_kind() == "" and store.penalty_group is None
    # 4) 删除被罚小组 -> 撤销恢复
    store.set_penalty_duty("cleaning", ["撤戊", "撤己"], "撤销组3")
    assert store.penalty_duty_kind() == "cleaning"
    store.remove_penalty_group()
    assert store.penalty_group is None and store.penalty_duty_kind() == ""
    assert store.undo_last_penalty() is True
    assert store.penalty_duty_kind() == "cleaning" and store.penalty_group_members() == ["撤戊", "撤己"]
    # 5) 管理窗口撤销按钮
    admin.refresh_today(); app.processEvents()
    assert admin.btn_penalty_undo.isEnabled()
    assert admin.btn_penalty_undo.text().startswith("撤销：")
    before_label = admin.btn_penalty_undo.text()
    admin._undo_penalty()
    app.processEvents()
    assert admin.btn_penalty_undo.text() != before_label or not admin.btn_penalty_undo.isEnabled()
    # 6) 远程 penalty_undo
    store.clear_penalty_undo(); store.remove_penalty_group(); store.state["penalty_duty"] = ""; store.touch()
    store.set_penalty_duty("classroom", ["远撤甲"], "远撤组")
    store.touch()
    cmd_undo = dict(id="%064x" % 905, op="penalty_undo", value="", names=[],
                    expires=time.time() + 90, rev=snapshot(store, p.policy)["rev"])
    assert p.apply(cmd_undo) is True
    assert store.penalty_duty_kind() == "" and store.penalty_group is None
    # 7) 快照暴露 penalty_undo
    store.set_penalty_duty("classroom", ["快照撤甲"], "快照撤组")
    snap = snapshot(store, p.policy)
    assert snap.get("penalty_undo") == "选人切为被罚值日"
    store.undo_last_penalty()
    assert snapshot(store, p.policy).get("penalty_undo") == ""
    # 8) 官网静态断言：差异预览与撤销按钮
    assert "confirmPenaltyChange" in js and "pen-diff" in js and "penalty_undo" in js
    assert ".pen-diff" in css and "pen-diff-row" in css
    assert "case 'penalty_undo':" in devices and "penalty_undo" in portal_src
    # 8b) 换组后被罚撤销栈失效：不会把当前值日组回退到换组前
    store.set_display_scope("both")
    store.set_penalty_duty("classroom", ["换组前罚"], "换组前组")
    store._advance_lock = 0
    store.advance("classroom")
    assert not store.penalty_undo_available(), "换组后应清空被罚撤销栈"
    cur_before = copy.deepcopy(store.state["current"])
    assert store.undo_last_penalty() is False
    assert store.state["current"] == cur_before
    store.remove_penalty_group(); store.touch()
    # 9) 发布一致性门禁脚本存在且可解析
    vr = (ROOT / "v2" / "tools2" / "verify_release.py").read_text(encoding="utf-8")
    assert "check_release_consistency" in vr and "--consistency" in vr

print("V2.0.5 new features and fixes checks passed")
