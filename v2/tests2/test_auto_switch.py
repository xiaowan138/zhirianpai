# -*- coding: utf-8 -*-
"""V2 自动换组核心模块自测：默认关闭 / 配置持久化 / 校验 / 触发窗口 / 防重复 / 跳过规则。

运行：python -B -X utf8 v2/tests2/test_auto_switch.py

隔离约定：整个测试进程的 APPDATA 在导入 app2 之前就指向临时目录，所有 Store 与
auto_switch.json 都使用临时路径；结束时恢复 APPDATA 并删除临时目录。
"""
from __future__ import annotations

import atexit
import datetime as dt
import json
import logging
import os
import shutil
import sys
import tempfile
from unittest.mock import patch

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

# ---------------- 先隔离 APPDATA，再导入 app2 ----------------
_ROOT = tempfile.mkdtemp(prefix="duty_auto_switch_test_")
_OLD_APPDATA = os.environ.get("APPDATA")
os.environ["APPDATA"] = _ROOT


def _cleanup() -> None:
    if _OLD_APPDATA is None:
        os.environ.pop("APPDATA", None)
    else:
        os.environ["APPDATA"] = _OLD_APPDATA
    shutil.rmtree(_ROOT, ignore_errors=True)


atexit.register(_cleanup)

from PySide6.QtCore import QCoreApplication  # noqa: E402

from app2 import auto_switch as auto_mod  # noqa: E402
from app2.auto_switch import (  # noqa: E402
    AutoSwitchService,
    ENABLE_HINT,
    TICK_MS,
    default_config,
)
from app2.data import Store, app_dir, default_state  # noqa: E402

logging.disable(logging.CRITICAL)      # 用例会故意触发损坏/失败分支，避免 stderr 噪音

FAILED = []
PASSED = 0


def check(name, cond, extra=""):
    global PASSED
    if cond:
        PASSED += 1
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name} {extra}")
        FAILED.append(name)


_SEQ = 0


def new_file_path(tag: str = "auto") -> str:
    global _SEQ
    _SEQ += 1
    return os.path.join(_ROOT, f"{tag}_{_SEQ}.json")


def new_store() -> Store:
    """新建一个只存在于临时目录的 Store（不读写真实 APPDATA）。"""
    path = new_file_path("store")
    st = Store(path)
    st.state = default_state()
    assert st.save(), "临时 Store 保存失败"
    return st


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def enabled_service(*, time="07:30", weekdays_only=True, skip_dates=None, now_fn=None):
    """返回 (store, service, 配置文件路径)，服务已启用且 autostart=False。"""
    st = new_store()
    cfg = new_file_path("auto")
    svc = AutoSwitchService(st, path=cfg, autostart=False, now_fn=now_fn)
    if time != "07:30":
        ok, msg = svc.set_time(time)
        assert ok, msg
    if not weekdays_only:
        svc.set_weekdays_only(False)
    if skip_dates:
        ok, msg = svc.set_skip_dates(skip_dates)
        assert ok, msg
    svc.set_enabled(True)
    return st, svc, cfg


def spy_advance(store):
    """记录 store.advance 的调用参数，同时仍调用真实实现。"""
    calls = []
    real = store.advance

    def wrapped(kind="both"):
        calls.append(kind)
        return real(kind)

    store.advance = wrapped
    return calls


def reset_cooldown(store) -> None:
    """Store.advance 自带 0.7 秒冷却，测试里连续触发时直接清零内部时间戳。"""
    store._advance_lock = 0.0


def attach(svc):
    got = {"triggered": [], "skipped": [], "failed": [], "changed": 0}
    svc.triggered.connect(lambda text: got["triggered"].append(text))
    svc.skipped.connect(lambda text: got["skipped"].append(text))
    svc.failed.connect(lambda text: got["failed"].append(text))

    def on_changed():
        got["changed"] += 1

    svc.changed.connect(on_changed)
    return got


# ================================================================ 逻辑测试（尚未创建 QCoreApplication）

print("== 默认关闭与首次创建配置 ==")
st = new_store()
cfg = new_file_path("default")
svc = AutoSwitchService(st, path=cfg, autostart=False)
got = attach(svc)
calls = spy_advance(st)
check("默认 enabled=False", svc.enabled is False)
check("默认 time=07:30", svc.time_text == "07:30")
check("默认 weekdays_only=True", svc.weekdays_only is True)
check("默认 skip_dates=[]", svc.skip_dates == [])
check("config 默认值齐全", svc.config == default_config(), svc.config)
check("构造时自动创建配置文件", os.path.isfile(cfg))
check("磁盘默认配置正确", load_json(cfg) == default_config(), load_json(cfg))
c = svc.config
c["enabled"] = True
c["skip_dates"].append("2026-10-01")
check("修改 config 返回值不影响服务", svc.enabled is False and svc.skip_dates == [], svc.config)
sd = svc.skip_dates
sd.append("2026-10-01")
check("修改 skip_dates 返回值不影响服务", svc.skip_dates == [], svc.skip_dates)
ok, reason = svc.should_fire(dt.datetime(2026, 12, 14, 7, 30, 0))
check("默认关闭时 should_fire=False", ok is False, (ok, reason))
check("默认关闭原因提到未开启", "未开启" in reason, reason)
check("默认关闭时 check=False", svc.check(dt.datetime(2026, 12, 14, 7, 30, 0)) is False)
check("默认关闭不调用 advance", calls == [], calls)
check("默认关闭不发 triggered/skipped/failed",
      not got["triggered"] and not got["skipped"] and not got["failed"], got)

print("== 开关、保存与重新加载 ==")
st = new_store()
cfg = new_file_path("reload")
svc = AutoSwitchService(st, path=cfg, autostart=False)
got = attach(svc)
svc.set_enabled(True)
check("set_enabled(True) 立即生效", svc.enabled is True)
check("set_enabled 发出 changed", got["changed"] == 1, got["changed"])
check("enabled 已写入配置文件", load_json(cfg)["enabled"] is True)
svc2 = AutoSwitchService(st, path=cfg, autostart=False)
check("重新加载后 enabled=True 且字段完整",
      svc2.enabled is True and svc2.time_text == "07:30" and svc2.weekdays_only is True
      and svc2.skip_dates == [], svc2.config)
check("正常配置 load_error 为空", svc2.load_error == "", svc2.load_error)
svc2.set_enabled(False)
svc3 = AutoSwitchService(st, path=cfg, autostart=False)
check("关闭后重新加载 enabled=False",
      svc3.enabled is False and load_json(cfg)["enabled"] is False)
ok, msg = svc3.set_time("08:45")
assert ok, msg
svc3.set_weekdays_only(False)
ok, msg = svc3.set_skip_dates("2026-10-01")
assert ok, msg
svc4 = AutoSwitchService(st, path=cfg, autostart=False)
check("时间/仅工作日/跳过日期可一起重新加载",
      svc4.time_text == "08:45" and svc4.weekdays_only is False
      and svc4.skip_dates == ["2026-10-01"], svc4.config)
svc4.set_enabled(True)
svc5 = AutoSwitchService(st, path=cfg, autostart=False)
check("重新加载的配置不是默认关闭", svc5.enabled is True and svc5.config["last_fired"] == "")

print("== 时间格式校验 ==")
st, svc, cfg = enabled_service(time="07:30")
got = attach(svc)
before_disk = load_json(cfg)
invalid_times = ["", "   ", "25:00", "24:00", "07:60", "7:60", "abc", "07:30:00",
                 "0730", "-1:00", "07:3", "07:30x", "１２:００", None, 730]
for bad in invalid_times:
    ok, msg = svc.set_time(bad)
    check(f"拒绝非法时间 {bad!r}",
          ok is False and isinstance(msg, str) and bool(msg) and svc.time_text == "07:30",
          (ok, msg, svc.time_text))
check("非法时间不改磁盘", load_json(cfg) == before_disk, load_json(cfg))
check("非法时间不发 changed", got["changed"] == 0, got["changed"])
ok, msg = svc.set_time(" 7:05 ")
check("接受 7:05 并补零为 07:05", ok is True and svc.time_text == "07:05", (ok, msg))
ok, msg = svc.set_time("08：15")
check("全角冒号规范化为 08:15", ok is True and svc.time_text == "08:15", (ok, msg))
ok, msg = svc.set_time("23:59")
check("23:59 合法且写入磁盘",
      ok is True and svc.time_text == "23:59" and load_json(cfg)["time"] == "23:59", (ok, msg))
check("合法时间变更发 changed", got["changed"] == 3, got["changed"])
check("时间变更不影响 enabled", svc.enabled is True)

print("== 跳过日期解析 / 严格校验 / 去重 / 清空 ==")
st = new_store()
cfg = new_file_path("skip")
svc = AutoSwitchService(st, path=cfg, autostart=False)
got = attach(svc)
ok, msg = svc.set_skip_dates(
    "2026-10-03, 2026-10-01、2026-10-02\n2026-10-04 2026-10-01")
check("文本中重复日期整体拒绝",
      ok is False and "重复" in msg and svc.skip_dates == [], (ok, msg, svc.skip_dates))
check("重复被拒时不发 changed", got["changed"] == 0, got["changed"])
ok, msg = svc.set_skip_dates(
    "2026-10-03, 2026-10-01、2026-10-02\n2026-10-04 2026-01-01")
expect = ["2026-01-01", "2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04"]
check("逗号/顿号/空格/换行解析并排序",
      ok is True and svc.skip_dates == expect, (ok, msg, svc.skip_dates))
check("成功设置 skip_dates 发 changed", got["changed"] == 1, got["changed"])
check("skip_dates 排序写入磁盘", load_json(cfg)["skip_dates"] == expect, load_json(cfg))
ok, msg = svc.set_skip_dates(["2026-05-02", "2026-05-01", "2026-05-02"])
check("列表内重复日期整体拒绝且保持原值",
      ok is False and "重复" in msg and svc.skip_dates == expect, (ok, msg))
ok, msg = svc.set_skip_dates([" 2026-05-02 ", "2026-05-01"])
check("列表输入排序保存",
      ok is True and svc.skip_dates == ["2026-05-01", "2026-05-02"], (ok, msg, svc.skip_dates))
kept = ["2026-05-01", "2026-05-02"]
invalid_dates = ["2026/10/01", "2026-1-1", "20261001", "2026.10.01", "2026-02-30",
                 "2025-02-29", "2026-13-01", "2026-00-10", "01-10-2026",
                 "2026-10-01T00:00:00", "not-a-date", "2026-10-0a"]
for bad in invalid_dates:
    ok, msg = svc.set_skip_dates(bad)
    check(f"拒绝非法日期 {bad!r}",
          ok is False and bool(msg) and svc.skip_dates == kept, (ok, msg, svc.skip_dates))
ok, msg = svc.set_skip_dates("2026-06-01, 2026-6-2")
check("混合非法项时整体拒绝", ok is False and svc.skip_dates == kept, (ok, msg))
ok, msg = svc.set_skip_dates(["2026-06-01", 20260602])
check("列表含非文本项时拒绝", ok is False and svc.skip_dates == kept, (ok, msg))
ok, msg = svc.set_skip_dates(123)
check("非法输入类型返回 False", ok is False and bool(msg), (ok, msg))
ok, msg = svc.set_skip_dates(expect)
assert ok, msg
check("is_skipped(date) 正确",
      svc.is_skipped(dt.date(2026, 10, 1)) is True
      and svc.is_skipped(dt.date(2026, 10, 5)) is False)
check("is_skipped(datetime) 正确", svc.is_skipped(dt.datetime(2026, 10, 2, 12, 0)) is True)
check("is_skipped(str) 正确",
      svc.is_skipped("2026-10-03") is True and svc.is_skipped("2026/10/03") is False)
ok, msg = svc.set_skip_dates("")
check("空字符串可清空",
      ok is True and svc.skip_dates == [] and load_json(cfg)["skip_dates"] == [], (ok, msg))
ok, msg = svc.set_skip_dates(["2026-07-01"])
assert ok, msg
ok, msg = svc.set_skip_dates([])
check("空列表可清空",
      ok is True and svc.skip_dates == [] and load_json(cfg)["skip_dates"] == [], (ok, msg))
ok, msg = svc.set_skip_dates("  \n 、 ")
check("仅分隔符/空白可清空", ok is True and svc.skip_dates == [], (ok, msg))

print("== 工作日与周末 ==")
st, svc, cfg = enabled_service(time="07:30", weekdays_only=True)
got = attach(svc)
calls = spy_advance(st)
ok, reason = svc.should_fire(dt.datetime(2026, 12, 19, 7, 30, 5))       # 周六
check("周六 should_fire=False 且原因提周末", ok is False and "周末" in reason, (ok, reason))
check("周六到点 check=False", svc.check(dt.datetime(2026, 12, 19, 7, 30, 5)) is False)
check("周六到点发一次 skipped（周末）",
      len(got["skipped"]) == 1 and "周末" in got["skipped"][0], got)
check("周六不调用 advance、不发 triggered", calls == [] and not got["triggered"], calls)
svc.check(dt.datetime(2026, 12, 19, 7, 30, 25))
check("窗口内 skipped 不重复", len(got["skipped"]) == 1, got["skipped"])
svc.check(dt.datetime(2026, 12, 20, 7, 29, 59))                           # 周日未到点
check("周末未到点不发 skipped", len(got["skipped"]) == 1 and not got["failed"], got)
svc.check(dt.datetime(2026, 12, 20, 7, 31, 0))                            # 周日过窗
check("周末过窗不发 skipped", len(got["skipped"]) == 1, got["skipped"])
check("周末期间不调用 advance", calls == [], calls)
reset_cooldown(st)
ok, reason = svc.should_fire(dt.datetime(2026, 12, 14, 7, 30, 0))        # 周一
check("周一 07:30 可触发", ok is True and "到点" in reason, (ok, reason))
check("周一 check=True 并换组",
      svc.check(dt.datetime(2026, 12, 14, 7, 30, 0)) is True and calls == ["both"], calls)
check("周一会发 triggered",
      len(got["triggered"]) == 1
      and got["triggered"][0] == "自动换组：07:30 已换到下一组", got["triggered"])

st2, svc2, cfg2 = enabled_service(weekdays_only=False)
got2 = attach(svc2)
calls2 = spy_advance(st2)
check("关闭仅工作日后周六 should_fire=True",
      svc2.should_fire(dt.datetime(2026, 12, 19, 7, 30, 0))[0] is True)
reset_cooldown(st2)
check("关闭仅工作日后周六 check=True",
      svc2.check(dt.datetime(2026, 12, 19, 7, 30, 0)) is True and calls2 == ["both"],
      (calls2, got2))
check("关闭仅工作日后周日也可触发",
      svc2.should_fire(dt.datetime(2026, 12, 20, 7, 30, 0))[0] is True)
svc3 = AutoSwitchService(st2, path=cfg2, autostart=False)
check("weekdays_only=False 已持久化", svc3.weekdays_only is False, svc3.config)

print("== 跳过日期跳过 ==")
st, svc, cfg = enabled_service(time="07:30", skip_dates="2026-12-16、2026-12-18")
got = attach(svc)
calls = spy_advance(st)
ok, reason = svc.should_fire(dt.datetime(2026, 12, 16, 7, 30, 10))       # 周三，跳过日
check("跳过日 should_fire=False 且原因提跳过", ok is False and "跳过" in reason, (ok, reason))
check("跳过日到点 check=False 且不调用 advance",
      svc.check(dt.datetime(2026, 12, 16, 7, 30, 10)) is False and calls == [], calls)
check("跳过日到点发一次 skipped",
      len(got["skipped"]) == 1 and "跳过" in got["skipped"][0]
      and "2026-12-16" in got["skipped"][0], got)
check("跳过日不发 triggered/failed",
      not got["triggered"] and not got["failed"], got)
svc.check(dt.datetime(2026, 12, 16, 7, 30, 30))
check("跳过日窗口内 skipped 不重复", len(got["skipped"]) == 1, got["skipped"])
svc.check(dt.datetime(2026, 12, 18, 7, 29, 0))
check("跳过日未到点不发 skipped", len(got["skipped"]) == 1, got["skipped"])
svc.check(dt.datetime(2026, 12, 18, 7, 31, 0))
check("跳过日过窗不发 skipped", len(got["skipped"]) == 1, got["skipped"])
check("跳过日 next_run 指向下一天",
      svc.next_run(dt.datetime(2026, 12, 16, 7, 30, 10)) == dt.datetime(2026, 12, 17, 7, 30),
      svc.next_run(dt.datetime(2026, 12, 16, 7, 30, 10)))
reset_cooldown(st)
check("跳过日的次日 07:30 正常触发",
      svc.check(dt.datetime(2026, 12, 17, 7, 30, 0)) is True and calls == ["both"],
      (calls, got))

print("== 窗口内触发、同一天不重复、advance('both') 与历史来源 ==")
st, svc, cfg = enabled_service(time="07:30")
got = attach(svc)
calls = spy_advance(st)
check("07:29:59 不触发",
      svc.should_fire(dt.datetime(2026, 12, 15, 7, 29, 59))[0] is False)
check("到点前 check=False", svc.check(dt.datetime(2026, 12, 15, 7, 29, 59)) is False)
check("到点前无信号且不调用 advance",
      calls == [] and not got["triggered"] and not got["skipped"] and not got["failed"],
      got)
ok, reason = svc.should_fire(dt.datetime(2026, 12, 15, 7, 30, 0))
check("到点 should_fire=True", ok is True, (ok, reason))
check("should_fire 无副作用（不调用 advance、不写 last_fired）",
      calls == [] and svc.config["last_fired"] == "", (calls, svc.config))
reset_cooldown(st)
fired = svc.check(dt.datetime(2026, 12, 15, 7, 30, 10))
check("07:30:10 在窗口内触发成功", fired is True)
check("恰好调用一次 store.advance('both')", calls == ["both"], calls)
check("triggered 文案符合约定",
      len(got["triggered"]) == 1
      and got["triggered"][0] == "自动换组：07:30 已换到下一组", got["triggered"])
check("last_fired 写回内存配置", svc.config["last_fired"] == "2026-12-15", svc.config)
disk = load_json(cfg)
check("last_fired 已持久化且其它字段保留",
      disk["last_fired"] == "2026-12-15" and disk["enabled"] is True
      and disk["time"] == "07:30", disk)
check("触发会发出 changed", got["changed"] == 1, got["changed"])
check("实际换到下一组",
      st.state["current"] == {"classroom": "g2", "cleaning": "g2"}, st.state["current"])
hist = st.state.get("history", [])
check("历史第一条是本次 both 换组",
      bool(hist) and hist[0].get("kind") == "both", hist[:1])
check("历史来源标为自动", bool(hist) and hist[0].get("source") == "自动", hist[:1])
check("历史原有字段未破坏",
      bool(hist) and "at" in hist[0] and "classroom" in hist[0] and "cleaning" in hist[0],
      hist[:1])
reloaded = Store(st.path)
check("历史来源已保存到磁盘（重读 Store 可见）",
      bool(reloaded.state.get("history"))
      and reloaded.state["history"][0].get("source") == "自动")
check("未被自动换组改动的字段仍在",
      bool(st.state.get("settings")) and st.state["groups"][0]["name"] == "第1组"
      and st.state.get("version") == 1 and "security" in st.state)
ok, reason = svc.should_fire(dt.datetime(2026, 12, 15, 7, 30, 30))
check("同日窗口内再次 should_fire=False", ok is False and "已" in reason, (ok, reason))
check("同日第二次 check=False 且不重复换组",
      svc.check(dt.datetime(2026, 12, 15, 7, 30, 30)) is False and calls == ["both"], calls)
check("同日不重复发 triggered", len(got["triggered"]) == 1, got["triggered"])
check("已触发后不发 skipped", len(got["skipped"]) == 0, got["skipped"])

st2 = Store(st.path)
svc2 = AutoSwitchService(st2, path=cfg, autostart=False)
got2 = attach(svc2)
calls2 = spy_advance(st2)
reset_cooldown(st2)
check("重启后 last_fired 仍阻止同日重复",
      svc2.should_fire(dt.datetime(2026, 12, 15, 7, 30, 40))[0] is False)
check("重启后同日 check=False 且不换组",
      svc2.check(dt.datetime(2026, 12, 15, 7, 30, 40)) is False
      and calls2 == [] and not got2["triggered"], (calls2, got2))
reset_cooldown(st2)
check("次日 07:30:59（窗口内最后一秒）仍触发",
      svc2.check(dt.datetime(2026, 12, 16, 7, 30, 59)) is True and calls2 == ["both"],
      calls2)

print("== 错过窗口不补换 / 过窗启动 ==")
st, svc, cfg = enabled_service(time="07:30")
got = attach(svc)
calls = spy_advance(st)
ok, reason = svc.should_fire(dt.datetime(2026, 12, 14, 7, 31, 0))
check("07:31:00 正好超窗 should_fire=False", ok is False, (ok, reason))
check("超窗原因说明已过点/窗口", ("已过点" in reason or "窗口" in reason), reason)
check("超窗 check=False 不换组",
      svc.check(dt.datetime(2026, 12, 14, 7, 31, 0)) is False and calls == [], calls)
check("超窗不发 triggered/skipped/failed",
      not got["triggered"] and not got["skipped"] and not got["failed"], got)
check("超窗不写 last_fired", svc.config["last_fired"] == "")
nxt = svc.next_run(dt.datetime(2026, 12, 14, 7, 31, 0))
check("超窗 next_run 给出下一次（次日 07:30）",
      nxt == dt.datetime(2026, 12, 15, 7, 30), nxt)

_st_a, _svc_a, cfg_enabled = enabled_service(time="07:30")   # 只用来生成 enabled=True 的配置
st_b = new_store()
svc_b = AutoSwitchService(st_b, path=cfg_enabled, autostart=False,
                          now_fn=lambda: dt.datetime(2026, 12, 14, 7, 31, 0))
got_b = attach(svc_b)
calls_b = spy_advance(st_b)
reset_cooldown(st_b)
check("过窗启动后加载到 enabled=True", svc_b.enabled is True)
check("启动过窗后首次 check 不补换",
      svc_b.check() is False and calls_b == [] and not got_b["triggered"], (calls_b, got_b))
check("启动过窗后 next_run 为下一次",
      svc_b.next_run() == dt.datetime(2026, 12, 15, 7, 30), svc_b.next_run())
check("启动过窗后 last_fired 仍为空且无 failed", svc_b.config["last_fired"] == "" and not got_b["failed"])

print("== next_run 与 hint_text ==")
st = new_store()
cfg = new_file_path("next")
svc = AutoSwitchService(st, path=cfg, autostart=False)
n0 = dt.datetime(2026, 12, 18, 15, 0)          # 周五 15:00
check("未开启 next_run=None", svc.next_run(n0) is None)
h_off = svc.hint_text()
check("未开启 hint 含未开启/默认关闭",
      "未开启" in h_off and "默认关闭" in h_off, h_off)
check("未开启 hint 预告开启后的时间与范围",
      "开启后" in h_off and "07:30" in h_off and "周一至周五" in h_off, h_off)
svc.set_enabled(True)
check("周五过点 next_run 跳到周一 07:30",
      svc.next_run(n0) == dt.datetime(2026, 12, 21, 7, 30), svc.next_run(n0))
check("周一未到点 next_run 为当天 07:30",
      svc.next_run(dt.datetime(2026, 12, 21, 6, 0)) == dt.datetime(2026, 12, 21, 7, 30))
check("窗口内 next_run 为本次计划时间",
      svc.next_run(dt.datetime(2026, 12, 21, 7, 30, 40)) == dt.datetime(2026, 12, 21, 7, 30))
check("窗口最后一毫秒仍算今天",
      svc.next_run(dt.datetime(2026, 12, 21, 7, 30, 59, 999000))
      == dt.datetime(2026, 12, 21, 7, 30))
check("07:31:00 起 next_run 为次日",
      svc.next_run(dt.datetime(2026, 12, 21, 7, 31, 0)) == dt.datetime(2026, 12, 22, 7, 30))
ok, msg = svc.set_skip_dates(["2026-12-22"])
check("设置跳过日期成功（next_run 用）", ok is True, msg)
check("skip_dates 在 next_run 中被跳过",
      svc.next_run(dt.datetime(2026, 12, 21, 7, 31, 0)) == dt.datetime(2026, 12, 23, 7, 30),
      svc.next_run(dt.datetime(2026, 12, 21, 7, 31, 0)))
check("周一过点 + 下周二跳过 → 周三 07:30",
      svc.next_run(dt.datetime(2026, 12, 21, 8, 0)) == dt.datetime(2026, 12, 23, 7, 30),
      svc.next_run(dt.datetime(2026, 12, 21, 8, 0)))
svc.set_weekdays_only(False)
check("weekdays_only=False 时 next_run 可落在周六",
      svc.next_run(dt.datetime(2026, 12, 18, 8, 0)) == dt.datetime(2026, 12, 19, 7, 30),
      svc.next_run(dt.datetime(2026, 12, 18, 8, 0)))
h_on = svc.hint_text()
check("已开启 hint 含已开启/每天/跳过数量/下次",
      "已开启" in h_on and "每天" in h_on and "跳过 1 个日期" in h_on and "下次：" in h_on,
      h_on)
check("ENABLE_HINT 是给 UI 的中文开启提示",
      isinstance(ENABLE_HINT, str) and "自动换组" in ENABLE_HINT
      and "跳过日期" in ENABLE_HINT, ENABLE_HINT)

clock = {"now": dt.datetime(2026, 12, 21, 7, 30, 10)}
st_c = new_store()
cfg_c = new_file_path("clock")
svc_c = AutoSwitchService(st_c, path=cfg_c, autostart=False, now_fn=lambda: clock["now"])
got_c = attach(svc_c)
calls_c = spy_advance(st_c)
svc_c.set_enabled(True)
reset_cooldown(st_c)
check("now_fn 注入驱动 check()（不传 now）",
      svc_c.should_fire()[0] is True and svc_c.check() is True and calls_c == ["both"],
      (calls_c, svc_c.should_fire()))
check("触发后 next_run 跳到下一次",
      svc_c.next_run() == dt.datetime(2026, 12, 22, 7, 30), svc_c.next_run())
h_clk = svc_c.hint_text()
check("已开启 hint 含下次具体时间",
      "已开启" in h_clk and "下次：2026-12-22 07:30" in h_clk, h_clk)
clock["now"] = dt.datetime(2026, 12, 21, 8, 0)
check("next_run 随 now_fn 变化",
      svc_c.next_run() == dt.datetime(2026, 12, 22, 7, 30), svc_c.next_run())
check("hint_text 再次调用仍反映下一次时间",
      "下次：2026-12-22 07:30" in svc_c.hint_text(), svc_c.hint_text())

print("== 配置损坏安全回退 / 字段级非法 / 有效配置加载 ==")
st = new_store()
bad = new_file_path("corrupt")
with open(bad, "w", encoding="utf-8") as f:
    f.write("{not valid json!!")
svc = AutoSwitchService(st, path=bad, autostart=False)
calls = spy_advance(st)
check("非法 JSON 回退默认配置", svc.config == default_config(), svc.config)
check("非法 JSON 记录 load_error", isinstance(svc.load_error, str) and bool(svc.load_error),
      svc.load_error)
check("回退后默认关闭且不触发",
      svc.enabled is False and svc.check(dt.datetime(2026, 12, 14, 7, 30, 0)) is False
      and calls == [])
with open(bad, "r", encoding="utf-8") as f:
    original = f.read()
check("损坏文件先保留，未被默认值覆盖", original == "{not valid json!!", original)
ok, msg = svc.set_time("08:05")
check("回退后显式保存可修复配置",
      ok is True
      and load_json(bad) == {"enabled": False, "time": "08:05", "weekdays_only": True,
                             "skip_dates": [], "last_fired": ""}, (ok, msg))

other = new_file_path("listcfg")
with open(other, "w", encoding="utf-8") as f:
    json.dump(["not", "an", "object"], f)
svc2 = AutoSwitchService(new_store(), path=other, autostart=False)
check("顶层非对象回退默认并记录",
      svc2.config == default_config() and bool(svc2.load_error),
      (svc2.config, svc2.load_error))

partial = new_file_path("partial")
with open(partial, "w", encoding="utf-8") as f:
    json.dump({"enabled": "yes", "time": "25:99", "weekdays_only": 0,
               "skip_dates": ["2026-10-03", "2026/10/01", "2026-10-01", 5],
               "last_fired": "2026-99-99", "unknown": 1}, f, ensure_ascii=False)
svc3 = AutoSwitchService(new_store(), path=partial, autostart=False)
check("非法字段逐项回退默认",
      svc3.enabled is False and svc3.time_text == "07:30" and svc3.weekdays_only is True
      and svc3.config["last_fired"] == ""
      and svc3.skip_dates == ["2026-10-01", "2026-10-03"], svc3.config)
check("字段级错误记入 load_error", bool(svc3.load_error), svc3.load_error)

valid = new_file_path("valid")
with open(valid, "w", encoding="utf-8") as f:
    json.dump({"enabled": True, "time": "6:45", "weekdays_only": False,
               "skip_dates": ["2026-10-03", "2026-10-01", "2026-10-01"],
               "last_fired": "2026-09-30", "说明": "中文备注应被忽略"},
              f, ensure_ascii=False)
svc4 = AutoSwitchService(new_store(), path=valid, autostart=False)
check("有效字段加载并规范化",
      svc4.enabled is True and svc4.time_text == "06:45" and svc4.weekdays_only is False
      and svc4.skip_dates == ["2026-10-01", "2026-10-03"]
      and svc4.config["last_fired"] == "2026-09-30", svc4.config)
check("完整有效配置不报 load_error", svc4.load_error == "", svc4.load_error)
check("config 只含约定字段",
      list(svc4.config.keys()) == ["enabled", "time", "weekdays_only", "skip_dates", "last_fired"],
      list(svc4.config.keys()))

print("== 失败处理与无可换小组 ==")
st, svc, cfg = enabled_service(time="07:30")
got = attach(svc)


def _boom(kind="both"):
    raise RuntimeError("模拟 advance 异常")


st.advance = _boom
check("advance 抛异常时 check 返回 False 不崩溃",
      svc.check(dt.datetime(2026, 12, 14, 7, 30, 5)) is False)
check("advance 异常发 failed 中文提示",
      len(got["failed"]) == 1 and "失败" in got["failed"][0]
      and "模拟 advance 异常" in got["failed"][0], got["failed"])
check("advance 异常不发 triggered、不写 last_fired",
      not got["triggered"] and svc.config["last_fired"] == "", (got, svc.config))
svc.check(dt.datetime(2026, 12, 14, 7, 30, 25))
check("同一天失败提示不刷屏", len(got["failed"]) == 1, got["failed"])

st3, svc3, cfg3 = enabled_service(time="07:30")
got3 = attach(svc3)
st3.advance = lambda kind="both": False
check("advance 返回 False 视为失败且不写 last_fired",
      svc3.check(dt.datetime(2026, 12, 14, 7, 30, 5)) is False
      and len(got3["failed"]) == 1 and not got3["triggered"]
      and svc3.config["last_fired"] == "", (got3, svc3.config))

st2 = new_store()
st2.state["groups"] = []
st2.state["q_groups"] = []
cfg2 = new_file_path("nogroups")
svc2 = AutoSwitchService(st2, path=cfg2, autostart=False)
got2 = attach(svc2)
calls2 = spy_advance(st2)
svc2.set_enabled(True)
ok, reason = svc2.should_fire(dt.datetime(2026, 12, 14, 7, 30, 5))
check("没有可见组时 should_fire=False", ok is False and "没有" in reason, (ok, reason))
check("没有可见组时 check=False 且不调用 advance",
      svc2.check(dt.datetime(2026, 12, 14, 7, 30, 5)) is False and calls2 == [], calls2)
check("没有可见组发 failed（中文）",
      len(got2["failed"]) == 1 and "失败" in got2["failed"][0], got2)
check("没有可见组不发 triggered", not got2["triggered"], got2)

print("== 原子写入与保存失败安全 ==")
st = new_store()
cfg = new_file_path("atomic")
svc = AutoSwitchService(st, path=cfg, autostart=False)
got = attach(svc)
with open(cfg, "r", encoding="utf-8") as f:
    before_text = f.read()


def _tmp_files():
    return [n for n in os.listdir(_ROOT) if n.startswith(".auto_switch.") and n.endswith(".tmp")]


check("正常保存后无临时文件残留", _tmp_files() == [], _tmp_files())
with patch.object(auto_mod.os, "replace", side_effect=OSError("模拟原子替换失败")):
    ok, msg = svc.set_time("09:15")
check("replace 失败时 set_time 返回 (False, 原因)",
      ok is False and "保存" in msg and "模拟原子替换失败" in msg, (ok, msg))
check("replace 失败后内存回滚到旧配置",
      svc.time_text == "07:30" and svc.enabled is False, svc.config)
with open(cfg, "r", encoding="utf-8") as f:
    after_text = f.read()
check("replace 失败后磁盘旧配置完整", after_text == before_text)
check("replace 失败后无临时文件残留", _tmp_files() == [], _tmp_files())
check("replace 失败会发 failed 与 changed",
      len(got["failed"]) == 1 and "保存" in got["failed"][0] and got["changed"] == 1,
      got)
ok, msg = svc.set_time("09:15")
check("replace 恢复后可正常保存",
      ok is True and svc.time_text == "09:15" and load_json(cfg)["time"] == "09:15",
      (ok, msg))
check("恢复后 save_error 清空", svc.save_error == "", svc.save_error)

print("== 默认配置路径与 APPDATA 隔离 ==")
check("测试进程 APPDATA 指向临时目录",
      os.path.abspath(os.environ["APPDATA"]) == os.path.abspath(_ROOT),
      os.environ.get("APPDATA"))
ad = app_dir()
check("app_dir 位于测试临时目录内",
      os.path.abspath(ad).startswith(os.path.abspath(_ROOT) + os.sep), ad)
st = new_store()
svc = AutoSwitchService(st, autostart=False)          # 不传 path，走默认路径
expected = os.path.join(ad, "auto_switch.json")
check("默认配置路径为 app_dir()/auto_switch.json",
      os.path.abspath(svc.path) == os.path.abspath(expected), svc.path)
check("默认路径配置已创建", os.path.isfile(expected))
check("默认路径配置位于隔离临时目录内",
      os.path.abspath(svc.path).startswith(os.path.abspath(_ROOT) + os.sep), svc.path)
check("默认路径配置默认关闭",
      svc.enabled is False and load_json(expected)["enabled"] is False)

# ================================================================ 定时器测试（最后创建 QCoreApplication，无 QApplication）

print("== 定时器与 autostart（QCoreApplication，无 QApplication） ==")
app = QCoreApplication.instance() or QCoreApplication(sys.argv[:1])
st = new_store()
cfg_t = new_file_path("timer")
svc0 = AutoSwitchService(st, path=cfg_t, autostart=False)
svc0.set_enabled(True)
calls = spy_advance(st)
svc_t = AutoSwitchService(st, path=cfg_t, autostart=True,
                          now_fn=lambda: dt.datetime(2026, 12, 14, 7, 30, 10))
got_t = attach(svc_t)
check("autostart=True 时 QTimer 已启动", svc_t._timer.isActive() is True)
check("tick 间隔约 20 秒（15–30 秒）",
      15000 <= svc_t._timer.interval() <= 30000 and svc_t._timer.interval() == TICK_MS,
      svc_t._timer.interval())
check("构造/启动不立即 check 或换组",
      calls == [] and not got_t["triggered"] and svc_t.config["last_fired"] == "",
      (calls, got_t, svc_t.config))
check("构造后 enabled=True 但尚未触发", svc_t.enabled is True and svc_t.config["last_fired"] == "")
reset_cooldown(st)
svc_t._timer.timeout.emit()                          # 模拟一次 QTimer tick → check()
check("一次 tick 后按 now_fn 自动换组",
      calls == ["both"] and svc_t.config["last_fired"] == "2026-12-14"
      and len(got_t["triggered"]) == 1, (calls, got_t, svc_t.config))
svc_t._timer.timeout.emit()
check("再次 tick 同日不重复", calls == ["both"] and len(got_t["triggered"]) == 1,
      (calls, got_t))
svc_t.stop()
check("stop() 后定时器停止", svc_t._timer.isActive() is False)
svc_t.start()
check("start() 后重新启动且不立即触发",
      svc_t._timer.isActive() is True and calls == ["both"])
svc_t.stop()
svc_off = AutoSwitchService(new_store(), path=new_file_path("timer_off"), autostart=False)
check("autostart=False 不启动定时器", svc_off._timer.isActive() is False)
svc_off.start()
check("手动 start() 可启动定时器", svc_off._timer.isActive() is True)
svc_off.stop()
check("手动 stop() 可停止定时器", svc_off._timer.isActive() is False)

print()
if FAILED:
    print(f"FAIL: 自动换组测试有 {len(FAILED)} 项失败: {FAILED}")
    sys.exit(1)
print(f"PASS: 自动换组模块测试全部通过（{PASSED} 项检查）")
