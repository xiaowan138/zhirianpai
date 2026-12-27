"""Opt-in public web search for a local model. Only the question leaves the PC."""
from __future__ import annotations

import re
import urllib.request
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree

from .data import split_members


def blocked_query(store, question):
    compact = re.sub(r"\s+", "", question)
    for pool in store.state.get('temporary', {}).values():
        if any(n in compact for text in pool.values() for n in split_members(text)):
            return True
    if any(n in compact for names in store.state.get('bench', {}).values() for n in names if n):
        return True
    for group in (*store.groups, *store.cleaning_groups):
        if any(name in compact for name in split_members(group.get("members", "")) if name):
            return True
    return False


def search(question):
    url = "https://cn.bing.com/search?" + urlencode({"format": "rss", "q": question})
    request = urllib.request.Request(url, headers={"Accept": "application/rss+xml,application/xml"})
    with urllib.request.urlopen(request, timeout=10) as response:
        if urlsplit(response.geturl()).scheme != "https":
            raise ValueError("搜索连接不可用")
        raw = response.read(512 * 1024)
    if b"<!DOCTYPE" in raw.upper():
        raise ValueError("未取得搜索结果")
    root = ElementTree.fromstring(raw)
    results = []
    for item in root.findall("./channel/item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        description = (item.findtext("description") or "").strip()
        parsed = urlsplit(link)
        if not title or parsed.scheme not in ("http", "https") or not parsed.hostname:
            continue
        if any(r[1] == link for r in results):
            continue
        results.append((title[:100], link, re.sub("<[^>]+>", "", description)[:220]))
        if len(results) == 3:
            break
    return results
