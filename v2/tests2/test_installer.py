# -*- coding: utf-8 -*-
"""Exercises install and uninstall with disposable files and stubbed system calls."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from app2 import install_state as state
from installer2 import installer_app
from installer2.installer_app import InstallerWindow
from installer2.uninstaller_app import UninstallerWindow


app = QApplication([])
app.setQuitOnLastWindowClosed(False)


def wait_for(predicate):
    deadline = time.monotonic() + 5
    while not predicate():
        assert time.monotonic() < deadline, "Timed out waiting for the installer"
        app.processEvents()
        time.sleep(0.01)


def exercise_pages(work, payload):
    first_frame = threading.Event()
    allow_finish = threading.Event()
    phases = []

    def slow_shortcut(*_):
        assert threading.current_thread() != threading.main_thread()
        first_frame.set()
        assert allow_finish.wait(4)

    window = InstallerWindow(payload)
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.show()
    QTest.qWait(50)
    assert window.stack.count() == 3 and window.btn_install.isVisible()
    assert not window.board.timer.isActive()
    window.ed_dir.setText(str(work / "interactive"))
    window.bar.valueChanged.connect(phases.append)
    with (patch.object(installer_app, "register_install", side_effect=[OSError("测试失败"), None]),
          patch.object(state, "shortcut_paths", return_value=(work / "desktop.lnk", work / "menu.lnk")),
          patch.object(installer_app, "write_shortcut", side_effect=slow_shortcut)):
        window.btn_install.click()
        wait_for(lambda: window.job is None)
        assert window.stack.currentIndex() == window.OPTIONS and window.lb_err.text() == "测试失败"
        assert not window.board.timer.isActive() and window._lock is None
        phases.clear()
        window.btn_install.click()
        try:
            wait_for(lambda: first_frame.is_set() and window.bar.value() == 55)
            assert window.board.timer.isActive() and window.board.isVisible()
            first = window.board.grab().toImage()
            wait_for(lambda: first != window.board.grab().toImage())
            assert window.bar.value() == 55 and window.stack.currentIndex() == window.INSTALLING
            assert not window.close()
        finally:
            allow_finish.set()
            wait_for(lambda: window.job is None)
        assert window.stack.currentIndex() == window.DONE and window.btn_finish.isVisible()
        assert not window.tip_timer.isActive()
        assert not window.board.timer.isActive() and window._lock is None
        assert phases == sorted(phases) and phases[-1] == 100
        window.ck_run.setChecked(False)
        window.btn_finish.click()
        assert not window.isVisible()
        window.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)


with tempfile.TemporaryDirectory(prefix="ClassDuty2-test-") as folder:
    work = Path(folder)
    payload = work / "payload"
    target = work / "install"
    payload.mkdir()
    for name in state.FILES:
        (payload / name).write_bytes(b"test payload")
    registered = None

    with (patch.object(state, "installed_dir", side_effect=lambda: registered),
          patch.object(state, "close_installed_app") as close,
          patch.object(state, "set_autostart") as startup,
          patch.object(state, "shortcut_paths", return_value=()),
          patch.object(state.winreg, "DeleteKey") as delete_key,
          patch.dict(os.environ, {"APPDATA": str(work), "LOCALAPPDATA": str(work)})):
        exercise_pages(work, payload)
        foreign = work / "unrelated"
        foreign.mkdir()
        (foreign / "notes.txt").touch()
        try:
            state.check_target(foreign)
        except ValueError:
            pass
        else:
            raise AssertionError("Refused to protect a nonempty unrelated directory")
        (payload / state.UNINST_EXE).unlink()
        try:
            state.install_files(target, payload)
        except ValueError:
            pass
        else:
            raise AssertionError("Installer accepted an incomplete payload")
        assert not target.exists()
        (payload / state.UNINST_EXE).touch()
        state.install_files(target, payload)
        registered = target
        assert state.manifest_files(target) == state.FILES
        data = work / "ClassDuty2"
        data.mkdir()
        (data / "data.json").write_text("{}", encoding="utf-8")
        (target / "notes.txt").touch()
        (target / "值日安排.exe").touch()
        (payload / state.APP_EXE).write_bytes(b"updated payload")
        state.install_files(target, payload)
        assert (target / state.APP_EXE).read_bytes() == b"updated payload"
        assert close.call_args.args == (target, state.APP_EXE)
        uninstaller = UninstallerWindow(str(target))
        assert uninstaller.lb_plea.text() == "期待你的下次使用"
        uninstaller.setAttribute(Qt.WA_DontShowOnScreen)
        uninstaller.show()
        uninstaller.btn_stay.click()
        assert not uninstaller.isVisible() and (target / state.APP_EXE).exists()
        uninstaller._do_uninstall(keep=True)
        assert uninstaller.exit_code == 0
        assert (data / "data.json").is_file()
        assert set(item.name for item in target.iterdir()) == {"notes.txt", "值日安排.exe"}
        assert delete_key.call_args.args[1] == state.REG_UNINST
        assert startup.call_args.args == (target, False)
        uninstaller.close()
        uninstaller.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)

print("安装载荷、升级及按清单卸载测试通过")
