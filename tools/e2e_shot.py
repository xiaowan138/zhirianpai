# -*- coding: utf-8 -*-
"""端到端截图：启动真实程序，抓完整桌面，确认悬浮窗/托盘的实机效果"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)

target = os.path.join(ROOT, "dist", "值日安排.exe")
if not os.path.exists(target):
    target = None

cmd = [target] if target else [sys.executable, os.path.join(ROOT, "main.py")]
print("启动:", cmd[0])
proc = subprocess.Popen(cmd, cwd=ROOT)
time.sleep(6)

screen = app.primaryScreen()
pm = screen.grabWindow(0)
out = os.path.join(ROOT, "preview", "desktop.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
pm.save(out, "PNG")
print("saved", out, pm.size(), "dpr:", screen.devicePixelRatio())

time.sleep(1)
try:
    proc.terminate()
    proc.wait(timeout=5)
except Exception:
    proc.kill()
print("已结束进程")
