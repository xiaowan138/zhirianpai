"""值日安排 V2 的 Windows 安装程序。"""
from __future__ import annotations

import os
import sys
import winreg
from pathlib import Path

from PySide6.QtCore import QThread, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QStackedWidget,
    QVBoxLayout, QWidget,
)

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app2 import __version__ as APP_VERSION
from app2 import install_state as state
from app2.install_state import APP_NAME, APP_EXE, UNINST_EXE, REG_UNINST
from app2.update import is_newer
from installer2.blackboard import Blackboard


PAYLOAD = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "payload"
ICON = PAYLOAD / "app.ico" if getattr(sys, "frozen", False) else (
    Path(__file__).resolve().parents[1] / "app2/assets/app.ico")

QSS = """
QDialog, QStackedWidget { background: white; }
QLabel, QCheckBox { color: #202020; background: transparent; }
QLabel#title { font-size: 21px; font-weight: 600; }
QLabel#secondary { color: #535353; font-size: 13px; }
QLabel#error { color: #ad2217; }
QFrame#footer { background: #f6f6f6; border-top: 1px solid #e2e2e2; }
QLineEdit { border: 1px solid #bdbdbd; border-bottom-color: #797979;
            border-radius: 3px; padding: 0 9px; background: white; color: #212121; }
QLineEdit:focus { border-bottom: 2px solid #0067b9; }
QLineEdit:read-only { background: #f7f7f7; }
QCheckBox { spacing: 9px; min-height: 36px; }
QPushButton { min-width: 86px; min-height: 36px; border: 1px solid #c9c9c9;
              background: #fff; color: #202020; border-radius: 4px; }
QPushButton:hover { background: #f4f4f4; border-color: #b9b9b9; }
QPushButton:pressed { background: #eaeaea; }
QPushButton:focus { border: 2px solid #005a9e; }
QPushButton#primary { background: #0067b9; color: white; border: 1px solid #005fa8; }
QPushButton#primary:hover { background: #1675c1; }
QPushButton#primary:pressed { background: #005697; }
QPushButton#primary:focus { border: 2px solid #00467a; }
QProgressBar { border: none; background: #dedede; }
QProgressBar::chunk { background: #0078d4; }
"""


def register_install(root: Path):
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, REG_UNINST, 0, winreg.KEY_WRITE) as key:
        for name, value in {
            "DisplayName": APP_NAME, "DisplayVersion": APP_VERSION, "Publisher": APP_NAME,
            "InstallLocation": str(root), "DisplayIcon": str(root / "app.ico"),
            "UninstallString": f'"{root / UNINST_EXE}"',
            "QuietUninstallString": f'"{root / UNINST_EXE}" /quiet',
        }.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        size = sum((root / name).stat().st_size for name in state.FILES)
        for name, value in (("NoModify", 1), ("NoRepair", 1), ("EstimatedSize", max(1, size // 1024))):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, value)


def write_shortcut(link: Path, target: Path):
    state.run_powershell(
        '$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CLASS_DUTY2_LINK)\n'
        '$s.TargetPath = $env:CLASS_DUTY2_TARGET\n'
        '$s.WorkingDirectory = Split-Path -LiteralPath $env:CLASS_DUTY2_TARGET\n'
        '$s.Save()',
        CLASS_DUTY2_LINK=str(link), CLASS_DUTY2_TARGET=str(target),
    )


class InstallJob(QThread):
    """Only the GUI thread owns the widgets and installation lock."""
    progress = Signal(int, str)

    def __init__(self, root, payload, desktop, autostart, upgrade=False):
        super().__init__()
        self.root = root
        self.payload = payload
        self.desktop = desktop
        self.autostart = autostart
        self.upgrade = upgrade
        self.error = ""

    def _copied(self, done, total):
        self.progress.emit(int(done * 42 / total), "正在复制程序文件…")

    def run(self):
        try:
            if self.upgrade:
                current = state.reg_value(REG_UNINST, "DisplayVersion")
                if not is_newer(APP_VERSION, current):
                    raise ValueError("此安装包的版本没有高于现有安装")
                state.manifest_files(self.root)
            state.install_files(self.root, self.payload, on_copy=self._copied)
            self.progress.emit(48, "正在登记应用信息…")
            register_install(self.root)
            if not self.upgrade:
                desktop, start = state.shortcut_paths()
                target = self.root / APP_EXE
                if self.desktop and desktop.parent.is_dir():
                    self.progress.emit(55, "正在创建桌面快捷方式…")
                    write_shortcut(desktop, target)
                if start.parent.is_dir():
                    self.progress.emit(76, "正在创建开始菜单快捷方式…")
                    write_shortcut(start, target)
                self.progress.emit(96, "正在保存启动选项…")
                state.set_autostart(self.root, self.autostart)
            self.progress.emit(100, "安装完成")
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


def label(text, style=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(style)
    return widget


def button(text, action, primary=False):
    widget = QPushButton(text)
    widget.setAutoDefault(False)
    widget.clicked.connect(action)
    if primary:
        widget.setObjectName("primary")
        widget.setMinimumWidth(108)
    return widget


class InstallerWindow(QDialog):
    OPTIONS, INSTALLING, DONE = range(3)

    def __init__(self, payload=PAYLOAD, upgrade=False):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} 安装程序")
        self.setWindowIcon(QIcon(str(ICON)))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setWindowFlag(Qt.WindowMinimizeButtonHint, True)
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(14)
        self.setFont(font)
        self.setStyleSheet(QSS)
        self.payload = payload
        self.upgrade = upgrade
        self._lock = None
        self.job = None
        self.exit_code = 0
        self.existing = state.installed_dir()
        self.root = self.existing or Path(os.environ["LOCALAPPDATA"]) / "ClassDuty2"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.stack.addWidget(self._options())
        self.stack.addWidget(self._progress())
        self.stack.addWidget(self._complete())
        self.footer = QFrame()
        self.footer.setObjectName("footer")
        bottom = QHBoxLayout(self.footer)
        bottom.setContentsMargins(28, 13, 28, 13)
        bottom.setSpacing(10)
        self.lb_space = label("", "secondary")
        if all((payload / name).is_file() for name in state.FILES):
            size = sum((payload / name).stat().st_size for name in state.FILES)
            self.lb_space.setText(f"所需空间  {size / 1024**2:.1f} MB")
        bottom.addWidget(self.lb_space, 1)
        self.btn_install = button("安装", self._start_install, True)
        self.btn_install.setDefault(True)
        self.btn_cancel = button("取消", self.reject)
        self.btn_finish = button("完成", self._finish, True)
        self.btn_finish.hide()
        for item in (self.btn_install, self.btn_cancel, self.btn_finish):
            bottom.addWidget(item)
        layout.addWidget(self.footer)
        self.setFixedSize(600, 420)
        self.quick = '--connect' in sys.argv and not self.existing and '--self-test' not in sys.argv
        if self.quick:
            self.ck_autostart.setChecked(False)
        if upgrade or self.quick:
            QTimer.singleShot(0, self._start_install)

    def _heading(self, title, subtitle):
        row = QHBoxLayout()
        row.setSpacing(15)
        icon = QLabel()
        icon.setPixmap(self.windowIcon().pixmap(50, 50))
        row.addWidget(icon)
        text = QVBoxLayout()
        text.setSpacing(3)
        text.addWidget(label(title, "title"))
        text.addWidget(label(subtitle, "secondary"))
        row.addLayout(text, 1)
        return row

    def _options(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 25, 28, 12)
        layout.setSpacing(0)
        layout.addLayout(self._heading(APP_NAME, f"版本 {APP_VERSION}    Windows x64"))
        layout.addSpacing(26)
        destination = label("安装位置")
        layout.addWidget(destination)
        layout.addSpacing(7)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.ed_dir = QLineEdit(str(self.root))
        self.ed_dir.setMinimumHeight(38)
        self.ed_dir.setCursorPosition(0)
        self.ed_dir.setAccessibleName("安装位置")
        self.ed_dir.setReadOnly(self.existing is not None)
        row.addWidget(self.ed_dir, 1)
        self.btn_browse = button("浏览…", self._browse)
        self.btn_browse.setVisible(self.existing is None)
        row.addWidget(self.btn_browse)
        layout.addLayout(row)
        layout.addSpacing(8)
        layout.addWidget(label("将更新已安装的程序，保留现有班级数据。" if self.existing
                               else "仅为当前 Windows 用户安装。", "secondary"))
        layout.addSpacing(13)
        self.ck_desktop = QCheckBox("创建桌面快捷方式")
        self.ck_autostart = QCheckBox("登录 Windows 时自动启动值日安排")
        self.ck_desktop.setChecked(not self.existing or state.shortcut_paths()[0].exists())
        self.ck_autostart.setChecked(not self.existing or bool(state.reg_value(state.RUN_KEY, "ClassDuty2")))
        layout.addWidget(self.ck_desktop)
        layout.addWidget(self.ck_autostart)
        self.lb_err = label("", "error")
        self.ed_dir.textChanged.connect(self.lb_err.clear)
        self.lb_err.setWordWrap(True)
        layout.addWidget(self.lb_err)
        layout.addStretch(1)
        return page

    def _progress(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(0)
        title = "正在更新" if self.upgrade else "正在安装"
        layout.addWidget(label(f"{title} {APP_NAME}", "title"))
        layout.addSpacing(17)
        self.board = Blackboard()
        layout.addWidget(self.board)
        layout.addSpacing(12)
        self.tip = label("", "secondary")
        self.tip_timer = QTimer(self)
        self.tip_timer.setInterval(Blackboard.PERIOD)
        self.tip_timer.timeout.connect(self._next_tip)
        self.tip.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.tip)
        layout.addStretch(1)
        status = QHBoxLayout()
        self.lb_act = label("正在准备安装…")
        self.percentage = label("0%")
        status.addWidget(self.lb_act, 1)
        status.addWidget(self.percentage)
        layout.addLayout(status)
        layout.addSpacing(10)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 100)
        self.bar.setFixedHeight(7)
        self.bar.setAccessibleName("安装进度")
        layout.addWidget(self.bar)
        return page

    def _complete(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 28, 28, 25)
        layout.setSpacing(12)
        layout.addLayout(self._heading("安装完成", f"{APP_NAME} 已安装到此电脑。"))
        layout.addSpacing(15)
        layout.addWidget(label("安装位置", "secondary"))
        self.lb_done = label("")
        self.lb_done.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lb_done.setWordWrap(True)
        layout.addWidget(self.lb_done)
        layout.addStretch(1)
        self.ck_run = QCheckBox("启动值日安排 V2")
        self.ck_run.setChecked(True)
        layout.addWidget(self.ck_run)
        return page

    def _browse(self):
        selected = QFileDialog.getExistingDirectory(self, "选择安装位置", self.ed_dir.text())
        if selected:
            folder = Path(selected)
            if folder.name.casefold() != "classduty2":
                folder /= "ClassDuty2"
            self.ed_dir.setText(str(folder))

    def _start_install(self):
        if self.job or self.stack.currentIndex() != self.OPTIONS:
            return
        try:
            self._lock = state.install_lock()
            if self.upgrade and not self.existing:
                raise ValueError("没有可升级的 V2 安装")
            self.root = state.check_target(self.ed_dir.text().strip())
        except (OSError, ValueError) as exc:
            self._failed(str(exc))
            return
        self.job = InstallJob(self.root, self.payload, self.ck_desktop.isChecked(),
                              self.ck_autostart.isChecked(), self.upgrade)
        self.job.progress.connect(self._progress_changed)
        self.job.finished.connect(self._completed)
        self.footer.hide()
        self.stack.setCurrentIndex(self.INSTALLING)
        self._progress_changed(0, "正在准备安装…")
        self.tip_index = 0
        self._next_tip()
        self.tip_timer.start()
        self.board.start()
        self.job.start()

    def _next_tip(self):
        tips = ("值日表示例    教室与清洁区分别排班",
                "小组管理    按人数自动分组",
                "桌面值日表    同时显示当前组和下一组")
        self.tip.setText(tips[self.tip_index % len(tips)])
        self.tip_index += 1

    @Slot(int, str)
    def _progress_changed(self, progress, message):
        self.lb_act.setText(message)
        self.percentage.setText(f"{progress}%")
        self.bar.setValue(progress)

    def _unlock(self):
        if self._lock is not None:
            self._lock.unlock()
            self._lock = None

    def _failed(self, reason):
        self._unlock()
        if self.upgrade:
            self.exit_code = 1
            QMessageBox.warning(self, "更新失败", reason)
            self.reject()
            return
        self.stack.setCurrentIndex(self.OPTIONS)
        self.footer.show()
        self.btn_install.setText("重试")
        self.lb_err.setText(reason if len(reason) < 70 else "安装未完成，请检查安装位置后重试。")
        if len(reason) >= 70:
            QMessageBox.warning(self, "安装未完成", reason)

    @Slot()
    def _completed(self):
        self.tip_timer.stop()
        self.board.stop()
        job, self.job = self.job, None
        job.wait()
        job.deleteLater()
        if job.error:
            self._failed(job.error)
            return
        self._unlock()
        if self.upgrade or self.quick:
            self._finish()
            return
        self.lb_done.setText(str(self.root))
        self.stack.setCurrentIndex(self.DONE)
        self.lb_space.clear()
        self.btn_install.hide()
        self.btn_cancel.hide()
        self.btn_finish.show()
        self.footer.show()
        self.btn_finish.setDefault(True)
        self.btn_finish.setFocus()

    def reject(self):
        if self.job is None:
            super().reject()

    def closeEvent(self, event):
        if self.job is not None:
            event.ignore()
        else:
            super().closeEvent(event)

    def _finish(self):
        if self.ck_run.isChecked():
            try:
                args = [self.root / APP_EXE]
                if '--connect' in sys.argv:
                    args.append('--connect')
                for arg in sys.argv[1:]:
                    if arg.startswith('--autobind='):
                        args.append(arg)
                state.spawn_executable(args)
            except OSError as exc:
                QMessageBox.warning(self, "无法启动值日安排", str(exc))
                if self.upgrade:
                    self.exit_code = 1
                else:
                    return
        self.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(f"{APP_NAME} 安装程序")
    if "--self-test" in sys.argv:
        if not all((PAYLOAD / name).is_file() for name in state.FILES):
            return 1
        window = InstallerWindow()
        window.show()
        app.processEvents()
        result = int(not window.btn_install.isVisible() or window.board.timer.isActive())
        window.close()
        return result
    upgrade = "--upgrade" in sys.argv
    try:
        window = InstallerWindow(upgrade=upgrade)
        window.show()
        app.exec()
        return window.exit_code
    except (OSError, ValueError) as exc:
        QMessageBox.warning(None, "无法安装值日安排", str(exc))
        return 1
    finally:
        if upgrade and getattr(sys, "frozen", False):
            try:
                state.cleanup_temporary_exe(Path(sys.executable), "ClassDuty2-update-")
            except (OSError, ValueError):
                pass


if __name__ == "__main__":
    raise SystemExit(main())
