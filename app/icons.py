# -*- coding: utf-8 -*-
"""程序图标：运行时用 QPainter 绘制，无需外部资源文件"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QBrush, QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)


def logo_pixmap(size: int = 256) -> QPixmap:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)

    # 渐变圆角方块
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#4f8cff"))
    grad.setColorAt(1.0, QColor("#8a6cff"))
    path = QPainterPath()
    r = size * 0.26
    path.addRoundedRect(QRectF(0, 0, size, size), r, r)
    p.fillPath(path, QBrush(grad))

    # 白色对勾（值日完成）
    pen = QPen(QColor(255, 255, 255, 240))
    pen.setWidthF(size * 0.095)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    tick = QPainterPath()
    tick.moveTo(size * 0.29, size * 0.53)
    tick.lineTo(size * 0.44, size * 0.69)
    tick.lineTo(size * 0.73, size * 0.33)
    p.drawPath(tick)
    p.end()
    return pm


def app_icon() -> QIcon:
    icon = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(logo_pixmap(s))
    return icon


def save_ico(path: str) -> bool:
    """把图标写成 .ico（供 exe 使用）。ICO 支持内嵌 PNG，Vista+ 可读取。"""
    import struct
    sizes = (16, 24, 32, 48, 64, 128, 256)
    pngs = []
    for s in sizes:
        pm = logo_pixmap(s)
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        pm.save(buf, "PNG")
        buf.close()
        pngs.append(bytes(ba.data()))

    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, data = b"", b""
    for s, png in zip(sizes, pngs):
        w = 0 if s >= 256 else s
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        data += png
    try:
        with open(path, "wb") as f:
            f.write(header + entries + data)
        return True
    except Exception:
        return False
