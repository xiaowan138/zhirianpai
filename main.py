# -*- coding: utf-8 -*-
"""班级值日管理 · 程序入口

- 半透明悬浮窗显示今日值日与清洁区安排
- 系统托盘常驻，可最小化、置顶切换、开机自启
"""
from __future__ import annotations

import logging
import os
import sys
import traceback

# 允许直接运行 main.py（非包模式）
_ROOT = os.path.dirname(os.path.abspath(__file__))


def _setup_logging():
    from app.data import app_dir
    log_path = os.path.join(app_dir(), "app.log")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.FileHandler(log_path, encoding="utf-8")],
    )

    def hook(exc_type, exc, tb):
        logging.error("未捕获异常: %s", "".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)
    sys.excepthook = hook


def main() -> int:
    _setup_logging()

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

    from app import __version__, autostart
    from app.admin_window import AdminWindow
    from app.data import Store, data_path
    from app.float_window import FloatWindow
    from app.icons import app_icon
    from app.theme import MENU_QSS, ui_font

    app = QApplication(sys.argv)
    app.setApplicationName("值日安排")
    app.setQuitOnLastWindowClosed(False)
    icon = app_icon()
    app.setWindowIcon(icon)
    app.setFont(ui_font(9.5))

    # ---------------- 单实例 ----------------
    # 测试可用独立实例名，避免唤醒正在使用的正式程序；正常启动仍严格单实例
    SERVER_NAME = os.environ.get("CLASS_DUTY_INSTANCE_ID", "ClassDuty-SingleInstance-v1")
    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(250):
        probe.write(b"show")
        probe.flush()
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        logging.info("已有实例在运行，唤醒后退出")
        return 0

    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

    # 命名互斥体：安装/卸载程序据此判断"值日安排是否正在运行"（AppMutex）
    try:
        import ctypes
        ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\ClassDuty_Mutex")
    except Exception:
        pass

    store = Store()
    autostart.sync_if_enabled()
    first_run = (not os.path.exists(data_path())
                 or bool(store.settings.get("setup_pending", False)))

    fw = FloatWindow(store)
    admin = AdminWindow(store)

    # ---------------- 联动 ----------------
    def sync_float():
        try:
            fw.refresh()
            want = bool(store.settings.get("always_on_top", True))
            cur = bool(fw.windowFlags() & Qt.WindowStaysOnTopHint)
            if want != cur:
                fw.apply_topmost(want)
            _sync_tray_checks()
        except Exception:
            logging.error("刷新失败\n%s", traceback.format_exc())

    fw.open_settings.connect(lambda: _open_admin())
    fw.hide_to_tray.connect(lambda: (_hide_float(), _tray_message("已最小化到托盘，双击托盘图标可再次打开")))
    fw.quit_app.connect(lambda: _quit())
    admin.data_changed.connect(sync_float)
    admin.reset_float.connect(lambda: (fw.restore_geometry(), fw.show()))

    def _hide_float():
        fw.hide()

    def _show_float():
        fw.show_and_raise()

    def _open_admin():
        """所有管理入口统一走这里：已打开则聚焦，否则直接显示（无密码）"""
        if admin.isVisible():
            admin.raise_()
            admin.activateWindow()
            return True
        admin.show()
        admin.raise_()
        admin.activateWindow()
        return True

    def _quit():
        try:
            store.save()
        except Exception:
            pass
        tray.hide()
        app.quit()

    def _tray_message(text: str):
        try:
            tray.showMessage("值日安排", text, icon, 2500)
        except Exception:
            pass

    def _tray_advance():
        if not store.advance():
            return
        if admin.isVisible():
            try:
                admin.refresh_today()
                admin.refresh_preview()
            except Exception:
                pass
        _tray_message("已换下一组")

    # ---------------- 托盘 ----------------
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("值日安排")

    menu = QMenu()
    menu.setStyleSheet(MENU_QSS)
    act_next = QAction("换下一组", menu)
    act_next.triggered.connect(_tray_advance)
    menu.addAction(act_next)
    menu.addSeparator()
    act_show = QAction("显示 / 隐藏悬浮窗", menu)
    act_show.triggered.connect(lambda: (fw.hide() if fw.isVisible() else _show_float()))
    act_admin = QAction("打开管理界面", menu)
    act_admin.triggered.connect(_open_admin)
    menu.addAction(act_show)
    menu.addAction(act_admin)
    menu.addSeparator()

    act_top = QAction("悬浮窗置顶", menu)
    act_top.setCheckable(True)
    act_top.setChecked(bool(store.settings.get("always_on_top", True)))
    act_top.toggled.connect(lambda on: (fw.apply_topmost(on),
                                        admin.refresh_settings() if admin.isVisible() else None))
    menu.addAction(act_top)

    def _set_autostart(on: bool):
        if not autostart.set_enabled(on):
            _tray_message("设置开机自启失败，请手动添加启动项")
            act_auto.blockSignals(True)
            act_auto.setChecked(autostart.is_enabled())
            act_auto.blockSignals(False)
            return
        store.set_setting("autostart", on)
        if admin.isVisible():
            admin.refresh_settings()

    act_auto = QAction("开机自动启动", menu)
    act_auto.setCheckable(True)
    act_auto.setChecked(autostart.is_enabled())
    act_auto.toggled.connect(_set_autostart)
    menu.addAction(act_auto)

    menu.addSeparator()
    act_quit = QAction("退出程序", menu)
    act_quit.triggered.connect(_quit)
    menu.addAction(act_quit)

    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: _on_tray_activated(reason))
    tray.show()

    def _on_tray_activated(reason):
        if reason == QSystemTrayIcon.Trigger:
            _show_float()
        elif reason == QSystemTrayIcon.DoubleClick:
            _open_admin()

    def _sync_tray_checks():
        act_next.setText(f"换下一组（距上次 {store.last_switch_text}）")
        act_next.setEnabled(bool(store.groups))
        for act, val in (
                (act_top, bool(store.settings.get("always_on_top", True))),
                (act_auto, autostart.is_enabled())):
            if act.isChecked() != val:
                act.blockSignals(True)
                act.setChecked(val)
                act.blockSignals(False)

    # 每次打开右键菜单前同步一次，避免显示过期的勾选状态
    menu.aboutToShow.connect(_sync_tray_checks)

    # 新实例请求唤醒
    def _on_new_conn():
        conn = server.nextPendingConnection()
        if conn is None:
            return
        conn.readyRead.connect(lambda: (conn.readAll(), _show_float()))
        conn.disconnected.connect(conn.deleteLater)

    server.newConnection.connect(_on_new_conn)

    # ---------------- 启动显示 ----------------
    fw.show()
    logging.info("程序启动 v%s，数据：%s，首次运行=%s", __version__, data_path(), first_run)
    # 自动化自检：启动后自动退出（用于打包验证，正常使用不会触发）
    if os.environ.get("CLASS_DUTY_SELFTEST"):
        logging.info("自检模式：窗口已创建，2.5 秒后退出")
        QTimer_single(lambda: _quit(), 2500)
        return app.exec()

    if first_run:
        # 首次使用引导：直接打开管理界面配置分组
        _open_admin()
        store.set_setting("setup_pending", False, notify=False)
        QTimer_single(lambda: _tray_message("首次使用：请先在「小组管理」里填写组员名字"), 800)
    else:
        _tray_message("值日安排已启动，悬浮窗显示当前值日")

    return app.exec()


def QTimer_single(fn, ms: int):
    """延时执行一次（用 QTimer.singleShot，由 Qt 持有定时器，避免被回收）"""
    from PySide6.QtCore import QTimer
    QTimer.singleShot(ms, fn)


if __name__ == "__main__":
    sys.exit(main())
