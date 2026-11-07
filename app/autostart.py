# -*- coding: utf-8 -*-
"""开机自启动（写入 HKCU 注册表 Run 项，无需管理员权限）"""
from __future__ import annotations

import os
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "ClassDuty"


def launch_command() -> str:
    """返回开机启动时应执行的命令行"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    runner = pyw if os.path.exists(pyw) else exe
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
    return f'"{runner}" "{script}"'


def current_value() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            v, _ = winreg.QueryValueEx(k, VALUE_NAME)
            return str(v)
    except Exception:
        return ""


def is_enabled() -> bool:
    v = current_value()
    if not v:
        return False
    # 路径变了（比如程序换目录）视为需要更新，这里仍算"已开启"
    return True


def is_up_to_date() -> bool:
    v = current_value()
    return bool(v) and v.strip().lower() == launch_command().strip().lower()


def set_enabled(on: bool) -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(k, VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


def sync_if_enabled() -> None:
    """如果已开启自启但路径已变化，自动修正"""
    try:
        if current_value() and not is_up_to_date():
            set_enabled(True)
    except Exception:
        pass
