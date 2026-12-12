"""Verified ModelScope GGUF downloads and local Ollama import."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Model:
    title: str
    tag: str
    repo: str
    filename: str
    size: int
    sha256: str

    @property
    def url(self):
        return f"https://modelscope.cn/models/{self.repo}/resolve/master/{self.filename}"


MODELS = (
    Model("Qwen3-0.6B · Q8", "qwen3-06b", "Qwen/Qwen3-0.6B-GGUF",
          "Qwen3-0.6B-Q8_0.gguf", 639446688,
          "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031"),
    Model("MiniMind2-Small · Q4", "minimind2-small", "gongjy/minimind2-gguf",
          "Q4-MiniMind2-Small.gguf", 17506368,
          "175aee237f69f00f9f70c56985cd7356d5e81e60df8151e9ae7d542414a02746"),
    Model("MiniMind-3 · Q8", "minimind-3", "gongjy/minimind-3-gguf",
          "minimind-3.q8.gguf", 68189920,
          "c994601ed72cb24addd206ed28ee7e8cea0283081a0434947c4e1e7a6d2ce45e"),
    Model("MiniMind2 · Q4", "minimind2", "gongjy/minimind2-gguf",
          "Q4-MiniMind2.gguf", 63656672,
          "e0e4592d6015327dbf1a71b8572284becd59e03344a3a4bc1365932ad7efa22e"),
    Model("SmolLM2 360M Instruct · Q4", "smollm2-360m", "bartowski/SmolLM2-360M-Instruct-GGUF",
          "SmolLM2-360M-Instruct-Q4_K_M.gguf", 270590880,
          "2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2"),
    Model("Gemma 3 1B IT · Q4", "gemma3-1b", "unsloth/gemma-3-1b-it-GGUF",
          "gemma-3-1b-it-Q4_K_M.gguf", 806058272,
          "8270790f3ab69fdfe860b7b64008d9a19986d8df7e407bb018184caa08798ebd"),
    Model("LFM2.5 1.2B Instruct · Q4", "lfm25-12b", "LiquidAI/LFM2.5-1.2B-Instruct-GGUF",
          "LFM2.5-1.2B-Instruct-Q4_K_M.gguf", 730895168,
          "b1b3de114215d9507409a662a501a631095a479a419584e8a2ded6304b19b4f5"),
)


def cache_dir():
    return Path(os.environ["LOCALAPPDATA"]) / "ClassDuty2Models"


def local_host(address):
    parts = urlsplit((address or "").strip() or "http://127.0.0.1:11434")
    if (parts.scheme not in ("http", "https") or parts.username is not None
            or parts.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parts.query or parts.fragment or parts.path.rstrip("/") not in ("", "/api/chat")):
        raise ValueError("本地模型仅连接本机 Ollama，请检查接口地址。")
    if parts.port == 0:
        raise ValueError("端口号无效")
    return f"{parts.scheme}://{parts.netloc}"


def download(model, cancel, progress):
    folder = cache_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / model.filename
    partial = target.with_suffix(".part")
    digest = hashlib.sha256()
    if target.exists():
        with target.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() == model.sha256:
                progress(model.size)
                return target
        raise ValueError("已有文件校验失败，请移走该文件再重试。")
    start = partial.stat().st_size if partial.exists() else 0
    if start >= model.size:
        partial.unlink()
        start = 0
    if shutil.disk_usage(folder).free < model.size - start:
        raise OSError("磁盘空间不足。")
    request = urllib.request.Request(model.url, headers={"User-Agent": "ClassDuty2/2.0"})
    if start:
        request.add_header("Range", f"bytes={start}-")
    with urllib.request.urlopen(request, timeout=25) as response:
        if urlsplit(response.geturl()).scheme != "https":
            raise ValueError("下载地址必须使用 HTTPS。")
        if response.status == 206:
            if not response.headers.get("Content-Range", "").startswith(f"bytes {start}-"):
                raise ValueError("服务器返回的文件位置不一致。")
        else:
            start = 0
        if start:
            with partial.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256")
        written = start
        with partial.open("ab" if start else "wb") as f:
            while written < model.size:
                if cancel.is_set():
                    raise InterruptedError("已暂停，下次下载可继续。")
                block = response.read(min(512 * 1024, model.size - written))
                if not block:
                    raise OSError("下载中断，可重试。")
                f.write(block)
                digest.update(block)
                written += len(block)
                progress(written)
    if digest.hexdigest() != model.sha256:
        partial.unlink(missing_ok=True)
        raise ValueError("模型未通过 SHA-256 校验，请重新下载。")
    partial.replace(target)
    return target


def ollama_path():
    installed = Path(os.environ["LOCALAPPDATA"]) / "Programs/Ollama/ollama.exe"
    if installed.is_file():
        return str(installed)
    return shutil.which("ollama.exe", path=os.environ.get("PATH", ""))


def import_gguf(model, path, endpoint):
    exe = ollama_path()
    if not exe:
        raise ValueError("文件已下载并校验。安装 Ollama 后可直接导入。")
    tag = f"classduty2-{model.tag}"
    config = f"FROM ./{path.name}\n"
    if model.tag.startswith("minimind"):
        config += '''TEMPLATE """<|im_start|>system
{{ .System }}<|im_end|>
<|im_start|>user
{{ .Prompt }}<|im_end|>
<|im_start|>assistant
{{ .Response }}<|im_end|>"""
PARAMETER stop "<|im_end|>"
'''
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False, prefix="Modelfile-") as f:
        f.write(config)
    try:
        result = subprocess.run(
            [exe, "create", tag, "-f", f.name], cwd=path.parent,
            env={**os.environ, "OLLAMA_HOST": local_host(endpoint)},
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=240, capture_output=True,
        )
        if result.returncode:
            raise ValueError("导入失败。请确认 Ollama 已启动且支持该模型。已保留下载文件。")
    finally:
        Path(f.name).unlink(missing_ok=True)
    return tag
