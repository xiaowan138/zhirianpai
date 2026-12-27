"""Opt-in HTTPS polling for application-level roster changes only."""
import copy
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from PySide6.QtCore import QObject, Signal, QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QInputDialog, QLineEdit, QMessageBox,
                               QPushButton, QVBoxLayout, QLabel)
from .data import app_dir, new_id, members_text, split_members

SITE_MANIFEST = 'https://raw.githubusercontent.com/xiaowan138/zhirianpai/main/website/homepage.json'
DEFAULT_SITE = 'https://github.com/xiaowan138/zhirianpai'


def origin(value):
    value = value.strip().rstrip('/').lower()
    if not re.fullmatch(r'https://(?:[a-z0-9-]+\.)+[a-z0-9-]+(?::[0-9]{1,5})?', value):
        raise ValueError('请输入 HTTPS 域名，不含路径。')
    return value


def protect(data, decrypt=False):
    class Blob(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('ptr', ctypes.c_void_p)]
    src = ctypes.create_string_buffer(data)
    inp, out = Blob(len(data), ctypes.addressof(src)), Blob()
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not fn(ctypes.byref(inp), None, None, None, None, 1, ctypes.byref(out)):
        raise OSError('Windows 无法处理本机配对信息')
    try:
        return ctypes.string_at(out.ptr, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.ptr))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(site, payload):
    req = urllib.request.Request(origin(site) + '/api.php', json.dumps(payload, ensure_ascii=False).encode(),
                                 {'Content-Type': 'application/json'})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=10) as response:
        body = json.loads(response.read(65537))
        if not isinstance(body, dict) or 'error' in body:
            raise ValueError('响应无效')
        return body


def preferences():
    from .theme import SKINS
    keys = dict.fromkeys(('position_locked','click_through','always_on_top','show_date',
        'show_weekday','show_elapsed','show_members','cleaning_paired','float_switch_locked','web_only_switch',
        'anim_enabled','anim_splash','anim_entrance','anim_switch','anim_low_power',
        'remind_native','remind_classisland','remind_skip_weekend'), None)
    keys.update(skin=list(SKINS), cleaning_direction=['forward','reverse'],
                float_scale=[.75,.9,1.,1.1,1.25,1.5], opacity=[n/100 for n in range(30,101)],
                classroom_layout=['single','side','stack','current_next','paired'],
                remind_times='times', remind_silent='quiet')
    return keys


def configure(store, changes):
    allowed = preferences()
    if not isinstance(changes, dict) or not changes or not changes.keys() <= allowed.keys():
        return False
    updates = {}
    for k, v in changes.items():
        choices = allowed[k]
        if choices is None:
            if type(v) is not bool:
                return False
        elif isinstance(choices, str):
            hour = r'(?:[01]\d|2[0-3]):[0-5]\d'
            rule = hour + ('(?:,'+hour+')*' if choices=='times' else '-'+hour)
            if not isinstance(v,str) or len(v)>240 or (v and not re.fullmatch(rule,v)):
                return False
        elif isinstance(v,bool) or v not in choices:
            return False
        if k == 'classroom_layout':
            updates['layout'] = 'single' if v == 'single' else 'dual'
            if v != 'single':
                updates['dual_mode'] = v
        else:
            updates[k] = v
    store.settings.update(updates)
    store.changed.emit()
    store.data_reloaded.emit()
    return True


def snapshot(store, policy):
    groups = []
    for kind in store.visible_kinds:
        for g in store.duty_at(kind):
            groups.append(dict(kind=kind, id=g['id'], name=g['name'][:100],
                               members=g['members'][:1000], temporary=bool(g.get('temporary'))))
    pools = ('classroom', 'cleaning') if store.group_mode == 'separate' else ('shared',)
    roster = {pool: [{key: g[key] for key in ('id','name','members')} for g in store.groups_for(pool)]
              for pool in pools}
    state = dict(groups=groups, scope=store.display_scope, policy=policy, roster=roster)
    state['options'] = {key:store.settings[key] for key in preferences() if key in store.settings}
    state['options']['classroom_layout'] = (store.settings['dual_mode']
        if store.settings['layout']=='dual' else 'single')
    state['rev'] = hashlib.sha256(json.dumps([state, store.state.get('web_receipt', ''),
                                              store.state.get('last_switch')]).encode()).hexdigest()
    return state


def change_roster(store, cmd, snap):
    pool, op, idx = cmd['pool'], cmd['op'], cmd['index']
    if pool not in snap['roster'] or type(idx) is not int:
        return False
    candidate = copy.deepcopy(store.state)
    groups = candidate['q_groups' if pool == 'cleaning' else 'groups']
    if op != 'group_add' and not 0 <= idx < len(groups):
        return False
    if op == 'member_move':
        dst, member = cmd['destination'], cmd['member']
        if type(dst) is not int or not 0 <= dst < len(groups) or dst == idx:
            return False
        src, dest = [split_members(groups[n]['members']) for n in (idx,dst)]
        if type(member) is not int or not 0 <= member < len(src):
            return False
        dest.append(src.pop(member))
        groups[idx]['members'],groups[dst]['members'] = members_text(src),members_text(dest)
    elif op in ('group_add', 'group_edit'):
        name, text = cmd['name'].strip(), cmd['value']
        if not name or len(name)>60 or len(text)>1000 or any(c in name+text for c in '<>'):
            return False
        group = dict(name=name, members=members_text(split_members(text)))
        if op == 'group_add':
            if len(groups) >= 100:
                return False
            groups.append(dict(group, id=new_id('g')))
        else:
            groups[idx].update(group)
    elif op == 'group_delete' and len(groups)>1:
        removed = groups.pop(idx)
        for kind in ('classroom','cleaning') if pool == 'shared' else (pool,):
            candidate.get('temporary',{}).get(kind,{}).pop(removed['id'],None)
    elif op in ('group_up','group_down'):
        target = idx + (-1 if op=='group_up' else 1)
        if not 0 <= target < len(groups):
            return False
        groups.insert(target, groups.pop(idx))
    else:
        return False
    store._fix_current(candidate)
    ok, _ = store.replace_roster(candidate, web_receipt=cmd['id'])
    if ok:
        store.data_reloaded.emit()
    return ok


def verify_pin(config, value):
    check = hashlib.pbkdf2_hmac('sha256', value.encode(), config['salt'].encode(), 600000)
    return hmac.compare_digest(config['hash'], check.hex())


class Portal(QObject):
    finished = Signal(int, str, object)
    status = Signal(str)
    homepage_ready = Signal(str)

    def __init__(self, store, close_admin):
        super().__init__(store)
        self.store = store
        self.close_admin = close_admin
        self.path = Path(app_dir()) / 'connection.dat'
        self.config = {}
        self.pending = False
        self.generation = 0
        self.ack = ''
        self.success = False
        self.pin_after = 0
        self.recovery = ''
        self.message = '未连接 · 名单仅保存在本机'
        if self.path.exists():
            try:
                self.config = json.loads(protect(self.path.read_bytes(), True))
                if self.bound:
                    self.message = '已配对，等待同步'
            except (ValueError, OSError):
                self.message = '无法读取配对信息，请在原 Windows 账户下重新配对'
                self.config = {'policy': 'blocked', 'damaged': True}
        self.finished.connect(self.receive)
        self.homepage_ready.connect(self._open_address)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.sync)
        if self.bound:
            self.timer.start(15000)
            QTimer.singleShot(1000, self.sync)

    @property
    def bound(self):
        return bool(self.config.get('token'))

    @property
    def policy(self):
        return self.config.get('policy', 'local')

    def save(self, config):
        tmp = self.path.with_suffix('.tmp')
        tmp.write_bytes(protect(json.dumps(config).encode()))
        tmp.replace(self.path)
        self.config = config

    def notify(self, text):
        self.message = text
        self.status.emit(text)

    def allow(self, parent):
        if self.policy == 'local':
            return True
        if self.policy == 'blocked':
            QMessageBox.information(parent, '远程管理', '管理界面已关闭。请在官网恢复，或从托盘使用恢复码解绑。')
            return False
        if time.monotonic() < self.pin_after:
            QMessageBox.warning(parent, '管理密码', '请稍后再试。')
            return False
        pin, ok = QInputDialog.getText(parent, '远程管理', '输入网页端设置的管理密码', QLineEdit.Password)
        if ok and self.policy == 'password' and verify_pin(self.config, pin):
            return True
        if ok:
            self.pin_after = time.monotonic() + 3
            QMessageBox.warning(parent, '管理密码', '密码错误，请 3 秒后再试。')
        return False

    def send(self, site, payload):
        self.pending = True
        generation = self.generation
        def worker():
            try:
                result = request(site, payload)
            except urllib.error.HTTPError as exc:
                result = exc.code
            except Exception:
                result = 0
            try:
                self.finished.emit(generation, payload['action'], result)
            except RuntimeError:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def sync(self):
        if self.bound and not self.pending:
            self.send(self.config['site'], dict(action='sync', token=self.config['token'],
                      snapshot=snapshot(self.store, self.policy), ack=self.ack, success=self.success))

    def clear(self):
        self.save({'homepage': self.config.get('homepage','')})
        self.timer.stop()
        self.generation += 1
        self.pending = False
        self.ack = self.recovery = ''
        self.notify('已解除本机配对。请在网页移除设备以清除云端快照。')

    def receive(self, generation, action, result):
        if generation != self.generation:
            return
        self.pending = False
        try:
            if action == 'bind':
                if not isinstance(result, dict) or not re.fullmatch('[0-9a-f]{64}', str(result.get('token'))):
                    self.notify('配对失败，请检查网址和配对码是否有效。')
                    return
                self.save(dict(site=self.binding_site, homepage=self.config.get('homepage',''), token=result['token'], policy='local',
                               recovery=hashlib.sha256(self.recovery.encode()).hexdigest()))
                self.timer.start(15000)
                self.notify('已连接，正在同步')
                box = QMessageBox(QMessageBox.Information, '配对成功',
                    '请另存本机恢复码，断网时可从托盘解绑。此码仅显示一次。\n' + self.recovery)
                box.setTextInteractionFlags(Qt.TextSelectableByMouse)
                self.recovery = ''
                box.exec()
                self.sync()
                return
            if result == 401:
                self.clear()
                return
            if not isinstance(result, dict) or 'command' not in result:
                self.notify('同步失败，保留本机排班和访问策略，稍后自动重试。')
                return
            self.notify('已同步  ' + time.strftime('%H:%M:%S'))
            cmd = result['command']
            if cmd:
                self.ack, self.success = cmd['id'], False
                try:
                    self.success = self.apply(cmd)
                finally:
                    QTimer.singleShot(300, self.sync)
        except (ValueError, OSError, TypeError, KeyError, IndexError, AttributeError):
            self.notify('未能应用，请检查网络、磁盘和本机排班。')

    def apply(self, cmd):
        if not re.fullmatch('[0-9a-f]{64}', cmd['id']):
            return False
        store = self.store
        if cmd['id'] == store.state.get('web_receipt'):
            return store.save()
        snap = snapshot(store, self.policy)
        if cmd['rev'] != snap['rev'] or time.time() > cmd['expires']:
            return False
        op, value = cmd['op'], cmd['value']
        if op in ('group_add','group_edit','group_delete','group_up','group_down','member_move'):
            return change_roster(store, cmd, snap)
        if op == 'preferences':
            if not configure(store, cmd['changes']):
                return False
        elif op == 'policy' and value in ('blocked', 'local', 'password'):
            new = {k: v for k, v in self.config.items() if k not in ('salt','hash')}
            if value == 'password':
                if not re.fullmatch('[0-9a-f]{32}', cmd['salt']) or not re.fullmatch('[0-9a-f]{64}', cmd['hash']):
                    return False
                new.update(salt=cmd['salt'], hash=cmd['hash'])
            self.save(dict(new, policy=value))
            self.close_admin()
        elif op in ('temporary', 'restore') and type(cmd['index']) is int and 0 <= cmd['index'] < len(snap['groups']):
            g = snap['groups'][cmd['index']]
            store.adjust_round(g['kind'], g['id'], value if op=='temporary' else None)
        elif op == 'scope':
            store.set_display_scope(value)
            store.data_reloaded.emit()
        elif op == 'advance' and value in ('both', *store.visible_kinds):
            if not store.advance_from_web(value):
                return False
        else:
            return False
        store.state['web_receipt'] = cmd['id']
        return store.save()

    def recover(self, parent):
        if not self.bound:
            QMessageBox.information(parent, '远程管理', self.message)
            return
        code, ok = QInputDialog.getText(parent, '本机解绑', '请输入配对时保存的本机恢复码', QLineEdit.Password)
        if not ok:
            return
        if not hmac.compare_digest(self.config['recovery'], hashlib.sha256(code.strip().encode()).hexdigest()):
            QMessageBox.warning(parent, '解绑失败', '恢复码不正确。')
            return
        site, token = self.config['site'], self.config['token']
        self.clear()
        def detach():
            try:
                request(site, dict(action='detach',token=token))
            except Exception:
                pass
        threading.Thread(target=detach, daemon=True).start()
        QMessageBox.information(parent, '远程管理', self.message)

    def _open_address(self, url):
        QDesktopServices.openUrl(QUrl(url or self.config.get('site') or DEFAULT_SITE))

    def open_homepage(self):
        if self.config.get('homepage'):
            self._open_address(self.config['homepage'])
            return
        def lookup():
            try:
                with urllib.request.build_opener(NoRedirect).open(SITE_MANIFEST, timeout=4) as r:
                    url = origin(json.loads(r.read(2048))['url'])
            except Exception:
                url = ''
            try:
                self.homepage_ready.emit(url)
            except RuntimeError:
                pass
        threading.Thread(target=lookup, daemon=True).start()

    def show_dialog(self, parent):
        dlg = QDialog(parent)
        dlg.setWindowTitle('官网与远程管理')
        dlg.resize(470, 390)
        layout = QVBoxLayout(dlg)
        def note(text):
            label = QLabel(text)
            label.setWordWrap(True)
            layout.addWidget(label)
            return label
        def button(text, fn):
            btn = QPushButton(text)
            btn.clicked.connect(fn)
            layout.addWidget(btn)
            return btn
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        self.status.connect(note(self.message).setText)
        note('官网地址 · 留空自动获取，失败时打开已配对站点或项目主页')
        site = QLineEdit(self.config.get('site', ''))
        site.setPlaceholderText('https://你的官网域名')
        layout.addWidget(site)
        def open_site():
            try:
                url = origin(site.text()) if site.text().strip() else ''
                self.save(dict(self.config, homepage=url))
                self.open_homepage()
            except (ValueError, OSError) as exc:
                QMessageBox.warning(dlg, '无法打开', str(exc))
        site.setText(self.config.get('homepage', ''))
        button('保存并打开官网', open_site)
        if self.bound:
            note('同步服务器  ' + self.config['site'] + '\n更换同步服务器需解绑后重新配对。')
            button('使用恢复码解绑', lambda: self.recover(dlg))
        else:
            note('登录官网，在设备管理中生成配对码，然后粘贴到这里。')
            code = QLineEdit()
            code.setEchoMode(QLineEdit.Password)
            layout.addWidget(code)
            name = QLineEdit('教室电脑')
            name.setMaxLength(20)
            layout.addWidget(name)
            def bind():
                if self.pending or self.bound:
                    return
                try:
                    address, token = code.text().strip().split('#')
                    address = origin(address)
                    if not re.fullmatch('[0-9a-f]{64}', token) or not name.text().strip():
                        raise ValueError()
                except ValueError:
                    QMessageBox.warning(dlg, '无法连接', '请粘贴完整配对码，并填写设备名称。')
                    return
                if QMessageBox.question(dlg, '确认授权', f'确认信任 {address} ？\n此网站将收到设备名、当前使用的完整小组名单和本轮调整，包括隐藏的姓名。网站账号可编辑或删除小组、换组、调整显示与穿透、动画、提醒、限制管理界面。仅在已获授权时继续。',
                                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                self.binding_site = address
                self.recovery = secrets.token_hex(12)
                self.notify('正在配对…')
                self.send(address, dict(action='bind', token=token, label=name.text().strip()))
            button('连接此设备', bind)
        layout.addStretch()
        button('完成', dlg.accept)
        dlg.exec()
