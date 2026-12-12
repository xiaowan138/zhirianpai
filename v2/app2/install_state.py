"""Shared ownership rules for the V2 Windows installer, updater and uninstaller."""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import tempfile
import winreg
from pathlib import Path

APP_NAME = "值日安排 V2"
APP_EXE = "值日安排V2.exe"
UNINST_EXE = "卸载值日安排V2.exe"
REG_UNINST = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ClassDuty2"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
MANIFEST = ".classduty2-install.json"
FILES = (APP_EXE, UNINST_EXE, "app.ico")
LEGACY = ("值日安排.exe", "卸载值日安排.exe")


def reg_value(key, name):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return winreg.QueryValueEx(handle, name)[0]
    except FileNotFoundError:
        return ""


def safe_path(value) -> Path:
    path = Path(value)
    if not path.is_absolute() or path.parent == path or ".." in path.parts:
        raise ValueError("请选择一个专用的绝对目录")
    for item in (path, *path.parents):
        try:
            attributes = getattr(item.lstat(), "st_file_attributes", 0)
        except FileNotFoundError:
            continue
        if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"不支持链接或重定向路径：{item}")
    return path.resolve()


def installed_dir() -> Path | None:
    value = reg_value(REG_UNINST, "InstallLocation")
    return safe_path(value) if value else None


def manifest_files(root: Path) -> tuple[str, ...]:
    path = safe_path(root / MANIFEST)
    data = json.loads(path.read_text(encoding="utf-8"))
    if data != {"app": "ClassDuty2", "files": list(FILES)}:
        raise ValueError("安装清单无效")
    return FILES


def check_target(value) -> Path:
    root = safe_path(value)
    registered = installed_dir()
    if registered is not None and registered != root:
        raise ValueError(f"已有 V2 安装，请使用原安装位置：{registered}")
    if root.exists() and any(root.iterdir()):
        if (root / MANIFEST).exists():
            manifest_files(root)
        elif root != registered:
            raise ValueError("请选择空目录，以便与其他应用分开安装")
        elif not all(safe_path(root / n).is_file() for n in LEGACY):
            raise ValueError("现有目录缺少可识别的 V2 安装文件")
    return root


def run_powershell(command, **values):
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command",
         "$ErrorActionPreference = 'Stop'\n" + command],
        env={**os.environ, **values}, capture_output=True, timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW, check=True,
    )


def close_installed_app(root: Path, filename: str):
    target = safe_path(root / filename)
    if not target.is_file():
        return
    run_powershell(r"""
$target = $env:CLASS_DUTY2_TARGET
Get-Process | Where-Object { $_.Path -eq $target } | ForEach-Object {
    if ($_.HasExited) { return }
    try { Stop-Process -InputObject $_ -ErrorAction Stop }
    catch { if (-not $_.HasExited) { throw } }
    if (-not $_.WaitForExit(5000)) { throw 'ClassDuty2 is still running' }
}
""", CLASS_DUTY2_TARGET=str(target))


def install_files(root: Path, payload: Path, on_copy=None):
    root = check_target(root)
    for name in FILES:
        if not (payload / name).is_file():
            raise ValueError(f"安装包缺少 {name}")
        safe_path(root / name)
    safe_path(root / MANIFEST)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".classduty2-", dir=root) as work:
        work = Path(work)
        total = sum((payload / name).stat().st_size for name in FILES)
        written = 0
        for name in FILES:
            source = payload / name
            dest = work / name
            if on_copy is None:
                shutil.copy2(source, dest)
                continue
            with source.open("rb") as src, dest.open("wb") as dst:
                while chunk := src.read(1024 * 1024):
                    dst.write(chunk)
                    written += len(chunk)
                    on_copy(written, total)
            shutil.copystat(source, dest)
        (work / MANIFEST).write_text(
            json.dumps({"app": "ClassDuty2", "files": list(FILES)}, ensure_ascii=False),
            encoding="utf-8",
        )
        close_installed_app(root, APP_EXE)
        if not (root / MANIFEST).exists() and root == installed_dir():
            close_installed_app(root, LEGACY[0])
        changed = []
        try:
            for name in (*FILES, MANIFEST):
                target = root / name
                backup = work / (name + ".bak")
                if target.exists():
                    target.replace(backup)
                changed.append((target, backup))
                (work / name).replace(target)
        except OSError:
            for target, backup in reversed(changed):
                if backup.exists():
                    backup.replace(target)
                else:
                    target.unlink(missing_ok=True)
            raise


def set_autostart(root: Path, enabled: bool):
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as handle:
        if enabled:
            winreg.SetValueEx(handle, "ClassDuty2", 0, winreg.REG_SZ,
                              f'"{root / APP_EXE}"')
        else:
            try:
                winreg.DeleteValue(handle, "ClassDuty2")
            except FileNotFoundError:
                pass


def install_lock():
    from PySide6.QtCore import QLockFile
    lock = QLockFile(str(Path(os.environ["LOCALAPPDATA"]) / "ClassDuty2-install.lock"))
    if not lock.tryLock(0):
        raise OSError("另一个 V2 安装或卸载程序正在运行")
    return lock


def remove_owned_shortcuts(root: Path):
    for path in shortcut_paths():
        link = safe_path(path)
        if not link.is_file():
            continue
        run_powershell(
            '$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CLASS_DUTY2_LINK)\n'
            'if ($s.TargetPath -eq $env:CLASS_DUTY2_TARGET) {\n'
            '    Remove-Item -LiteralPath $env:CLASS_DUTY2_LINK\n'
            '}', CLASS_DUTY2_LINK=str(link), CLASS_DUTY2_TARGET=str(root / APP_EXE),
        )


def cleanup_temporary_exe(exe: Path, prefix: str):
    exe = safe_path(exe)
    if (exe.parent.parent != Path(tempfile.gettempdir()).resolve()
            or not exe.parent.name.startswith(prefix)):
        return
    env = {**os.environ, "CLASS_DUTY2_TEMP_FILE": str(exe),
           "CLASS_DUTY2_TEMP_DIR": str(exe.parent)}
    subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", r"""
for ($i = 0; $i -lt 120; $i++) {
    try {
        Remove-Item -LiteralPath $env:CLASS_DUTY2_TEMP_FILE -ErrorAction Stop
        if (@(Get-ChildItem -Force -LiteralPath $env:CLASS_DUTY2_TEMP_DIR).Count -eq 0) {
            [System.IO.Directory]::Delete($env:CLASS_DUTY2_TEMP_DIR, $false)
        }
        break
    } catch { Start-Sleep -Milliseconds 500 }
}
"""], env=env, creationflags=subprocess.CREATE_NO_WINDOW,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def shortcut_paths() -> tuple[Path, ...]:
    appdata = Path(os.environ["APPDATA"])
    desktop = Path.home() / "Desktop"
    try:
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        value = reg_value(key, "Desktop")
        if value:
            desktop = Path(os.path.expandvars(value))
    except OSError:
        pass
    programs = appdata / "Microsoft/Windows/Start Menu/Programs"
    return (desktop / f"{APP_NAME}.lnk", programs / f"{APP_NAME}.lnk")


def spawn_executable(args, **kwargs):
    env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    return subprocess.Popen([str(arg) for arg in args], env=env, **kwargs)
