"""方案 A「管理台」安装页：白底列表卡片中的只读值日表示例。

所有姓名均为虚构，安装器不会读取任何班级数据。
保留原有类名、PERIOD、start/stop 接口，供安装器进度页嵌入。
"""
from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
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
        self.setAccessibleName("值日安排表示例，教室和清洁区按组轮换")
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
    def _text(p, x, y, w, h, text, size, color, weight=400, align=Qt.AlignLeft):
        font = QFont()
        font.setFamilies(["Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei"])
        font.setPixelSize(size)
        font.setWeight(QFont.Weight(weight))
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(QRectF(x, y, w, h), align | Qt.AlignVCenter, text)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / 544.0, self.height() / 166.0)

        # 浅灰桌面 + 细边白色卡片，和方案 A 管理台保持一致。
        p.fillRect(0, 0, 544, 166, QColor("#f3f3f3"))
        p.setPen(QPen(QColor("#d9d9d9"), 1))
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(QRectF(6.5, 8.5, 531, 149), 6, 6)

        # 卡片标题栏：蓝色标记点 + 标题 + 右侧状态。
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0f6cbd"))
        p.drawRoundedRect(QRectF(20, 21, 3, 15), 1.5, 1.5)
        self._text(p, 31, 17, 180, 24, "值日安排", 14, "#1f1f1f", 600)
        self._text(p, 300, 19, 220, 22, "教室与清洁区 · 独立轮换", 11, "#616161",
                   400, Qt.AlignRight)
        p.setPen(QPen(QColor("#e5e5e5"), 1))
        p.drawLine(20, 45, 524, 45)

        # 两列等宽：区块名 + 组别 + 当前成员。
        for left, label in ((20, "教室值日"), (286, "清洁区")):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#e8f1fb"))
            p.drawRoundedRect(QRectF(left, 55, 62, 21), 4, 4)
            self._text(p, left, 55, 62, 21, label, 11, "#0f548c", 600, Qt.AlignCenter)
            p.setPen(QPen(QColor("#efefef"), 1))
            p.drawLine(left + 74, 66, left + 236, 66)

        t = self.clock.elapsed() if self.clock.isValid() else 0
        index, phase = divmod(t, self.PERIOD)
        shift = min(1.0, phase / 520.0)
        shift = 1 - (1 - shift) ** 3
        clip = QPainterPath()
        clip.addRect(QRectF(20, 84, 240, 62))
        clip.addRect(QRectF(286, 84, 240, 62))
        p.save()
        p.setClipPath(clip)
        for offset in (0, 1):
            row = self.ROSTER[(index + offset) % len(self.ROSTER)]
            y = 86 + (offset - shift) * 58
            for column, x in enumerate((20, 286)):
                self._text(p, x, y, 240, 19, row[column * 2], 11, "#616161", 400)
                self._text(p, x, y + 18, 240, 34, row[column * 2 + 1], 19,
                           "#1f1f1f", 600)
        p.restore()

        # 底部细线与轮换指示，动效仅用于示意当前行上移。
        p.setPen(QPen(QColor("#efefef"), 1))
        p.drawLine(20, 147, 524, 147)
        for i in range(len(self.ROSTER)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#0f6cbd") if i == index % len(self.ROSTER)
                       else QColor("#d6d6d6"))
            p.drawRoundedRect(QRectF(20 + i * 15, 153.5, 11, 3), 1.5, 1.5)
        p.end()
