"""Stage group assignments by occurrence, so classmates sharing a name stay distinct."""
import copy
from PySide6.QtCore import Qt, QMimeData
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QGridLayout,
    QHBoxLayout, QLabel, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget)
from .data import members_text, split_members
from .touch import enable_touch_scroll


class Bucket(QListWidget):
    def __init__(self, board, title, names):
        super().__init__()
        self.board, self.title = board, title
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setMinimumSize(145, 135)
        self.setStyleSheet("""
            QListWidget {background:#212e3d;color:#f4f7fc;border:1px solid #526477}
            QListWidget::item {padding:7px;min-height:24px}
            QListWidget::item:selected {background:#356496;color:white}""")
        self.addItems(names)
        self.itemClicked.connect(lambda _: board.pick(self))
        # 触屏上下滑动小组列表（Windows 上列表默认只响应滚轮）
        enable_touch_scroll(self, max_flick=1.6, friction=0.82, gain=0.6)

    def startDrag(self, actions):
        if self.currentItem() is None:
            return
        self.board.pick(self)
        drag = QDrag(self)
        data = QMimeData()
        data.setData('application/x-duty-person', b'1')
        drag.setMimeData(data)
        drag.exec(Qt.CopyAction)

    def dragEnterEvent(self, event):
        if event.source() in self.board.buckets and event.mimeData().hasFormat('application/x-duty-person'):
            event.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, event):
        if event.source() in self.board.buckets and event.source() is self.board.source:
            self.board.transfer(self)
            event.acceptProposedAction()

    def names(self):
        return [self.item(i).text() for i in range(self.count())]


class RosterBoard(QDialog):
    def __init__(self, store, target, parent=None):
        super().__init__(parent)
        self.store, self.key = store, store._group_key(target)
        self.original = copy.deepcopy(store.state[self.key])
        self.mode = store.group_mode
        self.buckets, self.source = [], None
        self.setWindowTitle('拖拽分组 · 正式名单')
        self.setStyleSheet('QDialog{background:#192431;color:white} QLabel{color:#eee}')
        self.resize(805, 545)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel('粘贴新姓名，再拖到小组。触屏可点选姓名，选择目标后点「移入」。同名按不同人处理。'))
        row = QHBoxLayout()
        layout.addLayout(row)
        self.entry = QPlainTextEdit()
        self.entry.setMaximumHeight(72)
        self.entry.setPlaceholderText('换行、空格或顿号分隔。已有成员直接在下方移动，无需重复粘贴。')
        row.addWidget(self.entry)
        def button(row, text, fn):
            btn = QPushButton(text)
            btn.setAutoDefault(False)
            btn.setMinimumHeight(40)
            btn.clicked.connect(fn)
            row.addWidget(btn)
        button(row, '加入待分组', self.append)
        grid = QGridLayout()
        host = QWidget()
        host.setLayout(grid)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(host)
        enable_touch_scroll(scroll)
        self.scroll = scroll
        self.dest = QComboBox()
        self.dest.setMinimumContentsLength(8)
        self.dest.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        waiting = store.state.get('bench', {}).get(self.key, [])
        columns = QHBoxLayout()
        layout.addLayout(columns, 1)
        for i, (name, names) in enumerate([('待分组', waiting)] +
                [(g['name'],split_members(g['members'])) for g in self.original]):
            self.dest.addItem(name)
            box = QVBoxLayout()
            title = QLabel()
            title.setTextFormat(Qt.PlainText)
            title.setWordWrap(True)
            box.addWidget(title)
            bucket = Bucket(self, title, names)
            self.buckets.append(bucket)
            box.addWidget(bucket)
            if not i:
                columns.addLayout(box, 1)
            else:
                grid.addLayout(box, (i-1)//2, (i-1)%2)
        columns.addWidget(scroll, 3)
        self.update_counts()
        line = QHBoxLayout()
        layout.addLayout(line)
        line.addWidget(self.dest,1)
        button(line,'移入',lambda: self.transfer(self.buckets[self.dest.currentIndex()]))
        button(line,'移除姓名',lambda: self.transfer(None))
        button(line,'取消', self.reject)
        button(line,'保存分组', self.commit)

    def update_counts(self):
        for i,b in enumerate(self.buckets):
            b.title.setText(f'{self.dest.itemText(i)}  ·  {b.count()} 人')

    def append(self):
        self.buckets[0].addItems(split_members(self.entry.toPlainText()))
        self.entry.clear()
        self.update_counts()

    def pick(self, source):
        self.source = source
        for b in self.buckets:
            if b is not source:
                b.clearSelection()

    def transfer(self, dest):
        src = self.source
        if src is None or src is dest or not src.selectedItems():
            return
        item = src.takeItem(src.currentRow())
        if dest is not None:
            dest.addItem(item)
            dest.scrollToItem(item)
        src.clearSelection()
        self.source = None
        self.update_counts()

    def commit(self):
        if self.store.state[self.key] != self.original or self.mode != self.store.group_mode:
            QMessageBox.warning(self,'未覆盖名单','名单已从其他位置更新，请重新打开分组。')
            return
        self.append()
        candidate = copy.deepcopy(self.store.state)
        for group, bucket in zip(candidate[self.key], self.buckets[1:], strict=True):
            group['members'] = members_text(bucket.names())
        candidate.setdefault('bench',{})[self.key] = self.buckets[0].names()
        ok, message = self.store.replace_roster(candidate, keep_round=True)
        if not ok:
            QMessageBox.warning(self,'未保存',message)
            return
        self.accept()
