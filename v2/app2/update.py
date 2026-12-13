# -*- coding: utf-8 -*-
"""更新检查：读 GitHub Releases 最新版，和本机版本比较

只用 Python 标准库；网络请求放到线程里，避免卡住界面。
失败一律当成「暂时查不到」，不弹错误框打扰用户。
"""
from __future__ import annotations

import hashlib
import http.client
import queue
import threading
import time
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


MIRRORS = ("gh-proxy.com", "ghproxy.net", "gh.monlor.com", "gh.idayer.com",
           "ghfile.geekertao.top", "cdn.gh-proxy.org", "v4.gh-proxy.org")
GITHUB_HOSTS = {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


class _RestrictedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        if parts.scheme != "https" or parts.netloc not in self.hosts:
            raise ValueError("下载线路发生未知跳转")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_asset(asset, mirror, probe=False):
    if mirror and mirror not in MIRRORS:
        raise ValueError("未知镜像")
    if not asset["url"].startswith(f"https://github.com/{REPO}/releases/download/"):
        raise ValueError("无效的发布地址")
    url = (f"https://{mirror}/" if mirror else "") + asset["url"]
    headers = {"User-Agent": "ClassDuty2-Updater", "Accept": "application/octet-stream",
               "Accept-Encoding": "identity"}
    if probe:
        headers["Range"] = "bytes=0-1023"
    opener = urllib.request.build_opener(_RestrictedRedirect(GITHUB_HOSTS | {mirror}))
    return opener.open(urllib.request.Request(url, headers=headers), timeout=4 if probe else (8 if mirror else 15))


def _probe(asset, mirror):
    start = time.monotonic()
    with _open_asset(asset, mirror, probe=True) as response:
        if response.status == 206:
            if response.headers.get("Content-Range") != f"bytes 0-1023/{asset['size']}":
                return None
        elif response.status != 200 or response.headers.get("Content-Length") != str(asset["size"]):
            return None
        data = response.read(1024)
        if len(data) != 1024 or not data.startswith(b"MZ"):
            return None
    return round((time.monotonic() - start) * 1000)


def rank_sources(asset, cancel_event=None, timeout=4.5):
    """Time the first KiB of this exact installer, including redirects and TLS."""
    results = queue.Queue()
    def measure(host):
        try:
            elapsed = _probe(asset, host)
        except (OSError, ValueError, http.client.HTTPException):
            elapsed = None
        results.put((elapsed, host))

    hosts = ("", *MIRRORS)
    deadline = time.monotonic() + timeout
    for host in hosts:
        threading.Thread(target=measure, args=(host,), daemon=True).start()
    ranked = []
    pending = len(hosts)
    while pending and time.monotonic() < deadline:
        if cancel_event is not None and cancel_event.is_set():
            return []
        try:
            latency, host = results.get(timeout=.08)
        except queue.Empty:
            continue
        pending -= 1
        if latency is not None:
            ranked.append((latency, host))
    ranked.sort()
    if not any(not host for _, host in ranked):
        ranked.append((None, ""))  # GitHub may serve full downloads but decline range requests.
    return ranked


def download(asset: Dict, dest: Path, on_progress=None, cancel_event=None, *,
             mirrors=False, on_source=None) -> Tuple[bool, str]:
    if cancel_event is not None and cancel_event.is_set():
        return False, "已取消下载"
    routes = rank_sources(asset, cancel_event) if mirrors else [(None, "")]
    message = "已取消下载"
    for index, (latency, host) in enumerate(routes):
        if cancel_event is not None and cancel_event.is_set():
            return False, "已取消下载"
        if on_source:
            label = host or "GitHub 官方"
            on_source(("换用 " if index else "") + label +
                      (f" · {latency} ms" if latency is not None else ""))
        if on_progress:
            on_progress(0, asset["size"])
        ok, message = _download_one(asset, dest, host, on_progress, cancel_event,
                                    can_switch=index + 1 < len(routes))
        if ok:
            return True, ""
        if cancel_event is not None and cancel_event.is_set():
            return False, "已取消下载"
    return False, message


def _download_one(asset, dest, mirror, on_progress, cancel_event, *, can_switch=False):
    tmp = dest.with_suffix(".part")
    try:
        digest = hashlib.sha256()
        total = asset["size"]
        got = 0
        with _open_asset(asset, mirror) as response, tmp.open("wb") as output:
            final = urlsplit(response.geturl())
            if final.scheme != "https" or final.netloc not in GITHUB_HOSTS | {mirror}:
                raise ValueError("下载地址无效")
            # read1 returns after a single buffered read, even on trickling connections.
            read = getattr(response, "read1", response.read)
            window_start, window_bytes = time.monotonic(), 0
            last_report = window_start
            while chunk := read(128 * 1024):
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("已取消下载")
                got += len(chunk)
                if got > total:
                    raise ValueError("文件大小不符")
                digest.update(chunk)
                output.write(chunk)
                now = time.monotonic()
                if on_progress and (got == total or now - last_report >= .15):
                    on_progress(got, total)
                    last_report = now
                elapsed = now - window_start
                if can_switch and elapsed >= 12:
                    if got * 10 < total * 9 and got - window_bytes < elapsed * 96 * 1024:
                        raise TimeoutError("当前线路持续过慢")
                    window_start, window_bytes = now, got
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("已取消下载")
        if got != total or not hmac.compare_digest(digest.hexdigest(), asset["sha256"]):
            raise ValueError("文件未通过 SHA-256 校验")
        tmp.replace(dest)
        return True, ""
    except (OSError, ValueError, KeyError, http.client.HTTPException) as exc:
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
