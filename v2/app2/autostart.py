# -*- coding: utf-8 -*-
"""开机自启（HKCU Run），与 v1 使用不同值名，互不干扰"""
from __future__ import annotations

import os
import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "ClassDuty2"


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    py = sys.executable
    main_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main2.py")
    return f'"{py}" "{main_py}"'


def _open_key(write: bool = False):
    import winreg
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                          winreg.KEY_READ | (winreg.KEY_WRITE if write else 0))


def current_value() -> str:
    try:
        import winreg
        with _open_key() as k:
            val, _ = winreg.QueryValueEx(k, VALUE_NAME)
            return str(val)
    except Exception:
        return ""


def is_enabled() -> bool:
    return bool(current_value())


def is_up_to_date() -> bool:
    val = current_value()
    return bool(val) and val.lower() == launch_command().lower()


def set_enabled(on: bool) -> bool:
    try:
        import winreg
        with _open_key(write=True) as k:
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
    """程序移动过位置时，自动更新自启路径"""
    if is_enabled() and not is_up_to_date():
        set_enabled(True)
