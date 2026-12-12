"""Run V2 regressions and compare the installer payload to the delivered EXEs."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run_tests():
    failed = []
    suites = sorted((ROOT / "tests2").glob("test_*.py"))
    for suite in suites:
        with tempfile.TemporaryDirectory(prefix="ClassDuty2-check-") as work:
            env = dict(os.environ, APPDATA=work, LOCALAPPDATA=work, TEMP=work, TMP=work,
                       QT_QPA_PLATFORM="offscreen", PYTHONUTF8="1", CLASS_DUTY2_SELFTEST="1",
                       CLASS_DUTY2_INSTANCE_ID=uuid.uuid4().hex, CLASS_DUTY2_TEST_OUTPUT=work)
            result = subprocess.run([sys.executable, "-B", "-X", "faulthandler", str(suite)],
                                    cwd=work, env=env, capture_output=True, timeout=45)
            print(suite.name, result.returncode, flush=True)
            if result.returncode or b"Traceback (most recent call last)" in result.stderr:
                print((result.stdout + result.stderr).decode("utf-8", "replace")[-2000:])
                failed.append(suite.name)
    if failed:
        raise SystemExit("未通过：" + "、".join(failed))
    print(f"{len(suites)} suites passed")


def verify_package(dist):
    from PyInstaller.archive.readers import CArchiveReader
    from build2 import ICON, APP_EXE, UNINST_EXE, __version__, _selftest_main, installer_name

    installer = dist / installer_name(__version__)
    main = dist / APP_EXE
    uninstaller = dist / UNINST_EXE
    archive = CArchiveReader(str(installer))
    for file in (main, uninstaller, ICON):
        name = next(key for key in archive.toc if key.replace("\\", "/") == "payload/" + file.name)
        with file.open("rb") as f:
            if hashlib.sha256(archive.extract(name)).digest() != hashlib.file_digest(f, "sha256").digest():
                raise SystemExit(f"安装包内容不一致：{file.name}")
    for file, flag in ((main, "--check-settings"), (uninstaller, "--self-test"), (installer, "--self-test")):
        _selftest_main(file, flag)
        print(f"{file.name} {file.stat().st_size / 2**20:.2f} MiB OK", flush=True)


if __name__ == "__main__":
    if "--package" not in sys.argv:
        run_tests()
    if "--tests" not in sys.argv:
        verify_package(ROOT / "dist2")
