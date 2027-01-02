# -*- coding: utf-8 -*-
"""Build a signed ClassDuty website update package.

The package is a ZIP containing ``manifest.json`` (base64 payload + Ed25519
signature) and the exact files/migrations listed in the payload.  The private
key stays in ``handoff/`` (ignored by git and never included in any package).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "website"
DIST = ROOT / "v2" / "dist2"
DEFAULT_KEY = ROOT / "handoff" / "site-update-signing-key.pem"
DEFAULT_INSTALLER = DIST / "V2.1.1" / "ClassDuty2-Setup-2.1.1-win-x64.exe"
PUBKEY_FILE = WEB / "update_pubkey.php"
ROOT_FILES = (
    "admin.php", "admin_lib.php", "devices.php", "verify.php", "homepage.json",
    "site_release.php", "update_pubkey.php", "config.example.php", "schema.sql",
)
PUBLIC_SUFFIXES = {".php", ".html", ".css", ".js", ".svg", ".png", ".jpg", ".jpeg",
                   ".webp", ".ico", ".woff2", ".json", ".txt"}
FORBIDDEN_HINTS = {".exe", ".zip", ".phar"}
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:\.\d+)?$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HASH_RE = re.compile(r"const hash='(?:[a-f0-9]{64}|__INSTALLER_SHA256__)';")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def release_from_php(data: bytes) -> str:
    text = data.decode("utf-8")
    if not text.lstrip().startswith("<?php"):
        raise ValueError("site_release.php 必须以 <?php 开头")
    match = re.search(r"['\"]version['\"]\s*=>\s*['\"]([^'\"]+)['\"]", text)
    if not match or not VERSION_RE.match(match.group(1)):
        raise ValueError("site_release.php 未声明合法的 version")
    return match.group(1)


def public_key_b64_from_php(path: Path = PUBKEY_FILE) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(r"return\s+['\"]([A-Za-z0-9+/=]{40,})['\"]\s*;", text)
    if not match:
        raise ValueError("update_pubkey.php 中未找到 base64 公钥")
    return match.group(1)


def validate_rel_path(rel: str, *, migration: bool = False) -> None:
    if migration:
        if not re.fullmatch(r"migrations/[A-Za-z0-9._-]+\.sql", rel):
            raise ValueError(f"迁移路径不合法：{rel}")
        return
    if not rel or rel.startswith("/") or "\\" in rel or any(p in ("", ".", "..") for p in rel.split("/")):
        raise ValueError(f"路径不合法：{rel}")
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", rel):
        raise ValueError(f"路径包含不安全字符：{rel}")
    lowered = rel.lower()
    parts = lowered.split("/")
    if any(part.startswith(".") for part in parts):
        raise ValueError(f"不允许隐藏文件：{rel}")
    if lowered == "config.php" or lowered.endswith("/config.php"):
        raise ValueError("禁止在更新包中放置 config.php")
    if any(lowered.endswith(hint) for hint in FORBIDDEN_HINTS):
        raise ValueError(f"禁止更新包携带安装包或压缩包：{rel}")
    if rel in ROOT_FILES or (rel.startswith("upgrade-") and rel.endswith(".sql") and "/" not in rel):
        return
    if rel.startswith("public/") and "/" not in rel[len("public/"):] and Path(rel).suffix.lower() in PUBLIC_SUFFIXES:
        return
    raise ValueError(f"不在更新包允许白名单内：{rel}")


def normalize_site_js(source: bytes, installer: Path) -> bytes:
    text = source.decode("utf-8")
    replacement = "const hash='" + file_sha256(installer) + "';"
    text, count = HASH_RE.subn(replacement, text)
    if count != 1:
        raise ValueError("site-2056.js 中应当恰好有一个 const hash=... 安装器摘要")
    return text.encode("utf-8")


def collect_files(web: Path, installer: Path) -> tuple[dict[str, bytes], dict[str, bytes]]:
    files: dict[str, bytes] = {}
    for name in ROOT_FILES:
        path = web / name
        if path.is_file():
            files[name] = path.read_bytes()
    for extra in sorted(web.glob("upgrade-*.sql")):
        if extra.is_file():
            files[extra.name] = extra.read_bytes()
    public = web / "public"
    for path in sorted(public.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        if path.suffix.lower() not in PUBLIC_SUFFIXES:
            continue
        rel = "public/" + path.name
        validate_rel_path(rel)
        data = path.read_bytes()
        if rel == "public/site-2056.js":
            data = normalize_site_js(data, installer)
        files[rel] = data
    if "site_release.php" not in files:
        raise FileNotFoundError("缺少 website/site_release.php")
    return files, {}


def build_update(
    *, version: str, notes: str, released: str | None = None, min_version: str = "",
    web: Path = WEB, installer: Path = DEFAULT_INSTALLER, key_path: Path = DEFAULT_KEY,
    migrations: list[Path] | None = None, output: Path | None = None,
) -> Path:
    if not VERSION_RE.fullmatch(version):
        raise ValueError("version 必须形如 2.0.4.1 或 2.0.4")
    if min_version and not VERSION_RE.fullmatch(min_version):
        raise ValueError("min_version 格式不正确")
    released = released or dt.date.today().isoformat()
    if not DATE_RE.fullmatch(released):
        raise ValueError("released 必须为 YYYY-MM-DD")
    notes = notes.strip()
    if not notes or len(notes) > 4000:
        raise ValueError("更新说明不能为空，且不超过 4000 字")
    if not installer.is_file():
        raise FileNotFoundError(f"找不到用于写入 site-2056.js 的安装器：{installer}")
    files, _ = collect_files(web, installer)
    release_version = release_from_php(files["site_release.php"])
    if release_version != version:
        raise ValueError(f"website/site_release.php 版本为 {release_version}，与 --version {version} 不一致")
    if output is None:
        output = DIST / "site-updates" / f"ClassDuty-Web-Update-{version}.zip"
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("签名私钥必须是 Ed25519")
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    expected_pub = base64.b64decode(public_key_b64_from_php(web / "update_pubkey.php"), validate=True)
    if pub != expected_pub:
        raise ValueError("私钥与 website/update_pubkey.php 公钥不匹配")

    entries: dict[str, bytes] = {}
    manifest_files = []
    for rel in sorted(files):
        validate_rel_path(rel)
        data = files[rel]
        if len(data) > 5 * 1024 * 1024:
            raise ValueError(f"单个文件超过 5 MiB：{rel}")
        entries[rel] = data
        manifest_files.append({"path": rel, "sha256": sha256(data), "size": len(data)})
    manifest_migrations = []
    for raw in migrations or []:
        path = Path(raw)
        if not path.is_absolute():
            path = web / raw
        try:
            rel = path.resolve().relative_to(web.resolve()).as_posix()
        except ValueError as exc:
            raise ValueError(f"迁移文件必须位于 website 目录内：{raw}") from exc
        validate_rel_path(rel, migration=True)
        data = path.read_bytes()
        if len(data) > 5 * 1024 * 1024:
            raise ValueError(f"迁移文件超过 5 MiB：{rel}")
        entries[rel] = data
        manifest_migrations.append({"path": rel, "sha256": sha256(data), "size": len(data)})
    if len(entries) > 500 or sum(len(v) for v in entries.values()) > 20 * 1024 * 1024:
        raise ValueError("更新包文件数或解压总大小超过限制")

    payload = {
        "format": "classduty-site-update-v1",
        "version": version,
        "released": released,
        "min_version": min_version,
        "notes": notes,
        "files": manifest_files,
        "migrations": manifest_migrations,
    }
    payload_bytes = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    wrapper = {
        "payload": base64.b64encode(payload_bytes).decode("ascii"),
        "signature": base64.b64encode(key.sign(payload_bytes)).decode("ascii"),
    }
    manifest_bytes = json.dumps(wrapper, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(manifest_bytes) > 1024 * 1024:
        raise ValueError("manifest.json 过大")
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(output.suffix + ".tmp")
    with ZipFile(temp, "w", ZIP_DEFLATED, compresslevel=9) as zf:
        zf.writestr("manifest.json", manifest_bytes)
        for rel in sorted(entries):
            zf.writestr(rel, entries[rel])
    temp.replace(output)
    if output.stat().st_size > 20 * 1024 * 1024:
        output.unlink(missing_ok=True)
        raise ValueError("更新包超过 20 MiB 限制")
    # 独立复核：签名能由发布公钥验证，条目与清单相符。
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    pubkey = Ed25519PublicKey.from_public_bytes(expected_pub)
    with ZipFile(output) as zf:
        if zf.testzip() is not None:
            raise ValueError("更新 ZIP 校验失败")
        loaded = json.loads(zf.read("manifest.json").decode("utf-8"))
        raw_payload = base64.b64decode(loaded["payload"], validate=True)
        pubkey.verify(base64.b64decode(loaded["signature"], validate=True), raw_payload)
        check = json.loads(raw_payload.decode("utf-8"))
        if set(zf.namelist()) != {"manifest.json"} | set(entries):
            raise ValueError("更新 ZIP 条目与清单不一致")
        for item in check["files"] + check["migrations"]:
            body = zf.read(item["path"])
            if sha256(body) != item["sha256"] or len(body) != item["size"]:
                raise ValueError(f"更新 ZIP 内容校验失败：{item['path']}")
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成带 Ed25519 签名的值日安排网站更新包")
    parser.add_argument("--version", required=True, help="新版本，例如 2.0.4.2")
    notes_group = parser.add_mutually_exclusive_group(required=True)
    notes_group.add_argument("--notes", help="更新说明（≤4000 字）")
    notes_group.add_argument("--notes-file", help="更新说明文件（UTF-8）")
    parser.add_argument("--released", help="发布日期 YYYY-MM-DD（默认今天）")
    parser.add_argument("--min-version", default="", help="允许升级的最低当前版本，可留空")
    parser.add_argument("--migration", action="append", default=[], help="可选：website/migrations 下的 SQL 文件，可重复")
    parser.add_argument("--installer", help="用于写入 site-2056.js 的安装器路径")
    parser.add_argument("--key", default=str(DEFAULT_KEY), help="Ed25519 签名私钥 PEM（仅发布维护者本机）")
    parser.add_argument("--output", help="输出 ZIP 路径（默认 v2/dist2/site-updates/...）")
    args = parser.parse_args(argv)
    notes = Path(args.notes_file).read_text(encoding="utf-8") if args.notes_file else args.notes
    installer = Path(args.installer) if args.installer else DEFAULT_INSTALLER
    try:
        out = build_update(
            version=args.version, notes=notes, released=args.released,
            min_version=args.min_version, installer=installer, key_path=Path(args.key),
            migrations=[Path(p) for p in args.migration],
            output=Path(args.output) if args.output else None,
        )
    except Exception as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 1
    print(f"更新包：{out} ({out.stat().st_size} bytes)")
    print(f"SHA-256：{file_sha256(out)}")
    print("签名校验：通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
