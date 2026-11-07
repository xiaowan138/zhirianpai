# -*- coding: utf-8 -*-
"""生成程序图标 app/assets/app.ico"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.icons import save_ico, logo_pixmap  # noqa: E402

app = QApplication(sys.argv)

out_dir = os.path.join(ROOT, "app", "assets")
os.makedirs(out_dir, exist_ok=True)
ico = os.path.join(out_dir, "app.ico")
ok = save_ico(ico)
logo_pixmap(256).save(os.path.join(out_dir, "logo.png"), "PNG")
print("icon saved:", ico, os.path.getsize(ico), "bytes" if ok else "FAILED")
