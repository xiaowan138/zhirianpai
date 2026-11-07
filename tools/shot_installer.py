# -*- coding: utf-8 -*-
"""截图安装向导，确认中文界面正常"""
import os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
setup = os.path.join(ROOT, "dist", "值日安排_安装包_v1.4.1.exe")
p = subprocess.Popen([setup])
time.sleep(5)
pm = app.primaryScreen().grabWindow(0)
out = os.path.join(ROOT, "preview", "installer_wizard.png")
pm.save(out, "PNG")
print("saved", out, pm.size())
time.sleep(1)
p.terminate()
try:
    p.wait(timeout=8)
except Exception:
    p.kill()
print("closed")
