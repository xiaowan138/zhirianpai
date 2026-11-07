# -*- coding: utf-8 -*-
"""核心逻辑自测（手动值日板 + 旧数据迁移，不依赖 GUI）"""
import datetime as dt
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.data import Store, default_state, elapsed_since, today_iso  # noqa: E402

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name} {extra}")
        FAILED.append(name)


def new_store():
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.unlink(path)
    st = Store(path)
    st.state = default_state()
    st.state["groups"] = [{"id": f"g{i}", "name": f"第{i+1}组", "members": f"成员{i+1}A、成员{i+1}B"}
                          for i in range(6)]
    st.state["areas"] = [{"id": "a0", "name": "卫生区"}]
    st.state["current"] = {"classroom": "g0", "cleaning": "g5"}
    st.state["last_switch"] = "2026-03-02T08:00:00"
    return st, path


def names(plan):
    return plan.classroom["name"] if plan.classroom else None, \
        plan.areas[0][1]["name"] if plan.areas and plan.areas[0][1] else None


print("== 1. 当前值日 ==")
st, path = new_store()
p = st.resolve()
check("初始教室=第1组", names(p)[0] == "第1组", names(p))
check("初始清洁区=第6组", names(p)[1] == "第6组", names(p))
check("日期是今天", p.date == today_iso(), p.date)

print("== 2. 换下一组 ==")
st.advance()
check("教室前进一组=第2组", st.resolve().classroom["name"] == "第2组",
      st.resolve().classroom["name"])
check("清洁区倒序后退=第5组", names(st.resolve())[1] == "第5组", names(st.resolve()))
check("换组后 last_switch 更新", st.state["last_switch"] != "2026-03-02T08:00:00",
      st.state["last_switch"])
for _ in range(5):
    st.advance(guard=False)
check("教室循环回到第1组", st.resolve().classroom["name"] == "第1组",
      st.resolve().classroom["name"])
check("清洁区镜像位置正确", names(st.resolve())[1] == "第6组", names(st.resolve()))

print("== 3. 防连点：同一瞬间只换一步 ==")
st, _ = new_store()
r1 = st.advance()
first = st.resolve().classroom["id"]
r2 = st.advance()
check("第一次换组成功", r1 is True and r2 is False, (r1, r2))
check("重复请求没有继续换组", st.resolve().classroom["id"] == first,
      st.resolve().classroom["name"])
st.advance(guard=False)
check("强制换组可用于测试", st.resolve().classroom["name"] == "第3组",
      st.resolve().classroom["name"])

print("== 3b. 只换单项 ==")
st, _ = new_store()
st.advance(kind="classroom", guard=False)
check("只换教室：教室前进", st.resolve().classroom["name"] == "第2组",
      st.resolve().classroom["name"])
check("只换教室：清洁区不动", names(st.resolve())[1] == "第6组", names(st.resolve()))
st.advance(kind="cleaning", guard=False)
check("只换清洁区：教室不动", st.resolve().classroom["name"] == "第2组",
      st.resolve().classroom["name"])
check("只换清洁区：清洁区后退", names(st.resolve())[1] == "第5组", names(st.resolve()))

st2, _ = new_store()
r1 = st2.advance(kind="classroom")
r2 = st2.advance(kind="classroom")
r3 = st2.advance(kind="cleaning")
check("单项换组也防连点", r1 is True and r2 is False and r3 is True, (r1, r2, r3))

print("== 4. 手动指定当前小组 ==")
st.set_current_classroom("g3")
check("手动改教室=第4组", st.resolve().classroom["name"] == "第4组",
      st.resolve().classroom["name"])
st.set_current_cleaning("g1")
check("手动改清洁区=第2组", names(st.resolve())[1] == "第2组", names(st.resolve()))
check("手动修改也更新时间", st.state["last_switch"] != "2026-03-02T08:00:00")
st.advance(guard=False)
check("从手动值继续换组：教室=第5组", st.resolve().classroom["name"] == "第5组",
      st.resolve().classroom["name"])
check("从手动值继续换组：清洁区=第1组", names(st.resolve())[1] == "第1组", names(st.resolve()))

print("== 5. 接下来换组顺序 ==")
st, _ = new_store()
steps = st.next_steps(14)
check("预览 14 步", len(steps) == 14)
check("第0步是当前", (steps[0][0]["name"], steps[0][1]["name"]) == ("第1组", "第6组"),
      (steps[0][0]["name"], steps[0][1]["name"]))
check("第1步是下一次换组", (steps[1][0]["name"], steps[1][1]["name"]) == ("第2组", "第5组"),
      (steps[1][0]["name"], steps[1][1]["name"]))
check("第5步回到镜像循环", (steps[5][0]["name"], steps[5][1]["name"]) == ("第6组", "第1组"),
      (steps[5][0]["name"], steps[5][1]["name"]))

print("== 5. 删除小组后的当前值日修复 ==")
st, _ = new_store()
st.set_current_classroom("g2")
st.set_current_cleaning("g3")
st.remove_group("g2")
check("删除当前教室组后自动换成第一组", st.resolve().classroom["name"] == "第1组",
      st.resolve().classroom["name"])
check("清洁区保持不变", names(st.resolve())[1] == "第4组", names(st.resolve()))
st.remove_group("g3")
check("删除当前清洁区组后自动换成最后一组", names(st.resolve())[1] == "第6组",
      names(st.resolve()))
check("组数量=4", len(st.groups) == 4, len(st.groups))

print("== 6. 重新排序后按新顺序换组 ==")
st, _ = new_store()
st.set_current_classroom("g1")
st.set_current_cleaning("g4")
st.move_group("g1", 1)   # 第2组和第3组换位
st.advance()
check("教室按新顺序前进", st.resolve().classroom["id"] == "g3",
      st.resolve().classroom["name"])
check("清洁区按新顺序后退", st.resolve().areas[0][1]["id"] == "g3",
      st.resolve().areas[0][1]["name"])

print("== 7. 存储往返 ==")
st, path = new_store()
st.set_current_classroom("g3")
st.set_current_cleaning("g2")
st.save()
st2 = Store(path)
check("重新加载当前教室一致", st2.resolve().classroom["id"] == "g3")
check("重新加载当前清洁区一致", st2.resolve().areas[0][1]["id"] == "g2")
check("重新加载只有一个清洁区", len(st2.areas) == 1, st2.areas)
check("文件存在", os.path.exists(path))

print("== 8. 边界：无小组 ==")
st3, _ = new_store()
st3.state["groups"] = []
st3.state["current"] = {"classroom": "", "cleaning": ""}
p = st3.resolve()
check("无小组不崩溃", p.classroom is None)
check("无小组仍列出清洁区", len(p.areas) == 1)
check("无小组没有换组顺序", st3.next_steps(5) == [])
st3.advance()
check("无小组换组不崩溃", st3.resolve().classroom is None)

print("== 9. 距上次换组 ==")
now = dt.datetime.now()
check("刚刚", elapsed_since((now - dt.timedelta(seconds=10)).isoformat(timespec="seconds")) == "刚刚")
check("分钟", elapsed_since((now - dt.timedelta(minutes=35)).isoformat(timespec="seconds"))
      == "35 分钟")
check("小时", elapsed_since((now - dt.timedelta(minutes=90)).isoformat(timespec="seconds"))
      == "1 小时 30 分钟")
check("天", elapsed_since((now - dt.timedelta(hours=25)).isoformat(timespec="seconds"))
      == "1 天 1 小时")
check("无记录", elapsed_since("") == "尚未换组")

print("== 10. 数据导入 / 导出 ==")
st4, path4 = new_store()
st4.set_current_classroom("g3")
st4.set_current_cleaning("g2")
exp_path = path4 + ".export.json"
ok, msg = st4.export_to(exp_path)
check("导出成功", ok, msg)
check("导出文件已生成", os.path.exists(exp_path))
check("导出文件不含窗口位置",
      '"geometry": null' in open(exp_path, encoding="utf-8").read())
check("导出文件包含当前值日", '"current"' in open(exp_path, encoding="utf-8").read())
st4.remove_group(st4.groups[0]["id"])
check("删除后剩 5 组", len(st4.groups) == 5)
ok, msg = st4.import_from(exp_path)
check("导入成功", ok, msg)
check("导入后恢复 6 组", len(st4.groups) == 6, len(st4.groups))
check("导入后恢复当前值日", st4.resolve().classroom["id"] == "g3")
check("导入后仍只有一个清洁区", len(st4.areas) == 1)
bad_path = path4 + ".bad.json"
with open(bad_path, "w", encoding="utf-8") as f:
    f.write("{ this is not json")
ok, msg = st4.import_from(bad_path)
check("损坏文件被拒绝", ok is False, msg)
with open(bad_path, "w", encoding="utf-8") as f:
    f.write('{"hello": 1}')
ok, msg = st4.import_from(bad_path)
check("非本程序文件被拒绝", ok is False, msg)
check("被拒绝后原数据未损坏", len(st4.groups) == 6)

print("== 11. 旧版自动轮换数据迁移 ==")
old = {
    "version": 2,
    "class_name": "旧班",
    "groups": [{"id": "g0", "name": "一组", "members": ""},
               {"id": "g1", "name": "二组", "members": ""}],
    "areas": [{"id": "a0", "name": "走廊"}, {"id": "a1", "name": "楼梯间"}],
    "start_date": "2026-03-02",
    "start_index": 0,
    "overrides": {"2026-03-03": {"classroom": "g1", "areas": {"a0": "g0", "a1": "g1"}}},
    "delays": {"2026-03-02": 2},
    "security": {"salt": "x", "hash": "y"},
    "settings": {"opacity": 0.9},
}
old_path = os.path.join(tempfile.gettempdir(), "duty_old_data.json")
with open(old_path, "w", encoding="utf-8") as f:
    json.dump(old, f, ensure_ascii=False)
st_old = Store(old_path)
check("多清洁区收拢为第一个", [a["name"] for a in st_old.areas] == ["走廊"],
      st_old.areas)
check("旧数据变为手动值日", st_old.resolve().classroom is not None
      and st_old.resolve().areas[0][1] is not None)
check("旧密码数据已移除", "security" not in st_old.state, st_old.state.keys())
check("迁移后 last_switch 有值", bool(st_old.state.get("last_switch")))
check("旧版不透明度 0.9 升级为 0.82", abs(float(st_old.settings.get("opacity", 0)) - 0.82) < 1e-6,
      st_old.settings.get("opacity"))

# 按旧版算法计算"今天"应显示的小组，确认迁移后不变
days = (dt.date.today() - dt.date(2026, 3, 2)).days
idx = (0 + days - 2) % 2
want_class = f"g{idx}"
want_clean = f"g{(1 - (0 + days - 2)) % 2}"
check("迁移保留旧版今天教室组", st_old.resolve().classroom["id"] == want_class,
      (st_old.resolve().classroom["id"], want_class))
check("迁移保留旧版今天清洁区组", st_old.resolve().areas[0][1]["id"] == want_clean,
      (st_old.resolve().areas[0][1]["id"], want_clean))

print("== 12. 超过 10 个小组的默认组名 ==")
st7, _ = new_store()
st7.state["groups"] = [{"id": f"g{i}", "name": f"第{i+1}组", "members": ""} for i in range(10)]
g = st7.add_group()
check("第11组命名正确", g["name"] == "第11组", g["name"])

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("全部通过 ✓")
