# -*- coding: utf-8 -*-
"""自动换组：到设定时间自动调用 ``Store.advance("both")``。

设计约定
- 配置独立存放在 ``app_dir()/auto_switch.json``，不改动 data.py 与班级数据文件。
- 默认关闭；构造服务不会立即检查或换组，只会在 ``autostart`` 时启动内部 QTimer。
- 触发窗口为计划时间当分钟的 0–59 秒；错过不补换。
- 每个日期最多自动触发一次（``last_fired`` 持久化防重复）。
- 到达计划时间但被跳过（跳过日期 / 仅工作日时的周末）才发 ``skipped``，
  且同一类提示每天只发一次，不会每个 tick 刷屏。
- 所有逻辑方法（``should_fire`` / ``check`` / ``next_run``）都支持注入
  ``now`` 或 ``now_fn``，不依赖 QApplication。
- 不联网、不修改真实 APPDATA（测试请注入临时 path，并把 APPDATA 指向临时目录）。
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
import logging
import os
import re
import tempfile
from typing import Any, Callable, Dict, List, Optional, Tuple

from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal

from .data import app_dir

AUTO_SWITCH_FILENAME = "auto_switch.json"
DEFAULT_TIME = "07:30"
TICK_MS = 20_000                 # 内部 QTimer 间隔：20 秒
FIRE_WINDOW_SECONDS = 60         # 到点后 0–59 秒内算数，超过即错过、不补换
LOOKAHEAD_DAYS = 366 * 5         # next_run 最多向后找 5 年

DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
TIME_RE = re.compile(r"^(?:[01]?[0-9]|2[0-3]):[0-5][0-9]$")

# 给 UI 的“开启自动换组”明确提示（可放在复选框下方或确认框里）
ENABLE_HINT = (
    "开启自动换组后，程序会在设定时间自动换到下一组，换组记录会标注“自动”。"
    "请把节假日、调休等不自动换组的日子加入跳过日期；默认关闭，可随时关闭。"
)


def default_config() -> Dict[str, Any]:
    """返回一份全新的默认配置（默认关闭）。"""
    return {
        "enabled": False,
        "time": DEFAULT_TIME,
        "weekdays_only": True,
        "skip_dates": [],
        "last_fired": "",
    }


# ---------------------------------------------------------------- 校验工具

def _clean_date(value: Any) -> Optional[str]:
    """严格校验真实存在的 YYYY-MM-DD 日期，返回规范化字符串，否则 None。"""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not DATE_RE.fullmatch(text):
        return None
    try:
        _dt.date.fromisoformat(text)
    except ValueError:
        return None
    return text


def _clean_time(value: Any) -> Optional[str]:
    """校验并规范化 HH:MM（允许 H:MM、全角冒号与首尾空白），否则 None。"""
    if not isinstance(value, str):
        return None
    text = value.strip().replace("：", ":")
    if not TIME_RE.fullmatch(text):
        return None
    hour, minute = text.split(":", 1)
    return f"{int(hour):02d}:{int(minute):02d}"


def _as_day(value: Any) -> Optional[str]:
    if isinstance(value, _dt.datetime):
        return value.date().isoformat()
    if isinstance(value, _dt.date):
        return value.isoformat()
    return _clean_date(value)


def _parse_skip_dates(value: Any) -> List[str]:
    """解析并严格校验跳过日期；返回排序去重后的列表，非法时抛 ValueError。"""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.replace("，", ",").replace("、", ",")
        tokens = [tok for tok in re.split(r"[,\s]+", text) if tok]
    elif isinstance(value, (list, tuple, set, frozenset)):
        tokens = []
        for item in value:
            if not isinstance(item, str):
                raise ValueError("日期格式应为 YYYY-MM-DD：列表中的每一项都必须是文本")
            tokens.append(item.strip())
    else:
        raise ValueError("请输入日期列表，或用逗号、顿号、空格、换行分隔的日期文本")

    result: List[str] = []
    seen = set()
    for token in tokens:
        cleaned = _clean_date(token)
        if cleaned is None:
            shown = token if len(token) <= 40 else token[:37] + "..."
            if shown:
                raise ValueError(f"无效日期“{shown}”：请使用真实存在的 YYYY-MM-DD 日期")
            raise ValueError("无效日期：请使用真实存在的 YYYY-MM-DD 日期")
        if cleaned in seen:
            raise ValueError(f"日期重复：{cleaned}")
        seen.add(cleaned)
        result.append(cleaned)
    return sorted(result)


# ---------------------------------------------------------------- 服务

class AutoSwitchService(QObject):
    """自动换组服务。

    典型用法（main2.py）::

        auto_switch = AutoSwitchService(store, app)          # 默认 autostart=True，20 秒 tick
        auto_switch.triggered.connect(lambda msg: tray.showMessage("值日安排", msg))

    ``autostart`` 只负责启动 QTimer；构造、``start()``、加载配置都不会立即触发换组。
    若构造时没有 QCoreApplication，定时器无法运行（逻辑方法仍可用）。
    """

    changed = Signal()               # 配置发生变化（包括 last_fired 写回）
    triggered = Signal(str)          # 自动换组成功，参数为中文提示
    skipped = Signal(str)            # 到点但按规则跳过（跳过日期 / 周末）
    failed = Signal(str)             # 换组失败、没有可换小组或配置保存失败

    def __init__(
        self,
        store: Any,
        parent: Optional[QObject] = None,
        *,
        path: Optional[str] = None,
        now_fn: Optional[Callable[[], _dt.datetime]] = None,
        autostart: bool = True,
    ) -> None:
        super().__init__(parent)
        self.store = store
        if path is not None:
            self.path = os.path.abspath(os.fspath(path))
        else:
            self.path = os.path.abspath(os.path.join(app_dir(), AUTO_SWITCH_FILENAME))
        self._now_fn = now_fn or _dt.datetime.now
        self.load_error = ""      # 读取/字段校验错误：已安全回退默认值
        self.save_error = ""      # 最近一次保存失败的原因
        self._config: Dict[str, Any] = default_config()
        self._notices: Dict[str, str] = {}   # 提示去重：类别 -> 上次发送日期
        self._firing = False                 # 防止 store.changed 槽重入导致重复换组
        self._load()

        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._on_timeout)
        if autostart:
            self.start()

    # ------------------------------------------------------------ 只读属性
    @property
    def config(self) -> Dict[str, Any]:
        """配置的深拷贝，修改返回值不会影响服务。"""
        return copy.deepcopy(self._config)

    @property
    def enabled(self) -> bool:
        return bool(self._config["enabled"])

    @property
    def time_text(self) -> str:
        return str(self._config["time"])

    @property
    def weekdays_only(self) -> bool:
        return bool(self._config["weekdays_only"])

    @property
    def skip_dates(self) -> List[str]:
        return list(self._config["skip_dates"])

    # ------------------------------------------------------------ 配置读写
    def _load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8-sig") as f:
                raw = json.load(f)
        except FileNotFoundError:
            self._config = default_config()
            self.load_error = ""
            self._save()                       # 首次使用：创建设置文件
            return
        except Exception as exc:
            self._config = default_config()
            self.load_error = f"自动换组配置读取失败，已回退默认设置（{self.path}）：{exc}"
            logging.error("自动换组配置读取失败，已回退默认设置：%s (%s)", self.path, exc)
            return
        try:
            cfg, warnings = self._normalize(raw)
        except Exception as exc:
            self._config = default_config()
            self.load_error = f"自动换组配置格式不正确，已回退默认设置（{self.path}）：{exc}"
            logging.error("自动换组配置格式不正确，已回退默认设置：%s (%s)", self.path, exc)
            return
        self._config = cfg
        if warnings:
            self.load_error = ("自动换组配置有无效字段，已回退默认值（%s）：%s"
                               % (self.path, "；".join(warnings)))
            logging.warning("自动换组配置有无效字段，已回退默认值：%s (%s)",
                            self.path, "；".join(warnings))
        else:
            self.load_error = ""

    @staticmethod
    def _normalize(raw: Any) -> Tuple[Dict[str, Any], List[str]]:
        """把磁盘上的 JSON 规范成合法配置，非致命问题收集到 warnings。"""
        if not isinstance(raw, dict):
            raise ValueError("顶层应为 JSON 对象")
        cfg = default_config()
        warnings: List[str] = []

        if "enabled" in raw:
            value = raw["enabled"]
            if type(value) is bool:
                cfg["enabled"] = value
            else:
                warnings.append("enabled 不是布尔值，已使用默认 false")

        if "time" in raw:
            value = _clean_time(raw["time"])
            if value is None:
                warnings.append(f"time 格式无效，已使用默认 {DEFAULT_TIME}")
            else:
                cfg["time"] = value

        if "weekdays_only" in raw:
            value = raw["weekdays_only"]
            if type(value) is bool:
                cfg["weekdays_only"] = value
            else:
                warnings.append("weekdays_only 不是布尔值，已使用默认 true")

        if "skip_dates" in raw:
            value = raw["skip_dates"]
            if not isinstance(value, list):
                warnings.append("skip_dates 不是列表，已使用空列表")
            else:
                valid = set()
                for item in value:
                    cleaned = _clean_date(item)
                    if cleaned is None:
                        shown = str(item)[:40]
                        warnings.append(f"已忽略无效跳过日期 {shown!r}")
                    else:
                        valid.add(cleaned)
                cfg["skip_dates"] = sorted(valid)

        if "last_fired" in raw:
            value = raw["last_fired"]
            if value in (None, ""):
                cfg["last_fired"] = ""
            else:
                cleaned = _clean_date(value)
                if cleaned is None:
                    warnings.append("last_fired 不是有效的 YYYY-MM-DD，已清空")
                else:
                    cfg["last_fired"] = cleaned

        return cfg, warnings

    def _save(self) -> bool:
        """UTF-8 JSON + 同目录临时文件 + os.replace 原子写入。"""
        tmp_path = ""
        try:
            directory = os.path.dirname(self.path) or "."
            os.makedirs(directory, exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(prefix=".auto_switch.", suffix=".tmp",
                                            dir=directory)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(self._config, f, ensure_ascii=False, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.path)
            tmp_path = ""
            self.save_error = ""
            return True
        except Exception as exc:
            self.save_error = str(exc) or exc.__class__.__name__
            logging.error("自动换组配置保存失败：%s (%s)", self.path, exc)
            return False
        finally:
            if tmp_path:
                try:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)
                except OSError:
                    pass

    def _apply(self, updates: Dict[str, Any]) -> Tuple[bool, str]:
        """更新内存配置并保存；保存失败则回滚内存，保持与磁盘一致。"""
        previous = self._config
        candidate = copy.deepcopy(previous)
        candidate.update(updates)
        self._config = candidate
        if self._save():
            self.changed.emit()
            return True, ""
        self._config = previous
        message = f"无法保存自动换组配置：{self.save_error or '写入失败'}"
        self.changed.emit()                    # 让 UI 回到旧值
        self.failed.emit(message)
        return False, message

    def set_enabled(self, on: bool) -> None:
        """开启/关闭自动换组并保存；不改变定时器是否在运行。"""
        self._apply({"enabled": bool(on)})

    def set_weekdays_only(self, on: bool) -> None:
        """True=仅周一至周五；False=每天。"""
        self._apply({"weekdays_only": bool(on)})

    def set_time(self, text: Any) -> Tuple[bool, str]:
        """设置时间（HH:MM）；校验失败不改动配置，返回 (False, 原因)。"""
        cleaned = _clean_time(text)
        if cleaned is None:
            return False, "时间格式应为 HH:MM（24 小时制，例如 07:30）"
        ok, message = self._apply({"time": cleaned})
        if not ok:
            return False, message
        return True, f"自动换组时间已设为 {cleaned}"

    def set_skip_dates(self, dates_or_text: Any) -> Tuple[bool, str]:
        """设置不自动换组的日期。

        接受 list（或 tuple/set）或逗号、顿号、空格、换行分隔的字符串。
        严格校验真实存在的 YYYY-MM-DD，拒绝其他格式、非法日期和重复项；
        任意一项有误则整体拒绝、不改动原配置。传入空列表或空字符串可清空。
        """
        try:
            dates = _parse_skip_dates(dates_or_text)
        except ValueError as exc:
            return False, str(exc)
        ok, message = self._apply({"skip_dates": dates})
        if not ok:
            return False, message
        if dates:
            return True, f"已保存 {len(dates)} 个不自动换组的日期"
        return True, "已清空不自动换组的日期"

    def is_skipped(self, date: Any) -> bool:
        """date 可为 date / datetime / YYYY-MM-DD 字符串。"""
        day = _as_day(date)
        return bool(day) and day in self._config["skip_dates"]

    # ------------------------------------------------------------ 判断与执行
    def _coerce_now(self, now: Any = None) -> _dt.datetime:
        if now is None:
            now = self._now_fn()
        if isinstance(now, _dt.datetime):
            return now
        if isinstance(now, _dt.date):
            return _dt.datetime.combine(now, _dt.time(0, 0))
        raise TypeError("now 必须是 datetime.datetime")

    def _seconds_from_schedule(self, now: _dt.datetime) -> float:
        hour, minute = (int(part) for part in self.time_text.split(":", 1))
        scheduled = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return (now - scheduled).total_seconds()

    def _in_fire_window(self, now: _dt.datetime) -> bool:
        delta = self._seconds_from_schedule(now)
        return 0 <= delta < FIRE_WINDOW_SECONDS

    def _has_visible_groups(self) -> bool:
        """只在 store.visible_kinds 对应的组池里有组时才允许换组。"""
        try:
            raw_kinds = getattr(self.store, "visible_kinds", None)
            if raw_kinds is None:          # 最小测试替身没有该属性：交由 advance 判断
                return True
            kinds = tuple(raw_kinds)
        except Exception:
            logging.exception("自动换组：读取 store.visible_kinds 失败")
            return False
        if not kinds:
            return False
        groups_for = getattr(self.store, "groups_for", None)
        if not callable(groups_for):
            return True
        try:
            return any(bool(groups_for(kind)) for kind in kinds)
        except Exception:
            logging.exception("自动换组：读取 store 小组失败")
            return False

    def _evaluate(self, now: _dt.datetime) -> Tuple[bool, str, str]:
        """(是否可换组, 中文原因, 内部代码)。纯函数，不产生副作用。"""
        today = now.date().isoformat()
        if not self._config["enabled"]:
            return False, "自动换组已关闭（未开启）", "disabled"
        if self._web_only_locked():
            return False, "仅网页换组已开启，自动换组暂停", "web_only"
        if self._config["last_fired"] == today:
            return False, "今天已自动换组过，同一天不重复", "already"
        if today in self._config["skip_dates"]:
            return False, f"{today} 在跳过日期中（不自动换组）", "skip_date"
        if self._config["weekdays_only"] and now.weekday() >= 5:
            return False, "周末不自动换组（仅工作日）", "weekend"
        delta = self._seconds_from_schedule(now)
        if delta < 0:
            return False, f"未到点（{self.time_text}）", "before"
        if delta >= FIRE_WINDOW_SECONDS:
            return False, "已过点，超过触发窗口（不补换）", "missed"
        if not self._has_visible_groups():
            return False, "当前没有可换的小组", "no_groups"
        return True, f"到点（{self.time_text}）", "due"

    def should_fire(self, now: Any = None) -> Tuple[bool, str]:
        """判断此刻是否应自动换组，不触发、不发信号、不写文件。"""
        when = self._coerce_now(now)
        ok, reason, _code = self._evaluate(when)
        return ok, reason

    def _web_only_locked(self) -> bool:
        """网站在「应用设置」开启仅网页换组后，自动换组暂停但不丢配置。"""
        try:
            settings = getattr(self.store, "settings", None)
            return isinstance(settings, dict) and bool(settings.get("web_only_switch", False))
        except Exception:
            return False

    def _notify(self, kind: str, day: str, message: str) -> None:
        """同一类别提示每天最多发一次，避免 20 秒 tick 反复刷屏。"""
        if self._notices.get(kind) == day:
            return
        self._notices[kind] = day
        signal = self.skipped if kind == "skipped" else self.failed
        signal.emit(message)

    def check(self, now: Any = None) -> bool:
        """检查并执行自动换组；本次真正换组成功才返回 True。"""
        if self._firing:                     # 重入（例如 store.changed 槽里又调 check）
            return False
        when = self._coerce_now(now)
        should, _reason, code = self._evaluate(when)
        if should:
            return self._fire(when)

        today = when.date().isoformat()
        if code == "skip_date" and self._in_fire_window(when):
            self._notify(
                "skipped", today,
                f"自动换组：{today} 在跳过日期中，{self.time_text} 未换组",
            )
        elif code == "weekend" and self._in_fire_window(when):
            self._notify(
                "skipped", today,
                f"自动换组：今天是周末，{self.time_text} 未换组",
            )
        elif code == "no_groups" and self._in_fire_window(when):
            self._notify("failed", today, "自动换组失败：当前没有可换的小组")
        return False

    def _mark_history_auto(self, previous_top: Any) -> bool:
        """把本次 advance 新写入的最近一条“换下一组”记录标注为自动，并保存。"""
        try:
            state = getattr(self.store, "state", None)
            if not isinstance(state, dict):
                return False
            history = state.get("history")
            if not isinstance(history, list) or not history:
                return False
            item = history[0]
            if not isinstance(item, dict) or item is previous_top:
                return False
            if item.get("kind", "both") != "both":
                return False
            item["source"] = "自动"
            save = getattr(self.store, "save", None)
            if callable(save):
                try:
                    save()
                except Exception:
                    logging.exception("自动换组：保存更换记录来源失败")
            return True
        except Exception:
            logging.exception("自动换组：标注更换记录来源失败")
            return False

    def _fire(self, now: _dt.datetime) -> bool:
        self._firing = True
        try:
            previous_top = None
            try:
                state = getattr(self.store, "state", None)
                if isinstance(state, dict) and isinstance(state.get("history"), list):
                    if state["history"]:
                        previous_top = state["history"][0]
            except Exception:
                previous_top = None

            today = now.date().isoformat()
            try:
                advanced = bool(self.store.advance("both"))
            except Exception as exc:
                detail = str(exc).strip() or exc.__class__.__name__
                logging.exception("自动换组：调用 store.advance('both') 失败")
                self._notify("failed", today, f"自动换组失败：{detail[:120]}")
                return False
            if not advanced:
                logging.warning("自动换组：store.advance('both') 返回 False，本次未换组")
                self._notify("failed", today, "自动换组失败：未能换到下一组")
                return False

            self._mark_history_auto(previous_top)
            self._config["last_fired"] = today
            if not self._save():
                logging.error("自动换组已执行，但防重复记录保存失败：%s", self.save_error)
            self.changed.emit()

            message = f"自动换组：{self.time_text} 已换到下一组"
            self.triggered.emit(message)
            logging.info("自动换组已触发：%s", now.isoformat(timespec="seconds"))
            return True
        finally:
            self._firing = False

    # ------------------------------------------------------------ 下次时间与文案
    def next_run(self, now: Any = None) -> Optional[_dt.datetime]:
        """下一次计划换组时间（datetime，保留 now 的时区）；未开启或无可用日期返回 None。

        - 今天仍在窗口内且今天未触发过：返回今天的计划时间；
        - 今天已过窗口或已触发过：顺延到下一个符合规则的日子；
        - 自动跳过 skip_dates，以及 weekdays_only=True 时的周末。
        """
        if not self._config["enabled"]:
            return None
        if self._web_only_locked():
            return None
        when = self._coerce_now(now)
        today = when.date()
        hour, minute = (int(part) for part in self.time_text.split(":", 1))
        clock = _dt.time(hour, minute)
        for offset in range(LOOKAHEAD_DAYS + 1):
            day = today + _dt.timedelta(days=offset)
            day_text = day.isoformat()
            if day_text in self._config["skip_dates"]:
                continue
            if self._config["weekdays_only"] and day.weekday() >= 5:
                continue
            candidate = _dt.datetime.combine(day, clock, tzinfo=when.tzinfo)
            if offset == 0:
                if self._config["last_fired"] == day_text:
                    continue
                if when >= candidate + _dt.timedelta(seconds=FIRE_WINDOW_SECONDS):
                    continue
            return candidate
        return None

    def hint_text(self) -> str:
        """给管理界面/托盘提示用的简短中文说明（只读，不触发换组）。"""
        if self._web_only_locked():
            state = "自动换组已暂停：仅网页换组已开启" if self._config["enabled"] else "自动换组未开启（默认关闭），且当前仅网页换组"
            return state + "。请在网页控制台关闭「仅网页换组」后恢复；本机手动换组已禁用。"
        scope = "周一至周五" if self._config["weekdays_only"] else "每天"
        count = len(self._config["skip_dates"])
        skip_note = f"，跳过 {count} 个日期" if count else ""
        if not self._config["enabled"]:
            return (f"自动换组未开启（默认关闭）。开启后将在{scope} {self.time_text} "
                    f"自动换到下一组{skip_note}；节假日、调休等请加入不自动换组的日期。")
        nxt = self.next_run()
        if nxt is None:
            return (f"自动换组已开启：{scope} {self.time_text} 自动换到下一组{skip_note}。"
                    "近期没有可自动换组的日期。")
        return (f"自动换组已开启：{scope} {self.time_text} 自动换到下一组{skip_note}。"
                f"下次：{nxt.strftime('%Y-%m-%d %H:%M')}。")

    # ------------------------------------------------------------ 定时器
    def _on_timeout(self) -> None:
        try:
            self.check()
        except Exception:
            logging.exception("自动换组定时检查失败")

    def start(self) -> None:
        """启动内部 QTimer（幂等）。不会立即 check，首次 tick 在 TICK_MS 之后。"""
        if self._timer.isActive():
            return
        if QCoreApplication.instance() is None:
            logging.debug("自动换组：当前没有 Qt 事件循环，定时器未启动")
            return
        self._timer.start()

    def stop(self) -> None:
        """停止内部 QTimer（幂等）。已加载的配置与 last_fired 不受影响。"""
        if self._timer.isActive():
            self._timer.stop()
