"""A small, animated duty roster for the installation page."""
from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget


class Blackboard(QWidget):
    # All names are fictional. The installer never opens a class data file.
    ROSTER = (
        ("第一组", "林  夕    许  宁", "第三组", "周  晴    江  川"),
        ("第二组", "李  禾    方  雨", "第四组", "陆  文    孙  乔"),
        ("第三组", "周  晴    江  川", "第一组", "林  夕    许  宁"),
        ("第四组", "陆  文    孙  乔", "第二组", "李  禾    方  雨"),
    )
    PERIOD = 2450

    def __init__(self):
        super().__init__()
        self.setFixedHeight(166)
        self.setAccessibleName("值日表示例，教室和清洁区按组轮换")
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.update)

    def start(self):
        self.clock.start()
        self.timer.start()
        self.update()

    def stop(self):
        self.timer.stop()
        self.clock.invalidate()

    @staticmethod
    def _text(p, x, y, w, h, text, size, color):
        font = QFont()
        font.setFamilies(["KaiTi", "STKaiti", "Microsoft YaHei UI"])
        font.setPixelSize(size)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(QRectF(x, y, w, h), Qt.AlignCenter, text)

    @staticmethod
    def _chalk(p, x1, y1, x2, y2, color, width=1.4):
        p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / 544, self.height() / 166)
        p.fillRect(0, 0, 544, 166, QColor("#234e46"))
        p.fillRect(0, 0, 544, 3, QColor("#1c4039"))
        p.fillRect(0, 159, 544, 7, QColor("#b78960"))
        p.fillRect(0, 159, 544, 2, QColor("#deb68b"))
        white, yellow = "#f4f3e8", "#ffe39b"
        self._text(p, 0, 11, 544, 30, "值 日 表", 25, white)
        self._chalk(p, 271, 54, 272, 136, "#88a9a0")
        self._chalk(p, 34, 82, 510, 81, "#88a9a0")
        self._text(p, 20, 47, 232, 31, "教室值日", 19, yellow)
        self._text(p, 292, 47, 232, 31, "清洁区", 19, yellow)
        t = self.clock.elapsed() if self.clock.isValid() else 0
        index, phase = divmod(t, self.PERIOD)
        # Start moving as soon as installation begins, even on fast disks.
        shift = min(1.0, phase / 520)
        shift = 1 - (1 - shift) ** 3
        p.save()
        p.setClipRect(QRectF(14, 86, 516, 56))
        for offset in (0, 1):
            row = self.ROSTER[(index + offset) % len(self.ROSTER)]
            y = 86 + (offset - shift) * 58
            for column, x in enumerate((20, 292)):
                self._text(p, x, y, 232, 26, row[column * 2], 17, "#bedad2")
                self._text(p, x, y + 23, 232, 32, row[column * 2 + 1], 22, white)
        p.restore()
        for x, y, begin, end, dx, dy in (
            (222, 43, 0, 660, 100, -1),
            (188, 65, 660, 900, 7, 7), (195, 72, 900, 1340, 16, -18),
            (452, 65, 1340, 1580, 7, 7), (459, 72, 1580, 2020, 16, -18),
        ):
            if phase < begin:
                break
            ratio = min(1.0, (phase - begin) / (end - begin))
            tip_x, tip_y = x + dx * ratio, y + dy * ratio
            self._chalk(p, x, y, tip_x, tip_y, yellow, 2)
            if phase < end:
                self._chalk(p, tip_x, tip_y, tip_x + 17, tip_y - 10, yellow, 4)
        self._chalk(p, 34, 156, 55, 156, white, 4)
        self._chalk(p, 62, 156, 78, 156, yellow, 4)
        p.fillRect(459, 146, 50, 12, QColor("#d2ad79"))
        p.fillRect(457, 154, 54, 5, QColor("#152e2a"))
        p.end()
