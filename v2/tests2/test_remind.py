# -*- coding: utf-8 -*-
"""V2 提醒模块自测：时间解析 / 静音时段 / 防重复 / 周末 / 提醒正文

运行：python v2/tests2/test_remind.py
"""
from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app2.data import Store, default_state  # noqa: E402
from app2.remind import ReminderService, in_silent_range, parse_times  # noqa: E402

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


app = QApplication(sys.argv[:1])

print("== 时间解析 ==")
check("标准写法", parse_times("07:40") == ["07:40"])
check("多个用逗号", parse_times("07:40,16:20") == ["07:40", "16:20"])
check("中文逗号与顿号", parse_times("07：40、16：20") == ["07:40", "16:20"])
check("换行与空格", parse_times("07:40\n16:20 18:00") == ["07:40", "16:20", "18:00"])
check("数字补冒号", parse_times("0740") == ["07:40"])
check("去重保序", parse_times("07:40,07:40,08:00") == ["07:40", "08:00"])
check("非法值忽略", parse_times("25:00,07:99,abc,08:15") == ["08:15"])
check("空串", parse_times("") == [])

print("== 静音时段 ==")
check("时段内", in_silent_range("12:00-13:30", dt.time(12, 30)))
check("时段边界起点", in_silent_range("12:00-13:30", dt.time(12, 0)))
check("时段之外", not in_silent_range("12:00-13:30", dt.time(13, 30)))
check("跨零点", in_silent_range("22:00-06:00", dt.time(2, 0)))
check("跨零点之外", not in_silent_range("22:00-06:00", dt.time(12, 0)))
check("空设置不静音", not in_silent_range("", dt.time(12, 0)))
check("格式错误不静音", not in_silent_range("乱写", dt.time(12, 0)))

print("== 到点触发 ==")
st = tmp_store()
st.set_setting("remind_native", True)
st.set_setting("remind_times", "07:40")
st.set_setting("remind_silent", "")
st.set_setting("remind_skip_weekend", False)
svc = ReminderService(st)
fired = []
svc.fire.connect(lambda t, b: fired.append((t, b)))

svc.reset_fired()
check("到点触发", svc.check(dt.datetime(2026, 12, 14, 7, 40)) == ["07:40"], fired)
check("发出了提醒信号", len(fired) == 1, fired)
check("同一天不重复", svc.check(dt.datetime(2026, 12, 14, 7, 41)) == [])
check("窗口内补发（未提醒过的时刻）", svc.check(dt.datetime(2026, 12, 14, 7, 44)) == [])
svc.reset_fired()
check("重置后可再提醒", svc.check(dt.datetime(2026, 12, 14, 7, 42)) == ["07:40"])
check("超出 5 分钟不触发", svc.check(dt.datetime(2026, 12, 14, 7, 50)) == [])

print("== 开关与静音 ==")
svc.reset_fired()
st.set_setting("remind_native", False)
check("关闭开关不提醒", svc.check(dt.datetime(2026, 12, 14, 7, 40)) == [])
st.set_setting("remind_native", True)
st.set_setting("remind_silent", "07:00-08:00")
svc.reset_fired()
check("静音时段内不提醒", svc.check(dt.datetime(2026, 12, 14, 7, 40)) == [])
st.set_setting("remind_silent", "")

print("== 周末 ==")
svc.reset_fired()
st.set_setting("remind_skip_weekend", True)
check("周六不提醒", svc.check(dt.datetime(2026, 12, 12, 7, 40)) == [])
check("周日不提醒", svc.check(dt.datetime(2026, 12, 13, 7, 40)) == [])
st.set_setting("remind_skip_weekend", False)
svc.reset_fired()
check("关掉周末跳过后可提醒", svc.check(dt.datetime(2026, 12, 12, 7, 40)) == ["07:40"])

print("== 提醒正文 ==")
st2 = tmp_store()
st2.state["groups"] = [{"id": "g1", "name": "第1组", "members": "张三、李四"},
                       {"id": "g2", "name": "第2组", "members": "王五、赵六"}]
st2.state["q_groups"] = [dict(g) for g in st2.state["groups"]]
st2.state["current"] = {"classroom": "g2", "cleaning": "g1"}
svc2 = ReminderService(st2)
body = svc2.message()
check("正文含教室值日", "教室值日：第2组" in body, body)
check("正文含姓名", "王五" in body and "赵六" in body, body)
check("正文含清洁区", "清洁区：第1组" in body, body)
check("正文是一行", "\n" not in body, body)
st2.set_setting("show_members", False)
check("隐藏姓名后正文不出现姓名", "王五" not in svc2.message(), svc2.message())
st2.set_setting("show_members", True)
st2.set_setting("show_cleaning", False)
check("关闭清洁区后正文没有清洁区", "清洁区" not in svc2.message(), svc2.message())

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("提醒模块测试全部通过 ✓")