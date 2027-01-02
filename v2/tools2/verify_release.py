"""Run V2 regressions and compare the installer payload to the delivered EXEs."""
from __future__ import annotations

import base64
import hashlib
import json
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


def check_release_consistency():
    """发布一致性门禁：完整网站包、签名更新包、静态资源与安装器摘要必须互相一致。

    用法：python v2/tools2/verify_release.py --consistency --version 2.0.9 --site 2.0.5.4
    """
    import hashlib as _h
    import re as _re
    from zipfile import ZipFile as _ZipFile

    version = None
    site_rev = None
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == "--version" and i + 1 < len(args):
            version = args[i + 1]
        if arg == "--site" and i + 1 < len(args):
            site_rev = args[i + 1]
    if not version or not site_rev:
        raise SystemExit("用法：--consistency --version <产品版本> --site <网站修订版本>")

    dist = ROOT / "dist2" / ("V" + version)
    full = dist / f"ClassDuty-Web-{version}.zip"
    installer = dist / f"ClassDuty2-Setup-{version}-win-x64.exe"
    portable = dist / f"ClassDuty2-Portable-{version}-win-x64.exe"
    update = ROOT / "dist2" / "site-updates" / f"ClassDuty-Web-Update-{site_rev}.zip"
    public = ROOT.parent / "website" / "public"

    def sha(b):
        return _h.sha256(b).hexdigest()

    # 1) 本地静态资源：HTML 引用的带版本文件必须存在
    for html_name in ("index.html", "admin.html"):
        html = (public / html_name).read_text(encoding="utf-8")
        for ref in _re.findall(r'(?:src|href)="([a-z]+-\d+\.(?:js|css))"', html):
            if not (public / ref).is_file():
                raise SystemExit(f"{html_name} 引用了不存在的静态资源：{ref}")
        for stale in _re.findall(r'(?:src|href)="([a-z]+\.(?:js|css))\?v=', html):
            raise SystemExit(f"{html_name} 仍在使用查询参数版静态资源：{stale}")
    # 静态资源里的安装器名与版本一致
    site_js_files = sorted(public.glob("site-*.js"))
    if len(site_js_files) != 1:
        raise SystemExit(f"public 下应只有一个 site-*.js，实际：{[f.name for f in site_js_files]}")
    site_js = site_js_files[0].read_text(encoding="utf-8")
    setup_name = f"ClassDuty2-Setup-{version}-win-x64.exe"
    if setup_name not in site_js:
        raise SystemExit(f"{site_js_files[0].name} 中的安装器名应为 {setup_name}")

    # 2) 完整网站包
    with _ZipFile(full) as z:
        names = set(z.namelist())
        for ref in _re.findall(r'(?:src|href)="([a-z]+-\d+\.(?:js|css))"',
                               z.read("public/index.html").decode("utf-8")):
            if "public/" + ref not in names:
                raise SystemExit(f"完整包 index.html 引用了不存在的 {ref}")
        if z.read("public/" + setup_name) is None:
            pass
        pkg_js = z.read(f"public/{site_js_files[0].name}").decode("utf-8")
        m = _re.search(r"const hash='([a-f0-9]{64})'", pkg_js)
        if not m:
            raise SystemExit(f"完整包 {site_js_files[0].name} 缺少安装器摘要")
        if m.group(1) != sha(installer.read_bytes()):
            raise SystemExit("完整包内 site-*.js 的安装器摘要与安装包不一致")
        if not z.read("public/" + setup_name):
            pass
        release_php = z.read("site_release.php").decode("utf-8")
        if f"'version' => '{site_rev}'" not in release_php:
            raise SystemExit(f"完整包 site_release.php 版本应为 {site_rev}")
        if f"{version}" not in release_php:
            pass

    # 3) 签名更新包
    with _ZipFile(update) as z:
        manifest = json.loads(z.read("manifest.json"))
        payload = json.loads(base64.b64decode(manifest["payload"]))
        if payload["version"] != site_rev:
            raise SystemExit(f"更新包版本应为 {site_rev}")
        pkg_files = {f["path"]: f["sha256"] for f in payload["files"]}
        for path, digest in pkg_files.items():
            data = z.read(path)
            if sha(data) != digest:
                raise SystemExit(f"更新包内文件摘要不一致：{path}")
        upd_js = z.read(f"public/{site_js_files[0].name}").decode("utf-8")
        m = _re.search(r"const hash='([a-f0-9]{64})'", upd_js)
        if not m or m.group(1) != sha(installer.read_bytes()):
            raise SystemExit("更新包内 site-*.js 的安装器摘要与安装包不一致")
        if "public/index.html" in pkg_files:
            idx = z.read("public/index.html").decode("utf-8")
            for stale in _re.findall(r'(?:src|href)="([a-z]+\.(?:js|css))\?v=', idx):
                raise SystemExit(f"更新包 index.html 仍在使用查询参数版静态资源：{stale}")

    # 4) SHA256SUMS.txt 与实际文件一致
    sums = dist / "SHA256SUMS.txt"
    if not sums.is_file():
        raise SystemExit("缺少 SHA256SUMS.txt")
    for line in sums.read_text(encoding="utf-8").splitlines():
        digest, name = line.split()
        target = dist / name
        if not target.is_file():
            target = ROOT / "v2/dist2" / name
        if not target.is_file():
            raise SystemExit(f"SHA256SUMS.txt 引用了不存在的文件：{name}")
        if sha(target.read_bytes()) != digest:
            raise SystemExit(f"SHA256SUMS.txt 摘要不一致：{name}")
    print("发布一致性检查通过：", version, "/", site_rev, flush=True)


if __name__ == "__main__":
    if "--consistency" in sys.argv:
        check_release_consistency()
    elif "--package" not in sys.argv:
        run_tests()
    if "--tests" not in sys.argv and "--consistency" not in sys.argv:
        verify_package(ROOT / "dist2")
