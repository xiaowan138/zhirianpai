"""Opt-in HTTPS polling for application-level roster changes only."""
import copy
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import json
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from PySide6.QtCore import QObject, Signal, QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QInputDialog, QLineEdit, QMessageBox,
                               QPushButton, QVBoxLayout, QLabel, QHBoxLayout, QScrollArea, QWidget)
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
        'remind_native','remind_classisland','remind_skip_weekend','float_resize_locked'), None)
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
                               members=g['members'][:1000], temporary=bool(g.get('temporary')),
                               penalty=bool(g.get('penalty'))))
    pools = ('classroom', 'cleaning') if store.group_mode == 'separate' else ('shared',)
    roster = {pool: [{key: g[key] for key in ('id','name','members')} for g in store.groups_for(pool)]
              for pool in pools}
    state = dict(groups=groups, scope=store.display_scope, policy=policy, roster=roster)
    pg = store.penalty_group
    state['penalty_group'] = (dict(name=pg['name'][:100], members=pg['members'][:1000]) if pg else None)
    state['penalty_duty'] = store.penalty_duty_kind()
    state['penalty_undo'] = (store.penalty_undo_label() if store.penalty_undo_available() else '')
    state['options'] = {key:store.settings[key] for key in preferences() if key in store.settings}
    state['options']['classroom_layout'] = (store.settings['dual_mode']
        if store.settings['layout']=='dual' else 'single')
    state['rev'] = hashlib.sha256(json.dumps([state, store.state.get('web_receipt', ''),
                                              store.state.get('last_switch')]).encode()).hexdigest()
    return state


def _penalty_present(store, target, names):
    """判断被罚同学是否已经都在目标名单里（用于远程命令的幂等确认）。"""
    try:
        if target == 'group':
            have = set(store.penalty_group_members())
        else:
            have = set()
            for g in store.duty_at(target):
                have.update(split_members(g.get('members', '')))
        want = store._norm_penalty(names)
        return bool(want) and all(n in have for n in want)
    except Exception:
        return False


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


def official_site() -> str:
    """官方统一站点地址：优先读取随程序发布的 website/homepage.json。

    返回空字符串表示尚未配置官方站点。所有学校共用这一个官方站点，
    不再要求每位老师各自部署网站；本地手动填写的站点仍作为高级选项保留。
    """
    import os
    try:
        from .data import app_dir
        candidates = []
        base = getattr(sys, "_MEIPASS", None)
        if base:
            candidates.append(Path(base) / "website" / "homepage.json")
        here = Path(__file__).resolve().parents[2]
        candidates.append(here / "website" / "homepage.json")
        candidates.append(Path(app_dir()) / "official_site.json")
        for p in candidates:
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                url = str(raw.get("url") or "").strip()
                if url:
                    return origin(url)
            except (OSError, ValueError, TypeError):
                continue
    except Exception:
        pass
    return ""


def bind_url(origin_site: str, request_id: str, secret: str) -> str:
    """桌面端展示给老师扫码/打开的绑定确认链接。"""
    from urllib.parse import urlencode
    return origin(origin_site) + "/?" + urlencode({"bind": request_id, "k": secret})


def qr_pixmap(text: str, size: int = 220):
    """把文本画成二维码位图；未安装二维码库时返回 None（仍显示链接可手动打开）。"""
    try:
        import segno
        from PySide6.QtGui import QImage, QPainter, QColor
        qr = segno.make(text, error="m")
        matrix = [list(row) for row in qr.matrix]
        n = len(matrix)
        margin = 2
        total = n + margin * 2
        scale = max(1, size // total)
        img = QImage(total * scale, total * scale, QImage.Format_RGB32)
        img.fill(QColor("#FFFFFF"))
        painter = QPainter(img)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#111111"))
        for y, row in enumerate(matrix):
            for x, cell in enumerate(row):
                if cell:
                    painter.drawRect((x + margin) * scale, (y + margin) * scale, scale, scale)
        painter.end()
        from PySide6.QtGui import QPixmap
        return QPixmap.fromImage(img)
    except Exception:
        return None


class Portal(QObject):
    finished = Signal(int, str, object)
    status = Signal(str)
    homepage_ready = Signal(str)
    connect_ready = Signal(int, object)
    connect_polled = Signal(int, object)
    connect_changed = Signal()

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
        # 扫码 / 自动匹配绑定状态
        self.connect_id = ''
        self.connect_secret = ''
        self.connect_site = ''
        self.connect_expires = 0.0
        self.connect_status = ''
        self._connect_gen = 0
        self._connect_polling = False
        self.connect_url = ''
        self.connect_timer = QTimer(self)
        self.connect_timer.timeout.connect(self.poll_connect)
        self.connect_ready.connect(self.connect_ready_slot)
        self.connect_polled.connect(self.connect_polled_slot)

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

    # ------------------------------------------------------------ 扫码 / 自动匹配绑定
    def start_connect(self, site: str, label: str):
        """桌面端发起绑定请求：网站生成待确认记录，电脑轮询等待老师确认。"""
        try:
            site = origin(site)
        except ValueError:
            self.notify('官网地址无效，请填写 HTTPS 域名')
            return False
        label = (label or '教室电脑').strip()[:40] or '教室电脑'
        self._connect_gen += 1
        gen = self._connect_gen
        secret = secrets.token_hex(32)
        self.connect_id = ''
        self.connect_secret = secret
        self.connect_site = site
        self.connect_status = 'starting'
        self.notify('正在向官网申请绑定…')
        def worker():
            try:
                result = request(site, dict(action='connect_start', secret=secret, label=label))
            except urllib.error.HTTPError as exc:
                result = exc.code
            except Exception:
                result = 0
            try:
                self.connect_ready.emit(gen, result)
            except RuntimeError:
                pass
        threading.Thread(target=worker, daemon=True).start()
        return True

    def connect_ready_slot(self, gen, result):
        if gen != self._connect_gen:
            return
        if isinstance(result, dict) and result.get('id'):
            self.connect_id = str(result['id'])
            self.connect_expires = float(result.get('expires') or (time.time() + 600))
            self.connect_status = 'pending'
            self.connect_url = bind_url(self.connect_site, self.connect_id, self.connect_secret)
            self.notify('请用手机扫码，或打开官网确认绑定')
            self.connect_timer.start(2000)
            self.connect_changed.emit()
            return
        self.connect_status = 'error'
        self.connect_timer.stop()
        if result == 503:
            self.notify('官网尚未升级到扫码绑定版本，请管理员执行 upgrade-205.sql')
        elif isinstance(result, dict) and result.get('error'):
            self.notify(str(result['error']))
        else:
            self.notify('无法连接官网，请检查网络后重试')
        self.connect_changed.emit()

    def poll_connect(self):
        if not self.connect_id or self.bound:
            self.connect_timer.stop()
            return
        if time.time() > self.connect_expires:
            self.connect_timer.stop()
            self.connect_status = 'expired'
            self.notify('绑定请求已过期，请重新生成')
            self.connect_changed.emit()
            return
        if self._connect_polling:
            return
        self._connect_polling = True
        gen = self._connect_gen
        site, cid, secret = self.connect_site, self.connect_id, self.connect_secret
        def worker():
            try:
                result = request(site, dict(action='connect_poll', id=cid, secret=secret))
            except urllib.error.HTTPError as exc:
                result = exc.code
            except Exception:
                result = 0
            try:
                self.connect_polled.emit(gen, result)
            except RuntimeError:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def connect_polled_slot(self, gen, result):
        self._connect_polling = False
        if gen != self._connect_gen:
            return
        if isinstance(result, dict) and result.get('status') == 'approved' and result.get('token'):
            self.connect_timer.stop()
            self.connect_status = 'approved'
            self.recovery = secrets.token_hex(12)
            self.binding_site = self.connect_site
            self.save(dict(site=self.connect_site, homepage=self.config.get('homepage', ''),
                           token=result['token'], policy='local',
                           recovery=hashlib.sha256(self.recovery.encode()).hexdigest()))
            self.timer.start(15000)
            self.notify('绑定成功，正在同步')
            self.connect_changed.emit()
            box = QMessageBox(QMessageBox.Information, '绑定成功',
                '电脑已连接到官网。请另存本机恢复码，断网时可在托盘解绑。此码仅显示一次。\n' + self.recovery)
            box.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.recovery = ''
            box.exec()
            self.sync()
            return
        if isinstance(result, dict) and result.get('status') == 'pending':
            self.connect_expires = float(result.get('expires') or self.connect_expires)
            return
        if result in (404, 409, 410) or (isinstance(result, dict) and result.get('error')):
            self.connect_timer.stop()
            self.connect_status = 'expired'
            self.notify('绑定请求已失效，请重新生成二维码')
            self.connect_changed.emit()
            return
        # 网络暂时不可用：保持轮询，稍后重试
        self.notify('网络不稳定，正在重试…')

    def cancel_connect(self):
        self._connect_gen += 1
        self.connect_timer.stop()
        cid = self.connect_id
        site = self.connect_site
        self.connect_id = ''
        self.connect_status = ''
        if cid and site and not self.bound:
            def worker():
                try:
                    request(site, dict(action='connect_cancel', id=cid))
                except Exception:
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
        self._connect_gen += 1
        self.connect_id = ''
        self.connect_status = ''
        self.connect_timer.stop()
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
        elif op == 'select' and value in store.visible_kinds:
            gid = cmd.get('gid')
            if not isinstance(gid, str) or not store.select_from_web(value, gid):
                return False
            store.data_reloaded.emit()
        elif op == 'penalty_duty':
            # 远程：把被罚小组切为指定区域值日；对该区域再发一次表示「恢复原小组」（与官网按钮一致）
            kind = value if value in ('classroom', 'cleaning') else ''
            if not kind:
                return False
            try:
                if store.penalty_duty_active(kind):
                    store.revert_penalty_duty(kind)
                else:
                    store.apply_penalty_group_to(kind)
            except ValueError:
                return False
            store.data_reloaded.emit()
        elif op == 'penalty_undo':
            # 远程撤销最近一次被罚相关操作（加入/切值日/编辑/删除/恢复）
            if not store.undo_last_penalty():
                return False
            store.data_reloaded.emit()
        elif op == 'penalty_set_duty':
            # 远程：选好被罚同学后直接切为教室/清洁区值日（无需先新建被罚小组）
            kind = cmd.get('kind') if cmd.get('kind') in ('classroom', 'cleaning') else ''
            if not kind:
                return False
            try:
                store.set_penalty_duty(kind, cmd.get('names'), cmd.get('name'))
            except ValueError:
                return False
            store.data_reloaded.emit()
        elif op == 'penalty_add':
            # 远程把被罚同学加入教室/清洁区本轮值日名单，或加入独立的被罚小组
            target = value if value in ('classroom', 'cleaning', 'group') else ''
            names = cmd.get('names')
            if not target:
                return False
            try:
                _, added = store.add_penalty(target, names)
                if target == 'group' and cmd.get('name'):
                    store.set_penalty_group_name(str(cmd['name']))
            except ValueError:
                return False
            # 名单里已经包含这些同学时也视为成功（幂等），避免端点确认被误判为“未应用”
            if not added and not _penalty_present(store, target, names):
                return False
            store.data_reloaded.emit()
        elif op == 'penalty_set':
            # 整体设置/清空独立的被罚小组名单
            names = cmd.get('names')
            try:
                if not isinstance(names, list):
                    raise ValueError('bad names')
                store.set_penalty_group(names)
                if cmd.get('name'):
                    store.set_penalty_group_name(str(cmd['name']))
            except ValueError:
                return False
            store.data_reloaded.emit()
        else:
            return False
        store.state['web_receipt'] = cmd['id']
        return store.save()

    def auto_bind(self, code: str, label: str = '教室电脑'):
        """安装命令里带的一次性配对码：直接完成绑定，不需要手输。"""
        if self.bound:
            return True
        raw = (code or '').strip()
        if not raw:
            return False
        if '#' in raw:
            try:
                address, token = raw.split('#', 1)
                address = origin(address)
            except ValueError:
                self.notify('安装命令里的绑定码格式不正确')
                return False
        else:
            token = raw
            address = self.config.get('site') or official_site()
            if not address:
                self.notify('未配置官方站点，请在「官网与远程管理」手动填写')
                return False
            address = origin(address)
        if not re.fullmatch('[0-9a-f]{64}', token):
            self.notify('安装命令里的绑定码格式不正确')
            return False
        self.binding_site = address
        self.recovery = secrets.token_hex(12)
        self.notify('正在自动匹配并绑定官网…')
        self.send(address, dict(action='bind', token=token, label=label or '教室电脑'))
        return True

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

    def show_dialog(self, parent, auto_connect: bool = False):
        """官网与远程管理：优先扫码/自动匹配绑定，旧配对码作为备用。"""
        dlg = QDialog(parent)
        dlg.setWindowTitle('官网与远程管理')
        dlg.resize(500, 620)
        layout = QVBoxLayout(dlg)
        layout.setSpacing(8)

        def note(text):
            label = QLabel(text)
            label.setWordWrap(True)
            layout.addWidget(label)
            return label

        def button(text, fn):
            btn = QPushButton(text)
            btn.setMinimumHeight(36)
            btn.clicked.connect(fn)
            layout.addWidget(btn)
            return btn

        dlg.setAttribute(Qt.WA_DeleteOnClose)
        status_label = note(self.message)
        self.status.connect(status_label.setText)

        official = official_site()
        default_site = official or self.config.get('site', '') or ''
        note('官网是官方统一站点，所有学校共用同一个网站，不需要自己部署。'
             + ('当前官方站点：' + official if official else '（官方站点地址尚未配置，可在下方填写你信任的站点地址）'))
        site = QLineEdit(self.config.get('site', '') or default_site)
        site.setPlaceholderText('https://你的官网域名')
        layout.addWidget(site)

        def open_site():
            try:
                url = origin(site.text()) if site.text().strip() else ''
                self.save(dict(self.config, homepage=url))
                self.open_homepage()
            except (ValueError, OSError) as exc:
                QMessageBox.warning(dlg, '无法打开', str(exc))
        button('打开官网（在浏览器里登录或注册）', open_site)

        if self.bound:
            note('已连接官网：' + self.config['site'] + '\n更换官网需先解绑，再重新扫码绑定。')
            button('使用恢复码解绑', lambda: self.recover(dlg))
        else:
            name = QLineEdit('教室电脑')
            name.setMaxLength(20)
            note('教室名称（会显示在官网控制台）：')
            layout.addWidget(name)

            qr_label = QLabel('')
            qr_label.setAlignment(Qt.AlignCenter)
            qr_label.setMinimumHeight(230)
            qr_label.setWordWrap(True)
            layout.addWidget(qr_label)
            link = QLineEdit()
            link.setReadOnly(True)
            link.setPlaceholderText('点击下方「生成绑定二维码」后显示绑定链接')
            layout.addWidget(link)
            state = QLabel('')
            state.setWordWrap(True)
            layout.addWidget(state)

            def make_qr():
                if self.pending or self.bound:
                    return
                address = site.text().strip() or default_site
                if not address:
                    QMessageBox.warning(dlg, '请先填写官网地址', '请填写官方站点地址，或联系管理员获取。')
                    return
                if QMessageBox.question(
                    dlg, '确认授权',
                    f'确认把本机连接到 {address} ？\n连接后该官网账号会收到本机设备名、当前小组名单、'
                    '本轮临时调整和显示/提醒等远程设置，包括悬浮窗隐藏的姓名。仅在已获授权时继续。',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                qr_label.setText('正在向官网申请绑定…')
                link.setText('')
                state.setText('')
                self.start_connect(address, name.text().strip())

            def refresh_qr():
                if self.connect_status != 'pending' or not self.connect_url:
                    if self.connect_status == 'expired':
                        qr_label.setText('绑定请求已过期')
                        link.setText('')
                        state.setText('请重新点击「生成绑定二维码」。')
                    elif self.connect_status == 'error':
                        qr_label.setText('生成失败')
                        state.setText(self.message)
                    return
                pm = qr_pixmap(self.connect_url, 220)
                if pm is not None:
                    qr_label.setPixmap(pm)
                else:
                    qr_label.setText('二维码组件不可用，请复制下面的绑定链接，在手机或电脑浏览器中打开确认。')
                link.setText(self.connect_url)
                state.setText('用手机扫一扫，或在已登录的官网页面打开下方链接，在控制台「电脑正在等待绑定」里点「确认绑定」。'
                              '电脑会自动连接，不需要手动输入配对码。')

            self.connect_changed.connect(refresh_qr)
            button('生成绑定二维码', make_qr)
            button('复制绑定链接', lambda: (QApplication.clipboard().setText(link.text()) if link.text() else None))

            note('备用方式：已安装的旧版网页也可以在设备管理中生成一次性配对码，粘贴到这里连接。')
            code = QLineEdit()
            code.setEchoMode(QLineEdit.Password)
            code.setPlaceholderText('旧版配对码（https://域名#令牌），可不填')
            layout.addWidget(code)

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
                if QMessageBox.question(
                    dlg, '确认授权',
                    f'确认信任 {address} ？\n此网站将收到设备名、当前使用的完整小组名单和本轮调整，包括隐藏的姓名。'
                    '网站账号可编辑或删除小组、换组、调整显示与穿透、动画、提醒、限制管理界面。仅在已获授权时继续。',
                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
                    return
                self.binding_site = address
                self.recovery = secrets.token_hex(12)
                self.notify('正在配对…')
                self.send(address, dict(action='bind', token=token, label=name.text().strip()))
            button('用旧版配对码连接', bind)
        layout.addStretch()
        button('完成', dlg.accept)

        def cleanup(*_args):
            try:
                self.status.disconnect(status_label.setText)
            except (TypeError, RuntimeError):
                pass
            if not self.bound:
                try:
                    self.connect_changed.disconnect(refresh_qr)
                except (TypeError, RuntimeError):
                    pass
                self.cancel_connect()
        dlg.finished.connect(cleanup)
        if auto_connect and not self.bound:
            QTimer.singleShot(50, make_qr)
        dlg.exec()
