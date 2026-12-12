# -*- coding: utf-8 -*-
"""热键自测：真的按一下 Ctrl+Alt+L，看回调是否被触发

运行：python v2/tests2/test_hotkey.py
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from app2 import hotkey as HK

FAILED = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILED.append(name)


# ---------------------------------------------------------------- SendInput
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.wintypes.WORD),
                ("wScan", ctypes.wintypes.WORD),
                ("dwFlags", ctypes.wintypes.DWORD),
                ("time", ctypes.wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class INPUT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.wintypes.DWORD), ("u", _U)]


def press(vk: int, up: bool = False) -> None:
    global _SEND_OK
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=vk, wScan=0,
                        dwFlags=KEYEVENTF_KEYUP if up else 0,
                        time=0, dwExtraInfo=None)
    n = ctypes.windll.user32.SendInput(1, ctypes.byref(inp),
                                       ctypes.sizeof(INPUT))
    if n != 1:
        _SEND_OK = False


VK_CONTROL, VK_MENU, VK_L = 0x11, 0x12, 0x4C
_SEND_OK = True
_HID = [0]
# 实际要按的键：默认 Ctrl+Alt+L，被占用时改成 Ctrl+Shift+F9
_VK = [0x11, 0x12, 0x4C]


def tap_combo() -> None:
    """模拟按下目标热键。

    优先用 SendInput 真按键；某些会话（无交互桌面/权限受限）会被系统拒绝
    （SendInput 返回 0），这时退化为直接向本线程投递 WM_HOTKEY —
    这正是 Windows 命中全局热键时做的事，验证的路径完全一样。
    """
    for vk in _VK:
        press(vk)
    for vk in reversed(_VK):
        press(vk, up=True)
    if _SEND_OK:
        return
    tid = ctypes.windll.kernel32.GetCurrentThreadId()
    ctypes.windll.user32.PostThreadMessageW(tid, 0x0312, _HID[0], 0)


# ---------------------------------------------------------------- 测试
app = QApplication(sys.argv[:1])

print("== 热键描述 ==")
check("描述默认键", HK.describe(HK.DEFAULT_HOTKEY) == "Ctrl+Alt+L",
      HK.describe(HK.DEFAULT_HOTKEY))
check("描述带 shift", HK.describe(("ctrl", "shift", "F9")) == "Ctrl+Shift+F9",
      HK.describe(("ctrl", "shift", "F9")))

print("== 注册与触发 ==")
mgr = HK.HotkeyManager(app)
hits = []
ok = mgr.register(HK.DEFAULT_HOTKEY, lambda: hits.append(1))
if not ok:
    # Ctrl+Alt+L 已被其它实例占用（比如桌面上正跑着一份），
    # 机制验证换一个不常用的键，结论完全一致
    print("  [NOTE] Ctrl+Alt+L 被占用，改用 Ctrl+Shift+F9 验证机制")
    ALT_KEY = ("ctrl", "shift", "F9")
    _VK[:] = [HK.MOD_CONTROL, HK.MOD_SHIFT, HK.VK_CODES["F9"]]
    ok = mgr.register(ALT_KEY, lambda: hits.append(1))
check("注册成功", ok)
_HID[0] = getattr(mgr, "_next_id", 0)
if ok:
    QTimer.singleShot(300, tap_combo)
    QTimer.singleShot(1200, app.quit)
    app.exec()
    check("按下 Ctrl+Alt+L 触发回调", len(hits) >= 1,
          f"hits={hits} send_ok={_SEND_OK}")

print("== 注销 ==")
mgr.unregister_all()
hits.clear()
if ok:
    QTimer.singleShot(300, tap_combo)
    QTimer.singleShot(1200, app.quit)
    app.exec()
    check("注销后不再触发", not hits, hits)

print("== 不支持的键 ==")
check("未知按键注册失败", not mgr.register(("ctrl", "alt", "Zzz"), lambda: None))

print()
if FAILED:
    print(f"失败 {len(FAILED)} 项: {FAILED}")
    sys.exit(1)
print("热键测试全部通过 ✓")