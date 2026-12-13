# -*- coding: utf-8 -*-
"""V2 外观系统：8 套皮肤 = 设计令牌 + 背景绘制 + 样式表

皮肤只描述「质感」，不描述布局。悬浮窗、管理界面都从皮肤取色和字体，
因此切换皮肤只需要改一个 key，界面即时重绘。
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, Dict, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QLinearGradient,
                           QPainter, QPen, QPixmap, QRadialGradient)

# ------------------------------------------------------------------ 字体

_FONT_MAP = {
    "kai": ["KaiTi", "STKaiti", "Microsoft YaHei UI"],
    "fang": ["FangSong", "STFangsong", "Microsoft YaHei UI"],
    "hei": ["SimHei", "Microsoft YaHei UI"],
    "yahei": ["Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC"],
}

_family_cache: Dict[str, str] = {}


def family(kind: str) -> str:
    """取实际可用的字体族名（探测一次后缓存）"""
    if kind in _family_cache:
        return _family_cache[kind]
    cands = _FONT_MAP.get(kind, _FONT_MAP["yahei"])
    families = set(QFontDatabase.families())
    picked = next((f for f in cands if f in families), cands[0])
    _family_cache[kind] = picked
    return picked


def font(kind: str, size: float, bold: bool = False, spacing: float = 0.0) -> QFont:
    f = QFont(family(kind))
    f.setPointSizeF(max(6.0, size))
    f.setBold(bold)
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return f


# ------------------------------------------------------------------ 皮肤

@dataclass
class Skin:
    key: str
    name: str
    desc: str
    kind: str                      # glass / paper / chalk / exercise / sticky / kraft
    bg_a: str                      # 渐变起点 / 主底色
    bg_b: str = ""                 # 渐变终点
    alpha: float = 1.0             # 整卡不透明度
    card_bg: str = "#FFFFFF"
    card_alpha: float = 0.10
    card_border: str = "#FFFFFF"
    card_border_alpha: float = 0.10
    border_w: float = 1.0
    text: str = "#FFFFFF"
    sub: str = "#C8D2E4"
    accent: str = "#8FBAFF"
    radius: float = 18.0
    card_radius: float = 13.0
    title_font: str = "yahei"
    body_font: str = "yahei"
    name_font: str = "yahei"
    name_spacing: float = 0.0
    title_spacing: float = 0.0
    shadow: bool = True
    rotate_cards: float = 0.0      # 便签墙：卡片微旋转角度
    decor: Tuple[str, ...] = ()    # tape / stamp / double / margin / lines / noise
    icon: str = "#FFFFFF"          # 悬浮窗右上角图标颜色


SKINS: Dict[str, Skin] = {
    "glass": Skin(
        key="glass", name="雾面玻璃", desc="渐变蓝灰 · 半透明内卡", kind="glass",
        bg_a="#384C6C", bg_b="#1E2E46", alpha=1.0,
        card_bg="#FFFFFF", card_alpha=0.095,
        card_border="#FFFFFF", card_border_alpha=0.09,
        text="#FFFFFF", sub="#C3D0E2", accent="#8FBAFF",
        radius=18, card_radius=13, title_font="yahei", name_font="yahei",
        shadow=True, decor=("shadow",),
    ),
    "teal": Skin(
        key="teal", name="墨绿磨砂", desc="同款玻璃 · 换松绿", kind="glass",
        bg_a="#26483E", bg_b="#142A24", alpha=1.0,
        card_bg="#FFFFFF", card_alpha=0.078,
        card_border="#FFFFFF", card_border_alpha=0.08,
        text="#F2F6F0", sub="#BBD3C2", accent="#9FD3B0",
        radius=18, card_radius=13, shadow=True, decor=("shadow",),
    ),
    "warm": Skin(
        key="warm", name="暖灯深灰", desc="低蓝光 · 夜自习护眼", kind="glass",
        bg_a="#3A3430", bg_b="#221E1C", alpha=1.0,
        card_bg="#FFECD6", card_alpha=0.078,
        card_border="#FFECD6", card_border_alpha=0.08,
        text="#F5EDE2", sub="#C9BAA8", accent="#E8B464",
        radius=18, card_radius=13, shadow=True, decor=("shadow",),
    ),
    "paper": Skin(
        key="paper", name="纸白值日册", desc="手描墨线 · 白天投影最清楚", kind="paper",
        bg_a="#FAF7EF", card_bg="#FFFFFF", card_alpha=1.0,
        card_border="#2B2B2B", card_border_alpha=1.0, border_w=2.0,
        text="#2B2B2B", sub="#8A8073", accent="#2F5D50",
        radius=14, card_radius=12, title_font="kai", name_font="yahei",
        name_spacing=1.2, title_spacing=1.0, shadow=True,
        decor=("ink", "tape"), icon="#5A5247",
    ),
    "chalk": Skin(
        key="chalk", name="黑板报", desc="粉笔字 · 哑光不反光", kind="chalk",
        bg_a="#20342A", card_bg="#EDEDE4", card_alpha=0.0,
        card_border="#8FA396", card_border_alpha=0.67, border_w=1.5,
        text="#EDEDE4", sub="#A9BCB0", accent="#F2D06B",
        radius=3, card_radius=4, title_font="kai", name_font="kai",
        name_spacing=3.0, title_spacing=3.0, shadow=False,
        decor=("chalk", "double"), icon="#A9BCB0",
    ),
    "exercise": Skin(
        key="exercise", name="作业本", desc="横线纸 · 红边线 · 仿宋", kind="exercise",
        bg_a="#FBFAF4", card_bg="#FBFAF4", card_alpha=0.93,
        card_border="#2A3A5C", card_border_alpha=0.28, border_w=1.0,
        text="#2A3A5C", sub="#8C97AB", accent="#C4362E",
        radius=2, card_radius=0, title_font="kai", body_font="fang", name_font="fang",
        name_spacing=1.0, title_spacing=2.0, shadow=True,
        decor=("rule", "margin"), icon="#7B8AA3",
    ),
    "sticky": Skin(
        key="sticky", name="便签墙", desc="彩色便利贴 · 微旋转", kind="sticky",
        bg_a="#E7E2D6", card_bg="#F5E08A", card_alpha=1.0,
        card_border="#2B2B2B", card_border_alpha=0.0, border_w=0.0,
        text="#2B2B2B", sub="#6E6459", accent="#B5442E",
        radius=4, card_radius=1, title_font="kai", name_font="yahei",
        title_spacing=1.0, shadow=True, rotate_cards=1.3,
        decor=("board",), icon="#5A5247",
    ),
    "contrast": Skin(
        key="contrast", name="黑白投影", desc="黑底白字 · 大屏高对比", kind="glass",
        bg_a="#090909", bg_b="#090909", text="#FFFFFF", sub="#F5F5F5",
        card_alpha=0, card_border_alpha=.88, accent="#FFDD48", radius=4, card_radius=2,
    ),
    "berry": Skin(
        key="berry", name="梅子紫", desc="深紫底 · 浅粉标记", kind="glass",
        bg_a="#513748", bg_b="#281D2C", sub="#F2D6E5", accent="#FFB3BF",
        card_alpha=.08, card_radius=6, radius=10,
    ),
    "linen": Skin(
        key="linen", name="青瓷", desc="青白底 · 墨绿字", kind="glass",
        bg_a="#E6F3EE", bg_b="#CBE3DA", text="#133F36", sub="#345A50",
        card_alpha=.58, card_border="#416556", card_border_alpha=.28, accent="#16654F",
        radius=10, card_radius=5, icon="#163B33",
    ),
    "blueprint": Skin(
        key="blueprint", name="蓝图", desc="靛蓝底 · 浅蓝线框", kind="glass",
        bg_a="#17457A", bg_b="#153462", sub="#DBEBFE", accent="#97F0F9",
        card_alpha=.02, card_border_alpha=.5, radius=0, card_radius=0,
    ),
    "kraft": Skin(
        key="kraft", name="牛皮纸档案", desc="土黄纸 · 方章标签", kind="kraft",
        bg_a="#D8C4A0", card_bg="#E9DCC2", card_alpha=1.0,
        card_border="#3C2E1E", card_border_alpha=1.0, border_w=1.5,
        text="#3C2E1E", sub="#6B573C", accent="#A6703F",
        radius=1, card_radius=0, title_font="hei", name_font="hei",
        name_spacing=1.5, title_spacing=2.0, shadow=True,
        decor=("kraft", "stamp"), icon="#6B573C",
    ),
}

SKIN_ORDER = ["glass", "teal", "warm", "chalk", "paper", "exercise", "sticky", "kraft",
              "linen", "contrast", "berry", "blueprint"]
DEFAULT_SKIN = "glass"

# 管理界面固定用纸面配色：皮肤只影响悬浮窗，设置页必须始终可读
ADMIN = {
    "paper": "#F3F0E7",
    "nav": "#E9E3D5",
    "card": "#FFFDF8",
    "ink": "#2B2B2B",
    "sub": "#7A7266",
    "accent": "#2F5D50",
    "line": "#C9C1B0",
    "danger": "#B5442E",
}


def get(key: str) -> Skin:
    return SKINS.get(key) or SKINS[DEFAULT_SKIN]


def color(hexstr: str, alpha: float = 1.0) -> QColor:
    c = QColor(hexstr)
    if alpha < 1.0:
        c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


# ------------------------------------------------------------------ 纹理

_noise_cache: Dict[int, QPixmap] = {}


def _noise_tile(strength: int = 14) -> QPixmap:
    """手绘纸纹/粉笔颗粒：一次性生成并缓存"""
    if strength in _noise_cache:
        return _noise_cache[strength]
    size = 64
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    rnd = random.Random(20261211)
    for _ in range(260):
        a = rnd.randint(2, strength)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, a))
        p.drawRect(rnd.randint(0, size - 1), rnd.randint(0, size - 1), 1, 1)
    for _ in range(120):
        a = rnd.randint(2, strength)
        p.setBrush(QColor(255, 255, 255, a))
        p.drawRect(rnd.randint(0, size - 1), rnd.randint(0, size - 1), 1, 1)
    p.end()
    _noise_cache[strength] = pm
    return pm


def _paint_noise(p: QPainter, rect: QRectF, strength: int = 14) -> None:
    p.drawTiledPixmap(rect, _noise_tile(strength))


# ------------------------------------------------------------------ 背景绘制

def paint_panel(p: QPainter, rect: QRectF, skin: Skin, opacity: float = 1.0) -> None:
    """在 rect 内绘制皮肤底板（调用方需已开启抗锯齿）"""
    p.setRenderHint(QPainter.Antialiasing, True)
    eff = max(0.25, min(1.0, opacity))
    r = skin.radius

    if skin.kind == "glass":
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        g.setColorAt(0.0, color(skin.bg_a, eff))
        g.setColorAt(1.0, color(skin.bg_b or skin.bg_a, eff))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(g))
        p.drawRoundedRect(rect, r, r)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color("#FFFFFF", 0.15 * eff), 1.0))
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), r, r)

    elif skin.kind in ("paper", "exercise", "kraft", "sticky"):
        p.setPen(Qt.NoPen)
        p.setBrush(color(skin.bg_a, eff))
        if skin.kind == "paper":
            # 手描框：四角半径不同，模拟手画
            p.drawRoundedRect(rect, r, r)
            _paint_noise(p, rect, 10)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color(skin.bg_b or "#2B2B2B", eff), skin.border_w))
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), r, r)
        elif skin.kind == "sticky":
            p.drawRect(rect)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color("#2B2B2B", eff), 2.0))
            p.drawRect(rect.adjusted(1, 1, -1, -1))
        elif skin.kind == "kraft":
            p.drawRect(rect)
            # 竖向纸纹
            p.setPen(QPen(QColor(0, 0, 0, 12), 1))
            x = rect.left() + 3
            while x < rect.right():
                p.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
                x += 4
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color("#3C2E1E", eff), 2.0))
            p.drawRect(rect.adjusted(1, 1, -1, -1))
        else:  # exercise
            p.drawRect(rect)
            p.setPen(QPen(QColor(42, 58, 92, 26), 1))
            y = rect.top() + 10
            while y < rect.bottom():
                p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
                y += 17
            # 红色边线
            p.setPen(QPen(QColor(196, 54, 46, 90), 1.5))
            p.drawLine(QPointF(rect.left() + 18, rect.top()), QPointF(rect.left() + 18, rect.bottom()))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(color("#2A3A5C", 0.85 * eff), 1.2))
            p.drawRect(rect.adjusted(0.6, 0.6, -0.6, -0.6))

    elif skin.kind == "chalk":
        p.setPen(Qt.NoPen)
        p.setBrush(color(skin.bg_a, eff))
        p.drawRect(rect)
        _paint_noise(p, rect, 18)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color("#8FA396", 0.67 * eff), 2.0))
        p.drawRect(rect.adjusted(1, 1, -1, -1))
        p.setPen(QPen(color("#8FA396", 0.35 * eff), 1.0))
        p.drawRect(rect.adjusted(5, 5, -5, -5))


def paint_card(p: QPainter, rect: QRectF, skin: Skin, index: int = 0) -> None:
    """绘制值日卡片底板"""
    p.setRenderHint(QPainter.Antialiasing, True)
    r = skin.card_radius
    if skin.kind in ("glass", "teal", "warm"):
        p.setPen(Qt.NoPen)
        p.setBrush(color(skin.card_bg, skin.card_alpha))
        p.drawRoundedRect(rect, r, r)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color(skin.card_border, skin.card_border_alpha), 1.0))
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), r, r)
        return

    if skin.kind == "sticky":
        bg = "#F5E08A" if index % 2 == 0 else "#CFE3B4"
        p.setPen(Qt.NoPen)
        p.setBrush(color(bg))
        p.drawRect(rect)
        p.setPen(QPen(QColor(0, 0, 0, 30), 1))
        p.drawLine(rect.bottomLeft(), rect.bottomRight())
        return

    if skin.kind == "chalk":
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.NoBrush)
        accent = "#F2D06B" if index % 2 == 0 else "#E89A9A"
        p.setPen(QPen(color(accent, 0.6), 1.5))
        p.drawRoundedRect(rect, r, r)
        return

    if skin.kind == "kraft":
        p.setPen(Qt.NoPen)
        p.setBrush(color(skin.card_bg))
        p.drawRect(rect)
        side = "#A6703F" if index % 2 == 0 else "#7A5C3A"
        p.setBrush(color(side))
        p.drawRect(QRectF(rect.left(), rect.top(), 4, rect.height()))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color("#3C2E1E"), 1.2))
        p.drawRect(rect.adjusted(0.6, 0.6, -0.6, -0.6))
        return

    if skin.kind == "exercise":
        p.setPen(Qt.NoPen)
        p.setBrush(color(skin.card_bg, 0.93))
        p.drawRect(rect)
        side = "#2A3A5C" if index % 2 == 0 else "#C4362E"
        p.setBrush(color(side))
        p.drawRect(QRectF(rect.left(), rect.top(), 3, rect.height()))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color("#2A3A5C", 0.26), 1.0))
        p.drawRect(rect.adjusted(0.5, 0.5, -0.5, -0.5))
        return

    # paper
    p.setPen(Qt.NoPen)
    fill = "#F3F8F4" if index % 2 == 0 else "#FDF6EC"
    p.setBrush(color(fill))
    p.drawRoundedRect(rect, r, r)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(color("#2B2B2B"), 2.0))
    p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), r, r)


# ------------------------------------------------------------------ 样式表

def menu_qss(skin: Skin) -> str:
    """触屏友好的菜单（项高 >= 40px）"""
    bg = "#2A2A28" if skin.kind in ("glass", "teal", "warm", "chalk") else skin.bg_a
    fg = skin.text if skin.kind in ("glass", "teal", "warm", "chalk") else "#2B2B2B"
    r = max(4, int(skin.radius // 2))
    return f"""
    QMenu {{
        background: {bg};
        border: 1px solid rgba(255,255,255,0.12);
        border-radius: {r}px;
        padding: 6px;
        color: {fg};
    }}
    QMenu::item {{
        padding: 11px 28px 11px 26px;
        border-radius: 6px;
        min-width: 176px;
        min-height: 22px;
        font-size: 14px;
    }}
    QMenu::item:selected {{ background: rgba(255,255,255,0.12); }}
    QMenu::item:disabled {{ color: rgba(200,200,200,0.4); }}
    QMenu::separator {{ height: 1px; background: rgba(255,255,255,0.12); margin: 5px 10px; }}
    """
