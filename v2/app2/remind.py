# -*- coding: utf-8 -*-
"""定时提醒：到点用托盘气泡提醒该换组了

设计要点
- 只读 Store，不改动值日数据；周末可跳过。
- 同一天同一个时间点最多提醒一次（键为 "日期 时:分"）。
- 触发窗口 5 分钟，程序休眠/卡顿后恢复也能补上。
- 与 ClassIsland 插件互不依赖：装了插件也可以用本机提醒。
"""
from __future__ import annotations

import datetime as dt
import logging
from typing import Iterable, List, Optional, Tuple

from PySide6.QtCore import QObject, QTimer, Signal

from .data import Store, split_members

FIRE_WINDOW = 5 * 60          # 到点后 5 分钟内都算数（秒）
TICK_MS = 20_000              # 每 20 秒检查一次，够准也很省电


def parse_times(text: str) -> List[str]:
    """把「07:40、08:00 12:30」这类文本解析成标准 HH:MM 列表"""
    if not text:
        return []
    buf = (text.replace("：", ":").replace("，", ",").replace("、", ",")
               .replace("；", ",").replace(";", ",")
               .replace("\n", ",").replace("\r", ",").replace(" ", ",")
               .replace("\t", ",").replace("/", ",").replace("|", ","))
    out: List[str] = []
    for chunk in buf.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if chunk.isdigit() and len(chunk) in (3, 4):
            chunk = f"{chunk[:-2]}:{chunk[-2:]}"
        try:
            hh, mm = chunk.split(":", 1)
            h, m = int(hh), int(mm)
        except (ValueError, AttributeError):
            continue
        if 0 <= h <= 23 and 0 <= m <= 59:
            one = f"{h:02d}:{m:02d}"
            if one not in out:
                out.append(one)
    return out


def in_silent_range(spec: str, when: dt.time) -> bool:
    """静音时段，如 "12:00-13:30"；跨零点也能处理"""
    spec = (spec or "").replace("：", ":").replace("—", "-")
    if "-" not in spec:
        return False
    a, b = spec.split("-", 1)
    try:
        start = dt.time.fromisoformat(a.strip())
        end = dt.time.fromisoformat(b.strip())
        if start.tzinfo or end.tzinfo:
            return False
    except ValueError:
        return False
    if start <= end:
        return start <= when < end
    return when >= start or when < end       # 跨零点


class ReminderService(QObject):
    """到点发信号，由主程序决定怎么弹（托盘气泡 / 自定义窗口）"""

    fire = Signal(str, str)          # 标题, 正文

    def __init__(self, store: Store, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.store = store
        self._fired: set = set()
        self._last_day = ""
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self.check)
        self.store.changed.connect(self.sync_timer)

    def sync_timer(self) -> None:
        active = self.enabled() and bool(parse_times(self.store.settings.get("remind_times") or ""))
        if active and not self._timer.isActive():
            self._timer.start()
            self.check()
        elif not active:
            self._timer.stop()

    # ---------------------------------------------------------------- 状态
    def enabled(self) -> bool:
        return bool(self.store.settings.get("remind_native", False))

    def _reset_if_new_day(self, today: str) -> None:
        if today != self._last_day:
            self._last_day = today
            self._fired.clear()

    def reset_fired(self) -> None:
        """改过提醒时间后调用，允许今天重新提醒"""
        self._fired.clear()
        self._last_day = ""
        self.sync_timer()

    # ---------------------------------------------------------------- 内容
    def message(self) -> str:
        """一行式提醒正文：教室值日：第2组 张三、李四 ｜ 清洁区：第1组 王五"""
        parts: List[str] = []
        show_members = bool(self.store.settings.get("show_members", True))
        for kind in self.store.visible_kinds:
            label = "教室值日" if kind == "classroom" else "清洁区"
            for group in self.store.duty_at(kind):
                names = ("、".join(split_members(group.get("members", "")))
                         if show_members else "姓名已隐藏")
                parts.append(f"{label}：{group.get('name', '') or '未命名小组'} "
                             f"{names or '未填写姓名'}")
        return " ｜ ".join(parts) or "今天还没有值日安排"

    # ---------------------------------------------------------------- 检查
    def _due_slots(self, now: dt.datetime) -> List[str]:
        """返回此刻应该提醒的时间点（已去重、已排除已提醒过的）"""
        slots = parse_times(str(self.store.settings.get("remind_times") or ""))
        due: List[str] = []
        for slot in slots:
            h, m = (int(x) for x in slot.split(":"))
            start = now.replace(hour=h, minute=m, second=0, microsecond=0)
            delta = (now - start).total_seconds()
            if 0 <= delta < FIRE_WINDOW and slot not in self._fired:
                due.append(slot)
        return due

    def check(self, now: Optional[dt.datetime] = None) -> List[str]:
        """检查并触发；返回本次实际触发的时刻，方便测试"""
        if not self.enabled():
            return []
        now = now or dt.datetime.now()
        today = now.date().isoformat()
        self._reset_if_new_day(today)
        if now.weekday() >= 5 and bool(self.store.settings.get("remind_skip_weekend", True)):
            return []
        if in_silent_range(str(self.store.settings.get("remind_silent") or ""), now.time()):
            return []
        hit = self._due_slots(now)
        if not hit:
            return []
        for slot in hit:
            self._fired.add(slot)
        logging.info("触发值日提醒：%s", "、".join(hit))
        self.fire.emit("值日提醒 · 该换组了", self.message())
        return hit
