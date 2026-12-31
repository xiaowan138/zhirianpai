# -*- coding: utf-8 -*-
"""值日安排 V2 打包脚本

产出三个 exe：
  dist2/值日安排V2.exe      主程序（onefile）
  dist2/安装值日安排V2.exe   安装器（onefile，内部带主程序载荷）
  dist2/卸载值日安排V2.exe   卸载器（onefile）

用法：
  python v2/build2.py            全量打包
  python v2/build2.py main       只打主程序
  python v2/build2.py installer  只打安装器（需要先有主程序）
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from PyInstaller.building import makespec

from app2 import __version__
from app2.install_state import APP_EXE, FILES, UNINST_EXE
from app2.update import installer_name

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist2"
BUILD = ROOT / "build2"
ASSETS = ROOT / "app2" / "assets"
ICON = ASSETS / "app.ico"

# Raster Qt Widgets need the Windows platform plugin and the ICO reader.
# Offscreen remains available for isolated smoke tests.
EXTRA_QT = (
    "opengl32sw.dll", "Qt6OpenGL.dll", "Qt6Pdf.dll", "Qt6Qml.dll", "Qt6QmlMeta.dll",
    "Qt6QmlModels.dll", "Qt6QmlWorkerScript.dll", "Qt6Quick.dll", "Qt6VirtualKeyboard.dll",
    "qpdf.dll", "qtvirtualkeyboardplugin.dll", "qdirect2d.dll", "qtuiotouchplugin.dll",
)


def _build_exe(name, script, folder, datas=()):
    spec = Path(makespec.main(
        [str(ROOT / script)], name=name, onefile=True, console=False,
        pathex=[str(ROOT)], specpath=str(BUILD), shorthand_manifest=None, icon_file=[str(ICON)],
        datas=[(str(source), target) for source, target in datas],
        excludes=["tkinter", "unittest", "pydoc", "doctest", "PySide6.QtMultimedia",
                  "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtWebEngineCore"],
        hiddenimports=["segno"],
    ))
    source = spec.read_text(encoding="utf-8")
    before, after = source.split("pyz = PYZ(", 1)
    spec.write_text(before + f"""
unused_qt = {tuple(item.lower() for item in EXTRA_QT)!r}
a.binaries = [item for item in a.binaries
              if item[0].replace(chr(92), '/').rsplit('/', 1)[-1].lower() not in unused_qt]
a.datas = [item for item in a.datas
           if '/translations/' not in item[0].replace(chr(92), '/')
           or item[0].endswith(('_en.qm', '_zh_CN.qm', '_zh_TW.qm'))]

pyz = PYZ(""" + after, encoding="utf-8")
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm",
               "--distpath", str(DIST), "--workpath", str(BUILD / folder), str(spec)]
    subprocess.run(command, cwd=ROOT, check=True)
    return DIST / (name + ".exe")


def _selftest_main(exe: Path, *args: str) -> None:
    timeout = 60
    with tempfile.TemporaryDirectory(prefix="ClassDuty2-selftest-", ignore_cleanup_errors=True) as work:
        env = os.environ.copy()
        env.update(
            APPDATA=work,
            LOCALAPPDATA=work,
            CLASS_DUTY2_INSTANCE_ID=f"ClassDuty2-selftest-{uuid.uuid4().hex}",
            QT_QPA_PLATFORM="offscreen",
            CLASS_DUTY2_SELFTEST="1",
        )
        with tempfile.TemporaryFile() as output:
            try:
                with subprocess.Popen(
                    [str(exe), *args], cwd=work, env=env, stdout=output, stderr=subprocess.STDOUT,
                ) as process:
                    try:
                        code = process.wait(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        # Windows onefile 的引导进程会另起子进程，需要一并停止。
                        if os.name == "nt":
                            try:
                                subprocess.run(
                                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                    stdout=output, stderr=subprocess.STDOUT, timeout=5,
                                )
                            except (OSError, subprocess.TimeoutExpired) as exc:
                                output.seek(0, os.SEEK_END)
                                output.write(f"\ntaskkill: {exc}\n".encode("utf-8"))
                        if process.poll() is None:
                            process.kill()
                        raise
                if code == 0:
                    return
                reason = f"退出码 {code}"
            except subprocess.TimeoutExpired:
                reason = f"超过 {timeout} 秒"
            except OSError as exc:
                reason = str(exc)

            output.seek(0)
            console = output.read().decode("utf-8", errors="replace").strip()
        try:
            app_log = (Path(work) / "ClassDuty2" / "app.log").read_text(
                encoding="utf-8", errors="replace",
            ).strip()
        except OSError as exc:
            app_log = f"无法读取日志（{exc}）"
        raise SystemExit(
            f"主程序自检失败（{reason}）\n"
            f"进程输出：\n{console or '（无输出）'}\n"
            f"app.log：\n{app_log or '（空）'}"
        )


def build_main() -> Path:
    names = ("app.ico", "tray.png", "logo.png")
    datas = [(ASSETS / name, "app2/assets") for name in names]
    homepage = ROOT.parent / "website" / "homepage.json"
    if homepage.is_file():
        datas.append((homepage, "website"))
    exe = _build_exe(Path(APP_EXE).stem, "main2.py", "main", datas)
    _selftest_main(exe, "--check-settings")
    return exe


def build_uninstaller() -> Path:
    exe = _build_exe(Path(UNINST_EXE).stem, "installer2/uninstaller_app.py", "uninstaller")
    _selftest_main(exe, "--self-test")
    return exe


def build_installer(main_exe: Path, uninstaller: Path) -> Path:
    sources = (main_exe, uninstaller, ICON)
    if not all(source.is_file() for source in sources):
        raise SystemExit("需要先打包 V2 主程序、卸载程序和图标")
    _selftest_main(main_exe, "--check-settings")
    _selftest_main(uninstaller, "--self-test")
    with tempfile.TemporaryDirectory(prefix="payload-", dir=BUILD) as work:
        payload = Path(work)
        for source, name in zip(sources, FILES, strict=True):
            shutil.copy2(source, payload / name)
        exe = _build_exe(Path(installer_name(__version__)).stem,
                         "installer2/installer_app.py", "installer", [(payload, "payload")])
    _selftest_main(exe, "--self-test")
    return exe


def main() -> int:
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what not in {"all", "main", "installer", "uninstaller"}:
        raise SystemExit("用法：python build2.py [all|main|installer|uninstaller]")
    DIST.mkdir(exist_ok=True)
    BUILD.mkdir(exist_ok=True)
    main_exe = DIST / APP_EXE
    uninstaller = DIST / UNINST_EXE
    if what in {"all", "uninstaller"}:
        uninstaller = build_uninstaller()
        print(f"卸载程序：{uninstaller} ({uninstaller.stat().st_size / 2**20:.1f} MiB)")
    if what in {"all", "main"}:
        main_exe = build_main()
        print(f"主程序：{main_exe} ({main_exe.stat().st_size / 2**20:.1f} MiB)")
    if what in {"all", "installer"}:
        installer = build_installer(main_exe, uninstaller)
        print(f"安装包：{installer} ({installer.stat().st_size / 2**20:.1f} MiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
