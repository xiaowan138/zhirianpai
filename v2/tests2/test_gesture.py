# -*- coding: utf-8 -*-
"""手势密码自测：几何命中、序列记录、设置/验证、登录分流"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPointF, QPoint, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from app2.data import Store, default_state
from app2.gesture import GesturePad, GestureSetDialog, GestureAskDialog
from app2 import password_v1 as PW

FAILED = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILED.append(name)


app = QApplication(sys.argv[:1])

print("== 几何 ==")
pad = GesturePad()
c0 = pad._center(0)
c8 = pad._center(8)
check("左上点在盘内", 0 < c0.x() < pad.width() and 0 < c0.y() < pad.height(), c0)
check("右下点更靠右下", c8.x() > c0.x() and c8.y() > c0.y(), (c0, c8))
check("命中左上", pad._hit(QPointF(c0.x() + 2, c0.y() + 2)) == 0)
check("命中右下", pad._hit(QPointF(c8.x() - 2, c8.y() - 2)) == 8)
check("空白处不命中", pad._hit(QPointF(5, 5)) == -1)

print("== 轨迹记录 ==")
seqs = []
pad.done.connect(lambda s: seqs.append(s))
pts = [pad._center(i) for i in (0, 1, 2, 5)]
for pt in pts:
    pad.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, pt, pt,
                                    Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    pad.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, pt, pt,
                                     Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
pad.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, pts[0], pts[0],
                               Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
for pt in pts[1:]:
    pad.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, pt, pt,
                                  Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
pad.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, pts[-1], pts[-1],
                                 Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
check("走完一条线发出序列", len(seqs) == 1, seqs)
check("序列内容正确", seqs and seqs[0] == "0,1,2,5", seqs)

print("== 太短不通过 ==")
seqs.clear()
pad.clear()
two = [pad._center(i) for i in (0, 1)]
pad.mousePressEvent(QMouseEvent(QMouseEvent.MouseButtonPress, two[0], two[0],
                               Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
pad.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, two[1], two[1],
                              Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
pad.mouseReleaseEvent(QMouseEvent(QMouseEvent.MouseButtonRelease, two[1], two[1],
                                 Qt.LeftButton, Qt.NoButton, Qt.NoModifier))
check("少于 4 点不发出", not seqs, seqs)
check("少于 4 点标红", pad._error)

print("== 设置对话（两遍一致）==")
dlg = GestureSetDialog()
dlg._on_done("0,1,2,5")
check("第一遍只记下", dlg._first == "0,1,2,5" and dlg.result_seq is None, dlg._first)
dlg._on_done("0,1,2,8")
check("两遍不一致报错", dlg._first is None and dlg.result_seq is None)
dlg._on_done("0,1,2,5")
dlg._on_done("0,1,2,5")
check("两遍一致保存", dlg.result_seq == "0,1,2,5", dlg.result_seq)

print("== 数据层验证 ==")
fd, path = tempfile.mkstemp(suffix=".json")
os.close(fd)
os.remove(path)
st = Store(path)
st.state = default_state()
st.set_secret("0,1,2,5", gesture=True)
check("手势已标记", st.security.get("gesture") == "1", st.security.get("gesture"))
check("正确手势通过", st.verify("0,1,2,5"))
check("错误手势不通过", not st.verify("8,7,6,5"))
check("密码界面被手势取代",
      bool(st.security.get("gesture")) and st.password_set)

print("== 登录分流 ==")
import app2.gesture as G
orig = G.ask_gesture
calls = []
G.ask_gesture = lambda parent, store, hint="": (calls.append(hint), "0,1,2,5")[1]
try:
    got = PW.ask_password(None, st, "管理密码", "提示")
    check("走手势盘而不是密码框", len(calls) == 1, calls)
    check("返回手势序列", got == "0,1,2,5", got)
finally:
    G.ask_gesture = orig

print("== 手势切回文字密码 ==")
from unittest.mock import patch
with patch.object(G, "ask_gesture", return_value="0,1,2,5"), patch.object(PW.PasswordDialog, "exec", return_value=0):
    check("取消切换仍可用原手势", not PW.change_password(None, st) and st.verify("0,1,2,5"))

def enter_replacement(dialog):
    assert dialog.ed_current is None
    dialog.result_password = "new-password"
    return 1

with patch.object(G, "ask_gesture", return_value="0,1,2,5"), patch.object(PW.PasswordDialog, "exec", enter_replacement):
    check("验证手势后可切换", PW.change_password(None, st))
check("新文字密码可用", not st.security.get("gesture") and st.verify("new-password"))

st2 = Store(path.replace(".json", "_2.json"))
st2.state = default_state()
st2.set_secret("1234", gesture=False)
check("未开手势时走密码", not st2.security.get("gesture"))

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("手势密码测试全部通过 ✓")