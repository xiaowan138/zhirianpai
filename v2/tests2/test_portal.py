import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication, QPlainTextEdit, QPushButton
from PySide6.QtCore import QTimer, Qt
from app2.data import Store
from app2.portal import Portal, origin, snapshot, verify_pin
from app2.admin_v1 import AdminWindow

app = QApplication([])
with tempfile.TemporaryDirectory() as work, patch.dict(os.environ, APPDATA=work, LOCALAPPDATA=work):
    store = Store()
    store.settings.update(layout='dual', dual_mode='paired', cleaning_paired=True)
    original = copy.deepcopy(store.groups)
    gid = original[0]['id']
    second = original[1]['id']
    store.adjust_round('classroom', gid, '测试甲\n测试乙')
    store.adjust_round('classroom', second, '测试丙')
    store.adjust_round('cleaning', gid, '测试丁')
    assert store.current_classroom()['members'] == '测试甲、测试乙'
    assert store.current_cleaning()['members'] == '测试丁'
    assert store.dual_groups()[1]['members'] == '测试丙'
    assert Store().duty_at('cleaning')[0]['members'] == '测试丁'
    assert store.groups == original
    assert store.advance('classroom')
    assert 'classroom' not in store.state['temporary']
    assert store.current_cleaning()['members'] == '测试丁'
    store.adjust_round('cleaning', gid, None)
    assert store.current_cleaning()['members'] == original[0]['members']
    store.set_display_scope('cleaning')
    admin = AdminWindow(store)
    admin.setAttribute(Qt.WA_DontShowOnScreen)
    def adjust():
        dlg = app.activeModalWidget()
        dlg.findChild(QPlainTextEdit).setPlainText('测试一、测试二')
        next(btn for btn in dlg.findChildren(QPushButton) if btn.text()=='应用到本轮').click()
    QTimer.singleShot(5, adjust)
    admin.adjust_button.click()
    assert store.current_cleaning()['members'] == '测试一、测试二'
    store.export_to(str(Path(work)/'export.json'))
    assert 'temporary' not in json.loads((Path(work)/'export.json').read_text(encoding='utf8'))
    closed=[]
    p = Portal(store, lambda: closed.append(True))
    assert not p.bound and not p.timer.isActive()
    def cmd(op, value, n):
        return dict(id=str(n)*64, op=op, value=value, expires=time.time()+90, rev=snapshot(store,p.policy)['rev'])
    bad = cmd('advance', 'cleaning', 1)
    store.adjust_round('cleaning',gid,'新成员')
    assert not p.apply(bad)
    store._advance_lock=0
    valid = cmd('advance','cleaning',2)
    assert p.apply(valid)
    current = store.current_cleaning()
    assert p.apply(valid) and current == store.current_cleaning()
    assert not p.apply(cmd('unknown','test',3))
    assert not p.apply(dict(cmd('scope','both',4),expires=0))
    if sys.platform=='win32':
        salt = 'a'*32
        check = hashlib.pbkdf2_hmac('sha256', b'12345678',salt.encode(),600000).hex()
        assert p.apply(dict(cmd('policy','password',5),salt=salt,hash=check))
        assert verify_pin(p.config,'12345678') and not verify_pin(p.config,'incorrect')
        assert Portal(store,lambda:None).policy == 'password'
        assert p.apply(cmd('policy','blocked',6)) and len(closed)==2
        assert p.apply(cmd('policy','local',7)) and p.policy=='local'
    assert origin('https://school.example.org/')=='https://school.example.org'
    for value in ('http://school.example.org','https://example.org/path'):
        try: origin(value)
        except ValueError: pass
        else: raise AssertionError(value)
print('round adjustments and remote management passed')
