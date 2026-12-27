# -*- coding: utf-8 -*-
"""图标与托盘图：优先用打包资源，缺失时现画（保证源码直接运行也有图标）"""
from __future__ import annotations

import os
import sys
from functools import lru_cache

from PySide6.QtGui import QIcon, QPixmap

from . import theme


def assets_dir() -> str:
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, "app2", "assets")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


@lru_cache(maxsize=1)
def app_icon() -> QIcon:
    """应用图标：多尺寸 ico，找不到就用现画的"""
    ico = os.path.join(assets_dir(), "app.ico")
    if os.path.exists(ico):
        icon = QIcon(ico)
        if not icon.isNull():
            return icon
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_drawn(sz))
    return icon


@lru_cache(maxsize=8)
def _drawn(size: int) -> QPixmap:
    """与 tools2/make_icon.py 保持一致的简化绘制（小图专用）"""
    pm = QPixmap(size, size)
    pm.fill(theme.Qt.transparent)
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QPainter, QPen

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = float(size)
    body = QRectF(s * 0.08, s * 0.11, s * 0.84, s * 0.78)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FAF7EF"))
    p.drawRoundedRect(body, s * 0.10, s * 0.10)
    p.setPen(QPen(QColor("#2B2B2B"), max(1.0, s * 0.05)))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(body.adjusted(s * 0.03, s * 0.03, -s * 0.03, -s * 0.03),
                      s * 0.08, s * 0.08)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#B5442E"))
    p.drawEllipse(QPointF(body.left() + s * 0.22, body.top() + s * 0.24), s * 0.09, s * 0.09)
    p.setPen(QPen(QColor(43, 43, 43, 180), max(1.0, s * 0.045)))
    for i in range(2):
        y = body.top() + s * 0.50 + i * s * 0.17
        p.drawLine(QPointF(body.left() + s * 0.14, y), QPointF(body.right() - s * 0.10, y))
    p.end()
    return pm


@lru_cache(maxsize=1)
def tray_icon() -> QIcon:
    """托盘图标：优先用 assets/tray.png（小尺寸下更清晰），缺失时才现画"""
    from PySide6.QtCore import Qt, QRectF, QPointF
    from PySide6.QtGui import QPainter, QPen, QColor
    icon = QIcon()
    for size in (16,20,24,32,48,64):
        tile = QPixmap(size,size)
        tile.fill(Qt.transparent)
        with QPainter(tile) as p:
            p.setRenderHint(QPainter.Antialiasing)
            p.scale(size/32,size/32)
            p.setBrush(QColor('#155949'))
            p.setPen(QPen(QColor('#f5f1de'),1.8))
            p.drawRoundedRect(QRectF(2,3,28,26),6,6)
            p.setPen(QPen(QColor('#fff8e6'),3,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(8,10,22,10)
            p.drawLine(8,16,12,16)
            p.setPen(QPen(QColor('#ffd071'),3.6,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(13,21,17,24)
            p.drawLine(17,24,25,15)
        icon.addPixmap(tile)
    return icon


def logo_pixmap(size: int = 256) -> QPixmap:
    path = os.path.join(assets_dir(), "logo.png")
    if os.path.exists(path):
        pm = QPixmap(path)
        if not pm.isNull():
            return pm.scaled(size, size, theme.Qt.KeepAspectRatio,
                             theme.Qt.SmoothTransformation)
    return _drawn(size)
