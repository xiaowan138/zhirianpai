import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from app2.admin_v1 import AdminWindow
from app2.data import Store
from app2.float_v1 import FloatWindow
from app2.quickconfig import CONF_KIND, import_conf

app = QApplication([])
with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, APPDATA=tmp, LOCALAPPDATA=tmp):
    store = Store()
    store.settings['anim_enabled'] = False
    admin, fw = AdminWindow(store), FloatWindow(store)
    for window in (admin, fw):
        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
    admin.tabs.setCurrentIndex(5)
    for width in (640, 760):
        admin.resize(width, 510)
        for i in range(6):
            admin.section.button(i).click()
            app.processEvents()
            assert admin.settings_stack.currentIndex() == i
            assert not admin.settings_stack.currentWidget().horizontalScrollBar().maximum(), (width, i)
    admin.ck_mirrors.setChecked(False)
    admin.section.button(2).click()
    pixels = set()
    for key, button in admin.skin_buttons.items():
        button.click()
        app.processEvents()
        assert button.height() >= 89 and store.settings['skin'] == key
        image = fw.grab().toImage()
        pixels.add(hashlib.sha256(image.constBits()).digest())
    assert len(pixels) == len(admin.skin_buttons) == 13
    saved = Store()
    saved.load()
    assert saved.settings['skin'] == key and not saved.settings['update_mirrors']
    path = Path(tmp) / 'sample.json'
    path.write_text(json.dumps(dict(saved.state, settings={'update_mirrors': True, 'update_auto': True})))
    assert saved.import_from(str(path))[0]
    assert not saved.settings['update_mirrors'] and not saved.settings['update_auto']
    for bad in ({'groups': [{'name': 1}]}, {'settings': {'skin': 'none'}}):
        path.write_text(json.dumps(dict(bad, kind=CONF_KIND)))
        assert not import_conf(saved, str(path))[0]
    group = saved.state['groups'][0]
    saved.state['q_groups'] = [group.copy()]
    saved.edit_group(group['id'], 'Test', '', 'cleaning')
    assert group['name'] != 'Test' and saved.state['q_groups'][0]['name'] == 'Test'
    path.write_text('{"groups":[null]}')
    saved.path = str(path)
    saved.load()
    assert saved.load_error and not saved.save() and path.read_text() == '{"groups":[null]}'
    admin.hide()
    fw.hide()
