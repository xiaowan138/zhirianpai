# -*- coding: utf-8 -*-
"""V2 数据模型与本地存储

与 v1 完全独立：独立目录 %APPDATA%\\ClassDuty2、独立 schema。
数据形状（schema 1）::

    {
      "version": 1,
      "groups":    [{"id": "g1", "name": "第1组", "members": "张三、李四"}],
      "q_groups":  [],            # separate 模式下清洁区名单
      "areas":     [{"id": "a1", "name": "东侧走廊"}],
      "current":   {"classroom": "g1", "cleaning": "g1"},
      "last_switch": "2026-12-11T10:00:00",
      "settings": {...},
      "security": {"enabled": false, ...},
      "history": [...]
    }
"""
from __future__ import annotations

import copy
import datetime as _dt
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import tempfile
import uuid
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, Signal

from . import APP_DIR_NAME, DATA_VERSION

ADVANCE_COOLDOWN = 0.7
HISTORY_LIMIT = 200
PASSWORD_ITERATIONS = 200_000
GROUP_MODES = ("shared", "separate")
SINGLE = "single"
DUAL = "dual"
DUAL_MODES = ("side", "stack", "current_next")


# ---------------------------------------------------------------- 路径

def app_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, APP_DIR_NAME)
    os.makedirs(d, exist_ok=True)
    return d


def data_path() -> str:
    return os.path.join(app_dir(), "data.json")


def background_path() -> str:
    return os.path.join(app_dir(), "background.png")


def export_path_default() -> str:
    return os.path.join(os.path.expanduser("~"), "Desktop", "值日安排配置.dutycfg")


# ---------------------------------------------------------------- 工具

def new_id(prefix: str) -> str:
    return prefix + uuid.uuid4().hex[:8]


def now_iso() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def parse_dt(s: str) -> Optional[_dt.datetime]:
    try:
        return _dt.datetime.fromisoformat(s)
    except Exception:
        return None


def elapsed_text(iso: str) -> str:
    """「距上次换组」的中文时长"""
    then = parse_dt(iso or "")
    if then is None:
        return "尚未换组"
    now = _dt.datetime.now(then.tzinfo) if then.tzinfo else _dt.datetime.now()
    sec = max(0, int((now - then).total_seconds()))
    if sec < 60:
        return "刚刚"
    mins = sec // 60
    if mins < 60:
        return f"{mins} 分钟"
    hours = mins // 60
    if hours < 24:
        rest = mins % 60
        return f"{hours} 小时 {rest} 分钟" if rest else f"{hours} 小时"
    days = hours // 24
    rest = hours % 24
    return f"{days} 天 {rest} 小时" if rest else f"{days} 天"


def split_members(text: str) -> List[str]:
    """支持 顿号/逗号/分号/空格/换行/斜杠/竖线 分隔"""
    if not text:
        return []
    buf = text.replace("、", ",").replace("，", ",").replace("；", ",").replace(";", ",")
    buf = buf.replace("/", ",").replace("|", ",").replace("｜", ",")
    buf = buf.replace("\r", "\n").replace("\n", ",").replace("\t", ",")
    return [x for chunk in buf.split(",") for x in chunk.split()]


def members_text(names: List[str]) -> str:
    return "、".join(names)


def clean_name(name: str) -> str:
    """去掉前导「第」「第x组」之类多余修饰，只保留显示名"""
    n = (name or "").strip()
    return n


_ROSTER_PREFIX = re.compile(
    r"^\s*(?:\d{1,4}\s*[.、．,，:：)\-]\s*|[（(]\s*\d{1,4}\s*[)）]\s*|"
    r"\d{1,12}\s*号\s*|\d{2,12}\s*[ \-]+\s*|[①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳]\s*)"
)


def clean_roster_text(text: str) -> str:
    """清理老师常粘贴的名单：去掉学号/序号前缀、常见表头与多余空白。

    支持 "1. 张三"、"01 李四"、"2024003 王五"、"10、钱七"、"④赵六"、
    "01 张三 02 李四" 这类 Excel 学号+姓名混排，整理成纯姓名（顿号分隔）。
    一行内多个姓名仍会保持在同一行，供「一行一组」或按人数分组使用。
    """
    import re as _re

    def clean_token(tok: str) -> str:
        tok = tok.strip().strip('"\'')
        tok = _ROSTER_PREFIX.sub("", tok).strip()
        return tok

    out = []
    for raw in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line in ("姓名", "名字", "成员", "学生", "学生姓名", "名单"):
            continue
        line = line.replace("\t", " ").strip(' "\'')
        # 按常见分隔符切 token，保留「一行一组」的行结构
        tokens = [t for t in _re.split(r"[\s,，、;；/|｜]+", line) if t]
        cleaned = []
        for i, tok in enumerate(tokens):
            t = clean_token(tok)
            if not t or (t.isdigit() and len(t) <= 12):
                # 单独的学号/序号 token（后面还有姓名）直接丢弃
                if t.isdigit() and i + 1 < len(tokens):
                    continue
                if not t:
                    continue
            cleaned.append(t)
        if cleaned:
            out.append("、".join(cleaned))
    return "\n".join(out)


# ---------------------------------------------------------------- 默认值

def default_settings() -> Dict[str, Any]:
    return {
        # 外观
        "skin": "glass",
        "opacity": 0.65,
        "always_on_top": False,
        "show_classroom": True,
        "show_cleaning": True,
        "cleaning_paired": False,
        "show_members": True,
        "show_area_name": False,
        "show_group_name": True,
        "show_elapsed": True,
        "show_weekday": True,
        "show_date": True,
        "background_image": "",
        "background_dim": 0.35,
        # 布局
        "layout": SINGLE,             # single / dual
        "dual_mode": "current_next",  # side / stack / current_next / paired
        "float_scale": 1.0,
        "float_radius": -1,           # -1=跟随主题；0..40 自定义圆角
        "float_resize_locked": False, # 锁定悬浮窗放大缩小
        "float_pos": None,            # [x, y]
        "float_size": [360, 0],       # 0 = 自适应高度
        # 行为
        "group_mode": "shared",
        "cleaning_direction": "forward",
        "autostart": False,
        "float_switch_locked": False,
        "position_locked": False,
        "click_through": False,
        "web_only_switch": False,        # 仅网页可换组：禁用本机手动换组并暂停自动换组
        "menu_shortcut": "Ctrl+Alt+D",
        # 密码
        "lock_scope": "admin",        # admin / admin_switch / all
        "gesture_enabled": False,
        # 动画
        "anim_enabled": True,
        "anim_splash": True,
        "anim_switch": True,
        "anim_entrance": True,
        "anim_reminder": True,
        "anim_low_power": False,
        # 提醒
        "remind_native": False,
        "remind_classisland": False,
        "remind_times": "",
        "remind_silent": "12:00-13:30",
        "remind_skip_weekend": True,
        # AI
        "ai_enabled": False,
        "ai_provider": "openai",      # openai / ollama
        "ai_endpoint": "",
        "ai_model": "",
        "ai_key": "",
        "ai_local_model": "",
        "ai_local_endpoint": "",
        "ai_online_endpoint": "",
        "ai_online_model": "",
        "ai_search": False,
        # 更新
        "update_check": True,
        "update_auto": False,
        "update_mirrors": True,
        # 引导
        "onboard_done": False,
        "tray_hint_done": False,
    }


def default_state() -> Dict[str, Any]:
    groups = [
        {"id": "g1", "name": "第1组", "members": "张三、李四、王五"},
        {"id": "g2", "name": "第2组", "members": "赵六、孙七、周八"},
        {"id": "g3", "name": "第3组", "members": "吴九、郑十、冯十一"},
    ]
    return {
        "version": DATA_VERSION,
        "groups": groups,
        "q_groups": copy.deepcopy(groups),
        "areas": [{"id": "a1", "name": "东侧走廊"}],
        "current": {"classroom": "g1", "cleaning": "g1"},
        "last_switch": "",
        "settings": default_settings(),
        "security": {"enabled": False, "gesture": "", "salt": "", "hash": "",
                     "iterations": PASSWORD_ITERATIONS},
        "history": [],
        "penalty_group": {"name": "被罚小组", "members": ""},
        "penalty_duty": "",
        "penalty_undo": [],
    }


# ---------------------------------------------------------------- Store

class Store(QObject):
    changed = Signal()
    data_reloaded = Signal()
    save_failed = Signal(str)

    def __init__(self, path: Optional[str] = None):
        super().__init__()
        self.path = path or data_path()
        self.state: Dict[str, Any] = default_state()
        self._advance_lock = 0.0
        self.load()

    # -------------------------------------------------- 读写
    def load(self) -> None:
        self.load_error = ""
        self._last_save_error = ""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict) or not isinstance(raw.get("groups"), list) or not raw["groups"]:
                raise ValueError("名单数据格式不正确")
            self.state = self._normalize(raw)
            # Local round adjustments are deliberately excluded from transfers.
            pending = raw.get("temporary", {})
            if isinstance(pending, dict):
                self.state["temporary"] = {k: {g: m for g, m in entries.items()
                    if isinstance(m, str)} for k, entries in pending.items()
                    if k in ("classroom", "cleaning") and isinstance(entries, dict)}
            self.state["web_receipt"] = raw.get("web_receipt", "")
            self.state["penalty_group"] = self._norm_penalty_group(raw.get("penalty_group"))
            duty = raw.get("penalty_duty")
            if isinstance(duty, list):
                # V2.0.8 及更早把接管区域存成列表；现在同一时间只允许一个区域。
                duty = next((k for k in ("classroom", "cleaning") if k in duty), "")
            self.state["penalty_duty"] = (
                duty if duty in ("classroom", "cleaning") and self.penalty_group else "")
        except FileNotFoundError:
            self.state = default_state()
        except Exception as e:
            self.load_error = f"无法读取班级数据，已保留原文件。\n{self.path}\n{e}"
            logging.error("班级数据读取失败，已暂停写入")

    def save(self) -> bool:
        if self.load_error:
            return False
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.state, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
            self._last_save_error = ""
            return True
        except Exception as e:
            logging.error("保存失败: %s", e)
            if self._last_save_error != str(e):
                self._last_save_error = str(e)
                self.save_failed.emit(f"更改尚未保存到磁盘。\n{e}")
            return False

    def replace_roster(self, candidate, *, web_receipt=None, keep_round=False):
        """Back up the previous roster without passwords or model settings."""
        previous = self.state
        if self.has_custom_roster:
            directory = os.path.dirname(os.path.abspath(self.path))
            try:
                with tempfile.NamedTemporaryFile(dir=directory, delete=False, suffix=".json") as tmp:
                    path = tmp.name
                try:
                    ok, message = self.export_to(path)
                    if not ok:
                        raise OSError(message)
                    os.replace(path, self.path + ".before-import.json")
                finally:
                    if os.path.exists(path):
                        os.remove(path)
            except OSError:
                return False, "无法备份现有名单，未执行替换。"
        if web_receipt is None and not keep_round:
            candidate.pop("temporary", None)
        candidate["web_receipt"] = web_receipt or previous.get("web_receipt", "")
        self.state = candidate
        if not self.save():
            self.state = previous
            return False, "无法保存新名单，已保留原数据。"
        self.changed.emit()
        return True, ""

    def _normalize(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        st = default_state()
        if isinstance(raw, dict) and isinstance(raw.get('bench'), dict):
            st['bench'] = {k:list(v) for k,v in raw['bench'].items() if k in ('groups','q_groups')
                           and isinstance(v,list) and all(isinstance(n,str) for n in v)}
        if not isinstance(raw, dict):
            return st
        # 分组
        for key, fallback in (("groups", "groups"), ("q_groups", "groups")):
            src = raw.get(key)
            if isinstance(src, list) and src:
                st[key] = self._norm_groups(src)
            elif key == "groups":
                st[key] = st["groups"]
            else:
                st[key] = copy.deepcopy(st["groups"])
        areas = raw.get("areas")
        if isinstance(areas, list) and areas:
            fixed = []
            for a in areas:
                if not isinstance(a, dict):
                    continue
                fixed.append({"id": a.get("id") or new_id("a"),
                              "name": clean_name(a.get("name") or "清洁区")})
            if fixed:
                st["areas"] = fixed
        cur = raw.get("current")
        if isinstance(cur, dict):
            st["current"] = {"classroom": cur.get("classroom"),
                             "cleaning": cur.get("cleaning")}
        st["last_switch"] = raw.get("last_switch") or ""
        # 设置合并（缺项补默认）
        sets = raw.get("settings")
        if isinstance(sets, dict):
            for k, v in sets.items():
                default = st["settings"].get(k)
                if k in ("opacity", "float_scale"):
                    low, high = (0.3, 1.0) if k == "opacity" else (0.75, 1.5)
                    if type(v) in (int, float) and low <= v <= high:
                        st["settings"][k] = float(v)
                elif k == "float_radius":
                    if type(v) is int and -1 <= v <= 40:
                        st["settings"][k] = v
                elif k == "geometry":
                    if isinstance(v, list) and len(v) == 4 and all(type(n) is int and abs(n) < 100000 for n in v):
                        st["settings"][k] = v
                elif k in st["settings"] and (default is None or type(v) is type(default)):
                    st["settings"][k] = v
        from .theme import get as get_skin
        st["settings"]["skin"] = get_skin(st["settings"]["skin"]).key
        sec = raw.get("security")
        if isinstance(sec, dict):
            st["security"].update({k: sec.get(k, st["security"][k])
                                   for k in st["security"]})
        hist = raw.get("history")
        if isinstance(hist, list):
            st["history"] = [h for h in hist if isinstance(h, dict)][:HISTORY_LIMIT]
        st["version"] = DATA_VERSION
        self._fix_current(st)
        return st

    @staticmethod
    def _norm_groups(raw: List[Any]) -> List[Dict[str, Any]]:
        out = []
        for i, g in enumerate(raw):
            if not isinstance(g, dict) or not isinstance(g.get("name", ""), str):
                raise ValueError("小组名称格式不正确")
            mem = g.get("members", "")
            if not isinstance(mem, (str, list)):
                raise ValueError("小组成员格式不正确")
            if isinstance(mem, list):
                mem = members_text([str(x).strip() for x in mem if str(x).strip()])
            out.append({
                "id": g.get("id") or new_id("g"),
                "name": clean_name(g.get("name") or f"第{i + 1}组"),
                "members": str(mem),
            })
        return out or default_state()["groups"]

    @staticmethod
    def _norm_penalty(raw: Any) -> List[str]:
        """规范化被罚同学姓名（去重、去空白、限长）。"""
        if isinstance(raw, str):
            items = split_members(raw)
        elif isinstance(raw, list):
            items = [str(x).strip() for x in raw if isinstance(x, (str, int, float))]
        else:
            items = []
        out: List[str] = []
        for n in items:
            n = clean_name(n)[:40]
            if n and n not in out:
                out.append(n)
        return out[:60]

    def _fix_current(self, st: Dict[str, Any]) -> None:
        if not st["settings"].get("show_classroom", True) and not st["settings"].get("show_cleaning", True):
            st["settings"]["show_classroom"] = True
        cg = [g["id"] for g in st["groups"]]
        cleaning = "q_groups" if st["settings"].get("group_mode") == "separate" else "groups"
        qg = [g["id"] for g in st[cleaning]]
        cur = st["current"]
        if cur.get("classroom") not in cg:
            cur["classroom"] = cg[0] if cg else None
        if cur.get("cleaning") not in qg:
            cur["cleaning"] = qg[0] if qg else None

    def touch(self) -> None:
        self.save()
        self.changed.emit()

    # -------------------------------------------------- 只读属性
    @property
    def settings(self) -> Dict[str, Any]:
        return self.state["settings"]

    @property
    def security(self) -> Dict[str, Any]:
        return self.state["security"]

    @property
    def history(self) -> List[Dict[str, Any]]:
        return self.state["history"]

    def groups_for(self, kind: str) -> List[Dict[str, Any]]:
        if kind == "cleaning" and self.settings.get("group_mode") == "separate":
            return self.state["q_groups"]
        return self.state["groups"]

    def group_by_id(self, gid: Optional[str],
                    target: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """v1 兼容：第二个参数是 classroom/cleaning 目标池"""
        if not gid:
            return None
        if target in ("cleaning", "classroom", "shared"):
            pools = [self.groups_for(target)]
        else:
            pools = [self.state["groups"], self.state["q_groups"]]
        for lst in pools:
            for g in lst:
                if g["id"] == gid:
                    return g
        return None

    def group_index(self, gid: Optional[str]) -> int:
        for i, g in enumerate(self.state["groups"]):
            if g["id"] == gid:
                return i
        return -1

    def cleaning_group_index(self, gid: Optional[str]) -> int:
        for i, g in enumerate(self.groups_for("cleaning")):
            if g["id"] == gid:
                return i
        return -1

    @property
    def show_classroom(self) -> bool:
        return bool(self.settings.get("show_classroom", True)) or not self.show_cleaning

    @property
    def show_cleaning(self) -> bool:
        return bool(self.settings.get("show_cleaning", True))

    @property
    def visible_kinds(self):
        return tuple(kind for kind, shown in (("classroom", self.show_classroom),
                                              ("cleaning", self.show_cleaning)) if shown)

    @property
    def display_scope(self):
        return "both" if self.show_classroom and self.show_cleaning else self.visible_kinds[0]

    def set_display_scope(self, scope):
        if scope not in ("both", "classroom", "cleaning"):
            raise ValueError("请选择显示范围")
        self.settings.update(show_classroom=scope != "cleaning", show_cleaning=scope != "classroom")
        self.touch()

    def current_classroom(self) -> Optional[Dict[str, Any]]:
        return self.effective("classroom", self._group_at("classroom", 0))

    def current_cleaning(self) -> Optional[Dict[str, Any]]:
        return self.effective("cleaning", self._group_at("cleaning", 0))

    def next_group(self, kind: str = "classroom") -> Optional[Dict[str, Any]]:
        return self._group_at(kind, self.group_count(kind))

    def group_count(self, kind):
        paired = self.paired if kind == "classroom" else self.settings.get("cleaning_paired", False)
        return 2 if paired and len(self.groups_for(kind)) > 1 else 1

    @property
    def paired(self):
        return (self.settings.get("layout") == "dual" and self.settings.get("dual_mode") == "paired"
                and len(self.groups) > 1)

    def classroom_at(self, step=0):
        return self.duty_at("classroom", step)

    def duty_at(self, kind, step=0):
        if kind not in self.visible_kinds or not self.groups_for(kind):
            return []
        if step == 0 and self.penalty_duty_active(kind):
            base = self._group_at(kind, 0)
            return [self.effective(kind, base)] if base else []
        count = self.group_count(kind)
        groups = [self._group_at(kind, step * count + i) for i in range(count)]
        return groups if step else [self.effective(kind, group) for group in groups]

    def effective(self, kind, group):
        if group and self.penalty_duty_active(kind):
            pg = self.penalty_group
            if pg:
                # 被罚小组接管该区域值日：成员取当前被罚小组，标题仍是教室值日 / 清洁区。
                return dict(group, members=pg["members"], temporary=True, penalty=True)
        changes = self.state.get("temporary", {}).get(kind, {})
        if group and group["id"] in changes:
            return dict(group, members=changes[group["id"]], temporary=True)
        return group

    def adjust_round(self, kind, gid, text):
        if kind not in self.visible_kinds or gid not in [g["id"] for g in self.duty_at(kind)]:
            raise ValueError("当前小组已变化，请重新选择。")
        # 编辑当前显示的值日名单（含被罚值日）时，先从「被罚小组接管」回到正式小组再做临时调整。
        if self.penalty_duty_active(kind):
            self._drop_penalty_duty(kind)
        changes = self.state.setdefault("temporary", {}).setdefault(kind, {})
        if text is None:
            changes.pop(gid, None)
        else:
            if not isinstance(text, str) or len(text) > 1000 or any(c in text for c in '<>'):
                raise ValueError("请填写不超过 1000 字的纯文本名单。")
            changes[gid] = members_text(split_members(text))
        if not changes:
            self.state["temporary"].pop(kind, None)
        self.touch()

    def _direction(self, kind):
        return -1 if (kind == "cleaning" and self.group_mode == "shared"
                      and self.cleaning_direction == "reverse") else 1

    def display_name(self, kind: str, group: Optional[Dict[str, Any]]) -> str:
        """展示用组名。共用名单且清洁区倒序时，按实际值日顺序显示为 第1组、第2组……

        只改展示：内部排序、换组方向、历史记录与名单数据都保持原来的倒序逻辑。
        """
        if group is None:
            return ""
        if (kind == "cleaning" and self.group_mode == "shared"
                and self.cleaning_direction == "reverse"):
            groups = list(reversed(self.groups_for("cleaning")))
            for i, g in enumerate(groups):
                if g.get("id") == group.get("id"):
                    return f"第{i + 1}组"
        return str(group.get("name", ""))

    def _group_at(self, kind, offset):
        lst = self.groups_for(kind)
        if not lst:
            return None
        return lst[(self._index(kind) + self._direction(kind) * offset) % len(lst)]

    def next_steps(self, count):
        return [tuple((self.duty_at(kind, i) or [{}])[0] for kind in ("classroom", "cleaning"))
                for i in range(count)]

    def _index(self, kind: str) -> int:
        gid = self.state["current"].get(kind)
        lst = self.groups_for(kind)
        for i, g in enumerate(lst):
            if g["id"] == gid:
                return i
        return 0

    def dual_groups(self) -> List[Dict[str, Any]]:
        """双组模式下要显示的两组（不足两个时返回一个）"""
        if self.paired:
            return self.classroom_at()
        out = [g for g in (self.current_classroom(), self._group_at("classroom", 1)) if g]
        seen, uniq = set(), []
        for g in out:
            if g["id"] in seen:
                continue
            seen.add(g["id"])
            uniq.append(g)
        return uniq

    def elapsed(self) -> str:
        return elapsed_text(self.state.get("last_switch", ""))

    # -------------------------------------------------- 轮换
    def advance(self, kind: str = "both", _from_web: bool = False) -> bool:
        """kind: both / classroom / cleaning

        ``web_only_switch`` 开启时，本机换组一律拒绝；网页下发的换组走
        :meth:`advance_from_web`。自动换组服务也会暂停。
        """
        if self.web_only_switch and not _from_web:
            return False
        import time
        now = time.monotonic()
        if now - self._advance_lock < ADVANCE_COOLDOWN:
            return False
        before = copy.deepcopy(self.state["current"])
        restored = False
        for pool in self.visible_kinds:
            if kind in ("both", pool):
                if self.state.get("temporary", {}).pop(pool, None):
                    restored = True
                if self.penalty_duty_active(pool):
                    self._drop_penalty_duty(pool)
                    restored = True
                group = self.next_group(pool)
                if group:
                    self.state["current"][pool] = group["id"]
        if not restored and before == self.state["current"]:
            return False
        self._advance_lock = now
        self.state["last_switch"] = now_iso()
        self._record(before, kind)
        self.touch()
        return True

    def advance_from_web(self, kind: str = "both") -> bool:
        """仅网页控制台下发的换组：不受 ``web_only_switch`` 限制。"""
        return self.advance(kind, _from_web=True)

    def select_from_web(self, kind: str, gid: str) -> bool:
        """网页控制台直接选中某个小组（等效于本机下拉选组，不受仅网页换组限制）。

        即使选中的就是当前组，如果该区域还有本轮临时调整，也会结束临时调整
        并记入更换记录，保证网页「会结束本轮临时调整」的承诺成立。
        """
        if kind not in self.visible_kinds or not self.group_by_id(gid, kind):
            return False
        before = copy.deepcopy(self.state["current"])
        had_override = (bool(self.state.get("temporary", {}).get(kind))
                        or self.penalty_duty_active(kind))
        same_group = self.state["current"].get(kind) == gid
        if same_group and not had_override:
            return True
        self.state.get("temporary", {}).pop(kind, None)
        self._drop_penalty_duty(kind)
        if not same_group:
            self.state["current"][kind] = gid
        self.state["last_switch"] = now_iso()
        self._record(before, "manual_" + kind)
        self.touch()
        return True

    def set_current(self, kind: str, gid: str) -> None:
        if self.web_only_switch:
            return
        if kind not in self.visible_kinds:
            return
        before = copy.deepcopy(self.state["current"])
        if not self.group_by_id(gid, kind):
            return
        same = self.state["current"].get(kind) == gid
        had_override = (bool(self.state.get("temporary", {}).get(kind))
                        or self.penalty_duty_active(kind))
        if same and not had_override:
            return
        self.state.get("temporary", {}).pop(kind, None)
        self._drop_penalty_duty(kind)
        if not same:
            self.state["current"][kind] = gid
        self.state["last_switch"] = now_iso()
        self._record(before, "manual_" + kind)
        self.touch()

    def undo_last_switch(self) -> bool:
        """撤销最近一次换组/选组：恢复到那次之前的当前小组。返回是否成功。"""
        if self.web_only_switch:
            return False
        hist = self.state.get("history") or []
        if not hist:
            return False
        last = hist[0]
        before = last.get("before_ids")
        if not isinstance(before, dict) or not before:
            return False
        current = copy.deepcopy(self.state["current"])
        changed = False
        # 恢复到那次换组之前的全部区域，即使该区域现在被隐藏（例如只显示教室时，
        # 之前一起换过的清洁区也要一起还原，否则并不是真正回到换组前状态）。
        for pool in ("classroom", "cleaning"):
            gid = before.get(pool)
            if not gid or not self.group_by_id(gid, pool):
                continue
            if (self.state["current"].get(pool) != gid or self.penalty_duty_active(pool)
                    or self.state.get("temporary", {}).get(pool)):
                self.state["current"][pool] = gid
                self.state.get("temporary", {}).pop(pool, None)
                self._drop_penalty_duty(pool)
                changed = True
        if not changed:
            return False
        self.state["last_switch"] = now_iso()
        item = {"at": now_iso(), "kind": "undo", "before_ids": current, "source": "撤销上一次换组"}
        for pool in ("classroom", "cleaning"):
            old_group = self.group_by_id(current.get(pool), pool) or {}
            new_group = self.group_by_id(self.state["current"].get(pool), pool) or {}
            if old_group or new_group:
                item[pool] = {"from": {"name": old_group.get("name") or "—"},
                              "to": {"name": new_group.get("name") or "—"}}
        self.state["history"].insert(0, item)
        del self.state["history"][HISTORY_LIMIT:]
        # 换组后，之前基于旧本轮状态的被罚撤销记录不再适用，避免撤销时把当前值日组也回退。
        if self.state.get("penalty_undo"):
            self.state["penalty_undo"] = []
        self.touch()
        return True

    def _record(self, before: Dict[str, Any], kind: str) -> None:
        item = {"at": now_iso(), "kind": kind, "before_ids": dict(before)}
        for pool in self.visible_kinds:
            previous = self.group_by_id(before.get(pool), pool) or {}
            current = self.group_by_id(self.state["current"].get(pool), pool) or {}
            def label(group):
                name = group.get("name", "—")
                if self.group_count(pool) == 2 and group:
                    groups = self.groups_for(pool)
                    index = groups.index(group)
                    name += "、" + groups[(index + self._direction(pool)) % len(groups)]["name"]
                return name
            item[pool] = {"from": {"name": label(previous)}, "to": {"name": label(current)}}
        self.state["history"].insert(0, item)
        del self.state["history"][HISTORY_LIMIT:]
        # 换组后，之前基于旧本轮状态的被罚撤销记录不再适用，避免撤销时把当前值日组也回退。
        if self.state.get("penalty_undo"):
            self.state["penalty_undo"] = []

    # -------------------------------------------------- 小组增删改
    @staticmethod
    def _group_key(target):
        return "q_groups" if target in ("cleaning", "cleaning_separate") else "groups"

    def _list_for(self, target: str) -> List[Dict[str, Any]]:
        return self.state[self._group_key(target)]

    def add_group(self, target: str = "shared", name: str = "", members: str = "") -> Dict[str, Any]:
        lst = self._list_for(target)
        g = {"id": new_id("g"), "name": name.strip() or f"第{len(lst) + 1}组",
             "members": members}
        lst.append(g)
        self._sync_separate()
        self.touch()
        return g

    def update_group(self, gid: str, name: str, members: str) -> None:
        for lst in (self.state["groups"], self.state["q_groups"]):
            for g in lst:
                if g["id"] == gid:
                    g["name"] = name.strip() or g["name"]
                    g["members"] = members
                    self.touch()
                    return

    def remove_group(self, gid: str, target: str = "shared") -> None:
        lst = self._list_for(target)
        if len(lst) <= 1:
            return
        for kind in ("classroom", "cleaning"):
            if self.groups_for(kind) is lst:
                self.state.get("temporary", {}).get(kind, {}).pop(gid, None)
        self.state[self._group_key(target)] = [g for g in lst if g["id"] != gid]
        self._fix_current(self.state)
        self.touch()

    def move_group(self, gid: str, target: str, delta: int) -> None:
        lst = self._list_for(target)
        key = self._group_key(target)
        idx = next((i for i, g in enumerate(lst) if g["id"] == gid), -1)
        if idx < 0:
            return
        new = max(0, min(len(lst) - 1, idx + delta))
        if new == idx:
            return
        lst.insert(new, lst.pop(idx))
        self.state[key] = lst
        self.touch()

    def reorder(self, target: str, ids: List[str]) -> None:
        key = self._group_key(target)
        lst = self._list_for(target)
        by_id = {g["id"]: g for g in lst}
        ordered = [by_id[i] for i in ids if i in by_id]
        ordered += [g for g in lst if g["id"] not in set(ids)]
        self.state[key] = ordered
        self.touch()

    def _sync_separate(self) -> None:
        if self.settings.get("group_mode") != "separate":
            return
        self._fix_current(self.state)

    def set_group_mode(self, mode: str) -> None:
        if mode not in GROUP_MODES:
            return
        if mode != self.group_mode:
            self.state.get("temporary", {}).pop("cleaning", None)
        self.settings["group_mode"] = mode
        if mode == "separate" and not self.state["q_groups"]:
            self.state["q_groups"] = copy.deepcopy(self.state["groups"])
        self._fix_current(self.state)
        self.touch()

    @property
    def has_custom_roster(self) -> bool:
        demo = default_state()
        return any(self.state[key] and self.state[key] != demo[key]
                   for key in ("groups", "q_groups", "areas"))

    def apply_quick_setup(self, group_count: int, names: List[str],
                          with_cleaning: bool = True,
                          separate_cleaning: bool = False,
                          dual: bool = False, *, replace_existing: bool = False,
                          with_classroom: bool = True, cleaning_paired: bool = False,
                          classroom_paired: bool = False) -> None:
        """新手向导 / 快速配置：按最少的信息把数据立起来

        group_count 个小组，names 会平均分配进去（不填就留空）；
        其余选项只影响设置，覆盖自定义名单前需确认。
        """
        if self.has_custom_roster and not replace_existing:
            raise ValueError("请先确认替换已有的值日小组和名单")
        count = max(2, min(20, int(group_count or 4)))
        pool = [n for n in (names or []) if str(n).strip()]

        groups: List[Dict[str, Any]] = []
        for i in range(count):
            groups.append({"id": new_id("g"), "name": f"第{i + 1}组", "members": ""})

        # 平均分：余数给前面的组，跟老师手动分的习惯一致
        if pool:
            base, extra = divmod(len(pool), count)
            pos = 0
            for i, g in enumerate(groups):
                take = base + (1 if i < extra else 0)
                chunk = pool[pos:pos + take]
                pos += take
                g["members"] = members_text(chunk)

        candidate = copy.deepcopy(self.state)
        candidate["groups"] = groups
        candidate["q_groups"] = ([dict(g, id=new_id("g")) for g in groups]
                                 if separate_cleaning else [dict(g) for g in groups])
        candidate["settings"].update(group_mode="separate" if separate_cleaning else "shared",
                                     show_classroom=bool(with_classroom), show_cleaning=bool(with_cleaning),
                                     cleaning_paired=bool(cleaning_paired),
                                     layout="dual" if dual or classroom_paired else "single",
                                     dual_mode="paired" if classroom_paired else "current_next",
                                     onboard_done=True)
        candidate["current"] = {"classroom": groups[0]["id"],
                                "cleaning": candidate["q_groups"][0]["id"]}
        candidate["last_switch"] = ""
        self._fix_current(candidate)
        ok, message = self.replace_roster(candidate)
        if not ok:
            raise OSError(message)

    def bulk_import_members(self, text: str, per_group: int = 0, target: str = "shared",
                            replace: bool = False, *, group_count: int = 0) -> int:
        """把一整列姓名自动分组。

        per_group>0：每 N 人一组；group_count>0：固定分成 N 组（人数尽量平均）；
        两者都不传：一行一组。姓名可带学号/序号前缀，会自动去掉。
        """
        text = clean_roster_text(text)
        lines = [ln.strip() for ln in (text or "").replace("；", "\n").split("\n")]
        lines = [ln for ln in lines if ln]
        if not lines:
            return 0
        created = []
        if group_count > 0:
            pool: List[str] = []
            for ln in lines:
                pool.extend(split_members(ln))
            count = max(1, min(100, int(group_count)))
            if len(pool) < count:
                count = len(pool)
            base, extra = divmod(len(pool), count)
            pos = 0
            for i in range(count):
                take = base + (1 if i < extra else 0)
                chunk = pool[pos:pos + take]
                pos += take
                if chunk:
                    created.append({"id": new_id("g"), "name": f"第{len(created) + 1}组",
                                    "members": members_text(chunk)})
        elif per_group <= 0:
            for i, ln in enumerate(lines):
                names = split_members(ln)
                created.append({"id": new_id("g"), "name": f"第{i + 1}组",
                                "members": members_text(names)})
        else:
            pool: List[str] = []
            for ln in lines:
                pool.extend(split_members(ln))
            for i in range(0, len(pool), per_group):
                chunk = pool[i:i + per_group]
                created.append({"id": new_id("g"),
                                "name": f"第{len(created) + 1}组",
                                "members": members_text(chunk)})
        created = [g for g in created if g["members"]]
        if not created:
            return 0
        key = self._group_key(target)
        candidate = copy.deepcopy(self.state)
        if replace:
            candidate.get("bench", {}).pop(key, None)
        existing = [] if replace else candidate[key]
        for i, group in enumerate(created, len(existing) + 1):
            group["name"] = f"第{i}组"
        candidate[key] = existing + created
        self._fix_current(candidate)
        ok, message = self.replace_roster(candidate)
        if not ok:
            raise OSError(message)
        return len(created)

    def set_setting(self, key: str, value: Any, notify: bool = True) -> None:
        """v1 兼容：notify=False 时只保存不触发界面刷新"""
        self.settings[key] = value
        if notify:
            self.touch()
        else:
            self.save()

    # -------------------------------------------------- 密码 / 手势
    # 注意：v1 里这两个是「属性」，v2 里保持属性语义以兼容 v1 界面代码
    @property
    def security_enabled(self) -> bool:
        return bool(self.security.get("enabled")) and self.password_set

    @property
    def password_set(self) -> bool:
        return bool(self.security.get("hash"))

    @staticmethod
    def _hash(secret: str, salt: str, iterations: int) -> str:
        return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"),
                                   bytes.fromhex(salt), iterations).hex()

    def set_secret(self, secret: str, gesture: bool = False) -> None:
        salt = secrets.token_hex(16)
        self.security.update({
            "enabled": True,
            "gesture": "1" if gesture else "",
            "salt": salt,
            "hash": self._hash(secret, salt, PASSWORD_ITERATIONS),
            "iterations": PASSWORD_ITERATIONS,
        })
        self.touch()

    def verify(self, secret: str) -> bool:
        salt = self.security.get("salt") or ""
        if not salt or not self.security.get("hash"):
            return True
        try:
            it = int(self.security.get("iterations") or PASSWORD_ITERATIONS)
        except Exception:
            it = PASSWORD_ITERATIONS
        return hmac.compare_digest(self._hash(secret, salt, it), self.security["hash"])

    def clear_secret(self) -> None:
        self.security.update({"enabled": False, "gesture": "", "salt": "",
                              "hash": "", "iterations": PASSWORD_ITERATIONS})
        self.touch()

    # -------------------------------------------------- 导入导出
    EXPORT_KEYS = ("bench", "version", "groups", "q_groups", "areas", "current",
                   "last_switch", "settings", "history")

    def export_to(self, path: str) -> Tuple[bool, str]:
        payload = {k: copy.deepcopy(self.state[k]) for k in self.EXPORT_KEYS if k in self.state}
        payload["kind"] = "duty-config"
        payload["app"] = "值日安排"
        payload["settings"] = {k: v for k, v in payload["settings"].items()
                               if not k.startswith("ai_")}
        payload.pop("history", None)      # 记录不导出
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            return True, path
        except Exception as e:
            return False, str(e)

    def import_from(self, path: str, merge_settings: bool = True) -> Tuple[bool, str]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception as e:
            return False, f"无法读取：{e}"
        if (not isinstance(raw, dict) or not isinstance(raw.get("groups"), list)
                or not raw["groups"] or not all(isinstance(g, dict) for g in raw["groups"])):
            return False, "文件格式不正确"

        raw_settings = raw.get("settings")
        if raw_settings is not None and not isinstance(raw_settings, dict):
            return False, "设置格式不正确"
        compatible = raw.get("version") == DATA_VERSION and "q_groups" in raw
        if isinstance(raw_settings, dict):
            raw_settings = dict(raw_settings)
            if not compatible:
                raw_settings = v1_settings_map(raw_settings)
            raw_settings.pop("ai_key", None)
            raw_settings.pop("click_through", None)
        raw = dict(raw, settings=raw_settings if merge_settings else None)
        if not compatible and "cleaning_groups" in raw:
            raw["q_groups"] = raw["cleaning_groups"]
            separate = raw.get("separate_current")
            if (raw_settings or {}).get("group_mode") == "separate" and isinstance(separate, dict):
                current = raw.get("current")
                raw["current"] = dict(current if isinstance(current, dict) else {},
                                      cleaning=separate.get("cleaning"))
        try:
            st = self._normalize(raw)
        except (TypeError, ValueError, AttributeError):
            return False, "名单内容格式不正确"
        local = {"autostart", "tray_hint_done", "onboard_done", "background_image", "click_through"}
        st["settings"].update({k: v for k, v in self.settings.items()
                               if k in local or k.startswith(("ai_", "update_"))})
        st["security"] = copy.deepcopy(self.security)
        ok, message = self.replace_roster(st)
        if not ok:
            return False, message
        return True, f"已导入 {len(st['groups'])} 个教室小组"

    def preview_import(self, path: str) -> Optional[Dict[str, Any]]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception:
            return None
        if not isinstance(raw, dict):
            return None
        return raw

    # ================================================================
    # v1 兼容层：把 v1 界面代码里的调用映射到 v2 存储
    # ================================================================
    @property
    def groups(self) -> List[Dict[str, Any]]:
        return self.state["groups"]

    @property
    def cleaning_groups(self) -> List[Dict[str, Any]]:
        return self.state["q_groups"]

    @property
    def areas(self) -> List[Dict[str, Any]]:
        return self.state["areas"]

    @property
    def cleaning_area(self) -> Dict[str, Any]:
        if not self.state["areas"]:
            self.state["areas"].append({"id": new_id("a"), "name": "清洁区"})
        return self.state["areas"][0]

    @property
    def group_mode(self) -> str:
        mode = self.settings.get("group_mode", "shared")
        return mode if mode in GROUP_MODES else "shared"

    @property
    def cleaning_direction(self) -> str:
        d = self.settings.get("cleaning_direction", "forward")
        return d if d in ("forward", "reverse") else "forward"

    @property
    def float_switch_locked(self) -> bool:
        return bool(self.settings.get("float_switch_locked", False))

    @property
    def web_only_switch(self) -> bool:
        return bool(self.settings.get("web_only_switch", False))

    @property
    def last_switch_text(self) -> str:
        return elapsed_text(str(self.state.get("last_switch") or ""))



    def groups_for_editor(self, target: str) -> List[Dict[str, Any]]:
        if target == "cleaning":
            return self.state["q_groups"] if self.group_mode == "separate" else []
        return self.state["groups"]

    def group_by_id_target(self, gid: Optional[str],
                           target: Optional[str] = None) -> Optional[Dict[str, Any]]:
        if not gid:
            return None
        if target == "cleaning":
            pools = [self.state["q_groups"]]
        elif target == "classroom":
            pools = [self.state["groups"]]
        else:
            pools = [self.state["groups"], self.state["q_groups"]]
        for pool in pools:
            for g in pool:
                if g["id"] == gid:
                    return g
        return None

    def current_pair(self) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        return self.current_classroom(), self.current_cleaning()

    def resolve(self):
        """v1 名字：返回当日值日方案"""
        return self.resolve_plan()

    def resolve_plan(self):
        """v1 的 DayPlan 等价物：给界面直接取用"""
        import datetime as _d

        class _Plan:
            pass
        p = _Plan()
        today = _d.date.today()
        p.date = today.isoformat()
        p.weekday_cn = "周" + "一二三四五六日"[today.weekday()]
        p.date_cn = f"{today.month}月{today.day}日"
        p.classroom = self.current_classroom() if self.show_classroom else None
        area = self.cleaning_area
        p.areas = [(area, group) for group in self.duty_at("cleaning")]
        return p

    def set_current_classroom(self, gid: Optional[str]) -> None:
        self.set_current("classroom", gid or "")

    def set_current_cleaning(self, gid: Optional[str]) -> None:
        self.set_current("cleaning", gid or "")

    def advance_kind(self, kind: str) -> bool:
        return self.advance(kind)

    def set_password(self, password: str) -> None:
        self.set_secret(password)

    def verify_password(self, password: str) -> bool:
        return self.verify(password)

    def set_security_enabled(self, on: bool, password: str = "") -> bool:
        if on:
            if not self.password_set:
                if not password:
                    return False
                self.set_secret(password)
            else:
                self.security["enabled"] = True
                self.touch()
        else:
            self.clear_secret()
        return True

    def update_settings(self, **kw) -> None:
        self.settings.update(kw)
        self.touch()

    def edit_group(self, gid: str, name: str, members: str, target: str = "shared") -> None:
        for group in self._list_for(target):
            if group["id"] == gid:
                group.update(name=name.strip() or group["name"], members=members)
                self.touch()
                return

    def delete_group(self, gid: str, target: str = "shared") -> None:
        self.remove_group(gid, "cleaning_separate" if target == "cleaning" else "shared")

    def shift_group(self, gid: str, target: str, delta: int) -> None:
        self.move_group(gid, "cleaning_separate" if target == "cleaning" else "shared", delta)

    def set_area_name(self, name: str) -> None:
        self.cleaning_area["name"] = name.strip() or "清洁区"
        self.touch()

    def set_show_cleaning(self, on):
        self.set_display_scope(("both" if self.show_classroom else "cleaning") if on else "classroom")

    def set_float_switch_locked(self, on):
        self.set_setting("float_switch_locked", bool(on))

    def set_cleaning_direction(self, direction):
        if direction in ("forward", "reverse"):
            self.set_setting("cleaning_direction", direction)

    # -------------------------------------------------- 被罚操作撤销（最近 10 次）
    PENALTY_UNDO_LIMIT = 10

    def _penalty_snapshot(self) -> Dict[str, Any]:
        """保存一份被罚相关状态的深拷贝，用于撤销。"""
        return {
            "penalty_group": copy.deepcopy(self.state.get("penalty_group") or {"name": "被罚小组", "members": ""}),
            "penalty_duty": self.state.get("penalty_duty") or "",
            "temporary": copy.deepcopy(self.state.get("temporary") or {}),
            "current": copy.deepcopy(self.state.get("current") or {}),
        }

    def _push_penalty_undo(self, label: str) -> None:
        """在任何被罚修改之前调用：把当前被罚状态压入撤销栈（相同状态不重复压栈）。"""
        snap = self._penalty_snapshot()
        stack = self.state.setdefault("penalty_undo", [])
        if stack and stack[-1].get("snap") == snap:
            return
        stack.append({"at": now_iso(), "label": label, "snap": snap})
        del stack[:-self.PENALTY_UNDO_LIMIT]

    def penalty_undo_available(self) -> bool:
        return bool(self.state.get("penalty_undo"))

    def penalty_undo_label(self) -> str:
        stack = self.state.get("penalty_undo") or []
        return str(stack[-1].get("label") or "被罚操作") if stack else ""

    def undo_last_penalty(self) -> bool:
        """撤销最近一次被罚相关操作（加入/切值日/编辑/删除/恢复），恢复到操作前的状态。"""
        stack = self.state.get("penalty_undo") or []
        if not stack:
            return False
        entry = stack.pop()
        snap = entry.get("snap") or {}
        self.state["penalty_group"] = self._norm_penalty_group(snap.get("penalty_group"))
        duty = snap.get("penalty_duty") or ""
        self.state["penalty_duty"] = duty if duty in ("classroom", "cleaning") and self.penalty_group else ""
        self.state["temporary"] = copy.deepcopy(snap.get("temporary") or {})
        self._fix_current(self.state)
        self.touch()
        return True

    def clear_penalty_undo(self) -> None:
        if self.state.get("penalty_undo"):
            self.state["penalty_undo"] = []
            self.touch()

    # -------------------------------------------------- 被罚：加入本轮 或 新建被罚小组
    PENALTY_KINDS = ("classroom", "cleaning", "group")

    @staticmethod
    def _norm_penalty_group(raw: Any) -> Dict[str, str]:
        """被罚小组：独立于正式小组，只保存组名和成员名单。"""
        if not isinstance(raw, dict):
            return {"name": "被罚小组", "members": ""}
        name = clean_name(str(raw.get("name") or "被罚小组"))[:30].strip() or "被罚小组"
        members = raw.get("members", "")
        if isinstance(members, list):
            members = members_text([str(x).strip() for x in members if str(x).strip()])
        elif not isinstance(members, str):
            members = ""
        # 通过规范化拆分/重组，去掉 < > 与异常分隔
        cleaned = [n for n in split_members(members) if n and "<" not in n and ">" not in n]
        cleaned = [n[:40] for n in cleaned][:60]
        return {"name": name, "members": members_text(cleaned)}

    @property
    def penalty_group(self) -> Dict[str, Any]:
        """当前存在且非空的被罚小组（没有成员时为 None）。"""
        pg = self.state.get("penalty_group") or {}
        if split_members(pg.get("members", "")):
            return {"name": pg.get("name") or "被罚小组",
                    "members": pg.get("members", ""),
                    "temporary": True, "kind": "penalty"}
        return None

    def penalty_group_members(self) -> List[str]:
        return split_members((self.state.get("penalty_group") or {}).get("members", ""))

    def set_penalty_group_name(self, name: str) -> str:

        self._push_penalty_undo("修改被罚小组名称")
        pg = self.state.setdefault("penalty_group", {"name": "被罚小组", "members": ""})
        cleaned = clean_name(str(name or "被罚小组"))[:30].strip() or "被罚小组"
        if pg.get("name") != cleaned:
            pg["name"] = cleaned
            self.touch()
        return cleaned

    def add_penalty_to_group(self, names: Any) -> List[str]:
        """把被罚同学加入独立的「被罚小组」，不加入教室/清洁区本轮，不改正式小组。"""
        self._push_penalty_undo("加入被罚小组")
        incoming = self._norm_penalty(names)
        if not incoming:
            raise ValueError("请先选择或填写被罚同学。")
        pg = self.state.setdefault("penalty_group", {"name": "被罚小组", "members": ""})
        current = split_members(pg.get("members", ""))
        extra = [n for n in incoming if n not in current]
        if not extra:
            return []
        pg["members"] = members_text(current + extra)
        self.touch()
        return extra

    def set_penalty_group(self, names: Any) -> List[str]:
        """整体设置被罚小组名单（清空则移除被罚小组）。返回规范化后的姓名。"""
        self._push_penalty_undo("修改被罚小组名单")
        cleaned = [n for n in self._norm_penalty(names) if "<" not in n and ">" not in n]
        pg = self.state.setdefault("penalty_group", {"name": "被罚小组", "members": ""})
        changed = members_text(cleaned) != pg.get("members", "")
        if changed:
            pg["members"] = members_text(cleaned)
        if not cleaned and self.state.get("penalty_duty"):
            self.state["penalty_duty"] = ""
            changed = True
        if changed:
            self.touch()
        return cleaned

    def remove_penalty_group(self) -> None:

        self._push_penalty_undo("删除被罚小组")
        pg = self.state.get("penalty_group")
        changed = False
        if pg and pg.get("members"):
            pg["members"] = ""
            changed = True
        if self.state.get("penalty_duty"):
            self.state["penalty_duty"] = ""
            changed = True
        if changed:
            self.touch()

    # -------------------------------------------------- 被罚值日：被罚小组直接成为教室/清洁区当前值日
    def penalty_duty_kind(self) -> str:
        """当前被「被罚小组」接管的区域：classroom / cleaning / ""（同一时间只有一个）。"""
        if not self.penalty_group:
            return ""
        kind = self.state.get("penalty_duty") or ""
        return kind if kind in ("classroom", "cleaning") and kind in self.visible_kinds else ""

    def penalty_duty_kinds(self) -> List[str]:
        """兼容旧调用：返回被罚值日接管的区域列表（0 或 1 项）。"""
        kind = self.penalty_duty_kind()
        return [kind] if kind else []

    def penalty_duty_active(self, kind: str) -> bool:
        return kind in ("classroom", "cleaning") and self.penalty_duty_kind() == kind

    def _drop_penalty_duty(self, kind: str = "") -> None:
        """取消被罚值日；kind 为空或等于当前接管区域时清空，否则保持不变。"""
        current = self.state.get("penalty_duty") or ""
        if not current:
            return
        if not kind or current == kind:
            self.state["penalty_duty"] = ""

    def apply_penalty_group_to(self, kind: str) -> bool:
        """一键切换：让「被罚小组」成为指定区域（classroom / cleaning）的当前值日。

        同一时间只接管一个区域——从教室切到清洁区时，教室自动回到正常值日小组。
        接管后被罚小组不再单独显示（它就是这个区域的当前值日），悬浮窗与管理页的
        标题仍是「教室值日 / 清洁区值日」。下一次换组、直接选组、恢复本轮原名单或
        取消接管后，自动回到正常值日小组。返回是否发生了切换。
        """
        self._push_penalty_undo("切换被罚值日")
        if kind not in ("classroom", "cleaning"):
            raise ValueError("请选择教室或清洁区。")
        if kind not in self.visible_kinds:
            raise ValueError("该区域当前未显示，请先在显示范围中开启。")
        if not self.penalty_group:
            raise ValueError("请先选择被罚同学。")
        if self.state.get("penalty_duty") == kind:
            return True  # 已经由被罚小组接管：幂等成功，不重复写
        self.state["penalty_duty"] = kind
        self.state.get("temporary", {}).pop(kind, None)
        self.touch()
        return True

    def set_penalty_duty(self, kind: str, names: Any, name: Optional[str] = None) -> List[str]:
        """选好被罚同学后直接切换为该区域当前值日（无需先「新建被罚小组」）。

        会用本次选择的同学整体替换被罚名单（空名单拒绝），然后让这个名单成为
        classroom / cleaning 的当前值日；被罚小组不再单独显示。返回规范化后的姓名。
        """
        self._push_penalty_undo("选人切为被罚值日")
        if kind not in ("classroom", "cleaning"):
            raise ValueError("请选择教室还是清洁区值日。")
        if kind not in self.visible_kinds:
            raise ValueError("该区域当前未显示，请先在显示范围中开启。")
        cleaned = [n for n in self._norm_penalty(names) if "<" not in n and ">" not in n]
        if not cleaned:
            raise ValueError("请先选择或填写被罚同学。")
        pg = self.state.setdefault("penalty_group", {"name": "被罚小组", "members": ""})
        if name:
            pg["name"] = clean_name(str(name))[:30].strip() or "被罚小组"
        pg["members"] = members_text(cleaned)
        self.state["penalty_duty"] = kind
        self.state.get("temporary", {}).pop(kind, None)
        self.touch()
        return cleaned

    def revert_penalty_duty(self, kind: str = "") -> bool:
        """取消被罚值日，回到正常值日小组（被罚名单仍保留，可在需要时再次切换）。"""
        self._push_penalty_undo("恢复原小组")
        current = self.state.get("penalty_duty") or ""
        if not current or (kind and current != kind):
            return False
        self.state["penalty_duty"] = ""
        self.touch()
        return True

    def add_penalty_to_round(self, kind: str, names: Any) -> List[str]:
        """把被罚同学追加到指定区域（classroom / cleaning）当前值日的本轮名单。

        写入 temporary（本轮临时调整），不修改正式小组；该区域换组后自动恢复。
        返回真正新增的姓名列表。
        """
        self._push_penalty_undo("加入本轮值日")
        if kind not in ("classroom", "cleaning"):
            raise ValueError("请选择加入教室还是清洁区。")
        if kind not in self.visible_kinds:
            raise ValueError("该区域当前未显示，请先在显示范围中开启。")
        incoming = self._norm_penalty(names)
        if not incoming:
            raise ValueError("请先选择或填写被罚同学。")
        duty_cleared = self.penalty_duty_active(kind)
        if duty_cleared:
            # 当前由被罚小组接管：先回到正式小组，再把被罚同学追加到本轮名单。
            self._drop_penalty_duty(kind)
        groups = self.duty_at(kind)
        if not groups:
            raise ValueError("当前没有值日小组。")
        added: List[str] = []
        changes = self.state.setdefault("temporary", {}).setdefault(kind, {})
        for g in groups:
            current = split_members(g.get("members", ""))
            extra = [n for n in incoming if n not in current]
            if not extra:
                continue
            changes[g["id"]] = members_text(current + extra)
            added.extend(n for n in extra if n not in added)
        if added or duty_cleared:
            self.touch()
        return added

    def add_penalty(self, target: str, names: Any) -> Tuple[str, List[str]]:
        """统一入口：target 为 classroom / cleaning 时加入本轮，为 group 时新建/加入被罚小组。"""
        if target == "group":
            return "group", self.add_penalty_to_group(names)
        if target in ("classroom", "cleaning"):
            return target, self.add_penalty_to_round(target, names)
        raise ValueError("请选择加入教室、清洁区或新建被罚小组。")

    def penalty_targets(self) -> Dict[str, List[str]]:
        """当前本轮及被罚小组里的名单（用于界面提示与撤销）。"""
        out: Dict[str, List[str]] = {}
        for kind in ("classroom", "cleaning"):
            groups = self.duty_at(kind)
            names: List[str] = []
            for g in groups:
                for n in split_members(g.get("members", "")):
                    if n not in names:
                        names.append(n)
            if names:
                out[kind] = names
        pg = self.penalty_group
        if pg:
            out["group"] = split_members(pg["members"])
        return out



# ---------------------------------------------------------------- v1 名称别名
# v1 界面代码里用这些名字；v2 内部用 elapsed_text / parse_dt 等。
elapsed_since = elapsed_text
parse_datetime = parse_dt


def today_iso() -> str:
    return _dt.date.today().isoformat()


def v1_settings_map(s: Dict[str, Any]) -> Dict[str, Any]:
    """把 v1 设置键映射到 v2（仅映射确实存在的）"""
    out: Dict[str, Any] = {}
    if "opacity" in s:
        out["opacity"] = s["opacity"]
    if "always_on_top" in s:
        out["always_on_top"] = s["always_on_top"]
    if "show_cleaning" in s:
        out["show_cleaning"] = s["show_cleaning"]
    if "show_members" in s:
        out["show_members"] = s["show_members"]
    if "background_image" in s:
        out["background_image"] = s["background_image"]
    if s.get("group_mode") in GROUP_MODES:
        out["group_mode"] = s["group_mode"]
    if s.get("cleaning_direction") in ("forward", "reverse"):
        out["cleaning_direction"] = s["cleaning_direction"]
    return out
