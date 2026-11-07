# -*- coding: utf-8 -*-
"""数据模型 / 手动轮换 / 本地存储

v1.3 起改为手动值日板：
    current.classroom = 当前教室值日组 id
    current.cleaning  = 当前清洁区值日组 id
    点「换下一组」时，教室按小组列表正序前进一组，清洁区按倒序后退一组。
    不再按日期自动切换，也没有顺延/每日覆盖；程序重启后保持当前值日组。
    last_switch 记录最后一次换组时间，用来显示"距上次换组多久"。
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
import logging
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, Signal

APP_DIR_NAME = "ClassDuty"
CN_NUM = "一二三四五六七八九十"
WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
CLEAN_NONE = "__none__"   # 仅用于迁移旧版"不安排"数据
DATA_VERSION = 4
ADVANCE_COOLDOWN = 0.7    # 换组防连点：一次点击只前进一步


# ---------------------------------------------------------------- 路径 / 工具

def app_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_DIR_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def data_path() -> str:
    return os.path.join(app_dir(), "data.json")


def new_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:8]


def today_iso() -> str:
    return _dt.date.today().isoformat()


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def parse_date(s: str) -> Optional[_dt.date]:
    try:
        return _dt.date.fromisoformat(s)
    except Exception:
        return None


def parse_datetime(s: str) -> Optional[_dt.datetime]:
    try:
        return _dt.datetime.fromisoformat(s)
    except Exception:
        return None


def elapsed_since(iso: str) -> str:
    then = parse_datetime(iso or "")
    if then is None:
        return "尚未换组"
    now = _dt.datetime.now(then.tzinfo) if then.tzinfo else _dt.datetime.now()
    seconds = max(0, int((now - then).total_seconds()))
    if seconds < 60:
        return "刚刚"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} 分钟"
    hours = minutes // 60
    if hours < 24:
        rest = minutes % 60
        return f"{hours} 小时 {rest} 分钟" if rest else f"{hours} 小时"
    days = hours // 24
    rest = hours % 24
    return f"{days} 天 {rest} 小时" if rest else f"{days} 天"


def split_members(text: str) -> List[str]:
    """把成员文本拆成名字列表，支持 顿号/逗号/空格/换行/斜杠 分隔"""
    if not text:
        return []
    raw = text.replace("，", ",").replace("、", ",").replace("；", ",").replace(";", ",")
    raw = raw.replace("/", ",").replace("|", ",").replace("\n", ",").replace("\t", ",")
    raw = raw.replace(" ", ",")
    return [p.strip() for p in raw.split(",") if p.strip()]


# ---------------------------------------------------------------- 默认数据

def default_state() -> Dict[str, Any]:
    groups = [
        {"id": new_id("g"), "name": f"第{CN_NUM[i]}组", "members": ""}
        for i in range(6)
    ]
    current = {
        "classroom": groups[0]["id"] if groups else "",
        "cleaning": groups[-1]["id"] if groups else "",
    }
    return {
        "version": DATA_VERSION,
        "class_name": "本班",
        "groups": groups,
        "areas": [{"id": new_id("a"), "name": "清洁区"}],
        "current": current,
        "last_switch": now_iso(),
        "settings": {
            "always_on_top": True,
            "opacity": 0.82,
            "geometry": None,
            "autostart": False,
            "show_members": True,
            "setup_pending": False,
        },
    }


# ---------------------------------------------------------------- 当日结果

@dataclass
class DayPlan:
    date: str
    classroom: Optional[Dict[str, Any]]
    areas: List[Tuple[Dict[str, Any], Optional[Dict[str, Any]]]] = field(default_factory=list)

    @property
    def weekday_cn(self) -> str:
        d = parse_date(self.date)
        return WEEKDAY_CN[d.weekday()] if d else ""

    @property
    def date_cn(self) -> str:
        d = parse_date(self.date)
        return f"{d.month}月{d.day}日" if d else self.date


# ---------------------------------------------------------------- Store

class Store(QObject):
    """数据仓库：当前值日组、手动换组、本地存储、导入导出"""

    changed = Signal()

    def __init__(self, path: Optional[str] = None):
        super().__init__()
        self.path = path or data_path()
        self.state: Dict[str, Any] = self._load()
        self._last_action_at = {"both": 0.0, "classroom": 0.0, "cleaning": 0.0}

    # ---------- 加载 / 保存 ----------
    def _load(self) -> Dict[str, Any]:
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return self._migrate(data)
        except Exception:
            # 数据损坏时备份，避免覆盖用户原始文件
            try:
                if os.path.exists(self.path):
                    os.replace(self.path, self.path + ".broken")
            except Exception:
                pass
        return default_state()

    def _migrate(self, data: Dict[str, Any]) -> Dict[str, Any]:
        base = default_state()
        if not isinstance(data, dict):
            return base
        out = dict(base)
        out.update({k: v for k, v in data.items() if k in base})
        out["version"] = DATA_VERSION

        out["groups"] = [
            {
                "id": str(g["id"]),
                "name": str(g.get("name") or ""),
                "members": str(g.get("members") or ""),
            }
            for g in data.get("groups", [])
            if isinstance(g, dict) and g.get("id")
        ]

        # 只有一个清洁区：旧版多个区域保留第一个
        raw_areas = [a for a in data.get("areas", []) if isinstance(a, dict) and a.get("id")]
        if raw_areas:
            area = {
                "id": str(raw_areas[0]["id"]),
                "name": str(raw_areas[0].get("name") or "清洁区"),
            }
        else:
            area = {"id": new_id("a"), "name": "清洁区"}
        out["areas"] = [area]

        st = base["settings"].copy()
        st.update(data.get("settings") or {})
        # v4 默认更透明；旧版默认 0.90 的窗口升上来时自动调整为 0.82
        try:
            old_ver = int(data.get("version", 0) or 0)
        except Exception:
            old_ver = 0
        if old_ver < 4:
            try:
                if abs(float(st.get("opacity", 0.9)) - 0.90) < 1e-6:
                    st["opacity"] = 0.82
            except Exception:
                pass
        out["settings"] = st

        groups = out["groups"]
        raw_current = data.get("current")
        ids = {g["id"] for g in groups}
        if isinstance(raw_current, dict) and ids & {
                raw_current.get("classroom"), raw_current.get("cleaning")}:
            out["current"] = self._normalize_current(raw_current, groups)
        else:
            out["current"] = self._legacy_current(data, groups, area)

        last = data.get("last_switch")
        out["last_switch"] = str(last) if parse_datetime(str(last or "")) else now_iso()
        return out

    @staticmethod
    def _normalize_current(raw: Dict[str, Any], groups: List[Dict[str, Any]]) -> Dict[str, str]:
        if not groups:
            return {"classroom": "", "cleaning": ""}
        ids = {g["id"] for g in groups}
        cid = raw.get("classroom") if isinstance(raw, dict) else None
        qid = raw.get("cleaning") if isinstance(raw, dict) else None
        return {
            "classroom": cid if cid in ids else groups[0]["id"],
            "cleaning": qid if qid in ids else groups[-1]["id"],
        }

    @staticmethod
    def _legacy_delay_total(delays: Any, date_iso: str, kind: str) -> int:
        total = 0
        if not isinstance(delays, dict):
            return 0
        for d, v in delays.items():
            if not isinstance(d, str) or d >= date_iso:
                continue
            try:
                if isinstance(v, dict):
                    total += int(v.get(kind, 0) or 0)
                else:
                    total += int(v)
            except Exception:
                pass
        return total

    def _legacy_current(self, data: Dict[str, Any], groups: List[Dict[str, Any]],
                        area: Dict[str, Any]) -> Dict[str, str]:
        """把旧版按日期轮换的"今天"结果固化为新的当前值日组"""
        if not groups:
            return {"classroom": "", "cleaning": ""}
        date_iso = today_iso()
        try:
            day_idx = int(data.get("start_index", 0) or 0)
        except Exception:
            day_idx = 0
        start = parse_date(str(data.get("start_date") or ""))
        if start:
            day_idx += (_dt.date.today() - start).days
        c_delay = self._legacy_delay_total(data.get("delays"), date_iso, "classroom")
        q_delay = self._legacy_delay_total(data.get("delays"), date_iso, "cleaning")
        idx = day_idx - c_delay

        ov = data.get("overrides")
        ov = (ov.get(date_iso) or {}) if isinstance(ov, dict) else {}
        ov = ov if isinstance(ov, dict) else {}
        ids = {g["id"] for g in groups}

        classroom = None
        cid = ov.get("classroom")
        if cid in ids:
            classroom = next(g for g in groups if g["id"] == cid)
        if classroom is None:
            classroom = groups[idx % len(groups)]

        cleaning = None
        area_map = ov.get("areas") if isinstance(ov.get("areas"), dict) else {}
        qid = area_map.get(area["id"])
        if qid in ids:
            cleaning = next(g for g in groups if g["id"] == qid)
        if cleaning is None:
            # 旧版 CLEAN_NONE（不安排）在手动模式里恢复为自动镜像组，避免卡在空值
            cleaning = groups[(len(groups) - 1 - (day_idx - q_delay)) % len(groups)]
        return {"classroom": classroom["id"], "cleaning": cleaning["id"]}

    def save(self) -> None:
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.state, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def touch(self) -> None:
        """数据变化：保存并通知界面刷新"""
        self.save()
        self.changed.emit()

    # ---------- 快捷属性 ----------
    @property
    def groups(self) -> List[Dict[str, Any]]:
        return self.state["groups"]

    @property
    def areas(self) -> List[Dict[str, Any]]:
        return self.state["areas"]

    @property
    def cleaning_area(self) -> Dict[str, Any]:
        if not self.areas:
            self.areas.append({"id": new_id("a"), "name": "清洁区"})
        return self.areas[0]

    @property
    def settings(self) -> Dict[str, Any]:
        return self.state["settings"]

    @property
    def class_name(self) -> str:
        return self.state.get("class_name") or "本班"

    @property
    def last_switch_text(self) -> str:
        return elapsed_since(str(self.state.get("last_switch") or ""))

    def group_by_id(self, gid: Optional[str]) -> Optional[Dict[str, Any]]:
        if not gid:
            return None
        for g in self.groups:
            if g.get("id") == gid:
                return g
        return None

    def area_by_id(self, aid: Optional[str]) -> Optional[Dict[str, Any]]:
        if not aid:
            return None
        for a in self.areas:
            if a.get("id") == aid:
                return a
        return None

    def _group_pos(self, gid: Optional[str]) -> int:
        for i, g in enumerate(self.groups):
            if g.get("id") == gid:
                return i
        return -1

    def _current_pair(self) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        groups = self.groups
        if not groups:
            return None, None
        current = self.state.get("current") or {}
        classroom = self.group_by_id(current.get("classroom")) or groups[0]
        cleaning = self.group_by_id(current.get("cleaning")) or groups[-1]
        return classroom, cleaning

    # ---------- 轮换计算 ----------
    def resolve(self) -> DayPlan:
        classroom, cleaning = self._current_pair()
        plan = DayPlan(date=today_iso(), classroom=classroom)
        for area in self.areas:
            plan.areas.append((area, cleaning))
        return plan

    def next_steps(self, count: int = 14) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
        """从当前开始，模拟接下来每次手动换组的结果（第 0 项为当前）"""
        groups = self.groups
        if not groups:
            return []
        classroom, cleaning = self._current_pair()
        ci = self._group_pos(classroom.get("id")) if classroom else -1
        qi = self._group_pos(cleaning.get("id")) if cleaning else -1
        if ci < 0:
            ci = 0
        if qi < 0:
            qi = len(groups) - 1
        steps: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
        for _ in range(count):
            steps.append((groups[ci % len(groups)], groups[qi % len(groups)]))
            ci += 1
            qi -= 1
        return steps

    # ---------- 手动换组 ----------
    def set_current_classroom(self, group_id: Optional[str]) -> None:
        g = self.group_by_id(group_id)
        if not g:
            return
        self.state.setdefault("current", {})["classroom"] = g["id"]
        self.state["last_switch"] = now_iso()
        self.touch()

    def set_current_cleaning(self, group_id: Optional[str]) -> None:
        g = self.group_by_id(group_id)
        if not g:
            return
        self.state.setdefault("current", {})["cleaning"] = g["id"]
        self.state["last_switch"] = now_iso()
        self.touch()

    def advance(self, kind: str = "both", guard: bool = True) -> bool:
        """手动换组：教室正序 +1，清洁区倒序 -1

        kind: both / classroom / cleaning，可只换其中一项。
        guard=True 时做 0.7 秒防连点，避免触屏一次点击产生多次换组。
        返回是否真的换组。
        """
        if kind not in ("both", "classroom", "cleaning"):
            raise ValueError(kind)
        groups = self.groups
        if not groups:
            return False
        now = time.monotonic()
        if guard and now - self._last_action_at.get(kind, 0.0) < ADVANCE_COOLDOWN:
            logging.info("忽略重复换组请求（%s，%.2f 秒内）",
                         kind, now - self._last_action_at.get(kind, 0.0))
            return False
        self._last_action_at[kind] = now

        classroom, cleaning = self._current_pair()
        ci = self._group_pos(classroom.get("id")) if classroom else 0
        qi = self._group_pos(cleaning.get("id")) if cleaning else len(groups) - 1
        if ci < 0:
            ci = 0
        if qi < 0:
            qi = len(groups) - 1
        new_classroom = groups[(ci + 1) % len(groups)] \
            if kind in ("both", "classroom") else classroom
        new_cleaning = groups[(qi - 1) % len(groups)] \
            if kind in ("both", "cleaning") else cleaning
        self.state["current"] = {
            "classroom": new_classroom["id"],
            "cleaning": new_cleaning["id"],
        }
        self.state["last_switch"] = now_iso()
        logging.info("手动换组(%s)：教室 %s / 清洁区 %s -> %s / %s",
                     kind,
                     classroom.get("name", "") if classroom else "",
                     cleaning.get("name", "") if cleaning else "",
                     new_classroom.get("name", ""), new_cleaning.get("name", ""))
        self.touch()
        return True

    # ---------- 组 / 区域维护 ----------
    def add_group(self, name: str = "", members: str = "") -> Dict[str, Any]:
        n = len(self.groups) + 1
        default = f"第{CN_NUM[n - 1]}组" if n <= len(CN_NUM) else f"第{n}组"
        g = {"id": new_id("g"), "name": name or default, "members": members}
        self.groups.append(g)
        self.touch()
        return g

    def update_group(self, gid: str, name: Optional[str] = None, members: Optional[str] = None) -> None:
        g = self.group_by_id(gid)
        if not g:
            return
        if name is not None:
            g["name"] = name
        if members is not None:
            g["members"] = members
        self.touch()

    def _fix_current(self) -> None:
        groups = self.groups
        current = self.state.setdefault("current", {})
        ids = {g["id"] for g in groups}
        if groups:
            if current.get("classroom") not in ids:
                current["classroom"] = groups[0]["id"]
            if current.get("cleaning") not in ids:
                current["cleaning"] = groups[-1]["id"]
        else:
            current["classroom"] = ""
            current["cleaning"] = ""
        self.state["current"] = current

    def remove_group(self, gid: str) -> None:
        self.state["groups"] = [g for g in self.groups if g.get("id") != gid]
        self._fix_current()
        self.touch()

    def move_group(self, gid: str, delta: int) -> None:
        ids = [g["id"] for g in self.groups]
        if gid not in ids:
            return
        i = ids.index(gid)
        j = i + delta
        if 0 <= j < len(self.groups):
            self.groups[i], self.groups[j] = self.groups[j], self.groups[i]
            self.touch()

    def update_area(self, aid: str, name: str) -> None:
        a = self.area_by_id(aid)
        if a:
            a["name"] = name
            self.touch()

    # ---------- 导入 / 导出（迁移用） ----------
    def export_to(self, path: str) -> Tuple[bool, str]:
        """把当前全部数据导出为一个 JSON 文件"""
        try:
            data = copy.deepcopy(self.state)
            st = data.setdefault("settings", {})
            st["geometry"] = None
            st["setup_pending"] = False
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            return True, path
        except Exception as e:
            return False, str(e)

    def import_from(self, path: str) -> Tuple[bool, str]:
        """从导出的 JSON 文件恢复数据；成功后自动覆盖当前数据并刷新界面"""
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except UnicodeDecodeError:
            try:
                with open(path, "r", encoding="utf-8-sig") as f:
                    data = json.load(f)
            except Exception as e:
                return False, f"文件读取失败：{e}"
        except Exception as e:
            return False, f"文件读取失败：{e}"

        if not isinstance(data, dict) or "groups" not in data:
            return False, "这不是「值日安排」导出的数据文件"

        backup = ""
        try:
            if os.path.exists(self.path):
                backup = self.path + ".before-import"
                import shutil
                shutil.copyfile(self.path, backup)
        except Exception:
            backup = ""

        new_state = self._migrate(data)
        new_state["settings"]["geometry"] = None
        new_state["settings"]["setup_pending"] = False
        self.state = new_state
        self.save()
        self.changed.emit()

        classroom, cleaning = self._current_pair()
        msg = f"已导入 {len(self.groups)} 个小组，清洁区名称：「{self.cleaning_area.get('name') or '清洁区'}」"
        if classroom and cleaning:
            msg += f"\n当前值日：教室 {classroom.get('name', '')} / 清洁区 {cleaning.get('name', '')}"
        if backup:
            msg += f"\n原数据已备份为：{os.path.basename(backup)}"
        return True, msg

    # ---------- 设置 ----------
    def set_setting(self, key: str, value: Any, notify: bool = True) -> None:
        self.settings[key] = value
        if notify:
            self.touch()
        else:
            self.save()
