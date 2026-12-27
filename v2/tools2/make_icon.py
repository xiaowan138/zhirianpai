# -*- coding: utf-8 -*-
"""V2 图标生成：手绘值日册 + 粉笔勾

设计意图（避免「AI 味」）
- 不用渐变、不用发光、不用抽象几何
- 主体是一本翻开的纸质值日册，左上角一枚红色贴纸/印章
- 线条带轻微手抖，小尺寸（16px）单独简化，保证托盘里还能认出来

用法::

    python v2/tools2/make_icon.py
"""
from __future__ import annotations

import os
import random
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen,
                           QPixmap, QPolygonF)

PAPER = "#FAF7EF"
INK = "#2B2B2B"
SEAL = "#B5442E"
TAPE = "#E8DCA8"
GREEN = "#2F5D50"


def _c(hexstr: str, alpha: int = 255) -> QColor:
    col = QColor(hexstr)
    col.setAlpha(alpha)
    return col


def _wobble(p: QPainter, rect: QRectF, seed: int = 3, width: float = 2.0,
            color: str = INK, amp: float = 0.6) -> None:
    """手抖矩形"""
    rnd = random.Random(seed)
    x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
    def j(v, a=amp):
        return v + rnd.uniform(-a, a)
    path = QPolygonF([
        QPointF(j(x0), j(y0)), QPointF(j(x1), j(y0)),
        QPointF(j(x1), j(y1)), QPointF(j(x0), j(y1)),
        QPointF(j(x0), j(y0)),
    ])
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(path)


def draw_icon(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing, True)

    s = float(size)
    pad = s * 0.08
    body = QRectF(pad, pad * 1.1, s - pad * 2, s - pad * 2.1)

    if size <= 20:
        # 小尺寸：只画纸 + 红色印章 + 两条线，保证可辨识
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(PAPER))
        p.drawRoundedRect(body, s * 0.10, s * 0.10)
        p.setPen(QPen(QColor(INK), max(1.0, s * 0.055)))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(body.adjusted(s * 0.03, s * 0.03, -s * 0.03, -s * 0.03),
                          s * 0.08, s * 0.08)
        p.setBrush(QColor(SEAL))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(body.left() + s * 0.22, body.top() + s * 0.24), s * 0.10, s * 0.10)
        p.setPen(QPen(_c(INK, 190), max(1.0, s * 0.05)))
        for i in range(2):
            y = body.top() + s * 0.46 + i * s * 0.18
            p.drawLine(QPointF(body.left() + s * 0.14, y), QPointF(body.right() - s * 0.12, y))
        p.end()
        return img

    # ---- 纸面
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 34))
    p.drawRoundedRect(body.translated(s * 0.018, s * 0.020), s * 0.045, s * 0.045)
    p.setBrush(QColor(PAPER))
    p.drawRoundedRect(body, s * 0.045, s * 0.045)

    # ---- 横线（值日表的行）
    p.setPen(QPen(_c(INK, 92), max(1.0, s * 0.016)))
    rows = 4
    for i in range(1, rows + 1):
        y = body.top() + body.height() * (0.30 + i * 0.155)
        p.drawLine(QPointF(body.left() + s * 0.075, y),
                   QPointF(body.right() - s * 0.065, y))

    # ---- 手抖边框
    _wobble(p, body.adjusted(s * 0.012, s * 0.012, -s * 0.012, -s * 0.012),
            seed=11, width=max(2.0, s * 0.042), amp=s * 0.006)

    # ---- 顶部纸胶带
    tape_w = body.width() * 0.36
    tape = QRectF(body.center().x() - tape_w / 2, body.top() - s * 0.035,
                  tape_w, s * 0.085)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(TAPE))
    p.drawRoundedRect(tape, s * 0.012, s * 0.012)
    p.setPen(QPen(_c("#C8B77A", 150), max(1.0, s * 0.010), Qt.DashLine))
    p.drawLine(QPointF(tape.left() + s * 0.02, tape.top()),
               QPointF(tape.left() + s * 0.02, tape.bottom()))
    p.drawLine(QPointF(tape.right() - s * 0.02, tape.top()),
               QPointF(tape.right() - s * 0.02, tape.bottom()))

    # ---- 红色印章（左上，环形 + 中心点）
    seal_c = QPointF(body.left() + body.width() * 0.215, body.top() + body.height() * 0.20)
    seal_r = s * 0.055
    p.setPen(Qt.NoPen)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(SEAL), max(1.6, s * 0.030)))
    p.drawEllipse(seal_c, seal_r, seal_r)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(SEAL))
    p.drawEllipse(seal_c, seal_r * 0.42, seal_r * 0.42)

    # ---- 粉色 chalk 勾（右下）
    check = QPainterPath()
    check.moveTo(body.right() - s * 0.155, body.bottom() - s * 0.115)
    check.lineTo(body.right() - s * 0.115, body.bottom() - s * 0.072)
    check.lineTo(body.right() - s * 0.055, body.bottom() - s * 0.165)
    pen = QPen(QColor(GREEN), max(1.8, s * 0.042), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawPath(check)

    p.end()
    return img


def build_ico(path: str, sizes=(16, 20, 24, 32, 40, 48, 64, 128, 256)) -> None:
    """手写 ICO（PNG 压缩帧），不依赖 Pillow"""
    frames = []
    for sz in sizes:
        img = draw_icon(sz)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        buf.close()
        frames.append((sz, bytes(ba)))

    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries, blobs = b"", b""
    for sz, data in frames:
        w = 0 if sz >= 256 else sz
        h = 0 if sz >= 256 else sz
        entries += struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    with open(path, "wb") as f:
        f.write(header + entries + blobs)


def build_png(path: str, size: int = 512) -> None:
    draw_icon(size).save(path, "PNG")


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assets = os.path.join(root, "app2", "assets")
    os.makedirs(assets, exist_ok=True)

    ico = os.path.join(assets, "app.ico")
    build_ico(ico)
    build_png(os.path.join(assets, "logo.png"), 512)
    build_png(os.path.join(assets, "tray.png"), 64)
    print("图标已生成：", ico)
    for sz in (16, 32, 48, 256):
        draw_icon(sz).save(os.path.join(assets, f"preview_{sz}.png"), "PNG")
    print("预览图：", assets)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
