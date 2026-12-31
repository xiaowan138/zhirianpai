# -*- coding: utf-8 -*-
"""V2 数据层自测：姓名解析 / 换组 / 双组 / 密码 / 导入导出 / v1 迁移

运行：python v2/tests2/test_core.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app2 import theme  # noqa: E402
from app2.data import (Store, default_state, elapsed_text,  # noqa: E402
                       members_text, split_members, v1_settings_map)

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name} {extra}")
        FAILED.append(name)


def tmp_store() -> Store:
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.remove(path)
    st = Store(path)
    st.state = default_state()
    st.save()
    return st


print("== 姓名解析 ==")
check("顿号分隔", split_members("张三、李四、王五") == ["张三", "李四", "王五"])
check("逗号+空格混合", split_members("张三, 李四 ，王五") == ["张三", "李四", "王五"])
check("换行与分号", split_members("张三\n李四；王五") == ["张三", "李四", "王五"])
check("竖线分隔", split_members("张三｜李四") == ["张三", "李四"])
check("空串", split_members("") == [])
check("回写成员", members_text(["甲", "乙"]) == "甲、乙")

print("== 时长文本 ==")
now = dt.datetime.now()
check("刚刚", elapsed_text((now - dt.timedelta(seconds=20)).isoformat(timespec="seconds")) == "刚刚")
check("分钟", "分钟" in elapsed_text((now - dt.timedelta(minutes=8)).isoformat(timespec="seconds")))
check("小时", "小时" in elapsed_text((now - dt.timedelta(hours=3, minutes=5)).isoformat(timespec="seconds")))
check("天", "天" in elapsed_text((now - dt.timedelta(days=33, hours=7)).isoformat(timespec="seconds")))
check("空值", elapsed_text("") == "尚未换组")

print("== 换组 ==")
st = tmp_store()
first = st.current_classroom()["id"]
check("初始指向第1组", st.current_classroom()["name"] == "第1组")
st._advance_lock = 0.0
ok = st.advance("both")
check("换组成功", ok)
check("到达第2组", st.current_classroom()["name"] == "第2组", st.current_classroom()["name"])
check("记录了时间", bool(st.state["last_switch"]))
check("产生一条记录", len(st.history) == 1, len(st.history))
st._advance_lock = 0.0
st.advance("both")
check("换到第3组", st.current_classroom()["name"] == "第3组")
st._advance_lock = 0.0
st.advance("both")
check("换到第1组", st.current_classroom()["name"] == "第1组")

print("== 防连点 ==")
st = tmp_store()
st._advance_lock = 0.0
st.advance("both")
name_after_first = st.current_classroom()["name"]
r2 = st.advance("both")
check("连点被拦截", r2 is False)
check("组没变", st.current_classroom()["name"] == name_after_first)

print("== 关闭清洁区 ==")
st = tmp_store()
st.set_setting("show_cleaning", False)
st._advance_lock = 0.0
q_before = st.state["current"]["cleaning"]
st.advance("both")
check("清洁区不跟着换", st.state["current"]["cleaning"] == q_before)

print("== 双组 ==")
st = tmp_store()
duo = st.dual_groups()
check("双组返回 2 个", len(duo) == 2, len(duo))
check("双组第一个是当前组", duo[0]["name"] == "第1组" and duo[1]["name"] == "第2组",
      [g["name"] for g in duo])
st.set_current("classroom", st.state["groups"][-1]["id"])
duo = st.dual_groups()
check("最后一组的下一个是第1组", duo[1]["name"] == "第1组", [g["name"] for g in duo])

print("== 分开名单模式 ==")
st = tmp_store()
st.set_group_mode("separate")
check("切到分开模式", st.settings["group_mode"] == "separate")
check("清洁区有独立的名单", st.groups_for("cleaning") is st.state["q_groups"])
st.state["q_groups"] = [{"id": "q1", "name": "清洁A", "members": "甲、乙"}]
st.add_group("cleaning_separate", "清洁B", "丙、丁")
check("清洁区新增成功", len(st.state["q_groups"]) == 2, len(st.state["q_groups"]))
check("教室名单没受影响", len(st.state["groups"]) == 3, len(st.state["groups"]))

print("== 批量导入 ==")
st = tmp_store()
n = st.bulk_import_members("张三\n李四\n王五\n赵六\n钱七", per_group=0)
check("按人生成 5 组", n == 5, n)
check("成员正确", st.state["groups"][-1]["members"] == "钱七", st.state["groups"][-1]["members"])
st2 = tmp_store()
n2 = st2.bulk_import_members("张三、李四、王五、赵六、钱七、孙八", per_group=3)
check("按人数生成 2 组", n2 == 2, n2)
check("首组 3 人", len(split_members(st2.state["groups"][-2]["members"])) == 3)

print("== 密码 ==")
st = tmp_store()
check("默认不启用", not st.security_enabled)
st.set_secret("1234")
check("启用后生效", st.security_enabled)
check("正确密码通过", st.verify("1234"))
check("错误密码拒绝", not st.verify("12345"))
st.set_secret("13579", gesture=True)
check("手势标记写入", st.security["gesture"] == "1")
check("新手势可通过", st.verify("13579"))
check("旧密码失效", not st.verify("1234"))
st.clear_secret()
check("清除后关闭", not st.security_enabled)
check("清除后无 hash", st.security["hash"] == "")

print("== 导出导入 ==")
st = tmp_store()
st.set_secret("abcd")
st.settings.update(ai_key="test-only", layout="dual", anim_switch=False)
out = os.path.join(tempfile.gettempdir(), "dutycfg_test.dutycfg")
ok, msg = st.export_to(out)
check("导出成功", ok, msg)
with open(out, encoding="utf-8") as f:
    payload = json.load(f)
check("导出不含密码", "security" not in payload)
check("导出不含 API Key", "ai_key" not in payload["settings"])
check("导出不含历史", "history" not in payload)
check("带 kind 标记", payload.get("kind") == "duty-config")
st2 = tmp_store()
ok2, msg2 = st2.import_from(out)
check("导入成功", ok2, msg2)
check("导入后密码关闭", not st2.security_enabled)
check("恢复 V2 布局和动画", st2.settings["layout"] == "dual" and not st2.settings["anim_switch"])
check("导入后小组数量一致", len(st2.state["groups"]) == len(st.state["groups"]))
os.remove(out)

print("== v1 兼容 ==")
v1 = {"version": 7, "groups": [{"id": "x1", "name": "第一组", "members": "甲、乙"}],
      "q_groups": [], "current": {"classroom": "x1", "cleaning": "x1"},
      "areas": [{"id": "a1", "name": "走廊"}],
      "settings": {"opacity": 0.8, "show_cleaning": False}}
fd, p1 = tempfile.mkstemp(suffix=".json")
os.close(fd)
with open(p1, "w", encoding="utf-8") as f:
    json.dump(v1, f, ensure_ascii=False)
st3 = Store(p1)
check("v1 数据可读", len(st3.state["groups"]) == 1, st3.state["groups"])
check("v1 不透明度映射", abs(st3.settings["opacity"] - 0.8) < 1e-6, st3.settings["opacity"])
check("v1 清洁区开关映射", st3.settings["show_cleaning"] is False)
check("v1 区域名迁移", st3.state["areas"][0]["name"] == "走廊")
os.remove(p1)
check("v1 设置映射函数", v1_settings_map({"always_on_top": True})["always_on_top"] is True)

print("== 内置外观 ==")
check("13 套外观齐全（含新增云白管理台）", len(theme.SKINS) == 13 and set(theme.SKIN_ORDER) == set(theme.SKINS))
for key in theme.SKIN_ORDER:
    s = theme.get(key)
    check(f"皮肤 {key} 有名称", bool(s.name))
check("默认皮肤存在且为旧版雾面玻璃", theme.get(theme.DEFAULT_SKIN).key == theme.DEFAULT_SKIN and theme.DEFAULT_SKIN == "glass" and theme.get("glass").kind == "glass")

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    raise SystemExit(1)
print("数据层测试全部通过 ✓")
