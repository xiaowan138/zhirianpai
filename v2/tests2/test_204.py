import os,sys,tempfile,time,copy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from app2.board import RosterBoard
from app2.data import Store
from app2.portal import snapshot,Portal,configure
from app2.float_v1 import FloatWindow
from app2.admin_v1 import AdminWindow
from app2.icons import tray_icon
app=QApplication([])
with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,APPDATA=tmp,LOCALAPPDATA=tmp):
    s=Store();s.set_group_mode('separate');orig=copy.deepcopy(s.groups)
    w=RosterBoard(s,'cleaning');w.entry.setPlainText('甲 甲 乙');w.append()
    w.buckets[0].setCurrentRow(1);w.pick(w.buckets[0]);w.transfer(w.buckets[1]);w.commit()
    assert Store().state['bench']['q_groups']==['甲','乙'] and s.groups==orig
    assert s.cleaning_groups[0]['members'].endswith('甲')
    fw=FloatWindow(s);admin=AdminWindow(s);s.data_reloaded.connect(admin.refresh_all)
    assert not tray_icon().isNull()
    for fixed in [True,False]:
        for clicks in [True,False]:
            assert configure(s,dict(position_locked=fixed,click_through=clicks,skin='paper',opacity=.8))
            assert bool(fw.windowFlags()&Qt.WindowTransparentForInput)==clicks
            assert fw.property('position_locked')==fixed and admin.ck_position.isChecked()==fixed
    assert not configure(s,dict(ai_key='no')) and not configure(s,dict(opacity=3))
    assert not configure(s,dict(remind_times='25:91'))
    s.set_setting('ai_enabled',True);assert not fw.buddy.isHidden()
    p=Portal(s,lambda:None);c=dict(op='member_move',pool='cleaning',index=0,destination=1,member=0,value='',id='2'*64,expires=time.time()+60,rev=snapshot(s,p.policy)['rev'])
    assert p.apply(c) and p.apply(c);assert Store().cleaning_groups[1]['members'].endswith('张三')
    assert s.groups==orig
    if os.environ.get('BOARD_PREVIEW'):
        w=RosterBoard(s,'cleaning',admin);w.setAttribute(Qt.WA_DontShowOnScreen);w.show();app.processEvents();w.grab().save('v2/preview2/board204.png');w.hide()
