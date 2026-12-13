# -*- coding: utf-8 -*-
"""值日安排 V2.0 · 程序入口

界面沿用 v1 的实现（深蓝玻璃 QSS + 真实控件），
数据与目录独立：%APPDATA%\\ClassDuty2，可与 v1.6.2 共存。
"""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
import sys
import traceback

def _setup_logging() -> None:
    from app2.data import app_dir
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[RotatingFileHandler(os.path.join(app_dir(), "app.log"),
                                      maxBytes=512 * 1024, backupCount=1, encoding="utf-8")],
    )

    def hook(exc_type, exc, tb):
        logging.error("未捕获异常: %s", "".join(traceback.format_exception(exc_type, exc, tb)))
        sys.__excepthook__(exc_type, exc, tb)
    sys.excepthook = hook


def main() -> int:
    _setup_logging()

    from PySide6.QtCore import QTimer
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

    from app2 import autostart
    from app2 import hotkey
    from app2.data import Store
    from app2.float_v1 import FloatWindow
    from app2.icons import app_icon, tray_icon
    from app2.remind import ReminderService
    from app2.theme_v1 import MENU_QSS, ui_font
    from app2.touch import enable_global_touch
    from app2.tray_fix import promote_own_icon

    app = QApplication(sys.argv)
    app.setApplicationName("值日安排 V2")
    enable_global_touch(app)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())
    app.setFont(ui_font(9.5))

    # ---------------- 单实例（与 v1 不同的实例名，可共存） ----------------
    SERVER_NAME = os.environ.get("CLASS_DUTY2_INSTANCE_ID", "ClassDuty2-SingleInstance-v2")
    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(250):
        probe.write(b"show")
        probe.flush()
        probe.waitForBytesWritten(300)
        probe.disconnectFromServer()
        return 0
    QLocalServer.removeServer(SERVER_NAME)
    server = QLocalServer()
    server.listen(SERVER_NAME)

    store = Store()
    if store.load_error:
        QMessageBox.warning(None, "无法打开值日安排", store.load_error)
        return 1
    store.save_failed.connect(lambda text: QMessageBox.warning(None, "保存失败", text))
    if not os.environ.get("CLASS_DUTY2_SELFTEST"):
        autostart.sync_if_enabled()

    fw = FloatWindow(store)
    admin = None

    def get_admin():
        nonlocal admin
        if admin is None:
            from app2.admin_v1 import AdminWindow
            admin = AdminWindow(store)
            admin.reset_float.connect(fw.restore_geometry)
            admin.lock_changed.connect(apply_lock)
            admin.remind_changed.connect(reminder.reset_fired)
        return admin

    def _unlock(hint: str = "请输入管理密码") -> bool:
        """v1 风格：启用密码时先验密码"""
        if not store.security_enabled:
            return True
        from app2.password_v1 import ask_password
        return ask_password(fw, store, "管理密码", hint) is not None

    def open_admin() -> None:
        if not _unlock("请输入管理密码后才能修改设置"):
            return
        window = get_admin()
        window.show()
        window.raise_()
        window.activateWindow()

    def quit_app() -> None:
        store.save()
        app.exit(0)

    def _do_advance(kind: str = "both") -> None:
        fw._require_unlock(lambda: store.advance(kind))

    fw.open_settings.connect(open_admin)
    fw.hide_to_tray.connect(fw.hide)
    fw.quit_app.connect(quit_app)

    def open_assistant() -> None:
        from app2.ai_assistant import AssistantDialog
        dlg = AssistantDialog(store, fw)
        dlg.exec()
        dlg.deleteLater()

    fw.open_assistant.connect(open_assistant)

    # ---------------- 托盘 ----------------
    tray = QSystemTrayIcon(tray_icon(), app)
    tray.setToolTip("值日安排 V2")
    menu = QMenu()
    menu.setStyleSheet(MENU_QSS)

    def _tray_message(text: str, msec: int = 6000) -> None:
        try:
            tray.showMessage("值日安排", text, tray_icon(), msec)
        except Exception:
            logging.exception("托盘气泡失败")

    act_show = menu.addAction("显示悬浮窗")
    act_show.triggered.connect(fw.show_and_raise)
    act_hide = menu.addAction("隐藏悬浮窗")
    act_hide.triggered.connect(fw.hide)
    menu.addSeparator()
    act_next = menu.addAction("换下一组")
    act_next.triggered.connect(lambda: _do_advance("both"))
    menu.addSeparator()
    act_admin = menu.addAction("打开管理界面")
    act_admin.triggered.connect(open_admin)
    menu.addSeparator()
    act_lock = menu.addAction("锁定悬浮窗（鼠标穿透，点不到）")
    act_lock.setCheckable(True)
    act_lock.setChecked(bool(store.settings.get("click_through", False)))

    def apply_lock(on: bool) -> None:
        """所有入口（⋯ 菜单 / 托盘 / 设置页 / 热键）都走这里"""
        fw.set_click_through(bool(on))

    _state = {"hot": False}

    def _unlock_hint_text() -> str:
        key = hotkey.describe(hotkey.DEFAULT_HOTKEY)
        if _state["hot"]:
            return f"按 {key}、或单击托盘图标"
        return "单击托盘图标"

    def _on_fw_lock_changed(on: bool) -> None:
        """穿透态不管从哪个入口改的，这里统一刷新勾选与系统通知"""
        act_lock.blockSignals(True)
        act_lock.setChecked(on)
        act_lock.blockSignals(False)
        if admin is not None:
            admin.ck_through.blockSignals(True)
            admin.ck_through.setChecked(on)
            admin.ck_through.blockSignals(False)
        if on:
            _tray_message("已锁定：悬浮窗不再接受点击。\n"
                          f"{_unlock_hint_text()}即可解锁。", 8000)
        else:
            _tray_message("已解锁：悬浮窗恢复可点击。", 3000)

    fw.click_through_changed.connect(_on_fw_lock_changed)

    def toggle_click_through(on: bool) -> None:
        apply_lock(on)

    def unlock() -> None:
        apply_lock(False)
        fw.show_and_raise()

    act_lock.toggled.connect(toggle_click_through)
    menu.addSeparator()
    act_quit = menu.addAction("退出")
    act_quit.triggered.connect(quit_app)
    tray.setContextMenu(menu)
    def sync_advance():
        act_next.setEnabled(any(store.groups_for(kind) for kind in store.visible_kinds))
    store.changed.connect(sync_advance)
    sync_advance()

    def on_tray(reason):
        locked = bool(store.settings.get("click_through", False))
        if reason == QSystemTrayIcon.Trigger:
            if locked:
                unlock()          # 锁定时单击托盘 = 解锁，比弹菜单更直接
            else:
                fw.show_and_raise()
        elif reason == QSystemTrayIcon.DoubleClick:
            if locked:
                unlock()
            open_admin()
    tray.activated.connect(on_tray)
    tray.show()

    # ---------------- 托盘可见性引导 ----------------
    # Win11 默认把新托盘图标收进「^」溢出区，用户会以为没有图标。
    # 这里首次启动提示一次，并告知锁定后的三种解锁方式。
    def _tray_visibility_hint() -> None:
        if store.settings.get("tray_hint_done", False):
            return
        avail = QSystemTrayIcon.isSystemTrayAvailable()
        if not avail:
            logging.warning("系统托盘不可用")
            _tray_message("这个系统没有系统托盘，请用桌面快捷方式启动", 10_000)
        else:
            # Win11 默认把新图标塞进「^」；这里把自己设为常驻显示
            if promote_own_icon():
                _tray_message(
                    "已把托盘图标设为常驻显示（任务栏右下角）。"
                    "如果还是没看到，请重启一次本程序。", 8000)
            else:
                _tray_message(
                    "托盘图标在任务栏右下角。\n"
                    "如果没看到，点任务栏的「^」找一找，把它拖到外面就常驻了。\n"
                    f"锁定悬浮窗后：按 {hotkey.describe(hotkey.DEFAULT_HOTKEY)}、"
                    "或单击托盘图标即可解锁。",
                    12_000)
        store.set_setting("tray_hint_done", True, notify=False)
        store.save()

    # 每次启动都试一次：用户可能重装过或换了账户
    if not os.environ.get("CLASS_DUTY2_SELFTEST"):
        QTimer.singleShot(1500, _tray_visibility_hint)

    # ---------------- 全局热键：穿透锁定的逃生门 ----------------
    hot_mgr = hotkey.HotkeyManager(app)
    hot_ok = hot_mgr.register(hotkey.DEFAULT_HOTKEY, unlock)
    _state["hot"] = hot_ok

    # ---------------- 定时提醒 ----------------
    reminder = ReminderService(store, app)

    def show_reminder(title: str, body: str) -> None:
        try:
            tray.showMessage(title, body, tray_icon(), 12_000)
        except Exception:
            logging.exception("托盘提醒失败")
        fw.show_and_raise()

    reminder.fire.connect(show_reminder)
    reminder.sync_timer()

    def on_new_conn() -> None:
        sock = server.nextPendingConnection()
        if sock is not None:
            fw.show_and_raise()
            sock.disconnectFromServer()

    server.newConnection.connect(on_new_conn)

    # ---------------- 新手引导 ----------------
    # 首次启动时先问最少的三件事，填完立刻能用；之后不再打扰
    def _maybe_onboard() -> None:
        from app2.onboard import OnboardWizard, should_onboard
        if not should_onboard(store):
            return
        wiz = OnboardWizard(store, fw)
        if wiz.exec() == wiz.DialogCode.Accepted:
            fw.refresh()
            if admin is not None:
                admin.refresh_all()
        else:
            # 跳过了也记一下，避免每次启动都弹
            store.set_setting("onboard_done", True, notify=False)
            store.save()

    # ---------------- 启动 ----------------
    # 穿透锁定是「临时」状态：每次启动一律先解锁，避免上次锁死打不开
    if store.settings.get("click_through", False):
        logging.info("启动时自动解除穿透锁定")
        store.set_setting("click_through", False, notify=False)
        fw.sync_click_through()
    if not tray.isVisible():
        logging.warning("托盘图标不可用，请从开始菜单启动")
    elif not hot_ok:
        logging.info("热键不可用，仅剩托盘入口解锁")

    # ---------------- 开机动画 ----------------
    if (store.settings.get("anim_enabled", True)
            and store.settings.get("anim_splash", True)
            and not store.settings.get("anim_low_power", False)
            and not os.environ.get("CLASS_DUTY2_SELFTEST")):
        from app2.splash import show_splash

        def _after_splash() -> None:
            fw.show_and_raise()
            QTimer.singleShot(420, _maybe_onboard)

        _splash = show_splash(_after_splash)
    else:
        fw.show_and_raise()
        if not os.environ.get("CLASS_DUTY2_SELFTEST"):
            QTimer.singleShot(600, _maybe_onboard)

    # ---------------- 启动时静默检查更新 ----------------
    def _silent_update_check() -> None:
        if not store.settings.get("update_check", True):
            return
        from app2 import update as upd
        from app2.update_dialog import ReleaseCheck, UpdateDialog
        from pathlib import Path

        def ready(has_new, info):
            if not has_new or not store.settings.get("update_check", True):
                return
            if admin is not None and admin.isVisible():
                admin.lb_update.setText(f"发现新版本 {info['version']}。")
                return
            if QApplication.activeModalWidget() is not None:
                return
            dialog = UpdateDialog(info, fw, mirrors=store.settings.get("update_mirrors", True))
            if (store.settings.get("update_auto", False) and upd.pick_asset(info)
                    and getattr(sys, "frozen", False) and upd.can_upgrade(Path(sys.executable))):
                QTimer.singleShot(0, dialog._start)
            dialog.exec()
            dialog.deleteLater()

        ReleaseCheck(app, ready)

    def _shutdown() -> None:
        hot_mgr.unregister_all()
        fw.flush_pending_geometry()

    app.aboutToQuit.connect(_shutdown)

    if not os.environ.get("CLASS_DUTY2_SELFTEST"):
        QTimer.singleShot(6000, _silent_update_check)
        update_timer = QTimer(app)
        update_timer.setInterval(6 * 60 * 60 * 1000)
        update_timer.timeout.connect(_silent_update_check)
        update_timer.start()

    if os.environ.get("CLASS_DUTY2_SELFTEST"):
        if "--check-settings" in sys.argv:
            window = get_admin()
            window.tabs.setCurrentIndex(5)
            window.show()
        QTimer.singleShot(1200, lambda: app.exit(0))

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
