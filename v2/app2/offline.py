# -*- coding: utf-8 -*-
"""桌面离线版的启动辅助。

离线版不创建 Portal（网站远程管理）。如果机器上曾使用过带网页的版本，
data.json 中可能留有 web_only_switch=True 的锁定；开始运行前清除它，
否则没有网页控制台可以解锁，悬浮窗和管理窗口都不能换组。
"""
from __future__ import annotations


def prepare_offline_store(store) -> bool:
    """清除没有官网可解锁的历史“仅网页换组”锁；返回是否修改并保存了设置。

    V2.0.5 重新支持连接官网；若本机已绑定官网（connection.dat 存在有效 token），
    保留网页端设置的锁定，只有未连接官网时才清除，避免卡住。
    """
    if not bool(store.settings.get("web_only_switch", False)):
        return False
    try:
        from .data import app_dir
        from .portal import protect
        import json
        from pathlib import Path
        p = Path(app_dir()) / "connection.dat"
        if p.exists():
            cfg = json.loads(protect(p.read_bytes(), True))
            if isinstance(cfg, dict) and cfg.get("token"):
                return False
    except Exception:
        pass
    store.set_setting("web_only_switch", False, notify=False)
    store.save()
    return True
