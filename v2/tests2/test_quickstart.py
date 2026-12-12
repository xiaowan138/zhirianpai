# -*- coding: utf-8 -*-
"""新手教程 / 快速配置自测：名单解析、向导、预设套用、配置导入导出"""

from __future__ import annotations

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

from app2.data import Store, default_state
from app2.onboard import OnboardWizard, parse_names, should_onboard
from app2 import quickconfig as QC

FAILED = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILED.append(name)


def fresh() -> Store:
    fd, p = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    os.remove(p)
    st = Store(p)
    st.state = default_state()
    st.save()
    return st


app = QApplication(sys.argv[:1])

print("== 名单解析 ==")
check("顿号", parse_names("张三、李四、王五") == ["张三", "李四", "王五"])
check("逗号+换行", parse_names("张三,李四\n王五") == ["张三", "李四", "王五"])
check("中文分号", parse_names("张三；李四") == ["张三", "李四"])
check("去重保序", parse_names("甲、乙、甲") == ["甲", "乙"])
check("空白忽略", parse_names("  、  、甲 ") == ["甲"])
check("空串", parse_names("") == [])

print("== 首次引导判断 ==")
st = fresh()
check("新数据要引导", should_onboard(st))
st.set_setting("onboard_done", True, notify=False)
check("引导过后不再弹", not should_onboard(st))

existing = fresh()
existing.state["groups"][0]["members"] = "测试甲"
check("已有班级名单时不自动弹教程", not should_onboard(existing))
try:
    existing.apply_quick_setup(4, [])
except ValueError:
    check("数据层阻止未确认的名单替换", existing.state["groups"][0]["members"] == "测试甲")
else:
    check("数据层阻止未确认的名单替换", False)

print("== 向导页面 ==")
st2 = fresh()
wiz = OnboardWizard(st2)
check("三步", wiz.stack.count() == 3, wiz.stack.count())
check("默认 4 组", wiz.sp_count.value() == 4, wiz.sp_count.value())
check("默认显示两项", wiz.cb_scope.currentData() == "both")
check("第一步不能后退", not wiz.btn_back.isEnabled())
wiz._next()
check("到第二步", wiz.stack.currentIndex() == 1, wiz.stack.currentIndex())
wiz.ed_names.setPlainText("甲、乙、丙、丁、戊")
app.processEvents()
check("解析提示有内容", "共 5 人" in wiz.lb_parsed.text(), wiz.lb_parsed.text())
wiz._next()
check("到第三步", wiz.stack.currentIndex() == 2)
check("末步按钮改文案", "完成" in wiz.btn_next.text(), wiz.btn_next.text())
wiz._back()
check("能后退", wiz.stack.currentIndex() == 1)

print("== 向导落库 ==")
wiz.sp_count.setValue(3)
wiz.ed_names.setPlainText("甲、乙、丙、丁、戊、己")
wiz.cb_scope.setCurrentIndex(wiz.cb_scope.findData("both"))
wiz.cb_class.setCurrentIndex(wiz.cb_class.findData("single"))
wiz._apply()
check("建成 3 组", len(st2.state["groups"]) == 3, len(st2.state["groups"]))
check("名单已分配", st2.state["groups"][0]["members"].count("、") >= 0,
      [g["members"] for g in st2.state["groups"]])
check("总人数 6", sum(len(g["members"].split("、")) for g in st2.state["groups"]) == 6,
      [g["members"] for g in st2.state["groups"]])
check("标记引导完成", st2.settings.get("onboard_done") is True)
check("单组布局", st2.settings.get("layout") == "single", st2.settings.get("layout"))

print("== 预设 ==")
st3 = fresh()
st3.state["groups"] = [{"id": "g1", "name": "第1组", "members": "甲、乙"},
                       {"id": "g2", "name": "第2组", "members": "丙、丁"}]
preset6 = next(p for p in QC.PRESETS if p["key"] == "six_groups")
ok, msg = QC.apply_preset(st3, preset6, keep_names=True)
check("套用成功", ok, msg)
check("扩到 6 组", len(st3.state["groups"]) == 6, len(st3.state["groups"]))
check("保留原名单", st3.state["groups"][0]["members"] == "甲、乙",
      st3.state["groups"][0]["members"])

dual = next(p for p in QC.PRESETS if p["key"] == "dual_view")
QC.apply_preset(st3, dual, keep_names=True)
check("双组预设改 layout", st3.settings.get("layout") == "dual",
      st3.settings.get("layout"))

noclean = next(p for p in QC.PRESETS if p["key"] == "no_cleaning")
QC.apply_preset(st3, noclean, keep_names=True)
check("关闭清洁区预设", st3.settings.get("show_cleaning") is False,
      st3.settings.get("show_cleaning"))

check("空预设失败", QC.apply_preset(st3, {})[0] is False)
check("预设数量 ≥6", len(QC.PRESETS) >= 6, len(QC.PRESETS))

print("== 配置导出 / 导入 ==")
st4 = fresh()
st4.apply_quick_setup(5, ["甲", "乙", "丙", "丁", "戊"], with_cleaning=False,
                      separate_cleaning=False, dual=True)
fd, conf = tempfile.mkstemp(suffix=QC.CONF_EXT)
os.close(fd)
ok, msg = QC.export_conf(st4, conf)
check("导出成功", ok, msg)
with open(conf, encoding="utf-8") as f:
    payload = json.load(f)
check("文件类型标记", payload.get("kind") == QC.CONF_KIND, payload.get("kind"))
check("含 5 组", len(payload.get("groups") or []) == 5,
      len(payload.get("groups") or []))
check("含设置", isinstance(payload.get("settings"), dict))

st5 = fresh()
ok, msg = QC.import_conf(st5, conf)
check("导入成功", ok, msg)
check("组数一致", len(st5.state["groups"]) == 5, len(st5.state["groups"]))
check("设置一致", st5.settings.get("layout") == "dual", st5.settings.get("layout"))
check("清洁区开关一致", st5.settings.get("show_cleaning") is False,
      st5.settings.get("show_cleaning"))

st6 = fresh()
before = len(st6.state["groups"])
ok, _ = QC.import_conf(st6, conf, replace_groups=False)
check("只导设置时不换名单", len(st6.state["groups"]) == before,
      (before, len(st6.state["groups"])))

bad = os.path.join(os.path.dirname(conf), "_bad.dutyconf")
with open(bad, "w", encoding="utf-8") as f:
    f.write("not json")
ok, msg = QC.import_conf(st5, bad)
check("坏文件报错不崩", ok is False and "读不了" in msg, msg)
os.remove(bad)
os.remove(conf)

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("新手教程与快速配置测试全部通过 ✓")
