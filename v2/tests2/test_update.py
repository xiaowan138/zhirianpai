# -*- coding: utf-8 -*-
"""Checks the V2 GitHub release contract and the verified download path."""
import hashlib
import io
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication
from app2 import update as update
from app2.update_dialog import UpdateDialog


class FakeResponse(io.BytesIO):
    def geturl(self):
        return "https://release-assets.githubusercontent.com/example"


app = QApplication([])
assert update.is_newer("v2.1.0", "2.0.0")
assert update.is_newer("2.0.10", "2.0.9")
assert not update.is_newer("2.0.0", "2.0.0")
assert update.parse_version("abc") == ()

binary = b"simulated installer"
digest = hashlib.sha256(binary).hexdigest()
name = update.installer_name("2.1.0")
url = f"https://github.com/{update.REPO}/releases/download/v2.1.0/{name}"
asset = dict(name=name, browser_download_url=url, digest=f"sha256:{digest}", size=len(binary))
legacy = dict(asset, name="值日安排.exe")
info = dict(tag_name="v2.1.0", assets=[legacy, asset])
with patch.object(update, "_get_json", return_value=info):
    newer, release = update.check("2.0.0")
    assert newer
    selected = update.pick_asset(release)
    assert selected and selected["sha256"] == digest
for invalid in (dict(asset, digest=""), dict(asset, browser_download_url="http://localhost/setup"),
                dict(asset, size=-1), legacy, dict(asset, name="source.zip")):
    assert update.pick_asset(dict(release, assets=[invalid])) is None
for invalid in (dict(info, tag_name="v1.6.2"), dict(info, draft=True), dict(info, prerelease=True)):
    with patch.object(update, "_get_json", return_value=invalid):
        assert update.check("2.0.0") == (False, None)

with tempfile.TemporaryDirectory() as work:
    dest = Path(work) / name
    with patch.object(update.urllib.request, "urlopen", return_value=FakeResponse(binary)):
        assert update.download(selected, dest)[0]
    assert dest.read_bytes() == binary
    dest.unlink()
    with patch.object(update.urllib.request, "urlopen", return_value=FakeResponse(b"!" * len(binary))):
        assert not update.download(selected, dest)[0]
    assert list(Path(work).iterdir()) == []

dialog = UpdateDialog(dict(release, assets=[]))
dialog._start()
assert not dialog.btn_go.isEnabled() and "发布页" in dialog.lb_state.text()
dialog.close()
print("版本筛选、安装包限制及 SHA-256 下载校验通过")
