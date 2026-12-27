# -*- coding: utf-8 -*-
"""V2 悬浮窗：单组 / 双组、8 套皮肤、自定义外观、锁定与鼠标穿透

布局（单一自我绘制根组件，避免样式嵌套导致的层级问题）
    ┌──────────────────────────┐
    │ 今日值日        ···  —   │  头部：可拖动
    │ 12月11日 周五            │
    │ ┌──────────────────────┐ │
    │ │ ● 教室值日     第3组 │ │  卡片（可点 → 快捷换组）
    │ │ 张三 李四 王五       │ │
    │ └──────────────────────┘ │
    │ ┌──────────────────────┐ │
    │ │ ● 清洁区   东侧走廊  │ │
    │ └──────────────────────┘ │
    │ 距上次换组 2 小时  [换下一组]│
    └──────────────────────────┘
"""
from __future__ import annotations

import os
from typing import List, Optional

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF,
                            QSize, Qt, QTimer, Property, Signal)
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QGuiApplication, QPainter, QPainterPath,
                           QPen, QPixmap)
from PySide6.QtWidgets import QWidget

from . import theme
from .data import Store, members_text, split_members
from .theme import Skin
from .widgets import Dot, Sketchy, draw_icon

BASE_W = 360.0
MIN_W = 260
MIN_H = 96


class FloatWindow(QWidget):
    quick_switch = Signal(str, str)     # (kind, group_id)
    open_admin = Signal()
    advance_requested = Signal(str)      # both / classroom / cleaning
    lock_changed = Signal(bool)

    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self.store = store
        self.skin: Skin = theme.get(store.settings.get("skin", theme.DEFAULT_SKIN))
        self._drag_from: Optional[QPoint] = None
        self._drag_origin: Optional[QPoint] = None
        self._resize_from: Optional[QPoint] = None
        self._size_from: Optional[QSize] = None
        self._bg: Optional[QPixmap] = None
        self._bg_path = ""
        self._pressed_card: Optional[int] = None
        self._anim_t = 0.0
        self._anim_seq: List[float] = []
        self._switch_flash = 0.0
        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(16)
        self._flash_timer.timeout.connect(self._tick_flash)
        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(30_000)
        self._elapsed_timer.timeout.connect(self.update)
        self._elapsed_timer.start()

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, False)
        self.setMouseTracking(True)
        self.setMinimumSize(MIN_W, MIN_H)
        self.setContextMenuPolicy(Qt.CustomContextMenu)

        self._apply_geometry()
        self._apply_topmost()
        self._load_background()
        store.changed.connect(self.refresh_from_store)
        self._build_anim()

    # ------------------------------------------------------------ 外观
    @property
    def scale(self) -> float:
        return max(0.80, min(1.80, self.width() / BASE_W))

    def fs(self, base: float) -> float:
        return max(7.5, base * self.scale)

    def set_skin(self, skin: Skin) -> None:
        self.skin = skin
        self.update()

    def _load_background(self) -> None:
        path = self.store.settings.get("background_image") or ""
        if path and path != self._bg_path and os.path.exists(path):
            pm = QPixmap(path)
            if not pm.isNull():
                self._bg = pm
                self._bg_path = path
                self.update()
                return
        if not path:
            self._bg = None
            self._bg_path = ""
            self.update()

    def _apply_geometry(self) -> None:
        s = self.store.settings
        pos = s.get("float_pos")
        size = s.get("float_size") or [360, 0]
        w = max(MIN_W, int(size[0] or 360))
        if pos and isinstance(pos, list) and len(pos) == 2:
            self.move(int(pos[0]), int(pos[1]))
        else:
            scr = QGuiApplication.primaryScreen().availableGeometry()
            self.move(scr.right() - w - 40, scr.top() + 60)
        self.resize(w, max(MIN_H, int(size[1] or 0)))
        self._fit_height()

    def _fit_height(self) -> None:
        """高度未手动锁定时，按内容自适应"""
        locked = int((self.store.settings.get("float_size") or [0, 0])[1] or 0)
        if locked:
            self.setFixedHeight(max(MIN_H, locked))
            return
        self.setMinimumHeight(MIN_H)
        self.setMaximumHeight(16777215)
        h = max(MIN_H, self.content_height())
        if self.height() != h:
            self.resize(self.width(), h)

    def _apply_topmost(self) -> None:
        flags = self.windowFlags()
        if self.store.settings.get("always_on_top"):
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        if self.store.settings.get("click_through"):
            flags |= Qt.WindowTransparentForInput
        else:
            flags &= ~Qt.WindowTransparentForInput
        if flags != self.windowFlags():
            was = self.isVisible()
            self.setWindowFlags(flags)
            if was:
                self.show()

    def set_click_through(self, on: bool) -> None:
        self.store.settings["click_through"] = on
        self._apply_topmost()
        self.store.save()
        self.lock_changed.emit(on)

    # ------------------------------------------------------------ 动画
    def _build_anim(self) -> None:
        self._anim = QPropertyAnimation(self, b"animT", self)
        self._anim.setDuration(260)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def _get_anim(self) -> float:
        return self._anim_t

    def _set_anim(self, v: float) -> None:
        self._anim_t = v
        self.update()

    animT = Property(float, _get_anim, _set_anim)

    def play_switch_anim(self) -> None:
        if not self._anim_enabled("anim_switch"):
            return
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._switch_flash = 1.0
        self._flash_timer.start()

    def _tick_flash(self) -> None:
        self._switch_flash = max(0.0, self._switch_flash - 0.06)
        self.update()
        if self._switch_flash <= 0.0:
            self._flash_timer.stop()

    def _anim_enabled(self, key: str) -> bool:
        s = self.store.settings
        if not s.get("anim_enabled", True):
            return False
        if s.get("anim_low_power", False):
            return False
        return bool(s.get(key, True))

    # ------------------------------------------------------------ 计算尺寸
    def _header_metrics(self) -> dict:
        """标题/日期行的统一行高，绘制与测高共用，避免重叠"""
        sc = self.scale
        title_h = self.fs(16) * 1.42
        date_h = self.fs(10.5) * 1.95
        return {"sc": sc, "title_h": title_h, "date_h": date_h,
                "top": 13 * sc, "x": 15 * sc}

    def content_height(self) -> int:
        s = self.store.settings
        sc = self.scale
        hm = self._header_metrics()
        h = hm["top"] + hm["title_h"]
        if s.get("show_date", True):
            h += hm["date_h"]
        h += 6 * sc
        rows = self._visible_rows()
        dual = s.get("layout") == "dual" and len(rows) > 1
        card_h = self._card_height()
        if dual and s.get("dual_mode") in ("side", "current_next"):
            h += card_h + 7 * sc
        else:
            h += (card_h + 7 * sc) * len(rows)
        if s.get("show_elapsed", True):
            h += 8 * sc + max(32 * sc, self.fs(10) * 2.6)
        return int(h + 14 * sc)

    def _card_height(self) -> float:
        sc = self.scale
        s = self.store.settings
        h = 10 * sc + self.fs(11.5) * 1.45           # 标签行
        if s.get("show_members", True):
            h += self._names_height() + 4 * sc
        else:
            h += 3 * sc
        return h + 9 * sc

    def _names_height(self) -> float:
        w = self._names_area_width()
        total = 0.0
        fm = QFontMetricsF(theme.font(self.skin.name_font, self.fs(17), True,
                                      self.skin.name_spacing))
        for _g, names in self._rows_data():
            if not names:
                continue
            text = "、".join(names)
            rect = fm.boundingRect(QRect(0, 0, max(40, int(w)), 10000),
                                   int(Qt.TextWordWrap), text)
            total = max(total, rect.height())
        return max(18.0, total) if total else 18.0

    def _names_area_width(self) -> float:
        s = self.store.settings
        dual = s.get("layout") == "dual" and s.get("dual_mode") == "side"
        w = self.width() - 32 * self.scale - 20
        if dual:
            w = (w - 10) / 2
        return max(60.0, w)

    def sizeHint(self) -> QSize:
        return QSize(int(360 * self.store.settings.get("float_scale", 1.0) or 360),
                     self.content_height())

    # ------------------------------------------------------------ 数据
    def _visible_rows(self) -> List[str]:
        s = self.store.settings
        dual = s.get("layout") == "dual"
        if dual:
            return ["classroom_a", "classroom_b"]
        rows = ["classroom"]
        if s.get("show_cleaning", True):
            rows.append("cleaning")
        return rows

    def _rows_data(self):
        """[(key, [names])]"""
        s = self.store.settings
        out = []
        if s.get("layout") == "dual":
            for g in self.store.dual_groups():
                out.append((g.get("id") or "", split_members(g.get("members", ""))))
        else:
            for key in self._visible_rows():
                g = (self.store.current_classroom() if key == "classroom"
                     else self.store.current_cleaning())
                if g:
                    out.append((g.get("id") or "", split_members(g.get("members", ""))))
        return out

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        s = self.store.settings
        sc = self.scale
        skin = self.skin
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -3)

        opacity = float(s.get("opacity", 0.65))
        if skin.kind in ("paper", "exercise", "kraft", "sticky", "chalk"):
            opacity = max(opacity, 0.86)   # 浅色皮肤不适合过透，保证可读

        # 背景图
        if self._bg is not None:
            p.save()
            path = QPainterPath()
            path.addRoundedRect(rect, skin.radius, skin.radius)
            p.setClipPath(path)
            scaled = self._bg.scaled(self.size(), Qt.KeepAspectRatioByExpanding,
                                     Qt.SmoothTransformation)
            p.setOpacity(min(1.0, 0.55 + opacity * 0.45))
            p.drawPixmap(int((self.width() - scaled.width()) / 2),
                         int((self.height() - scaled.height()) / 2), scaled)
            p.setOpacity(1.0)
            dim = float(s.get("background_dim", 0.35))
            p.fillRect(self.rect(), QColor(0, 0, 0, int(255 * dim)))
            p.restore()

        # 底板
        if skin.shadow:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 30))
            p.drawRoundedRect(rect.translated(0, 3), skin.radius, skin.radius)
        theme.paint_panel(p, rect, skin, opacity)

        # 内容
        self._paint_header(p, sc, s)
        self._paint_cards(p, sc, s)
        self._paint_footer(p, sc, s)

        # 换组闪烁（粉笔高亮/微光）
        if self._switch_flash > 0 and self._anim_enabled("anim_switch"):
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color("#FFFFFF", 0.10 * self._switch_flash))
            p.drawRoundedRect(rect, skin.radius, skin.radius)

        p.end()

    def _paint_header(self, p: QPainter, sc: float, s) -> None:
        skin = self.skin
        hm = self._header_metrics()
        x = hm["x"]
        y = hm["top"]
        icon_col = theme.color(skin.icon, 0.75)
        # 更多/最小化图标
        icon_y = y + (hm["title_h"] - 20 * sc) / 2
        draw_icon(p, "more", QRectF(self.width() - 66 * sc, icon_y, 20 * sc, 20 * sc), icon_col, 1.6)
        draw_icon(p, "min", QRectF(self.width() - 38 * sc, icon_y, 20 * sc, 20 * sc), icon_col, 1.6)

        p.setFont(theme.font(skin.title_font, self.fs(16), True, skin.title_spacing))
        p.setPen(theme.color(skin.text))
        p.drawText(QRectF(x, y, self.width() - 90 * sc, hm["title_h"]),
                   Qt.AlignLeft | Qt.AlignVCenter, "今日值日")

        if s.get("show_date", True):
            import datetime as _dt
            today = _dt.date.today()
            parts = []
            if s.get("show_weekday", True):
                parts.append("周" + "一二三四五六日"[today.weekday()])
            parts.append(f"{today.month}月{today.day}日")
            p.setFont(theme.font(skin.body_font, self.fs(10.5)))
            p.setPen(theme.color(skin.sub))
            p.drawText(QRectF(x, y + hm["title_h"], self.width() - 40 * sc, hm["date_h"]),
                       Qt.AlignLeft | Qt.AlignVCenter, "　".join(parts))

    def _card_rects(self) -> List[QRectF]:
        s = self.store.settings
        sc = self.scale
        x = 14 * sc
        w = self.width() - 28 * sc
        top = self._cards_top()
        rows = self._visible_rows()
        ch = self._card_height()
        gap = 8 * sc
        rects: List[QRectF] = []
        if s.get("layout") == "dual" and len(self._rows_data()) > 1:
            mode = s.get("dual_mode", "current_next")
            if mode == "stack":
                for i in range(len(self._rows_data())):
                    rects.append(QRectF(x, top + i * (ch + gap), w, ch))
            else:  # side / current_next 并排
                half = (w - gap) / 2
                for i in range(len(self._rows_data())):
                    rects.append(QRectF(x + i * (half + gap), top, half, ch))
        else:
            for i in range(len(rows)):
                rects.append(QRectF(x, top + i * (ch + gap), w, ch))
        return rects

    def _cards_top(self) -> float:
        s = self.store.settings
        hm = self._header_metrics()
        y = hm["top"] + hm["title_h"]
        if s.get("show_date", True):
            y += hm["date_h"]
        return y + 6 * hm["sc"]

    def _paint_cards(self, p: QPainter, sc: float, s) -> None:
        skin = self.skin
        rects = self._card_rects()
        data = self._rows_data()
        dual = s.get("layout") == "dual"
        rows_meta = self._card_meta()
        for i, r in enumerate(rects):
            if i >= len(rows_meta):
                break
            meta = rows_meta[i]
            p.save()
            if skin.rotate_cards:
                ang = skin.rotate_cards if i % 2 == 0 else -skin.rotate_cards
                p.translate(r.center())
                p.rotate(ang)
                p.translate(-r.center())
            if skin.shadow:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 24))
                p.drawRoundedRect(r.translated(0, 2), skin.card_radius, skin.card_radius)
            theme.paint_card(p, r, skin, i)

            # 标签行：圆点 + 标题 + 右侧组名/区域名
            pad = 11 * sc
            dot_r = QRectF(r.left() + pad, r.top() + 9 * sc, 12 * sc, 14 * sc)
            shape = {"chalk": "square", "kraft": "bar"}.get(skin.kind, "dot")
            p.setPen(Qt.NoPen)
            p.setBrush(theme.color(skin.accent))
            if shape == "square":
                p.drawRect(QRectF(dot_r.left() + 2, dot_r.top() + 2, 7 * sc, 8 * sc))
            elif shape == "bar":
                p.drawRect(QRectF(dot_r.left() + 1, dot_r.top(), 4 * sc, dot_r.height()))
            else:
                p.drawEllipse(QPointF(dot_r.center().x(), dot_r.center().y()),
                              3.6 * sc, 3.6 * sc)

            p.setFont(theme.font(skin.body_font, self.fs(11.5), True))
            p.setPen(theme.color(skin.text))
            lbl_rect = QRectF(r.left() + pad + 16 * sc, r.top() + 8 * sc,
                              r.width() - pad * 2 - 16 * sc, self.fs(11.5) * 1.6)
            p.drawText(lbl_rect, Qt.AlignLeft | Qt.AlignVCenter, meta["label"])

            if meta.get("right") and not dual:
                p.setFont(theme.font(skin.body_font, self.fs(10)))
                p.setPen(theme.color(skin.sub))
                p.drawText(lbl_rect, Qt.AlignRight | Qt.AlignVCenter, meta["right"])

            # 姓名
            if s.get("show_members", True) and i < len(data):
                names = data[i][1]
                p.setFont(theme.font(skin.name_font, self.fs(17), True, skin.name_spacing))
                p.setPen(theme.color(skin.text))
                nr = QRectF(r.left() + pad, r.top() + 10 * sc + self.fs(11.5) * 1.55,
                            r.width() - pad * 2,
                            self._names_height() + 4 * sc)
                p.drawText(nr, int(Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap),
                           "、".join(names) if names else "（未填写成员）")

            # 双组模式的角标（当前 / 下一组）
            if dual and meta.get("tag"):
                tag = meta["tag"]
                p.setFont(theme.font("yahei", self.fs(9), True))
                fm = QFontMetricsF(p.font())
                tw = fm.horizontalAdvance(tag) + 12 * sc
                tr = QRectF(r.right() - tw - 7 * sc, r.top() + 6 * sc, tw, 15 * sc)
                p.setPen(Qt.NoPen)
                p.setBrush(theme.color(skin.accent, 0.85))
                p.drawRoundedRect(tr, 3, 3)
                p.setPen(theme.color("#FFFFFF" if skin.kind != "chalk" else "#20342A"))
                p.drawText(tr, Qt.AlignCenter, tag)
            p.restore()

        self._card_hit_rects = rects

    def _card_meta(self) -> List[dict]:
        s = self.store.settings
        skin = self.skin
        out: List[dict] = []
        if s.get("layout") == "dual":
            groups = self.store.dual_groups()
            mode = s.get("dual_mode", "current_next")
            for i, g in enumerate(groups):
                # 并排时空间紧张：右侧只放角标或组名，二选一
                right = ""
                tag = ""
                if mode == "current_next":
                    tag = "当前" if i == 0 else "下一组"
                elif s.get("show_group_name", True):
                    right = g.get("name", "")
                out.append({"label": "教室值日", "right": right, "tag": tag})
            return out
        out.append({"label": "教室值日",
                    "right": (self.store.current_classroom() or {}).get("name", "")
                    if s.get("show_group_name", True) else ""})
        if s.get("show_cleaning", True):
            area = (self.store.state["areas"][0]["name"]
                    if self.store.state["areas"] else "清洁区")
            out.append({"label": ("清洁区 " + area) if s.get("show_area_name") else "清洁区",
                        "right": (self.store.current_cleaning() or {}).get("name", "")
                        if s.get("show_group_name", True) else ""})
        return out

    def _paint_footer(self, p: QPainter, sc: float, s) -> None:
        skin = self.skin
        rects = self._card_hit_rects or []
        bottom = (max((r.bottom() for r in rects), default=self.height() - 34 * sc)) + 8 * sc
        btn_w = 104 * sc
        btn_h = 32 * sc
        btn = QRectF(self.width() - 13 * sc - btn_w, bottom, btn_w, btn_h)
        self._next_btn_rect = btn

        if s.get("show_elapsed", True):
            p.setFont(theme.font(skin.body_font, self.fs(10)))
            p.setPen(theme.color(skin.sub))
            p.drawText(QRectF(14 * sc, bottom, self.width() - btn_w - 36 * sc, btn_h),
                       Qt.AlignLeft | Qt.AlignVCenter,
                       f"距上次换组 {self.store.elapsed()}")

        # 换下一组
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 40 if skin.kind != "paper" else 30))
        p.drawRoundedRect(btn.translated(0, 2), skin.card_radius * 0.7, skin.card_radius * 0.7)
        p.setBrush(theme.color(skin.accent))
        p.drawRoundedRect(btn, skin.card_radius * 0.7, skin.card_radius * 0.7)
        p.setBrush(Qt.NoBrush)
        if skin.kind in ("paper", "exercise", "kraft", "sticky"):
            p.setPen(QPen(theme.color("#2B2B2B"), 1.6))
            p.drawRoundedRect(btn.adjusted(1, 1, -1, -1), skin.card_radius * 0.7,
                              skin.card_radius * 0.7)
        p.setFont(theme.font(skin.title_font if skin.kind in ("paper", "chalk", "sticky",
                                                             "exercise", "kraft") else "yahei",
                             self.fs(11.5), True))
        p.setPen(theme.color("#FFFFFF" if skin.kind != "chalk" else "#20342A"))
        p.drawText(btn, Qt.AlignCenter, "换下一组")

        # 缩放角标
        p.setPen(QPen(theme.color(skin.icon, 0.45), 1.4))
        for i in range(3):
            x = self.width() - 12 * sc - i * 3.4 * sc
            y = self.height() - 8 * sc
            p.drawLine(QPointF(x, y), QPointF(x - 4.6 * sc, y + 4.6 * sc))

    # ------------------------------------------------------------ 交互
    def _hit(self, pos: QPoint) -> str:
        x, y = pos.x(), pos.y()
        if hasattr(self, "_next_btn_rect") and self._next_btn_rect.contains(QPointF(pos)):
            return "next"
        if y < int(self._cards_top() + 2 * self.scale):
            if x > self.width() - 76 * self.scale:
                if x > self.width() - 42 * self.scale:
                    return "min"
                return "more"
            return "title"
        for i, r in enumerate(getattr(self, "_card_hit_rects", [])):
            if r.contains(QPointF(pos)):
                return f"card{i}"
        if x > self.width() - 22 * self.scale and y > self.height() - 22 * self.scale:
            return "resize"
        return "body"

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        kind = self._hit(e.position().toPoint())
        if kind == "resize":
            self._resize_from = e.globalPosition().toPoint()
            self._size_from = self.size()
        elif kind in ("title", "body"):
            if not self.store.settings.get("float_switch_locked"):
                self._drag_from = e.globalPosition().toPoint()
                self._drag_origin = self.pos()
        elif kind.startswith("card"):
            self._pressed_card = int(kind[4:])
            self.update()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._resize_from is not None and self._size_from is not None:
            delta = e.globalPosition().toPoint() - self._resize_from
            w = max(MIN_W, self._size_from.width() + delta.x())
            h = max(MIN_H, self._size_from.height() + delta.y())
            self.resize(w, h)
            self.update()
        elif self._drag_from is not None and self._drag_origin is not None:
            delta = e.globalPosition().toPoint() - self._drag_from
            self.move(self._drag_origin + delta)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._resize_from is not None:
            self._resize_from = None
            self._size_from = None
            self._persist_geometry()
        elif self._drag_from is not None:
            self._drag_from = None
            self._drag_origin = None
            self._persist_geometry()
        elif self._pressed_card is not None:
            idx = self._pressed_card
            self._pressed_card = None
            self.update()
            kind = self._hit(e.position().toPoint())
            if kind == f"card{idx}":
                self._on_card_click(idx)
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        kind = self._hit(e.position().toPoint())
        if kind in ("title", "body"):
            self.open_admin.emit()
        super().mouseDoubleClickEvent(e)

    def wheelEvent(self, e):
        # 滚轮调整不透明度（触屏场景基本用不到，但保留快捷键）
        if e.modifiers() & Qt.ControlModifier:
            cur = float(self.store.settings.get("opacity", 0.65))
            self.store.settings["opacity"] = max(0.25, min(1.0, cur + e.angleDelta().y() / 2000))
            self.store.save()
            self.update()
        super().wheelEvent(e)

    def _on_card_click(self, index: int) -> None:
        from .data import GROUP_MODES  # noqa: F401
        kind = "classroom"
        if self.store.settings.get("layout") != "dual" and index == 1:
            kind = "cleaning"
        self._open_quick_picker(kind)

    def _persist_geometry(self) -> None:
        self.store.settings["float_pos"] = [self.x(), self.y()]
        self.store.settings["float_size"] = [self.width(), self.height() if
                                             self.store.settings.get("float_size", [0, 0])[1] else 0]
        self.store.settings["float_scale"] = round(self.scale, 2)
        self.store.save()

    # ------------------------------------------------------------ 快捷换组面板
    def _open_quick_picker(self, kind: str) -> None:
        groups = self.store.groups_for(kind)
        if not groups:
            return
        if getattr(self, "_picker", None) is not None:
            self._picker.close()
            self._picker = None
        from .picker import QuickPicker
        self._picker = QuickPicker(self, self.store, self.skin, kind)
        self._picker.chosen.connect(self._on_pick)
        self._picker.popup_near(self)

    def _on_pick(self, kind: str, gid: str) -> None:
        self.store.set_current(kind, gid)
        self.play_switch_anim()

    # ------------------------------------------------------------ 刷新
    def refresh_from_store(self) -> None:
        new_skin = theme.get(self.store.settings.get("skin", theme.DEFAULT_SKIN))
        if new_skin.key != self.skin.key:
            self.set_skin(new_skin)
        self._load_background()
        self._apply_topmost()
        self._fit_height()
        self.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not int((self.store.settings.get("float_size") or [0, 0])[1] or 0):
            h = max(MIN_H, self.content_height())
            if h != self.height():
                self.setMinimumHeight(MIN_H)
                self.setMaximumHeight(16777215)
                self.resize(self.width(), h)

    def show_and_raise(self) -> None:
        self._fit_height()
        self.show()
        self.raise_()
        self.update()
