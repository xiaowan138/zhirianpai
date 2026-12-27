"""桌面离线版：不创建网站远程管理、隐藏网页入口、清理历史网页锁。"""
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
assert EDITION_LABEL == "离线版" and BUILD_TAG == "20261226"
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
    assert admin.lb_tip.text().endswith(f"{EDITION_LABEL} · {BUILD_TAG}") and "离线版" in admin.lb_tip.text()
    assert admin.web_button.isHidden() and not admin.web_button.isEnabled()

    main_src = (ROOT / "v2" / "main2.py").read_text(encoding="utf-8")
    for forbidden in ("store.portal", "from app2.portal", "打开官网", "远程管理 · 恢复码解绑", "store.portal.show_dialog"):
        assert forbidden not in main_src, forbidden
    assert "prepare_offline_store" in main_src
    assert "packaged-portal" not in main_src

print("offline desktop edition checks passed")
