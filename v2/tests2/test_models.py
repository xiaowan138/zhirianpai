"""Offline checks for ModelScope downloads, Ollama import and search."""
import hashlib
import io
import os
import sys
import tempfile
import threading
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QEvent, QEventLoop, QTimer, Qt
from PySide6.QtWidgets import QApplication
from app2 import local_models, web_search
from app2.ai_assistant import Assistant, AssistantDialog, OllamaBackend
from app2.data import Store
from app2.model_dialog import ModelDialog


class Response(io.BytesIO):
    status = 200
    headers = {}

    def geturl(self):
        return "https://modelscope.cn/test"


app = QApplication([])
with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, APPDATA=tmp, LOCALAPPDATA=tmp):
    assert len(local_models.MODELS) == 7
    assert all(len(m.sha256) == 64 and m.url.startswith("https://modelscope.cn/models/")
               for m in local_models.MODELS)
    content = b"GGUF" + b"test" * 200000
    model = replace(local_models.MODELS[1], size=len(content), sha256=hashlib.sha256(content).hexdigest())
    cancel = threading.Event()
    with patch("urllib.request.urlopen", return_value=Response(content)):
        try:
            local_models.download(model, cancel, lambda _: cancel.set())
        except InterruptedError:
            pass
        else:
            raise AssertionError("Pause failed")
    cancel.clear()
    partial = (local_models.cache_dir() / model.filename).with_suffix(".part")
    start = partial.stat().st_size
    reply = Response(content[start:])
    reply.status = 206
    reply.headers = {"Content-Range": f"bytes {start}-{len(content) - 1}/{len(content)}"}
    with patch("urllib.request.urlopen", return_value=reply) as get:
        file = local_models.download(model, cancel, lambda _: None)
        assert get.call_args.args[0].get_header("Range") == f"bytes={start}-"
        assert file.read_bytes() == content and not partial.exists()
    with patch.object(local_models, "ollama_path", return_value="ollama.exe"), \
            patch.object(local_models.subprocess, "run") as create:
        create.return_value.returncode = 0
        tag = local_models.import_gguf(model, file, "")
        assert create.call_args.args[0][1:3] == ["create", tag]
        assert create.call_args.kwargs["env"]["OLLAMA_HOST"] == "http://127.0.0.1:11434"
    file.unlink()
    with patch("urllib.request.urlopen", return_value=Response(b"x" * model.size)):
        try:
            local_models.download(model, cancel, lambda _: None)
        except ValueError:
            assert not file.exists() and not partial.exists()
        else:
            raise AssertionError("Invalid model accepted")
    xml = b"<rss><channel><item><title>page</title><link>https://example.org/</link><description>fact</description></item></channel></rss>"
    with patch("urllib.request.urlopen", return_value=Response(xml)):
        assert web_search.search("test") == [("page", "https://example.org/", "fact")]
    store = Store()
    store.settings.update(ai_provider="ollama", ai_model=tag, ai_enabled=True, ai_search=True)
    dialog = ModelDialog("", None)
    assert dialog.choice.count() == 7
    dialog.deleteLater()
    chat = AssistantDialog(store)
    chat.setAttribute(Qt.WA_DontShowOnScreen)
    chat.show()
    assert chat.search.isVisible() and not chat.search.isChecked()
    with patch.object(web_search, "search", return_value=[("来源", "https://example.org/", "测试资料")]) as search, \
            patch.object(OllamaBackend, "ask", return_value=(True, "本地回答")) as ask:
        chat.search.setChecked(True)
        chat._quick("张三 的值日")
        assert not search.called and not ask.called and "姓名" in chat.lb_speech.text()
        loop = QEventLoop()
        chat.assistant.answered.connect(lambda *_: loop.quit())
        QTimer.singleShot(3000, loop.quit)
        chat._quick("世界地球日")
        loop.exec()
        assert chat.lb_speech.text() == "本地回答"
        assert chat.sources[0].isVisible()
        assert "测试资料" in ask.call_args.args[0][1]["content"]
        search.assert_called_once_with("世界地球日")
        chat.search.setChecked(False)
        chat._quick("今天星期几")
        QTimer.singleShot(3000, loop.quit)
        loop.exec()
        assert search.call_count == 1 and not chat.sources[0].isVisible()
    chat.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
print("模型校验、暂停续传、导入命令、搜索来源和隐私开关通过")
