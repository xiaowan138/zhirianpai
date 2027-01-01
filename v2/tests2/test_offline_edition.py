"""V2.0.8：支持官网扫码绑定；未连接官网时清理历史网页锁，连接后保留。"""
import copy
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from app2 import BUILD_TAG, EDITION_LABEL
from app2.admin_v1 import AdminWindow
from app2.data import Store
from app2.offline import prepare_offline_store

ROOT = Path(__file__).resolve().parents[2]
app = QApplication([])
assert EDITION_LABEL == "桌面版" and BUILD_TAG == "20270103"
with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, APPDATA=work, LOCALAPPDATA=work):
    path = str(Path(work) / "offline.json")
    store = Store(path)
    assert not hasattr(store, "portal")
    # 模拟旧网页版留下 web_only_switch=true 的数据，启动前必须被清掉
    store.set_setting("web_only_switch", True)
    assert store.save()
    stale = Store(path)
    assert stale.web_only_switch is True and stale.advance("both") is False
    assert prepare_offline_store(stale) is True
    assert stale.web_only_switch is False and not stale.settings["web_only_switch"]
    assert Store(path).web_only_switch is False
    before = copy.deepcopy(stale.state["current"])
    stale._advance_lock = 0
    assert stale.advance("both") is True
    assert stale.state["current"] != before
    # 准备第二次校验：再次清除后不修改
    assert prepare_offline_store(stale) is False

    admin = AdminWindow(stale)
    assert admin.lb_tip.text().endswith(f"{EDITION_LABEL} · {BUILD_TAG}") and "桌面版" in admin.lb_tip.text()
    # V2.0.5 重新开放官网扫码绑定入口
    assert not admin.web_button.isHidden() and admin.web_button.isEnabled()
    main_src = (ROOT / "v2" / "main2.py").read_text(encoding="utf-8")
    assert "from app2.portal import Portal" in main_src and "store.portal = Portal(store, close_admin)" in main_src
    assert "打开官网 / 扫码绑定设备" in main_src
    assert "prepare_offline_store" in main_src
    # 扫码绑定接口与二维码工具存在
    from app2.portal import official_site, bind_url, qr_pixmap
    assert bind_url("https://duty.example.org", "abc", "def").startswith("https://duty.example.org/?bind=abc")
    pm = qr_pixmap("https://duty.example.org/?bind=abc&k=def", 160)
    assert pm is not None and not pm.isNull() and pm.width() > 50

print("offline desktop edition checks passed")
