# -*- coding: utf-8 -*-
"""让托盘图标在 Windows 11 上默认显示出来（而不是被塞进「^」溢出区）

背景：Win11 把新出现的托盘图标默认设为「隐藏」，用户会以为程序没有托盘图标。
Qt 没有提供「把图标固定到任务栏」的 API，但 Windows 自己在
    HKCU\\Control Panel\\NotifyIconSettings\\<每一项>\\IsPromoted
里记录这个开关（=1 表示常驻显示）。

做法：枚举这些项，找到 ExecutablePath 等于本程序 exe 的那一项，
把 IsPromoted 设成 1。只改自己这一项，不动别的程序；失败就安静跳过。
"""
from __future__ import annotations

import logging
import os
import sys


def _exe_path() -> str:
    """本程序的 exe 路径：打包后是 exe 自己，源码运行是 python/pythonw"""
    if getattr(sys, "frozen", False):
        return os.path.normcase(os.path.abspath(sys.executable))
    # 源码运行时托盘项登记的是解释器路径
    return os.path.normcase(os.path.abspath(sys.executable))


def promote_own_icon() -> bool:
    """把本程序的托盘项设为常驻显示；返回是否做了修改"""
    if sys.platform != "win32":
        return False
    try:
        import winreg
    except Exception:
        return False

    base = r"Control Panel\NotifyIconSettings"
    target = _exe_path()
    changed = False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, base, 0,
                            winreg.KEY_READ | winreg.KEY_WRITE) as root:
            count = winreg.QueryInfoKey(root)[0]
            for i in range(count):
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                try:
                    with winreg.OpenKey(root, sub, 0,
                                        winreg.KEY_READ | winreg.KEY_WRITE) as k:
                        try:
                            exe, _ = winreg.QueryValueEx(k, "ExecutablePath")
                        except FileNotFoundError:
                            continue
                        if os.path.normcase(str(exe)) != target:
                            continue
                        try:
                            promoted, _ = winreg.QueryValueEx(k, "IsPromoted")
                        except FileNotFoundError:
                            promoted = None
                        if promoted == 1:
                            return False        # 已经是常驻，不用动
                        winreg.SetValueEx(k, "IsPromoted", 0, winreg.REG_DWORD, 1)
                        changed = True
                except OSError:
                    continue
    except OSError as e:
        logging.info("调整托盘图标设置失败（不影响使用）：%s", e)
        return False

    if changed:
        logging.info("已把本程序的托盘图标设为常驻显示")
    return changed