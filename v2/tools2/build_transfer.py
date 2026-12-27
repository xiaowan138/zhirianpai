"""Rebuild the V2 application and installer, keeping the existing uninstaller."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build2

dist = build2.DIST
build2.BUILD = build2.BUILD / "transfer-fix"
build2.DIST = build2.BUILD / "output"
build2.DIST.mkdir(parents=True, exist_ok=True)
main = build2.build_main()
print("Tested", main, flush=True)
print("Tested", build2.build_installer(main, dist / build2.UNINST_EXE), flush=True)
