# -*- coding: utf-8 -*-
"""开机动画自测：属性动画、开关、跳过、淡出"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

from app2.splash import SplashScreen, show_splash

FAILED = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILED.append(name)


app = QApplication(sys.argv[:1])

print("== 动画构成 ==")
sp = SplashScreen()
check("尺寸固定 460x300", (sp.width(), sp.height()) == (460, 300),
      (sp.width(), sp.height()))
check("可接收跳过点击", not bool(sp.windowFlags() & Qt.WindowTransparentForInput),
      sp.windowFlags())
check("不抢焦点", bool(sp.testAttribute(Qt.WA_ShowWithoutActivating)))
check("有描边点集", len(sp._dots) > 20, len(sp._dots))
check("初始进度 0", sp.progress == 0.0, sp.progress)

print("== 属性动画 ==")
done = []
sp.show_then(lambda: done.append(1))
app.processEvents()
check("已显示", sp.isVisible())
check("进度动画在跑", sp._anim.state() == sp._anim.State.Running,
      sp._anim.state())

QTest.qWait(260)
check("动画实际改变绘制进度", 0.0 < sp.progress < 1.0, sp.progress)
QTimer.singleShot(1600, app.quit)
app.exec()
check("动画结束后回调", done == [1], done)
check("动画结束后关闭", not sp.isVisible())

print("== 点一下跳过 ==")
done2 = []
sp2 = SplashScreen()
sp2.show_then(lambda: done2.append(1))
app.processEvents()
QTest.mouseClick(sp2, Qt.LeftButton)
check("跳过后不再启动淡出", not sp2._hold.isActive())
app.processEvents()
check("跳过立即回调", done2 == [1], done2)
check("跳过后关闭", not sp2.isVisible())

print("== 淡出属性 ==")
sp3 = SplashScreen()
sp3.set_fade(0.4)
check("fade 属性生效", abs(sp3.windowOpacity() - 0.4) < 0.05, sp3.windowOpacity())
sp3.set_fade(1.0)

print("== 便捷入口 ==")
sp4 = show_splash(lambda: None)
check("show_splash 返回实例", isinstance(sp4, SplashScreen))
sp4._skip()

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("开机动画测试全部通过 ✓")
