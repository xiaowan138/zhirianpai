"""ModelScope download and local import UI."""
import os
import threading

from PySide6.QtCore import QThread, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout,
)

from . import local_models as models
from .touch import enable_touch_scroll


class ModelJob(QThread):
    progress = Signal(int)
    importing = Signal()

    def __init__(self, model, endpoint):
        super().__init__()
        self.model = model
        self.endpoint = endpoint
        self.cancel = threading.Event()
        self.error = ""
        self.tag = ""

    def run(self):
        try:
            path = models.download(self.model, self.cancel, self.progress.emit)
            if self.cancel.is_set():
                raise InterruptedError("已暂停。")
            self.importing.emit()
            self.tag = models.import_gguf(self.model, path, self.endpoint)
        except Exception as exc:
            self.error = str(exc) or "下载未完成，请重试。"


class ModelDialog(QDialog):
    def __init__(self, endpoint, parent):
        super().__init__(parent)
        self.setWindowTitle("本地模型")
        self.setStyleSheet("QDialog { background: #141830; } QProgressBar { background: #424d61; border: none; }"
                           "QProgressBar::chunk { background: #5fa68c; }")
        self.resize(520, 325)
        self.endpoint = endpoint
        self.selected = ""
        self.job = None
        box = QVBoxLayout(self)
        box.setContentsMargins(22, 20, 22, 20)
        box.setSpacing(12)
        box.addWidget(QLabel("魔搭社区 · GGUF 模型"))
        self.choice = QComboBox()
        for model in models.MODELS:
            self.choice.addItem(f"{model.title}   ({model.size / 2**20:.1f} MiB)")
        self.choice.setMinimumHeight(40)
        enable_touch_scroll(self.choice.view())
        box.addWidget(self.choice)
        self.repo = QLabel()
        self.repo.setObjectName("hint")
        self.repo.setWordWrap(True)
        box.addWidget(self.repo)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(7)
        self.bar.setTextVisible(False)
        box.addWidget(self.bar)
        self.message = QLabel()
        self.message.setTextFormat(Qt.PlainText)
        self.message.setWordWrap(True)
        box.addWidget(self.message, 1)
        links = QHBoxLayout()
        for title, action in (("模型主页", self._repo), ("获取 Ollama", self._ollama),
                              ("下载目录", self._folder)):
            button = QPushButton(title)
            button.clicked.connect(action)
            links.addWidget(button)
        box.addLayout(links)
        actions = QHBoxLayout()
        self.close_button = QPushButton("关闭")
        self.close_button.clicked.connect(self.reject)
        self.start_button = QPushButton()
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self._start)
        actions.addStretch()
        actions.addWidget(self.close_button)
        actions.addWidget(self.start_button)
        box.addLayout(actions)
        self.choice.currentIndexChanged.connect(self._refresh)
        self._refresh()

    def _refresh(self):
        self.model = models.MODELS[self.choice.currentIndex()]
        self.repo.setText(self.model.repo)
        self.bar.setRange(0, self.model.size)
        path = models.cache_dir() / self.model.filename
        partial = path.with_suffix(".part")
        if path.is_file():
            self.bar.setValue(self.model.size)
            self.start_button.setText("校验并导入 Ollama")
            self.message.setText("已下载，导入后可在本机使用。")
        else:
            done = partial.stat().st_size if partial.is_file() else 0
            self.bar.setValue(done)
            self.start_button.setText("继续下载" if done else "下载并导入" if models.ollama_path() else "下载模型")
            self.message.setText("下载后将导入本机 Ollama。" if models.ollama_path()
                                 else "未检测到 Ollama。可先下载模型，安装 Ollama 后再导入。")

    def _repo(self):
        QDesktopServices.openUrl(QUrl(f"https://modelscope.cn/models/{self.model.repo}"))

    def _ollama(self):
        QDesktopServices.openUrl(QUrl("https://ollama.com/download/windows"))

    def _folder(self):
        folder = models.cache_dir()
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)

    def _start(self):
        if self.job:
            return
        self.job = ModelJob(self.model, self.endpoint)
        self.choice.setEnabled(False)
        self.start_button.setEnabled(False)
        self.close_button.setText("暂停")
        self.message.setText("正在准备模型文件…")
        self.job.progress.connect(self._progress)
        self.job.importing.connect(self._importing)
        self.job.finished.connect(self._done)
        self.job.start()

    def _progress(self, done):
        self.bar.setValue(done)
        self.message.setText(f"{done / 2**20:.1f} / {self.model.size / 2**20:.1f} MiB")

    def _importing(self):
        self.message.setText("校验通过，正在导入 Ollama…")
        self.close_button.setEnabled(False)

    def _done(self):
        job, self.job = self.job, None
        job.wait()
        job.deleteLater()
        if job.tag:
            self.selected = job.tag
            self.accept()
            return
        self.choice.setEnabled(True)
        self.start_button.setEnabled(True)
        self.close_button.setText("关闭")
        self.close_button.setEnabled(True)
        self._refresh()
        self.message.setText(job.error[:200])

    def reject(self):
        if self.job:
            if self.close_button.isEnabled():
                self.job.cancel.set()
                self.message.setText("正在暂停…")
            return
        super().reject()

    def closeEvent(self, event):
        if self.job:
            event.ignore()
            self.reject()
        else:
            super().closeEvent(event)
