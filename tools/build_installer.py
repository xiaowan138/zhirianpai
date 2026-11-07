# -*- coding: utf-8 -*-
"""一键生成 Inno Setup 安装包

用法：python tools/build_installer.py
前提：dist\\值日安排.exe 已由 PyInstaller 生成（build.bat 会自动先做这步）
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISS = os.path.join(ROOT, "installer", "setup.iss")
ISL = os.path.join(ROOT, "installer", "ChineseSimplified.isl")
EXE = os.path.join(ROOT, "dist", "值日安排.exe")

ISCC_CANDIDATES = [
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
    r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    r"C:\Program Files\Inno Setup 6\ISCC.exe",
]


def find_iscc() -> str:
    if os.environ.get("ISCC"):
        return os.environ["ISCC"]
    for p in ISCC_CANDIDATES:
        if os.path.exists(p):
            return p
    found = shutil.which("ISCC") or shutil.which("iscc")
    if found:
        return found
    raise SystemExit("未找到 ISCC.exe，请先安装 Inno Setup 6：\n"
                     "  winget install JRSoftware.InnoSetup -e --silent")


def ensure_bom(path: str) -> None:
    """Inno Setup 需要 UTF-8 BOM 才能正确解析中文"""
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(b"\xef\xbb\xbf"):
        with open(path, "wb") as f:
            f.write(b"\xef\xbb\xbf" + data)
        print("  已添加 UTF-8 BOM:", os.path.basename(path))


def main() -> int:
    if not os.path.exists(EXE):
        print("缺少 dist\\值日安排.exe，请先运行 PyInstaller 打包")
        return 1

    iscc = find_iscc()
    print("ISCC:", iscc)
    print("检查文本文件编码…")
    for p in (ISS, ISL):
        if os.path.exists(p):
            ensure_bom(p)

    out_dir = os.path.join(ROOT, "dist")
    before = set(os.listdir(out_dir))
    print("开始编译安装包…")
    r = subprocess.run([iscc, "/Q", ISS], cwd=ROOT, capture_output=True)
    out = (r.stdout or b"").decode("utf-8", "replace") + (r.stderr or b"").decode("utf-8", "replace")
    print(out.strip()[-3000:])
    if r.returncode != 0:
        print("编译失败，返回码", r.returncode)
        return r.returncode

    after = set(os.listdir(out_dir))
    new_files = sorted(f for f in (after - before) if f.lower().endswith(".exe"))
    if new_files:
        for f in new_files:
            p = os.path.join(out_dir, f)
            print(f"生成: {p}  ({os.path.getsize(p) / 1048576:.1f} MB)")
    else:
        cands = [f for f in after if "安装包" in f or "setup" in f.lower()]
        print("已生成:", cands)
    return 0


if __name__ == "__main__":
    sys.exit(main())
