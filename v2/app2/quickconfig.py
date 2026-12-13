# -*- coding: utf-8 -*-
"""快速配置：把一整套设置做成「预设」，一键套用或存档带走

两种用法：
1. 点预设卡片（常见班级规模）→ 立刻按那个样子配好，最适合开学第一周
2. 导出/导入 .dutyconf 文件 → 换电脑、换班级、给同事抄一份

预设只改「设置 + 小组数量 + 名单分配」，不会偷偷覆盖已有名单，
除非用户明确选了「连名单一起换」。
"""
from __future__ import annotations

import copy
import json
import os
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QVBoxLayout, QScrollArea,
                               QWidget)

from .data import Store, app_dir, default_settings, new_id
from .theme import SKINS
from .touch import enable_touch_scroll
from .transfer_dialog import TransferDialog, prompt

CONF_EXT = ".dutyconf"
CONF_KIND = "duty-quickconf"

QSS = """
QDialog { background: #161d30; }
QLabel { color: #eef2ff; font-size: 14px; background: transparent; }
QLabel#h1 { font-size: 20px; font-weight: 700; }
QLabel#hint { color: #9aa6c8; font-size: 13px; }
QPushButton {
    background: rgba(255,255,255,0.08);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 11px; padding: 10px 18px;
    color: #eef2ff; font-size: 14px; min-height: 34px; text-align: left;
}
QPushButton:hover { background: rgba(255,255,255,0.15); }
QPushButton#primary { background: #4f8cff; border-color: #4f8cff; font-weight: 600; }
QCheckBox { color: #c9d4ea; font-size: 13px; spacing: 8px; min-height: 30px; }
QCheckBox::indicator {
    width: 19px; height: 19px; border-radius: 6px;
    border: 1px solid rgba(255,255,255,0.25);
    background: rgba(255,255,255,0.06);
}
QCheckBox::indicator:checked { background: #4f8cff; border-color: #4f8cff; }
"""


# ---------------------------------------------------------------- 预设定义
PRESETS: List[Dict[str, Any]] = [
    {
        "key": "classic4",
        "name": "4 组轮换（最常见）",
        "desc": "教室 + 清洁区同一套名单，一组同时做两处，按顺序往下轮。",
        "group_count": 4,
        "settings": {"group_mode": "shared", "show_cleaning": True,
                     "layout": "single", "dual_mode": "current_next",
                     "flat": False},
    },
    {
        "key": "six_groups",
        "name": "6 组轮换",
        "desc": "教室和清洁区共用六个小组。",
        "group_count": 6,
        "settings": {"group_mode": "shared", "show_cleaning": True,
                     "layout": "single", "dual_mode": "current_next"},
    },
    {
        "key": "dual_view",
        "name": "同时看当前组和下一组",
        "desc": "悬浮窗多一张卡，提前知道下一组是谁，方便通知。",
        "group_count": 4,
        "settings": {"group_mode": "shared", "show_cleaning": True,
                     "layout": "dual", "dual_mode": "current_next"},
    },
    {
        "key": "separate",
        "name": "分开排班",
        "desc": "教室和清洁区各有一份名单。",
        "group_count": 4,
        "settings": {"group_mode": "separate", "show_cleaning": True,
                     "layout": "single"},
    },
    {
        "key": "no_cleaning",
        "name": "只排教室值日",
        "desc": "没有清洁区，只显示教室值日生。",
        "group_count": 4,
        "settings": {"group_mode": "shared", "show_cleaning": False,
                     "layout": "single"},
    },
    {
        "key": "cleaning_only",
        "name": "只排清洁区",
        "desc": "只显示清洁区，每次轮换两组。",
        "group_count": 4,
        "settings": {"show_classroom": False, "show_cleaning": True, "cleaning_paired": True},
    },
    {
        "key": "big_class",
        "name": "大班（8 组、分工细）",
        "desc": "8 组轮换，适合组多人少的情况。",
        "group_count": 8,
        "settings": {"group_mode": "shared", "show_cleaning": True,
                     "layout": "single", "dual_mode": "current_next"},
    },
]

# 会被预设/导入改动的设置键（白名单，避免误改别的）
CONF_KEYS = (
    "group_mode", "show_classroom", "show_cleaning", "cleaning_paired", "show_members", "show_date",
    "show_weekday", "show_elapsed", "layout", "dual_mode",
    "float_scale", "opacity", "always_on_top", "cleaning_direction", "skin",
    "anim_enabled", "anim_switch", "anim_entrance", "anim_splash",
    "anim_low_power", "remind_times", "remind_silent", "remind_skip_weekend", "remind_native",
)


def apply_preset(store: Store, preset: Dict[str, Any], *,
                 replace_groups: bool = False,
                 keep_names: bool = True) -> Tuple[bool, str]:
    """套用一个预设；keep_names=True 时尽量保留原有名单"""
    if not preset:
        return False, "预设内容为空"

    count = int(preset.get("group_count") or 0)
    candidate = copy.deepcopy(store.state)
    candidate["settings"].update(show_classroom=True, cleaning_paired=False)
    for key, value in (preset.get("settings") or {}).items():
        if key in CONF_KEYS:
            candidate["settings"][key] = value

    if count > 0:
        lists = ("groups", "q_groups") if candidate["settings"]["group_mode"] == "separate" else ("groups",)
        for key in lists:
            groups = candidate[key]
            if replace_groups and not keep_names:
                groups = []
            if len(groups) < count:
                groups = list(groups) + [
                    {"id": new_id("g"), "name": f"第{i + 1}组", "members": ""}
                    for i in range(len(groups), count)
                ]
            candidate[key] = groups

    store._fix_current(candidate)
    ok, message = store.replace_roster(candidate)
    if not ok:
        return False, message
    return True, f"已套用「{preset.get('name', '预设')}」"


# ---------------------------------------------------------------- 导出导入
def export_conf(store: Store, path: str) -> Tuple[bool, str]:
    payload = {
        "kind": CONF_KIND,
        "app": "值日安排",
        "version": 2,
        "settings": {k: store.settings.get(k) for k in CONF_KEYS
                     if k in store.settings},
        "groups": [{"name": g.get("name", ""), "members": g.get("members", "")}
                   for g in (store.state.get("groups") or [])],
        "q_groups": [{"name": g.get("name", ""), "members": g.get("members", "")}
                     for g in store.state["q_groups"]],
        "areas": [{"name": a.get("name", "")} for a in (store.state.get("areas") or [])],
    }
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        return True, path
    except Exception as e:
        return False, str(e)


def import_conf(store: Store, path: str, *,
                replace_groups: bool = True) -> Tuple[bool, str]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return False, f"读不了这个文件：{e}"
    if not isinstance(data, dict) or data.get("kind") != CONF_KIND:
        return False, "请选择有效的 .dutyconf 配置文件"
    settings = data.get("settings", {})
    if not isinstance(settings, dict):
        return False, "设置格式不正确"
    defaults = default_settings()
    settings = {k: v for k, v in settings.items() if k in CONF_KEYS and k in defaults}
    if "show_cleaning" in settings:
        settings.setdefault("show_classroom", True)
        settings.setdefault("cleaning_paired", False)
    if settings.get("show_classroom") is False and settings.get("show_cleaning") is False:
        return False, "教室和清洁区至少要显示一项。"
    for key, value in settings.items():
        expected = type(defaults[key])
        if expected is float:
            low, high = (0.3, 1.0) if key == "opacity" else (0.75, 1.5)
            if type(value) not in (int, float) or not low <= value <= high:
                return False, f"配置中的 {key} 超出允许范围"
        elif type(value) is not expected:
            return False, f"配置中的 {key} 格式不正确"
    for key, choices in {"skin": SKINS, "layout": ("single", "dual"), "group_mode": ("shared", "separate"),
                         "dual_mode": ("side", "stack", "current_next", "paired"),
                         "cleaning_direction": ("forward", "reverse")}.items():
        if key in settings and settings[key] not in choices:
            return False, f"配置中的 {key} 无效"

    incoming = {}
    if replace_groups:
        for key in ("groups", "q_groups", "areas"):
            items = data.get(key)
            if items is None:
                continue
            if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
                return False, "名单或清洁区格式不正确"
            if not items:
                continue
            if key == "areas":
                incoming[key] = [{"id": new_id("a"), "name": str(item.get("name") or "清洁区")}
                                 for item in items]
            else:
                try:
                    incoming[key] = Store._norm_groups(items)
                except ValueError as exc:
                    return False, str(exc)
        if "groups" in incoming and "q_groups" not in incoming and not store.has_custom_roster:
            incoming["q_groups"] = [dict(group) for group in incoming["groups"]]

    got_groups = len(incoming.get("groups", []))
    got_settings = len(settings)
    candidate = copy.deepcopy(store.state)
    candidate["settings"].update(settings)
    candidate.update(incoming)
    store._fix_current(candidate)
    ok, message = store.replace_roster(candidate)
    if not ok:
        return False, message
    msg = f"导入了 {got_settings} 项设置"
    if got_groups:
        msg += f"、{got_groups} 个小组"
    return True, msg


# ---------------------------------------------------------------- 界面
class QuickConfigDialog(QDialog):
    """预设列表 + 导出/导入入口"""

    def __init__(self, store: Store, parent=None) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("快速配置")
        self.setStyleSheet(QSS)
        self.setModal(True)
        self.setMinimumWidth(470)
        self.changed = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 20)
        lay.setSpacing(10)

        t = QLabel("快速配置")
        t.setObjectName("h1")
        lay.addWidget(t)
        h = QLabel("套用预设只改设置和组数，原有名单默认保留；"
                   "之后随时能在「小组管理」里调整。")
        h.setObjectName("hint")
        h.setWordWrap(True)
        lay.addWidget(h)

        self.ck_keep = QCheckBox("保留现有名单（只改组数和设置）")
        self.ck_keep.setChecked(True)
        lay.addWidget(self.ck_keep)

        view = QScrollArea()
        view.setWidgetResizable(True)
        view.setStyleSheet("QScrollArea, QWidget#presetList { border: none; background: transparent; }")
        content = QWidget()
        content.setObjectName("presetList")
        presets = QVBoxLayout(content)
        presets.setContentsMargins(0, 0, 6, 0)
        for p in PRESETS:
            btn = QPushButton(f"{p['name']}\n{p['desc']}")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, pr=p: self._use(pr))
            presets.addWidget(btn)
        view.setWidget(content)
        enable_touch_scroll(view)
        lay.addWidget(view, 1)

        lay.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(10)
        b_exp = QPushButton("导出这份配置…")
        b_exp.clicked.connect(self._export)
        row.addWidget(b_exp)
        b_imp = QPushButton("导入配置…")
        b_imp.setObjectName("primary")
        b_imp.clicked.connect(self._import)
        row.addWidget(b_imp)
        row.addStretch(1)
        lay.addLayout(row)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        close = QPushButton("关闭")
        close.clicked.connect(self.reject)
        bottom.addWidget(close)
        lay.addLayout(bottom)

        self._center()

    def _use(self, preset: Dict[str, Any]) -> None:
        keep = self.ck_keep.isChecked()
        if not keep and self.store.has_custom_roster and QMessageBox.question(
            self, "替换已有名单", "套用此预设会重建相关小组并清空成员。继续吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        ) != QMessageBox.Yes:
            return
        ok, msg = apply_preset(self.store, preset, keep_names=keep, replace_groups=not keep)
        self.changed = self.changed or ok
        prompt(self, "已套用" if ok else "套用失败", msg)

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "导出配置", os.path.join(app_dir(), "值日配置" + CONF_EXT),
            f"值日配置 (*{CONF_EXT})")
        if not path:
            return
        ok, msg = export_conf(self.store, path)
        if ok:
            prompt(
                self, "导出成功",
                f"配置已保存到：\n{msg}\n\n拿到别的电脑用「导入配置」即可还原。")
        else:
            prompt(self, "导出失败", msg)

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入配置", app_dir(), f"值日配置 (*{CONF_EXT})")
        if not path:
            return
        replace = prompt(self, "导入快速配置",
                         f"所选文件：{os.path.basename(path)}\n\n"
                         "仅导入设置会保留当前名单。\n"
                         "导入设置和名单会替换文件中包含的小组及清洁区。", "preset")
        if replace == TransferDialog.CANCEL:
            return
        ok, msg = import_conf(self.store, path,
                              replace_groups=(replace == TransferDialog.REPLACE))
        self.changed = self.changed or ok
        if ok:
            prompt(self, "导入成功", msg)
        else:
            prompt(self, "导入失败", msg)

    def _center(self):
        scr = self.screen()
        if scr is None:
            return
        g = scr.availableGeometry()
        self.resize(min(560, g.width() - 40), min(620, g.height() - 64))
        self.move(g.center() - self.rect().center())
