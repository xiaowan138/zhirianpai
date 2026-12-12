# -*- coding: utf-8 -*-
"""值日安排 V2 · 自制卸载器

卸载不是一按就没，而是先问一句「真的要走吗」：
- 画一个悲伤的小人（手绘线条，皱眉、低着头、眼睛有水光）
- 写清楚会删掉什么、会保留什么，让人能放心
- 给三个选择：保留数据卸载 / 连数据一起删 / 我再想想
- 选「继续使用」直接退出卸载

没有倒计时逼迫、没有故意藏起来的取消按钮 —— 挽留要靠说理，不靠陷阱。
"""
from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path
import sys
import winreg

from PySide6.QtCore import (Property, QEasingCurve, QPropertyAnimation, QRectF, Qt,
                            QTimer)
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QHBoxLayout,
                               QLabel, QProgressBar, QPushButton, QVBoxLayout,
                               QWidget)

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app2 import install_state as state
from app2.install_state import APP_NAME, APP_EXE, UNINST_EXE, REG_UNINST

PAPER = QColor(250, 247, 239)
SAD = QColor("#7f9fd0")

QSS = """
QDialog { background: white; }
QWidget { color: #202020; font-family: "Microsoft YaHei UI"; font-size: 14px; }
QLabel#h1 { font-size: 21px; font-weight: 600; }
QLabel#sub { color: #535353; font-size: 14px; }
QCheckBox { spacing: 9px; min-height: 34px; font-size: 14px; }
QPushButton {
    background: white; border: 1px solid #c9c9c9;
    border-radius: 4px; padding: 0 18px; min-height: 36px;
}
QPushButton:hover { background: #f3f3f3; }
QPushButton#danger { color: #b3281d; }
QPushButton#primary { background: #0067b9; color: white; border-color: #005fa8; }
QPushButton:disabled { color: #757575; }
QProgressBar { background: #dedede; border: none; }
QProgressBar::chunk { background: #0078d4; }
"""


def draw_sad_figure(size: int, mood: str = "sad") -> QPixmap:
    """画一个小人：mood = sad 时低头皱眉，hopeful 时眼睛亮一点"""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = float(size)
    ink = QColor(43, 43, 43, 235)

    # 头（略微下垂：整体下移一点）
    drop = s * 0.03 if mood == "sad" else 0.0
    p.setPen(QPen(ink, max(1.7, s * 0.028)))
    p.setBrush(PAPER)
    head = QRectF(s * 0.20, s * 0.18 + drop, s * 0.60, s * 0.60)
    p.drawEllipse(head)

    # 头发（歪向一边，显得没精神）
    p.setPen(QPen(SAD, max(2.0, s * 0.042), Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(s * 0.22, s * 0.12 + drop, s * 0.56, s * 0.44),
              10 * 16, (-150 if mood == "sad" else -110) * 16)

    # 眼睛
    eye_y = s * 0.44 + drop
    if mood == "sad":
        # 低头：眼睛是向下弯的弧
        p.setPen(QPen(ink, max(1.4, s * 0.026), Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(s * 0.34, eye_y, s * 0.09, s * 0.06), 0, -180 * 16)
        p.drawArc(QRectF(s * 0.57, eye_y, s * 0.09, s * 0.06), 0, -180 * 16)
        # 一点水光
        p.setPen(QPen(QColor(127, 176, 255, 170), max(1.2, s * 0.022)))
        p.drawArc(QRectF(s * 0.335, eye_y + s * 0.02, s * 0.09, s * 0.05),
                  200 * 16, 60 * 16)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        p.drawEllipse(QRectF(s * 0.355, eye_y, s * 0.06, s * 0.065))
        p.drawEllipse(QRectF(s * 0.585, eye_y, s * 0.06, s * 0.065))

    # 嘴
    p.setPen(QPen(ink, max(1.4, s * 0.026), Qt.SolidLine, Qt.RoundCap))
    if mood == "sad":
        p.drawArc(QRectF(s * 0.43, s * 0.63 + drop, s * 0.16, s * 0.10),
                  20 * 16, 140 * 16)
    else:
        p.drawLine(s * 0.45, s * 0.66 + drop, s * 0.55, s * 0.66 + drop)

    # 肩膀（简单的两条线，表示身体）
    p.setPen(QPen(ink, max(1.6, s * 0.026), Qt.SolidLine, Qt.RoundCap))
    p.drawLine(s * 0.20, s * 0.90, s * 0.80, s * 0.90)
    p.end()
    return pm


class SadFigure(QWidget):
    """小人 + 轻微呼吸般的起伏，让静态画面不显得死板"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(150, 150)
        self._mood = "sad"
        self._pm = draw_sad_figure(146, "sad")
        self._dy = 0.0
        self._anim = QPropertyAnimation(self, b"dy", self)
        self._anim.setDuration(2200)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(3.0)
        self._anim.setEasingCurve(QEasingCurve.InOutSine)
        self._anim.setLoopCount(-1)
        self._anim.start()

    def get_dy(self) -> float:
        return self._dy

    def set_dy(self, v: float) -> None:
        self._dy = float(v)
        self.update()

    dy = Property(float, get_dy, set_dy)

    def set_mood(self, mood: str) -> None:
        self._mood = mood
        self._pm = draw_sad_figure(146, mood)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.drawPixmap(2, int(self._dy), self._pm)
        p.end()


class UninstallerWindow(QDialog):
    def __init__(self, install_dir: str, silent: bool = False) -> None:
        super().__init__()
        self.install_dir = install_dir
        self.silent = silent
        self.exit_code = 0
        self._busy = False
        self.keep_data = True
        self.setWindowTitle(f"卸载 {APP_NAME}")
        self.setStyleSheet(QSS)
        self.setFixedSize(600, 420)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)

        self.stack = QWidget()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.stack)

        self._build_ask()
        self._build_progress()

        if silent:
            QTimer.singleShot(200, lambda: self._do_uninstall(keep=True))

    # ---------------------------------------------------------- 挽留页
    def _build_ask(self) -> None:
        w = QWidget(self.stack)
        w.setGeometry(0, 0, self.width(), self.height())
        self.ask_page = w
        v = QVBoxLayout(w)
        v.setContentsMargins(28, 14, 28, 20)
        v.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(16)
        self.figure = SadFigure()
        top.addWidget(self.figure)

        txt = QVBoxLayout()
        txt.setSpacing(6)
        t = QLabel("卸载值日安排 V2？")
        t.setObjectName("h1")
        txt.addWidget(t)
        self.lb_plea = QLabel("期待你的下次使用")
        self.lb_plea.setObjectName("sub")
        self.lb_plea.setWordWrap(True)
        txt.addWidget(self.lb_plea)
        top.addLayout(txt, 1)
        v.addLayout(top)

        info = QLabel("将关闭值日安排 V2，移除程序文件、快捷方式和开机启动项。\n"
                      "已下载的本地模型会保留。")
        info.setObjectName("sub")
        info.setWordWrap(True)
        v.addWidget(info)

        self.ck_keep = QCheckBox("保留名单、换组记录和设置")
        self.ck_keep.setChecked(True)
        v.addWidget(self.ck_keep)
        v.addStretch(1)

        brow = QHBoxLayout()
        brow.setSpacing(10)
        self.btn_stay = QPushButton("继续使用")
        self.btn_stay.setObjectName("primary")
        self.btn_stay.setDefault(True)
        self.btn_stay.clicked.connect(self.reject)
        brow.addWidget(self.btn_stay)
        brow.addStretch(1)
        self.btn_go = QPushButton("确认卸载")
        self.btn_go.setObjectName("danger")
        self.btn_go.clicked.connect(self._confirm)
        brow.addWidget(self.btn_go)
        v.addLayout(brow)

    # ---------------------------------------------------------- 进度页
    def _build_progress(self) -> None:
        w = QWidget(self.stack)
        w.setGeometry(0, 0, self.width(), self.height())
        w.hide()
        self.prog_page = w
        v = QVBoxLayout(w)
        v.setContentsMargins(40, 40, 40, 34)
        v.setSpacing(12)
        t = QLabel("正在卸载")
        t.setObjectName("h1")
        v.addWidget(t)
        self.lb_act = QLabel("准备中…")
        self.lb_act.setObjectName("sub")
        self.lb_act.setWordWrap(True)
        v.addWidget(self.lb_act)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(7)
        v.addWidget(self.bar)
        v.addStretch(1)
        self.btn_close = QPushButton("关闭")
        self.btn_close.setEnabled(False)
        self.btn_close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.btn_close)
        v.addLayout(row)

    # ---------------------------------------------------------- 交互
    def _confirm(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.keep_data = self.ck_keep.isChecked()
        self.figure._anim.stop()
        self.ask_page.hide()
        self.prog_page.show()
        QApplication.processEvents()
        QTimer.singleShot(120, lambda: self._do_uninstall(self.keep_data))

    def _do_uninstall(self, keep: bool) -> None:
        self._busy = True
        root = Path(self.install_dir)
        lock = None
        try:
            lock = state.install_lock()
            if root != state.installed_dir():
                raise ValueError("找不到已登记的 V2 安装")
            state.manifest_files(root)
            state.close_installed_app(root, APP_EXE)
            self.bar.setValue(35)
            state.set_autostart(root, False)
            state.remove_owned_shortcuts(root)
            self.bar.setValue(65)
            self._remove_files(keep)
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, REG_UNINST)
        except Exception as exc:
            self.exit_code = 1
            self.lb_act.setText(f"卸载失败：{exc}")
        else:
            self.bar.setValue(100)
            self.lb_act.setText("卸载完成，已保留班级数据。" if keep else "卸载完成，已删除班级数据。")
            self.figure.set_mood("hopeful")
        finally:
            if lock is not None:
                lock.unlock()
        self._busy = False
        self.btn_close.setEnabled(True)
        if self.silent:
            self.accept()

    def reject(self) -> None:
        if not self._busy:
            super().reject()

    def _remove_files(self, keep: bool) -> None:
        root = Path(self.install_dir)
        for name in state.manifest_files(root):
            target = state.safe_path(root / name)
            # The copied uninstaller waits for the installed launcher to exit.
            for attempt in range(30):
                try:
                    target.unlink(missing_ok=True)
                    break
                except PermissionError:
                    if attempt == 29:
                        raise
                    time.sleep(0.15)
        if not keep:
            data_dir = state.safe_path(Path(os.environ["APPDATA"]) / "ClassDuty2")
            for name in ("data.json", "data.json.tmp", "data.json.before-import.json", "background.png", "app.log",
                         "app.log.1", "classisland_test.json"):
                state.safe_path(data_dir / name).unlink(missing_ok=True)
            try:
                data_dir.rmdir()
            except OSError:
                pass
        state.safe_path(root / state.MANIFEST).unlink()
        try:
            root.rmdir()
        except OSError:
            pass


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(f"{APP_NAME} 卸载程序")
    args = sys.argv[1:]
    if "--self-test" in args:
        probe = UninstallerWindow("ClassDuty2")
        probe.show()
        app.processEvents()
        probe.btn_stay.click()
        return int(probe.isVisible())
    silent = "/quiet" in [arg.lower() for arg in args]
    try:
        root = state.installed_dir()
        if root is None:
            raise ValueError("找不到已登记的 V2 安装")
        state.manifest_files(root)
        if getattr(sys, "frozen", False) and "--copied" not in args:
            current = state.safe_path(sys.executable)
            if current != root / UNINST_EXE:
                raise ValueError("请从系统的已安装应用列表启动卸载程序")
            folder = Path(tempfile.mkdtemp(prefix="ClassDuty2-uninstall-"))
            helper = folder / UNINST_EXE
            shutil.copy2(current, helper)
            state.spawn_executable([helper, "--copied", *args])
            return 0
    except (OSError, ValueError, state.subprocess.SubprocessError) as exc:
        if not silent:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(None, "无法卸载 V2", str(exc))
        return 1
    w = UninstallerWindow(str(root), silent=silent)
    w.finished.connect(app.quit)
    if not silent:
        scr = app.primaryScreen()
        if scr is not None:
            w.move(scr.availableGeometry().center() - w.rect().center())
        w.show()
    app.exec()
    if "--copied" in args:
        try:
            state.cleanup_temporary_exe(Path(sys.executable), "ClassDuty2-uninstall-")
        except (OSError, ValueError):
            pass
    return w.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
