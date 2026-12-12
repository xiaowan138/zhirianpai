# -*- coding: utf-8 -*-
"""更新检查：读 GitHub Releases 最新版，和本机版本比较

只用 Python 标准库；网络请求放到线程里，避免卡住界面。
失败一律当成「暂时查不到」，不弹错误框打扰用户。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
import urllib.error
import urllib.request
from typing import Dict, List, Optional, Tuple

REPO = "xiaowan138/zhirianpai"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
TIMEOUT = 6.0


def parse_version(text: str) -> Tuple[int, ...]:
    """把 v1.6.2 / 2.0.0 / 2.0.0-beta 变成可比较的元组"""
    if not text:
        return ()
    m = re.search(r"(\d+(?:\.\d+)*)", str(text))
    if not m:
        return ()
    parts: List[int] = []
    for chunk in m.group(1).split("."):
        try:
            parts.append(int(chunk))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer(remote: str, local: str) -> bool:
    a, b = parse_version(remote), parse_version(local)
    if not a or not b:
        return False
    return a > b


def _get_json(url: str) -> Optional[Dict]:
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "ClassDuty2-UpdateCheck",
    })
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read(4 * 1024 * 1024).decode("utf-8", "replace")
    data = json.loads(raw)
    return data if isinstance(data, dict) else None


def fetch_latest() -> Optional[Dict]:
    """返回 {version, tag, url, notes, published_at, assets}；失败返回 None"""
    try:
        data = _get_json(API)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
        logging.info("检查更新失败（网络）：%s", e)
        return None
    except (ValueError, json.JSONDecodeError) as e:
        logging.info("检查更新失败（解析）：%s", e)
        return None
    if not data or data.get("draft") or data.get("prerelease"):
        return None
    tag = str(data.get("tag_name") or "")
    if not re.fullmatch(r"v?2\.\d+\.\d+", tag, re.IGNORECASE):
        return None
    version = parse_version(tag)
    if not version:
        return None
    assets = data.get("assets")
    if not isinstance(assets, list):
        assets = []
    return {
        "version": ".".join(str(x) for x in version),
        "tag": tag,
        "url": f"https://github.com/{REPO}/releases/tag/{tag}",
        "notes": str(data.get("body") or "").strip(),
        "published_at": str(data.get("published_at") or ""),
        "assets": assets,
    }


def check(local_version: str) -> Tuple[bool, Optional[Dict]]:
    """(是否有新版, 最新版信息)"""
    info = fetch_latest()
    if not info:
        return False, None
    return is_newer(info["version"], local_version), info


MAX_INSTALLER_SIZE = 200 * 1024 * 1024


def installer_name(version: str) -> str:
    return f"ClassDuty2-Setup-{version}-win-x64.exe"


def pick_asset(info: Optional[Dict]) -> Optional[Dict]:
    """Only accept the matching V2 Windows installer with a GitHub SHA-256 digest."""
    if not info or not re.fullmatch(r"2\.\d+\.\d+", str(info.get("version", ""))):
        return None
    name = installer_name(info["version"])
    tag = str(info.get("tag", ""))
    if tag.lower().removeprefix("v") != info["version"]:
        return None
    for asset in info.get("assets", []):
        if not isinstance(asset, dict) or asset.get("name") != name:
            continue
        url = str(asset.get("browser_download_url", ""))
        try:
            parts = urlsplit(url)
        except ValueError:
            continue
        if (parts.scheme, parts.netloc, unquote(parts.path), parts.query, parts.fragment) != (
            "https", "github.com", f"/{REPO}/releases/download/{tag}/{name}", "", "",
        ):
            continue
        digest = str(asset.get("digest", ""))
        size = asset.get("size")
        if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
            continue
        if type(size) is not int or not 0 < size <= MAX_INSTALLER_SIZE:
            continue
        return {"name": name, "url": url, "sha256": digest[7:].lower(), "size": size}
    return None


def download(asset: Dict, dest: Path, on_progress=None, cancel_event=None) -> Tuple[bool, str]:
    tmp = dest.with_suffix(".part")
    try:
        request = urllib.request.Request(asset["url"], headers={
            "User-Agent": "ClassDuty2-Updater", "Accept": "application/octet-stream",
        })
        digest = hashlib.sha256()
        total = asset["size"]
        got = 0
        with urllib.request.urlopen(request, timeout=20) as response, tmp.open("wb") as output:
            final = urlsplit(response.geturl())
            if final.scheme != "https" or final.netloc not in {
                "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
            }:
                raise ValueError("下载地址无效")
            while chunk := response.read(256 * 1024):
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("已取消下载")
                got += len(chunk)
                if got > total:
                    raise ValueError("文件大小不符")
                digest.update(chunk)
                output.write(chunk)
                if on_progress:
                    on_progress(got, total)
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("已取消下载")
        if got != total or not hmac.compare_digest(digest.hexdigest(), asset["sha256"]):
            raise ValueError("文件未通过 SHA-256 校验")
        tmp.replace(dest)
        return True, ""
    except (OSError, ValueError, KeyError) as exc:
        return False, f"下载失败：{exc}"
    finally:
        tmp.unlink(missing_ok=True)


def staging_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="ClassDuty2-update-"))


def can_upgrade(exe: Path) -> bool:
    from . import install_state as state
    try:
        root = state.installed_dir()
        return (root is not None and state.safe_path(exe) == root / state.APP_EXE
                and bool(state.manifest_files(root)))
    except (OSError, ValueError):
        return False


def launch_installer(path: Path) -> None:
    from .install_state import spawn_executable
    spawn_executable([path, "--upgrade"])
