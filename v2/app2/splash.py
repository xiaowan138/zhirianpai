# -*- coding: utf-8 -*-
"""开机动画：程序启动时的一张淡入淡出封面

不是启动画面式的「进度条 + 大字」，而是安静地亮一下：
浅灰白底 → 值日册图标轻描出来 → 两行字浮上来 → 整体淡出。
时长约 1.1 秒，可以点任意处跳过；设置里 anim_splash 关掉就完全不出现。

方案 A 的 Fluent 管理台配色：中性灰白、系统蓝 #0f6cbd、细边卡片；
没有渐变光晕、没有网格线、没有飘动粒子，只用一支笔的描线感。
"""
from __future__ import annotations

import random

from PySide6.QtCore import (Property, QEasingCurve, QPointF, QPropertyAnimation, QRectF,
                            Qt, QTimer)
from PySide6.QtGui import (QColor, QFont, QPainter, QPainterPath, QPen,
                           QPixmap)
from PySide6.QtWidgets import QWidget

BG_TOP = QColor("#ffffff")
BG_BOTTOM = QColor("#f3f3f3")
INK = QColor("#1f1f1f")
SUB = QColor("#616161")
ACCENT = QColor("#0f6cbd")


class SplashScreen(QWidget):
    """1.1 秒的启动封面；show_then(callback) 结束后自动关闭并回调"""

    def __init__(self, title: str = "值日安排", subtitle: str = "今日谁值日，一眼看清") -> None:
        super().__init__(None)
        self._title = title
        self._subtitle = subtitle
        self._progress = 0.0      # 0 → 1，控制描边动画
        self._fade = 1.0
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint |
                            Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(460, 300)
        self._dots = self._make_ink_dots()

        self._anim = QPropertyAnimation(self, b"progress", self)
        self._anim.setDuration(620)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

        self._fade_anim = QPropertyAnimation(self, b"fade", self)
        self._fade_anim.setDuration(320)
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.setEasingCurve(QEasingCurve.InCubic)
        self._fade_anim.finished.connect(self._finish)
        self._hold = QTimer(self)
        self._hold.setSingleShot(True)
        self._hold.timeout.connect(self._fade_anim.start)

        self._on_done = None

    # ------------------------------------------------------------ 属性动画
    def get_progress(self) -> float:
        return self._progress

    def set_progress(self, v: float) -> None:
        self._progress = float(v)
        self.update()

    progress = Property(float, get_progress, set_progress)

    def get_fade(self) -> float:
        return self._fade

    def set_fade(self, v: float) -> None:
        self._fade = float(v)
        self.setWindowOpacity(max(0.0, min(1.0, self._fade)))
        self.update()

    fade = Property(float, get_fade, set_fade)

    # ------------------------------------------------------------ 绘制素材
    def _make_ink_dots(self):
        """沿图标轮廓撒一些笔触点，模拟手绘描边（固定随机种子保持稳定）"""
        rnd = random.Random(20261211)
        pts = []
        w, h = 96.0, 96.0
        steps = 46
        for i in range(steps):
            t = i / steps
            if t < 0.62:                      # 左边垂直边
                x, y = 0.0, t / 0.62 * h
            elif t < 0.90:                    # 底边
                x, y = (t - 0.62) / 0.28 * w, h
            else:                             # 斜回右上
                x, y = w * (1 - (t - 0.90) / 0.10 * 0.35), h * (1 - (t - 0.90) / 0.10 * 0.55)
            pts.append((x + rnd.uniform(-1.6, 1.6), y + rnd.uniform(-1.6, 1.6),
                        rnd.uniform(0.9, 1.9)))
        return pts

    # ------------------------------------------------------------ 流程
    def show_then(self, on_done) -> None:
        self._on_done = on_done
        self._place()
        self.setWindowOpacity(1.0)
        self.show()
        self._anim.start()
        self._hold.start(760)

    def _finish(self) -> None:
        self.close()
        if self._on_done is not None:
            cb, self._on_done = self._on_done, None
            cb()

    def _place(self) -> None:
        scr = self.screen()
        if scr is None:
            return
        g = scr.availableGeometry()
        self.move(g.center().x() - self.width() // 2,
                  g.center().y() - self.height() // 2 - 40)

    def mousePressEvent(self, e):
        self._skip()

    def _skip(self) -> None:
        """点一下直接跳过：先停动画再淡出，别让用户等"""
        self._hold.stop()
        self._anim.stop()
        self._fade_anim.stop()
        self._progress = 1.0
        if self._on_done is not None:
            self._finish()
        else:
            self.close()

    # ------------------------------------------------------------ 绘制
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)

        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(BG_TOP)
        p.drawRoundedRect(QRectF(0, 0, w, h), 12, 12)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#d5dbe2"), 1))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), 12, 12)
        p.setPen(Qt.NoPen)

        # ---- 值日册：用描边一点点长出来
        icon_w = 78.0
        ix = w / 2 - icon_w / 2
        iy = 52.0
        p.save()
        p.translate(ix, iy)
        scale = icon_w / 96.0
        p.scale(scale, scale)

        prog = self._progress
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(243, 248, 253, int(255 * min(1.0, prog * 1.5))))
        p.drawRoundedRect(QRectF(2, 2, 92, 92), 10, 10)

        # 手绘描边：按进度逐点显现
        n = int(len(self._dots) * min(1.0, prog / 0.62))
        p.setBrush(Qt.NoBrush)
        for i, (dx, dy, rr) in enumerate(self._dots[:n]):
            a = int(210 * (0.4 + 0.6 * (i / max(1, len(self._dots)))))
            p.setPen(QPen(QColor(43, 43, 43, a), rr))
            p.drawPoint(QPointF(6 + dx, 6 + dy))

        # 蓝点（装订）
        if prog > 0.30:
            t = min(1.0, (prog - 0.30) / 0.25)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ACCENT.red(), ACCENT.green(), ACCENT.blue(), int(235 * t)))
            r = 7.0 * (0.6 + 0.4 * t)
            p.drawEllipse(QPointF(24, 30), r, r)

        # 两条横线：从左往右画出来
        p.setPen(QPen(QColor(43, 43, 43, 150), 2.0))
        for k in range(2):
            if prog <= 0.45 + k * 0.18:
                continue
            t = min(1.0, (prog - (0.45 + k * 0.18)) / 0.25)
            y = 52 + k * 18
            p.drawLine(QPointF(16, y), QPointF(16 + 64 * t, y))
        p.restore()

        # ---- 标题：淡入 + 上浮
        if prog > 0.20:
            t = min(1.0, (prog - 0.20) / 0.45)
            dy = (1 - t) * 8
            p.setPen(QColor(INK.red(), INK.green(), INK.blue(), int(255 * t)))
            f = QFont()
            f.setPixelSize(25)
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(0, 150 + dy, w, 38), Qt.AlignCenter, self._title)

        if prog > 0.42:
            t = min(1.0, (prog - 0.42) / 0.45)
            dy = (1 - t) * 6
            p.setPen(QColor(SUB.red(), SUB.green(), SUB.blue(), int(255 * t)))
            f2 = QFont()
            f2.setPixelSize(13)
            p.setFont(f2)
            p.drawText(QRectF(0, 190 + dy, w, 26), Qt.AlignCenter, self._subtitle)

        # ---- 底部一条极细的笔痕（进度感，但不是进度条）
        if prog > 0.15:
            t = min(1.0, (prog - 0.15) / 0.7)
            p.setPen(QPen(QColor(31, 31, 31, 26), 1.0))
            y = h - 34
            p.drawLine(QPointF(w / 2 - 60, y), QPointF(w / 2 - 60 + 120 * t, y))
        p.end()


def show_splash(on_done, title: str = "值日安排",
                subtitle: str = "今日谁值日，一眼看清") -> SplashScreen:
    """便捷入口：显示开机动画，结束后调 on_done"""
    sp = SplashScreen(title, subtitle)
    sp.show_then(on_done)
    return sp
