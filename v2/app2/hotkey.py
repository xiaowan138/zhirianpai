# -*- coding: utf-8 -*-
"""全局热键：穿透锁定后的「逃生门」

锁定穿透 = 窗口点不到、托盘图标又可能被 Win11 收进溢出区，
所以必须有一条完全不依赖界面元素的解锁通道：系统级热键。

只用 ctypes + Qt 的原生事件过滤器，不引第三方库（键盘钩子会被杀软拦）。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import logging
from typing import Callable, Dict, Optional

from PySide6.QtCore import QAbstractNativeEventFilter

WM_HOTKEY = 0x0312

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000

VK_CODES: Dict[str, int] = {
    "L": 0x4C, "K": 0x4B, "J": 0x4A, "U": 0x55, "P": 0x50,
    "0": 0x30, "1": 0x31, "2": 0x32, "3": 0x33,
    "F8": 0x77, "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
}

MOD_NAMES = {"ctrl": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT}

# 默认解锁热键：Ctrl+Alt+L（L = Lock/解锁）
DEFAULT_HOTKEY = ("ctrl", "alt", "L")


def describe(hotkey=("ctrl", "alt", "L")) -> str:
    """Ctrl+Alt+L 这种可读写法"""
    key = hotkey[-1]
    mods = hotkey[:-1]
    words = []
    for m in mods:
        words.append({"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift"}[m])
    words.append(key if len(key) > 1 else key)
    return "+".join(words)


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self) -> None:
        super().__init__()
        self._handlers: Dict[int, Callable[[], None]] = {}

    def add(self, hid: int, fn: Callable[[], None]) -> None:
        self._handlers[hid] = fn

    def nativeEventFilter(self, event_type, message):  # noqa: N802 (Qt 命名)
        try:
            if event_type in ("windows_generic_MSG", "windows_dispatcher_MSG"):
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    fn = self._handlers.get(int(msg.wParam))
                    if fn is not None:
                        fn()
                        return True, 0
        except Exception:
            logging.exception("热键事件处理失败")
        return False, 0


class HotkeyManager:
    """注册/注销全局热键；注册失败（被占用）会返回 False，由调用方降级"""

    def __init__(self, app) -> None:
        self._app = app
        self._filter: Optional[_HotkeyFilter] = None
        self._registered: Dict[int, int] = {}   # hid -> modifiers|vk 记录，便于注销
        self._next_id = 0xB200

    # ------------------------------------------------------------------ 内部
    def _ensure_filter(self) -> _HotkeyFilter:
        if self._filter is None:
            self._filter = _HotkeyFilter()
            self._app.installNativeEventFilter(self._filter)
        return self._filter

    def register(self, hotkey, callback: Callable[[], None]) -> bool:
        """hotkey 形如 ("ctrl", "alt", "L")；成功返回 True"""
        try:
            key = str(hotkey[-1]).upper()
            vk = VK_CODES.get(key)
            if vk is None:
                logging.warning("不支持的热键按键：%s", key)
                return False
            mods = MOD_NOREPEAT
            for m in hotkey[:-1]:
                mods |= MOD_NAMES.get(str(m).lower(), 0)
            self._next_id += 1
            hid = self._next_id
            ok = bool(ctypes.windll.user32.RegisterHotKey(None, hid, mods, vk))
            if not ok:
                logging.info("热键 %s 注册失败（可能被其它程序占用）", describe(hotkey))
                return False
            self._ensure_filter().add(hid, callback)
            self._registered[hid] = vk
            logging.info("热键 %s 已注册", describe(hotkey))
            return True
        except Exception:
            logging.exception("注册热键出错")
            return False

    def unregister_all(self) -> None:
        for hid in list(self._registered):
            try:
                ctypes.windll.user32.UnregisterHotKey(None, hid)
            except Exception:
                pass
        self._registered.clear()
        if self._filter is not None:
            try:
                self._app.removeNativeEventFilter(self._filter)
            except Exception:
                pass
            self._filter = None