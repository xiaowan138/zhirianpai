# -*- coding: utf-8 -*-
"""桌面离线版的启动辅助。

离线版不创建 Portal（网站远程管理）。如果机器上曾使用过带网页的版本，
data.json 中可能留有 web_only_switch=True 的锁定；开始运行前清除它，
否则没有网页控制台可以解锁，悬浮窗和管理窗口都不能换组。
"""
from __future__ import annotations


def prepare_offline_store(store) -> bool:
    """清除历史远程换组锁；返回是否修改并保存了设置。"""
    if not bool(store.settings.get("web_only_switch", False)):
        return False
    store.set_setting("web_only_switch", False, notify=False)
    store.save()
    return True
