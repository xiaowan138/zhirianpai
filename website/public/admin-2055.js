/* 值日安排 · 站长后台前端（无框架、无外部依赖） */
(() => {
  'use strict';

  const API_URL = 'admin.php';
  const SVG_NS = 'http://www.w3.org/2000/svg';

  const ICONS = Object.freeze({
    plus: ['M10 4v12M4 10h12'],
    refresh: ['M16 7.5A6.5 6.5 0 1 0 16.4 12', 'M16 3.5v4.2h-4.2'],
    download: ['M10 3.5v9', 'M6.3 9.2 10 12.9l3.7-3.7', 'M4 15.8h12'],
    upload: ['M10 13V4.2', 'M6.3 7.9 10 4.2l3.7 3.7', 'M4 15.8h12'],
    restore: ['M4.2 9.8A5.8 5.8 0 1 1 6 14.2', 'M4 4.7v4.8h4.8'],
    trash: ['M4.5 6.2h11', 'M8 3.8h4l.6 2.4H7.4z', 'M6.2 6.2l.7 9.6h6.2l.7-9.6', 'M8.6 9v4M11.4 9v4'],
    shield: ['M10 2.8 16 5.2v4.3c0 3.8-2.4 6.4-6 7.7-3.6-1.3-6-3.9-6-7.7V5.2z', 'M7.4 10.1l1.8 1.8 3.4-3.7'],
    check: ['M4.8 10.4l3.2 3.2 7.2-7.4'],
    alert: ['M10 3.3 17.2 15.8H2.8z', 'M10 8v3.6M10 13.8v.2'],
    info: ['M10 2.8a7.2 7.2 0 1 0 0 14.4 7.2 7.2 0 0 0 0-14.4z', 'M10 9v4.2M10 6.4v.1'],
    x: ['M5 5l10 10M15 5 5 15'],
    lock: ['M6 9V7a4 4 0 0 1 8 0v2', 'M4.5 9h11v7.2h-11z', 'M10 12v1.8'],
    clock: ['M10 2.8a7.2 7.2 0 1 0 0 14.4 7.2 7.2 0 0 0 0-14.4z', 'M10 6.2v4.2l2.8 1.6'],
    archive: ['M3.5 5.2h13v3.2h-13z', 'M5 8.4v6.8h10V8.4', 'M7.5 11.3h5'],
    package: ['M3.5 6.7 10 3.3l6.5 3.4v6.6L10 16.7l-6.5-3.4z', 'M3.7 6.8 10 10.2l6.3-3.4', 'M10 10.2v6.4'],
    file: ['M5 2.8h6l4 4v10.4H5z', 'M11 2.8v4.2h4'],
    arrowRight: ['M4 10h12', 'M11.5 5.5 16 10l-4.5 4.5']
  });

  const KIND_LABELS = Object.freeze({
    manual: '手动备份',
    'auto-pre-update': '更新前自动',
    'auto-pre-restore': '恢复前自动'
  });
  const KIND_CLASSES = Object.freeze({
    manual: 'badge-accent',
    'auto-pre-update': 'badge-warn',
    'auto-pre-restore': 'badge-ok'
  });
  const VIEW_IDS = Object.freeze({
    loading: 'viewLoading',
    login: 'viewLogin',
    forbidden: 'viewForbidden',
    error: 'viewError',
    admin: 'viewAdmin'
  });

  const byId = (id) => document.getElementById(id);
  const dom = {
    accountAvatar: byId('accountAvatar'),
    accountRole: byId('accountRole'),
    accountName: byId('accountName'),

    messageBanner: byId('messageBanner'),
    bannerIcon: byId('bannerIcon'),
    bannerTitle: byId('bannerTitle'),
    bannerDetail: byId('bannerDetail'),
    bannerClose: byId('bannerClose'),

    viewLoading: byId('viewLoading'),
    viewLogin: byId('viewLogin'),
    viewForbidden: byId('viewForbidden'),
    viewError: byId('viewError'),
    viewAdmin: byId('viewAdmin'),
    viewErrorMessage: byId('viewErrorMessage'),
    viewErrorRetry: byId('viewErrorRetry'),
    forbiddenUid: byId('forbiddenUid'),
    forbiddenEmail: byId('forbiddenEmail'),
    forbiddenRetry: byId('forbiddenRetry'),

    statVersionCard: byId('statVersionCard'),
    statVersion: byId('statVersion'),
    statVersionNote: byId('statVersionNote'),
    statReleaseCard: byId('statReleaseCard'),
    statReleased: byId('statReleased'),
    statReleaseNote: byId('statReleaseNote'),
    statPhpCard: byId('statPhpCard'),
    statPhp: byId('statPhp'),
    statZipCard: byId('statZipCard'),
    statZip: byId('statZip'),
    statSodiumCard: byId('statSodiumCard'),
    statSodium: byId('statSodium'),
    statStorageCard: byId('statStorageCard'),
    statStorage: byId('statStorage'),

    refreshBackups: byId('refreshBackups'),
    createBackup: byId('createBackup'),
    storageWarning: byId('storageWarning'),
    restoreResult: byId('restoreResult'),
    restoreResultSummary: byId('restoreResultSummary'),
    restoreResultSnapshot: byId('restoreResultSnapshot'),
    restoreResultNote: byId('restoreResultNote'),
    restoreResultClose: byId('restoreResultClose'),
    backupsBody: byId('backupsBody'),

    refreshUpdates: byId('refreshUpdates'),
    updateCurrentVersion: byId('updateCurrentVersion'),
    updateExtWarning: byId('updateExtWarning'),
    updateExtWarningText: byId('updateExtWarningText'),
    updateMaxSize: byId('updateMaxSize'),
    updateFileInput: byId('updateFileInput'),
    updateDropzone: byId('updateDropzone'),
    selectedFile: byId('selectedFile'),
    selectedFileName: byId('selectedFileName'),
    selectedFileSize: byId('selectedFileSize'),
    clearFile: byId('clearFile'),
    fileError: byId('fileError'),
    uploadUpdate: byId('uploadUpdate'),
    uploadStatus: byId('uploadStatus'),
    uploadStatusText: byId('uploadStatusText'),
    uploadPercent: byId('uploadPercent'),
    uploadProgress: byId('uploadProgress'),
    uploadProgressBar: byId('uploadProgressBar'),
    uploadError: byId('uploadError'),
    pendingCount: byId('pendingCount'),
    pendingList: byId('pendingList'),
    historyBody: byId('historyBody'),

    restoreDialog: byId('restoreDialog'),
    restoreBackupName: byId('restoreBackupName'),
    restoreBackupVersion: byId('restoreBackupVersion'),
    restoreBackupCreated: byId('restoreBackupCreated'),
    restoreModalError: byId('restoreModalError'),
    restoreConfirmCheck: byId('restoreConfirmCheck'),
    restoreConfirmBtn: byId('restoreConfirmBtn'),

    deleteDialog: byId('deleteDialog'),
    deleteBackupName: byId('deleteBackupName'),
    deleteBackupMeta: byId('deleteBackupMeta'),
    deleteModalError: byId('deleteModalError'),
    deleteConfirmBtn: byId('deleteConfirmBtn'),

    discardDialog: byId('discardDialog'),
    discardPackageName: byId('discardPackageName'),
    discardPackageMeta: byId('discardPackageMeta'),
    discardModalError: byId('discardModalError'),
    discardConfirmBtn: byId('discardConfirmBtn'),

    applyDialog: byId('applyDialog'),
    applyCurrentVersion: byId('applyCurrentVersion'),
    applyNewVersion: byId('applyNewVersion'),
    applyPackageName: byId('applyPackageName'),
    applyNotes: byId('applyNotes'),
    applyModalError: byId('applyModalError'),
    applyConfirmCheck: byId('applyConfirmCheck'),
    applyConfirmBtn: byId('applyConfirmBtn')
  };

  const state = {
    view: 'loading',
    admin: false,
    session: null,
    csrf: '',
    currentVersion: '',

    backups: [],
    backupsLoading: true,
    backupsLoaded: false,
    backupsLoadedOnce: false,
    backupsError: '',
    storageWritable: null,

    pending: [],
    history: [],
    updatesLoading: true,
    updatesLoaded: false,
    updatesError: '',

    selectedFile: null,
    fileError: '',
    uploadError: '',
    uploading: false,
    uploadProgress: 0,
    uploadIndeterminate: false,
    uploadStatusText: '正在上传并校验签名与文件哈希…',
    uploadSeq: 0,
    uploadXhr: null,

    creatingBackup: false,
    downloading: new Set(),
    restoreBusy: false,
    deleteBusy: false,
    discardBusy: false,
    applyBusy: false,

    restoreTarget: null,
    deleteTarget: null,
    discardTarget: null,
    applyTarget: null,

    reqSession: 0,
    reqBackups: 0,
    reqUpdates: 0
  };

  let modalTrigger = null;
  let modalFallbackId = '';
  let pendingTitleSeq = 0;
  let lastFocusedAfterRestoreClose = null;

  /* ---------------------------------------------------------------------
     基础工具
     --------------------------------------------------------------------- */
  class ApiError extends Error {
    constructor(message, data = null, status = 0) {
      super(message);
      this.name = 'ApiError';
      this.data = data;
      this.status = status;
    }
  }

  function isObject(value) {
    return value !== null && typeof value === 'object' && !Array.isArray(value);
  }

  function svgIcon(name, size = 16) {
    const paths = ICONS[name] || ICONS.info;
    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('class', 'icon');
    svg.setAttribute('viewBox', '0 0 20 20');
    svg.setAttribute('width', String(size));
    svg.setAttribute('height', String(size));
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    for (const d of paths) {
      const path = document.createElementNS(SVG_NS, 'path');
      path.setAttribute('d', d);
      path.setAttribute('fill', 'none');
      path.setAttribute('stroke', 'currentColor');
      path.setAttribute('stroke-width', '1.6');
      path.setAttribute('stroke-linecap', 'round');
      path.setAttribute('stroke-linejoin', 'round');
      svg.appendChild(path);
    }
    return svg;
  }

  function appendAll(parent, ...children) {
    for (const child of children.flat(Infinity)) {
      if (child === null || child === undefined || child === false) continue;
      parent.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
  }

  function make(tag, options, ...children) {
    const el = document.createElement(tag);
    const opts = options || {};
    for (const [key, value] of Object.entries(opts)) {
      if (key === 'text' || value === undefined || value === null || value === false) continue;
      if (key === 'class') {
        el.className = String(value);
      } else if (key === 'dataset') {
        if (isObject(value)) {
          for (const [dataKey, dataValue] of Object.entries(value)) {
            if (dataValue !== undefined && dataValue !== null) el.dataset[dataKey] = String(dataValue);
          }
        }
      } else if (key === 'onClick') {
        if (typeof value === 'function') el.addEventListener('click', value);
      } else if (key === 'disabled' || key === 'hidden' || key === 'checked') {
        el[key] = Boolean(value);
      } else if (key === 'value') {
        el.value = value;
      } else {
        el.setAttribute(key, value === true ? '' : String(value));
      }
    }
    if (Object.prototype.hasOwnProperty.call(opts, 'text') && opts.text !== undefined && opts.text !== null && opts.text !== false) {
      el.textContent = String(opts.text);
    }
    appendAll(el, children);
    return el;
  }

  function fillButton(btn, { label, icon = '', busy = false }) {
    if (!btn) return;
    btn.replaceChildren();
    if (busy) {
      btn.append(make('span', { class: 'spinner', 'aria-hidden': 'true' }));
      btn.setAttribute('aria-busy', 'true');
    } else {
      btn.removeAttribute('aria-busy');
      if (icon) btn.append(svgIcon(icon, 14));
    }
    btn.append(document.createTextNode(String(label)));
  }

  function actionButton({ label, icon = '', variant = 'btn-secondary', size = 'btn-xs', busy = false, busyLabel = '', disabled = false, title = '', onClick = null }) {
    const btn = make('button', {
      type: 'button',
      class: `btn ${variant} ${size}`,
      title,
      disabled
    });
    fillButton(btn, { label: busy && busyLabel ? busyLabel : label, icon, busy });
    if (typeof onClick === 'function') btn.addEventListener('click', onClick);
    return btn;
  }

  function textValue(value, fallback = '—') {
    if (value === null || value === undefined) return fallback;
    const text = String(value);
    return text.trim() === '' ? fallback : text;
  }

  function formatCount(value) {
    if (Array.isArray(value)) return value.length.toLocaleString('zh-CN');
    if (typeof value === 'number' && Number.isFinite(value)) return value.toLocaleString('zh-CN');
    if (typeof value === 'string' && value.trim() !== '' && Number.isFinite(Number(value))) {
      return Number(value).toLocaleString('zh-CN');
    }
    return '—';
  }

  function trimFixed(value, digits) {
    let text = value.toFixed(digits);
    if (text.includes('.')) text = text.replace(/0+$/, '').replace(/\.$/, '');
    return text;
  }

  function formatBytes(value) {
    if (value === null || value === undefined || value === '') return '—';
    const bytes = Number(value);
    if (!Number.isFinite(bytes) || bytes < 0) return '—';
    if (bytes < 1024) return `${Math.round(bytes)} B`;
    const units = ['KB', 'MB', 'GB', 'TB'];
    let number = bytes / 1024;
    let unitIndex = 0;
    while (number >= 1024 && unitIndex < units.length - 1) {
      number /= 1024;
      unitIndex += 1;
    }
    const digits = number >= 100 ? 0 : number >= 10 ? 1 : 2;
    return `${trimFixed(number, digits)} ${units[unitIndex]}`;
  }

  function parseDateValue(value) {
    if (value === null || value === undefined || value === '') return null;
    if (typeof value === 'number' && Number.isFinite(value)) {
      const date = new Date(value < 1e12 ? value * 1000 : value);
      return Number.isNaN(date.getTime()) ? null : date;
    }
    const text = String(value).trim();
    if (!text) return null;
    if (/^\d{10,13}$/.test(text)) {
      let milliseconds = Number(text);
      if (text.length === 10) milliseconds *= 1000;
      const date = new Date(milliseconds);
      return Number.isNaN(date.getTime()) ? null : date;
    }
    let date = new Date(text);
    if (Number.isNaN(date.getTime())) date = new Date(text.replace(' ', 'T'));
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function intlDate(date, withTime) {
    const options = withTime
      ? { year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }
      : { year: 'numeric', month: '2-digit', day: '2-digit' };
    const parts = {};
    for (const part of new Intl.DateTimeFormat('zh-CN', options).formatToParts(date)) {
      if (part.type !== 'literal') parts[part.type] = part.value;
    }
    const dayPart = `${parts.year}-${parts.month}-${parts.day}`;
    if (!withTime) return dayPart;
    return `${dayPart} ${parts.hour}:${parts.minute}`;
  }

  function formatDate(value) {
    if (value === null || value === undefined || value === '') return '—';
    const text = String(value).trim();
    if (!text) return '—';
    const yearFirst = /^(\d{4}-\d{2}-\d{2})/.exec(text);
    if (yearFirst) return yearFirst[1];
    const date = parseDateValue(value);
    if (date) return intlDate(date, false);
    return text;
  }

  function formatDateTime(value) {
    if (value === null || value === undefined || value === '') return '—';
    const text = String(value).trim();
    if (!text) return '—';
    const local = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2})/.exec(text);
    if (local) return `${local[1]} ${local[2]}:${local[3]}`;
    if (/^\d{4}-\d{2}-\d{2}$/.test(text)) return text;
    const date = parseDateValue(value);
    if (date) return intlDate(date, true);
    return text;
  }

  function parseTimeForSort(value) {
    const date = parseDateValue(value);
    return date ? date.getTime() : 0;
  }

  function compareVersions(a, b) {
    const leftText = String(a ?? '').trim();
    const rightText = String(b ?? '').trim();
    if (!leftText && !rightText) return 0;
    if (!leftText) return -1;
    if (!rightText) return 1;
    const left = leftText.replace(/^v/i, '').match(/\d+|[A-Za-z]+/g) || [leftText];
    const right = rightText.replace(/^v/i, '').match(/\d+|[A-Za-z]+/g) || [rightText];
    const max = Math.max(left.length, right.length);
    for (let index = 0; index < max; index += 1) {
      if (index >= left.length || index >= right.length) {
        const longer = index < left.length ? left : right;
        const remainder = longer.slice(index);
        const prerelease = remainder.every((token) => !/^\d+$/.test(token));
        const sign = index < left.length ? 1 : -1;
        return prerelease ? -sign : sign;
      }
      const leftToken = left[index];
      const rightToken = right[index];
      const leftNumeric = /^\d+$/.test(leftToken);
      const rightNumeric = /^\d+$/.test(rightToken);
      if (leftNumeric && rightNumeric) {
        const diff = Number(leftToken) - Number(rightToken);
        if (diff !== 0) return diff > 0 ? 1 : -1;
      } else if (!leftNumeric && !rightNumeric) {
        const diff = leftToken.toLowerCase().localeCompare(rightToken.toLowerCase());
        if (diff !== 0) return diff > 0 ? 1 : -1;
      } else {
        return leftNumeric ? 1 : -1;
      }
    }
    return 0;
  }

  function isHigherThanCurrent(version) {
    if (!version || !state.currentVersion) return false;
    return compareVersions(version, state.currentVersion) > 0;
  }

  function getTableCount(tables) {
    if (Array.isArray(tables)) return tables.length;
    if (typeof tables === 'number' && Number.isFinite(tables)) return tables;
    if (typeof tables === 'string' && /^\d+$/.test(tables.trim())) return Number(tables.trim());
    return null;
  }

  function getMaxUploadMb() {
    const raw = state.session && state.session.max_upload_mb;
    const value = Number(raw);
    return Number.isFinite(value) && value > 0 ? value : 20;
  }

  function formatMb(value) {
    return `${trimFixed(value, value % 1 === 0 ? 0 : 2)} MB`;
  }

  function initialOf(value) {
    const text = String(value || '').trim();
    if (!text) return '·';
    return Array.from(text)[0].toUpperCase();
  }

  function setAlert(el, message) {
    if (!el) return;
    el.replaceChildren();
    if (message) {
      el.textContent = String(message);
      el.hidden = false;
    } else {
      el.textContent = '';
      el.hidden = true;
    }
  }

  function clearAlert(el) {
    if (!el) return;
    el.replaceChildren();
    el.textContent = '';
    el.hidden = true;
  }

  /* ---------------------------------------------------------------------
     请求、会话与错误处理
     --------------------------------------------------------------------- */
  async function requestJson(payload, { includeCsrf = true, requireOk = true } = {}) {
    const headers = { 'Content-Type': 'application/json', 'Accept': 'application/json' };
    if (includeCsrf && state.csrf) headers['X-CSRF-Token'] = state.csrf;
    let response;
    try {
      response = await fetch(API_URL, {
        method: 'POST',
        credentials: 'same-origin',
        cache: 'no-store',
        headers,
        body: JSON.stringify(payload)
      });
    } catch (_error) {
      throw new ApiError('无法连接服务器，请检查网络后重试。');
    }
    let text = '';
    try {
      text = await response.text();
    } catch (_error) {
      throw new ApiError('读取服务器响应失败，请稍后重试。', null, response.status);
    }
    let data = null;
    let parsed = true;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (_error) {
        parsed = false;
      }
    } else {
      parsed = false;
    }
    if (!response.ok) {
      const message = isObject(data) && typeof data.error === 'string' && data.error.trim()
        ? data.error
        : `请求失败（HTTP ${response.status}）。`;
      throw new ApiError(message, isObject(data) ? data : null, response.status);
    }
    if (!parsed || !isObject(data)) {
      throw new ApiError('服务器返回了无法识别的响应。', null, response.status);
    }
    if (requireOk && data.ok !== true) {
      const message = typeof data.error === 'string' && data.error.trim()
        ? data.error
        : '操作未成功，请稍后重试。';
      throw new ApiError(message, data, response.status);
    }
    return data;
  }

  function isAuthError(error) {
    if (!error || typeof error !== 'object') return false;
    if (error.status === 401 || error.status === 403) return true;
    return isObject(error.data) && (error.data.login_required === true || error.data.not_admin === true);
  }

  /* ---------------------------------------------------------------------
     消息横幅、账号与视图
     --------------------------------------------------------------------- */
  function hideMessage() {
    dom.messageBanner.hidden = true;
    dom.messageBanner.className = 'banner';
    dom.bannerTitle.textContent = '';
    dom.bannerDetail.textContent = '';
    dom.bannerDetail.hidden = true;
    dom.bannerIcon.replaceChildren();
  }

  function showMessage(type, title, detail = '') {
    const safeType = type === 'success' || type === 'error' || type === 'info' ? type : 'info';
    dom.messageBanner.className = `banner banner-${safeType}`;
    dom.messageBanner.setAttribute('aria-live', safeType === 'error' ? 'assertive' : 'polite');
    dom.bannerIcon.replaceChildren(svgIcon(safeType === 'success' ? 'check' : safeType === 'error' ? 'alert' : 'info', 18));
    dom.bannerTitle.textContent = String(title || '');
    dom.bannerDetail.textContent = detail === null || detail === undefined ? '' : String(detail);
    dom.bannerDetail.hidden = !dom.bannerDetail.textContent;
    dom.messageBanner.hidden = false;
  }

  function setAccount(role, name, avatar) {
    dom.accountRole.textContent = role;
    dom.accountName.textContent = name;
    dom.accountName.title = name;
    dom.accountAvatar.textContent = avatar;
  }

  function setAccountLoading() {
    setAccount('正在验证', '请稍候…', '…');
  }

  function setAccountLogin() {
    setAccount('尚未登录', '未登录', '未');
  }

  function setAccountAdmin(session) {
    const nickname = textValue(session.nickname, '');
    const email = textValue(session.email, '');
    const uid = session.uid === null || session.uid === undefined || session.uid === '' ? '' : String(session.uid);
    let name = '管理员';
    if (nickname && email) name = `${nickname}（${email}）`;
    else if (email) name = email;
    else if (nickname) name = nickname;
    else if (uid) name = `UID ${uid}`;
    setAccount('当前管理员', name, initialOf(nickname || email || uid || '管'));
  }

  function setAccountForbidden(email, uid) {
    const safeEmail = textValue(email, '');
    const safeUid = uid === null || uid === undefined || uid === '' ? '' : String(uid);
    const name = safeEmail || (safeUid ? `UID ${safeUid}` : '当前账号');
    setAccount('当前账号', name, initialOf(safeEmail || safeUid || '用'));
  }

  function populateForbidden(uid, email) {
    dom.forbiddenUid.textContent = uid === null || uid === undefined || uid === '' ? '—' : String(uid);
    dom.forbiddenEmail.textContent = email === null || email === undefined || email === '' ? '—' : String(email);
  }

  function showView(view) {
    const requested = VIEW_IDS[view] ? view : 'error';
    for (const [name, id] of Object.entries(VIEW_IDS)) {
      const el = byId(id);
      if (el) el.hidden = name !== requested;
    }
    state.view = requested;
    document.body.dataset.view = requested;
  }

  /* ---------------------------------------------------------------------
     清理后台状态
     --------------------------------------------------------------------- */
  function closeAllModals({ restoreFocus = false } = {}) {
    let returnTarget = null;
    for (const dialog of [dom.restoreDialog, dom.deleteDialog, dom.discardDialog, dom.applyDialog]) {
      if (dialog && dialog.open) dialog.close();
    }
    if (restoreFocus && modalTrigger && modalTrigger.isConnected) returnTarget = modalTrigger;
    modalTrigger = null;
    modalFallbackId = '';
    if (returnTarget) returnTarget.focus({ preventScroll: false });
  }

  function resetOverviewDom() {
    const cards = [dom.statVersionCard, dom.statReleaseCard, dom.statPhpCard, dom.statZipCard, dom.statSodiumCard, dom.statStorageCard];
    for (const card of cards) if (card) card.dataset.status = 'neutral';
    dom.statVersion.textContent = '—';
    dom.statVersionNote.textContent = '';
    dom.statReleased.textContent = '—';
    dom.statReleaseNote.textContent = '';
    dom.statPhp.textContent = '—';
    dom.statZip.textContent = '—';
    dom.statSodium.textContent = '—';
    dom.statStorage.textContent = '检查中…';
  }

  function clearAdminData() {
    state.reqSession += 1;
    state.reqBackups += 1;
    state.reqUpdates += 1;
    state.uploadSeq += 1;
    const activeXhr = state.uploadXhr;
    state.uploadXhr = null;
    if (activeXhr) {
      try { activeXhr.abort(); } catch (_error) { /* 忽略取消上传异常 */ }
    }
    closeAllModals({ restoreFocus: false });

    state.admin = false;
    state.session = null;
    state.csrf = '';
    state.currentVersion = '';

    state.backups = [];
    state.backupsLoading = true;
    state.backupsLoaded = false;
    state.backupsLoadedOnce = false;
    state.backupsError = '';
    state.storageWritable = null;

    state.pending = [];
    state.history = [];
    state.updatesLoading = true;
    state.updatesLoaded = false;
    state.updatesError = '';

    state.selectedFile = null;
    state.fileError = '';
    state.uploadError = '';
    state.uploading = false;
    state.uploadProgress = 0;
    state.uploadIndeterminate = false;
    state.uploadStatusText = '正在上传并校验签名与文件哈希…';

    state.creatingBackup = false;
    state.downloading.clear();
    state.restoreBusy = false;
    state.deleteBusy = false;
    state.discardBusy = false;
    state.applyBusy = false;
    state.restoreTarget = null;
    state.deleteTarget = null;
    state.discardTarget = null;
    state.applyTarget = null;

    dom.backupsBody.replaceChildren();
    dom.pendingList.replaceChildren();
    dom.historyBody.replaceChildren();
    const backupsTable = dom.backupsBody.closest('table');
    const historyTable = dom.historyBody.closest('table');
    if (backupsTable) backupsTable.removeAttribute('aria-busy');
    if (historyTable) historyTable.removeAttribute('aria-busy');

    dom.storageWarning.hidden = true;
    dom.restoreResult.hidden = true;
    dom.restoreResultSummary.textContent = '';
    dom.restoreResultSnapshot.textContent = '';
    dom.restoreResultNote.textContent = '';
    dom.restoreResultNote.hidden = true;

    dom.updateFileInput.value = '';
    dom.updateDropzone.classList.remove('is-dragover');
    dom.selectedFile.hidden = true;
    dom.selectedFileName.textContent = '';
    dom.selectedFileSize.textContent = '';
    dom.fileError.hidden = true;
    dom.fileError.textContent = '';
    dom.uploadError.hidden = true;
    dom.uploadError.textContent = '';
    dom.uploadStatus.hidden = true;
    dom.uploadStatusText.textContent = '正在上传并校验签名与文件哈希…';
    dom.uploadPercent.textContent = '';
    dom.uploadProgressBar.classList.remove('is-indeterminate');
    dom.uploadProgressBar.style.width = '0';
    dom.uploadProgress.setAttribute('aria-valuenow', '0');
    dom.updateExtWarning.hidden = true;
    dom.updateExtWarningText.textContent = '';

    dom.restoreModalError.replaceChildren();
    dom.restoreModalError.hidden = true;
    dom.deleteModalError.replaceChildren();
    dom.deleteModalError.hidden = true;
    dom.discardModalError.replaceChildren();
    dom.discardModalError.hidden = true;
    dom.applyModalError.replaceChildren();
    dom.applyModalError.hidden = true;
    dom.restoreConfirmCheck.checked = false;
    dom.applyConfirmCheck.checked = false;
    dom.restoreBackupName.textContent = '';
    dom.restoreBackupVersion.textContent = '';
    dom.restoreBackupCreated.textContent = '';
    dom.deleteBackupName.textContent = '';
    dom.deleteBackupMeta.textContent = '';
    dom.discardPackageName.textContent = '';
    dom.discardPackageMeta.textContent = '';
    dom.applyCurrentVersion.textContent = '—';
    dom.applyNewVersion.textContent = '—';
    dom.applyPackageName.textContent = '';
    dom.applyNotes.textContent = '';

    resetOverviewDom();
    dom.updateCurrentVersion.textContent = '—';
    dom.updateMaxSize.textContent = '20 MB';
    dom.pendingCount.textContent = '0 个';
    state.updatesLoading = true;
    updateBackupToolbar();
    updateUpdatesToolbar();
    renderUploadControls();
    renderModalControls();
    state.updatesLoading = true;
    dom.pendingCount.textContent = '0 个';
  }

  /* ---------------------------------------------------------------------
     概览与更新环境
     --------------------------------------------------------------------- */
  function renderStorageStatus() {
    const writable = state.storageWritable;
    dom.storageWarning.hidden = !(state.backupsLoaded && writable === false);
    if (writable === true) {
      dom.statStorage.textContent = '可写';
      dom.statStorageCard.dataset.status = 'ok';
    } else if (writable === false) {
      dom.statStorage.textContent = '不可写';
      dom.statStorageCard.dataset.status = 'danger';
    } else if (state.backupsLoading) {
      dom.statStorage.textContent = '检查中…';
      dom.statStorageCard.dataset.status = 'neutral';
    } else if (state.backupsError) {
      dom.statStorage.textContent = '读取失败';
      dom.statStorageCard.dataset.status = 'warn';
    } else {
      dom.statStorage.textContent = '待检查';
      dom.statStorageCard.dataset.status = 'neutral';
    }
  }

  function setBinaryStatus(card, valueEl, value) {
    if (value === true) {
      valueEl.textContent = '可用';
      card.dataset.status = 'ok';
    } else if (value === false) {
      valueEl.textContent = '不可用';
      card.dataset.status = 'danger';
    } else {
      valueEl.textContent = '状态未知';
      card.dataset.status = 'warn';
    }
  }

  function renderOverview() {
    const session = isObject(state.session) ? state.session : {};
    const version = textValue(session.current_version, '');
    dom.statVersion.textContent = version || '—';
    dom.statVersionCard.dataset.status = 'neutral';
    dom.statVersionNote.textContent = '';

    const released = session.released ?? session.published_on ?? '';
    dom.statReleased.textContent = released ? formatDate(released) : '—';
    dom.statReleaseCard.dataset.status = 'neutral';
    let releaseNote = '';
    if (session.released && session.published_on) releaseNote = `上线：${formatDate(session.published_on)}`;
    else if (!session.released && session.published_on) releaseNote = '站点上线时间';
    dom.statReleaseNote.textContent = releaseNote;

    dom.statPhp.textContent = textValue(session.php_version, '—');
    dom.statPhpCard.dataset.status = 'neutral';

    setBinaryStatus(dom.statZipCard, dom.statZip, session.zip);
    setBinaryStatus(dom.statSodiumCard, dom.statSodium, session.sodium);
    renderStorageStatus();
  }

  function updateBlockedReason() {
    if (!state.session) return '管理员会话尚未就绪，暂时无法更新。';
    const missing = [];
    const unknown = [];
    if (state.session.zip === true) { /* 可用 */ } else if (state.session.zip === false) missing.push('ZipArchive'); else unknown.push('ZipArchive');
    if (state.session.sodium === true) { /* 可用 */ } else if (state.session.sodium === false) missing.push('Sodium'); else unknown.push('Sodium');
    if (missing.length === 0 && unknown.length === 0) return '';
    const parts = [];
    if (missing.length) parts.push(`缺少 ${missing.join('、')} 扩展`);
    if (unknown.length) parts.push(`无法确认 ${unknown.join('、')} 扩展是否可用`);
    return `服务器${parts.join('，且')}，上传与应用更新已禁用；请启用所需扩展后刷新页面。`;
  }

  function renderUpdateEnvironment() {
    dom.updateCurrentVersion.textContent = state.currentVersion || '—';
    dom.updateMaxSize.textContent = formatMb(getMaxUploadMb());
    const blockedReason = updateBlockedReason();
    dom.updateExtWarning.hidden = !blockedReason;
    dom.updateExtWarningText.textContent = blockedReason || '';
    renderUploadControls();
  }

  /* ---------------------------------------------------------------------
     弹窗基础
     --------------------------------------------------------------------- */
  function openModal(dialog, fallbackId) {
    for (const other of [dom.restoreDialog, dom.deleteDialog, dom.discardDialog, dom.applyDialog]) {
      if (other && other !== dialog && other.open) other.close();
    }
    const active = document.activeElement;
    modalTrigger = active instanceof HTMLElement && active !== document.body ? active : null;
    modalFallbackId = fallbackId || '';
    if (!dialog.open) dialog.showModal();
  }

  function focusFallback(fallbackId, trigger, forceFallback) {
    let target = null;
    let allowScroll = false;
    if (!forceFallback && trigger && trigger.isConnected && !trigger.disabled) {
      target = trigger;
      allowScroll = true;
    }
    if (!target && fallbackId) target = document.getElementById(fallbackId);
    if (target && typeof target.focus === 'function') {
      const options = { preventScroll: !allowScroll };
      target.focus(options);
      window.setTimeout(() => {
        if (target.isConnected && document.activeElement !== target) target.focus(options);
      }, 0);
    }
  }

  function closeModal(dialog, { fallbackId = '', forceFallback = false } = {}) {
    if (!dialog || !dialog.open) return;
    const trigger = modalTrigger;
    const chosenFallback = fallbackId || modalFallbackId;
    modalTrigger = null;
    modalFallbackId = '';
    dialog.close();
    focusFallback(chosenFallback, trigger, forceFallback);
  }

  function isDialogBusy(dialog) {
    if (dialog === dom.restoreDialog) return state.restoreBusy;
    if (dialog === dom.deleteDialog) return state.deleteBusy;
    if (dialog === dom.discardDialog) return state.discardBusy;
    if (dialog === dom.applyDialog) return state.applyBusy;
    return false;
  }

  function setDismissDisabled(dialog, disabled) {
    if (!dialog) return;
    for (const btn of dialog.querySelectorAll('[data-dismiss]')) btn.disabled = Boolean(disabled);
  }

  function renderModalControls() {
    dom.restoreConfirmCheck.disabled = state.restoreBusy;
    fillButton(dom.restoreConfirmBtn, {
      label: state.restoreBusy ? '正在恢复…' : '确认恢复',
      icon: 'restore',
      busy: state.restoreBusy
    });
    dom.restoreConfirmBtn.disabled = state.restoreBusy || !dom.restoreConfirmCheck.checked;
    setDismissDisabled(dom.restoreDialog, state.restoreBusy);

    fillButton(dom.deleteConfirmBtn, {
      label: state.deleteBusy ? '正在删除…' : '确认删除',
      icon: 'trash',
      busy: state.deleteBusy
    });
    dom.deleteConfirmBtn.disabled = state.deleteBusy;
    setDismissDisabled(dom.deleteDialog, state.deleteBusy);

    fillButton(dom.discardConfirmBtn, {
      label: state.discardBusy ? '正在丢弃…' : '确认丢弃',
      icon: 'trash',
      busy: state.discardBusy
    });
    dom.discardConfirmBtn.disabled = state.discardBusy;
    setDismissDisabled(dom.discardDialog, state.discardBusy);

    dom.applyConfirmCheck.disabled = state.applyBusy;
    fillButton(dom.applyConfirmBtn, {
      label: state.applyBusy ? '正在应用…' : '确认应用',
      icon: 'check',
      busy: state.applyBusy
    });
    dom.applyConfirmBtn.disabled = state.applyBusy || !dom.applyConfirmCheck.checked;
    setDismissDisabled(dom.applyDialog, state.applyBusy);
  }

  /* ---------------------------------------------------------------------
     会话加载与刷新
     --------------------------------------------------------------------- */
  async function initialize() {
    clearAdminData();
    const requestId = ++state.reqSession;
    hideMessage();
    setAccountLoading();
    showView('loading');

    try {
      const data = await requestJson({ action: 'session' }, { includeCsrf: false, requireOk: false });
      if (requestId !== state.reqSession) return;
      if (!isObject(data) || data.admin !== true) {
        const code = isObject(data) && data.not_admin === true ? 403 : isObject(data) && data.login_required === true ? 401 : 0;
        throw new ApiError(
          isObject(data) && typeof data.error === 'string' ? data.error : '会话响应异常，请重新登录后重试。',
          isObject(data) ? data : null,
          code
        );
      }

      clearAdminData();
      state.admin = true;
      state.session = data;
      state.csrf = typeof data.csrf === 'string' ? data.csrf : '';
      state.currentVersion = data.current_version ? String(data.current_version) : '';
      setAccountAdmin(data);
      renderOverview();
      renderUpdateEnvironment();
      updateBackupToolbar();
      updateUpdatesToolbar();
      renderBackups();
      renderPending();
      renderHistory();
      renderUploadControls();
      showView('admin');

      await Promise.allSettled([loadBackups(), loadUpdates()]);
    } catch (error) {
      if (requestId !== state.reqSession) return;
      handleSessionLoadError(error);
    }
  }

  function handleSessionLoadError(error) {
    const data = isObject(error && error.data) ? error.data : {};
    if (isAuthError(error)) {
      const loginRequired = data.login_required === true || error.status === 401;
      clearAdminData();
      hideMessage();
      if (loginRequired) {
        setAccountLogin();
        showView('login');
      } else {
        populateForbidden(data.uid, data.email);
        setAccountForbidden(data.email, data.uid);
        showView('forbidden');
      }
      return;
    }
    clearAdminData();
    hideMessage();
    setAccount('会话异常', '请重试', '!');
    dom.viewErrorMessage.textContent = error && error.message ? error.message : '请检查网络连接后重试。';
    showView('error');
  }

  async function refreshSessionData() {
    const requestId = ++state.reqSession;
    try {
      const data = await requestJson({ action: 'session' }, { includeCsrf: false, requireOk: false });
      if (requestId !== state.reqSession || !state.admin) return false;
      if (!isObject(data) || data.admin !== true) {
        const loginRequired = isObject(data) && data.login_required === true;
        const code = loginRequired ? 401 : 403;
        throw new ApiError(
          isObject(data) && typeof data.error === 'string' ? data.error : '当前管理会话已失效，请重新登录。',
          isObject(data) ? data : null,
          code
        );
      }
      state.session = data;
      if (typeof data.csrf === 'string' && data.csrf) state.csrf = data.csrf;
      state.currentVersion = data.current_version ? String(data.current_version) : state.currentVersion;
      setAccountAdmin(data);
      renderOverview();
      renderUpdateEnvironment();
      updateBackupToolbar();
      updateUpdatesToolbar();
      return true;
    } catch (error) {
      if (requestId !== state.reqSession) return false;
      if (isAuthError(error)) {
        handleAuthError(error);
        return false;
      }
      return false;
    }
  }

  function handleAuthError(error) {
    if (!isAuthError(error)) return false;
    const data = isObject(error.data) ? error.data : {};
    const previous = isObject(state.session) ? state.session : {};
    const uid = data.uid !== undefined && data.uid !== null ? data.uid : previous.uid;
    const email = data.email !== undefined && data.email !== null ? data.email : previous.email;
    const loginRequired = data.login_required === true || error.status === 401;

    clearAdminData();
    if (loginRequired) {
      setAccountLogin();
      showView('login');
      showMessage(
        'error',
        error.message || '登录已失效，请重新登录。',
        '请返回网站登录，登录成功后再重新打开 /admin.html。'
      );
    } else {
      populateForbidden(uid, email);
      setAccountForbidden(email, uid);
      showView('forbidden');
      showMessage(
        'error',
        error.message || '当前账号没有站长权限。',
        '当前账号已不具备站长权限。请让站长把该 UID 加入服务器 config.php 的 admin_ids 后刷新。'
      );
    }
    return true;
  }

  /* ---------------------------------------------------------------------
     备份列表与备份操作
     --------------------------------------------------------------------- */
  function updateBackupToolbar() {
    if (!dom.refreshBackups || !dom.createBackup) return;
    fillButton(dom.refreshBackups, { label: '刷新', icon: 'refresh', busy: state.backupsLoading });
    dom.refreshBackups.disabled = state.backupsLoading;
    fillButton(dom.createBackup, {
      label: state.creatingBackup ? '正在备份…' : '立即备份',
      icon: 'plus',
      busy: state.creatingBackup
    });
    dom.createBackup.disabled = state.creatingBackup || state.backupsLoading || state.storageWritable !== true;
    dom.createBackup.title = state.storageWritable === false ? '备份目录不可写，无法创建备份' : '';
  }

  function makeEmptyState({ icon = 'info', title, text = '', actionLabel = '', actionIcon = '', onAction = null }) {
    const box = make('div', { class: 'empty-state' });
    box.append(svgIcon(icon, 24));
    box.append(make('strong', { text: title }));
    if (text) box.append(make('p', { text }));
    if (actionLabel && typeof onAction === 'function') {
      box.append(actionButton({
        label: actionLabel,
        icon: actionIcon,
        variant: 'btn-secondary',
        size: 'btn-sm',
        onClick: onAction
      }));
    }
    return box;
  }

  function skeletonCell(widthClass) {
    return make('td', null, make('span', { class: `skeleton ${widthClass}`, 'aria-hidden': 'true' }));
  }

  function renderBackups() {
    dom.backupsBody.replaceChildren();
    const table = dom.backupsBody.closest('table');
    if (table) {
      table.setAttribute('aria-busy', state.backupsLoading ? 'true' : 'false');
      table.dataset.state = state.backupsLoading ? 'loading' : state.backupsError ? 'error' : state.backups.length ? 'rows' : 'empty';
    }

    if (state.backupsLoading) {
      for (let index = 0; index < 3; index += 1) {
        const row = make('tr', { class: 'skeleton-row' });
        const first = make('td');
        if (index === 0) first.append(make('span', { class: 'sr-only', text: '正在加载备份列表…' }));
        first.append(make('span', { class: 'skeleton sk-lg', 'aria-hidden': 'true' }));
        row.append(first, skeletonCell('sk-md'), skeletonCell('sk-sm'), skeletonCell('sk-ver'), skeletonCell('sk-xs'), skeletonCell('sk-md'), skeletonCell('sk-md'));
        dom.backupsBody.append(row);
      }
      return;
    }

    if (state.backupsError) {
      const cell = make('td', { colspan: 7 });
      cell.append(makeEmptyState({
        icon: 'alert',
        title: '备份列表加载失败',
        text: state.backupsError,
        actionLabel: '重新加载',
        actionIcon: 'refresh',
        onAction: () => { loadBackups(); }
      }));
      dom.backupsBody.append(make('tr', { class: 'empty-row' }, cell));
      return;
    }

    if (!state.backups.length) {
      const cell = make('td', { colspan: 7 });
      cell.append(makeEmptyState({
        icon: 'archive',
        title: '还没有备份',
        text: '点击“立即备份”创建第一份完整备份。'
      }));
      dom.backupsBody.append(make('tr', { class: 'empty-row' }, cell));
      return;
    }

    for (const backup of state.backups) {
      const name = typeof backup.name === 'string' ? backup.name : (backup.name === null || backup.name === undefined ? '' : String(backup.name));
      const canMutate = state.storageWritable === true && Boolean(name);

      const nameCell = make('td');
      const nameWrap = make('div', { class: 'backup-name-wrap' });
      nameWrap.append(
        make('span', { class: 'file-ico', 'aria-hidden': 'true' }, svgIcon('archive', 14)),
        make('span', { class: 'backup-name', text: textValue(backup.name, '未命名备份') })
      );
      nameCell.append(nameWrap);

      const kindKey = typeof backup.kind === 'string' ? backup.kind : '';
      const kindLabel = Object.prototype.hasOwnProperty.call(KIND_LABELS, kindKey) ? KIND_LABELS[kindKey] : textValue(backup.kind, '未知类型');
      const kindClass = Object.prototype.hasOwnProperty.call(KIND_CLASSES, kindKey) ? KIND_CLASSES[kindKey] : 'badge-muted';
      const kindCell = make('td', null, make('span', { class: `badge ${kindClass}`, text: kindLabel }));

      const createdCell = make('td', { class: 'cell-nowrap', text: formatDateTime(backup.created) });
      const versionCell = make('td', { class: 'cell-nowrap', text: textValue(backup.site_version, '—') });
      const sizeCell = make('td', { class: 'cell-nowrap', text: formatBytes(backup.size) });

      const contentCell = make('td');
      const contentWrap = make('div', { class: 'backup-content' });
      const tableCount = getTableCount(backup.tables);
      contentWrap.append(make('span', {
        class: 'badge badge-muted',
        text: tableCount === null ? '表数未知' : `${formatCount(tableCount)} 张表`
      }));
      if (backup.has_config === true) contentWrap.append(make('span', { class: 'badge badge-ok', text: '配置 ✓', title: '包含 config.php' }));
      else if (backup.has_config === false) contentWrap.append(make('span', { class: 'badge badge-muted', text: '配置 —', title: '不包含 config.php' }));
      else contentWrap.append(make('span', { class: 'badge badge-muted', text: '配置未知' }));
      if (backup.has_homepage === true) contentWrap.append(make('span', { class: 'badge badge-ok', text: '首页 ✓', title: '包含 homepage.json' }));
      else if (backup.has_homepage === false) contentWrap.append(make('span', { class: 'badge badge-muted', text: '首页 —', title: '不包含 homepage.json' }));
      else contentWrap.append(make('span', { class: 'badge badge-muted', text: '首页未知' }));
      contentCell.append(contentWrap);

      const actionsCell = make('td', { class: 'actions-cell' });
      const actionWrap = make('div', { class: 'row-actions' });
      const downloading = name ? state.downloading.has(name) : false;
      const downloadBtn = actionButton({
        label: '下载',
        icon: 'download',
        variant: 'btn-secondary',
        busy: downloading,
        busyLabel: '正在准备…',
        disabled: !name || downloading,
        onClick: () => { downloadBackup(name); }
      });
      const mutateReason = !name ? '缺少备份名称' : state.storageWritable !== true ? '备份目录不可写或状态未确认' : '';
      const restoreBtn = actionButton({
        label: '恢复',
        icon: 'restore',
        variant: 'btn-secondary',
        disabled: !canMutate,
        title: mutateReason,
        onClick: () => { openRestoreDialog(backup); }
      });
      const deleteBtn = actionButton({
        label: '删除',
        icon: 'trash',
        variant: 'btn-secondary',
        disabled: !canMutate,
        title: mutateReason,
        onClick: () => { openDeleteDialog(backup); }
      });
      actionWrap.append(downloadBtn, restoreBtn, deleteBtn);
      actionsCell.append(actionWrap);

      dom.backupsBody.append(make('tr', null, nameCell, kindCell, createdCell, versionCell, sizeCell, contentCell, actionsCell));
    }
  }

  async function loadBackups({ quiet = false } = {}) {
    if (!state.admin) return false;
    const requestId = ++state.reqBackups;
    state.backupsLoading = true;
    if (!quiet) {
      state.backupsError = '';
      renderBackups();
    }
    updateBackupToolbar();

    try {
      const data = await requestJson({ action: 'backups_list' });
      if (requestId !== state.reqBackups || !state.admin) return false;
      state.backups = Array.isArray(data.backups) ? data.backups.filter(isObject) : [];
      state.storageWritable = data.storage_writable === true ? true : data.storage_writable === false ? false : null;
      state.backupsLoaded = true;
      state.backupsLoadedOnce = true;
      state.backupsError = '';
      state.backupsLoading = false;
      renderStorageStatus();
      renderBackups();
      updateBackupToolbar();
      return true;
    } catch (error) {
      if (requestId !== state.reqBackups) return false;
      if (handleAuthError(error)) return false;
      state.backupsLoading = false;
      state.backupsError = error && error.message ? error.message : '备份列表加载失败，请稍后重试。';
      state.backupsLoaded = true;
      state.backupsLoadedOnce = true;
      renderStorageStatus();
      renderBackups();
      updateBackupToolbar();
      if (!quiet) showMessage('error', '备份列表加载失败', state.backupsError);
      return false;
    }
  }

  async function createBackup() {
    if (state.creatingBackup || state.backupsLoading || state.storageWritable !== true) return;
    state.creatingBackup = true;
    updateBackupToolbar();
    try {
      const data = await requestJson({ action: 'backup_create' });
      const backupName = isObject(data.backup) ? textValue(data.backup.name, '') : typeof data.backup === 'string' ? data.backup : '';
      showMessage('success', '备份已创建', backupName ? `备份名称：${backupName}` : '新的网站备份已保存。');
      await loadBackups({ quiet: true });
    } catch (error) {
      if (!handleAuthError(error)) {
        showMessage('error', '创建备份失败', error && error.message ? error.message : '请稍后重试。');
      }
    } finally {
      state.creatingBackup = false;
      if (state.admin) updateBackupToolbar();
    }
  }

  function filenameFromDisposition(headerValue) {
    if (!headerValue) return '';
    const encoded = /filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i.exec(headerValue);
    if (encoded) {
      const raw = encoded[1].trim().replace(/^"|"$/g, '');
      try { return decodeURIComponent(raw); } catch (_error) { return raw; }
    }
    const quoted = /filename\s*=\s*"((?:\\.|[^"])*)"/i.exec(headerValue);
    if (quoted) return quoted[1].replace(/\\(.)/g, '$1');
    const plain = /filename\s*=\s*([^;]+)/i.exec(headerValue);
    return plain ? plain[1].trim() : '';
  }

  function cleanDownloadName(value, fallback) {
    const withoutBreaks = String(value || '').replace(/[\r\n]/g, ' ').trim();
    const base = withoutBreaks.split(/[\\/]/).pop() || '';
    return base || fallback;
  }

  async function downloadBackup(name) {
    if (!name || state.downloading.has(name)) return;
    state.downloading.add(name);
    renderBackups();
    showMessage('info', '正在准备下载…', `正在准备 ${name}，请稍候。`);
    try {
      const headers = { 'Content-Type': 'application/json' };
      if (state.csrf) headers['X-CSRF-Token'] = state.csrf;
      let response;
      try {
        response = await fetch(API_URL, {
          method: 'POST',
          credentials: 'same-origin',
          cache: 'no-store',
          headers,
          body: JSON.stringify({ action: 'backup_download', name })
        });
      } catch (_error) {
        throw new ApiError('无法连接服务器，下载失败，请检查网络后重试。');
      }
      const contentType = (response.headers.get('content-type') || '').toLowerCase();
      if (contentType.includes('application/json')) {
        let data = null;
        try { data = await response.json(); } catch (_error) { data = null; }
        const message = isObject(data) && typeof data.error === 'string' && data.error.trim()
          ? data.error
          : '服务器返回了非下载响应，下载失败。';
        throw new ApiError(message, isObject(data) ? data : null, response.status);
      }
      if (!response.ok) {
        throw new ApiError(`下载备份失败（HTTP ${response.status}）。`, null, response.status);
      }
      const blob = await response.blob();
      const filename = cleanDownloadName(filenameFromDisposition(response.headers.get('content-disposition')), name);
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = objectUrl;
      link.download = filename;
      link.style.display = 'none';
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
      showMessage('success', '备份下载已开始', `文件名：${filename}。若浏览器没有自动保存，请检查下载设置。`);
    } catch (error) {
      if (!handleAuthError(error)) {
        showMessage('error', '下载备份失败', error && error.message ? error.message : '请稍后重试。');
      }
    } finally {
      state.downloading.delete(name);
      if (state.admin) renderBackups();
    }
  }

  function openRestoreDialog(backup) {
    if (!backup || state.storageWritable !== true || state.restoreBusy) return;
    state.restoreTarget = backup;
    dom.restoreBackupName.textContent = textValue(backup.name, '未命名备份');
    dom.restoreBackupVersion.textContent = textValue(backup.site_version, '—');
    dom.restoreBackupCreated.textContent = formatDateTime(backup.created);
    dom.restoreConfirmCheck.checked = false;
    setAlert(dom.restoreModalError, '');
    renderModalControls();
    openModal(dom.restoreDialog, 'backupsTitle');
  }

  function formatRestoreError(error) {
    let message = error && error.message ? error.message : '恢复备份失败，请稍后重试。';
    const details = isObject(error && error.data) && isObject(error.data.details) ? error.data.details : null;
    if (details) {
      const backupName = details.safety_backup ?? details.backup;
      if (typeof backupName === 'string' && backupName.trim()) message += ` 恢复前备份：${backupName}。`;
    }
    return message;
  }

  function showRestoreResult(restored, target) {
    const data = isObject(restored) ? restored : {};
    const tables = formatCount(data.tables);
    const rows = formatCount(data.rows);
    const files = formatCount(data.files);
    const snapshot = textValue(data.safety_backup, '—');
    const backupName = textValue(data.name, textValue(target && target.name, ''));
    dom.restoreResultSummary.textContent = `已恢复 ${tables} 张表、${rows} 行数据，还原 ${files} 个文件。`;
    dom.restoreResultSnapshot.textContent = snapshot;
    if (data.note !== null && data.note !== undefined && String(data.note).trim() !== '') {
      dom.restoreResultNote.textContent = String(data.note);
      dom.restoreResultNote.hidden = false;
    } else {
      dom.restoreResultNote.textContent = '';
      dom.restoreResultNote.hidden = true;
    }
    dom.restoreResult.hidden = false;

    let detail = `备份${backupName && backupName !== '—' ? `“${backupName}”` : ''}已恢复：${tables} 张表、${rows} 行数据、${files} 个文件。安全快照：${snapshot}。`;
    if (data.note !== null && data.note !== undefined && String(data.note).trim() !== '') detail += `\n${String(data.note)}`;
    showMessage('success', '备份已恢复', detail);
  }

  async function confirmRestore() {
    const target = state.restoreTarget;
    if (!target || state.restoreBusy || !dom.restoreConfirmCheck.checked) return;
    state.restoreBusy = true;
    setAlert(dom.restoreModalError, '');
    renderModalControls();
    try {
      const data = await requestJson({
        action: 'backup_restore',
        name: target.name,
        confirm: '恢复'
      });
      state.restoreBusy = false;
      renderModalControls();
      closeModal(dom.restoreDialog, { fallbackId: 'backupsTitle', forceFallback: true });
      showRestoreResult(data.restored, target);
      await loadBackups({ quiet: true });
    } catch (error) {
      state.restoreBusy = false;
      if (handleAuthError(error)) return;
      renderModalControls();
      const message = formatRestoreError(error);
      setAlert(dom.restoreModalError, message);
      showMessage('error', '恢复备份失败', message);
    }
  }

  function openDeleteDialog(backup) {
    if (!backup || state.storageWritable !== true || state.deleteBusy) return;
    state.deleteTarget = backup;
    dom.deleteBackupName.textContent = textValue(backup.name, '未命名备份');
    const kindKey = typeof backup.kind === 'string' ? backup.kind : '';
    const kindLabel = Object.prototype.hasOwnProperty.call(KIND_LABELS, kindKey) ? KIND_LABELS[kindKey] : textValue(backup.kind, '未知类型');
    dom.deleteBackupMeta.textContent = `${kindLabel} · ${formatDateTime(backup.created)} · ${formatBytes(backup.size)}`;
    setAlert(dom.deleteModalError, '');
    renderModalControls();
    openModal(dom.deleteDialog, 'backupsTitle');
  }

  async function confirmDelete() {
    const target = state.deleteTarget;
    if (!target || state.deleteBusy) return;
    state.deleteBusy = true;
    setAlert(dom.deleteModalError, '');
    renderModalControls();
    try {
      await requestJson({ action: 'backup_delete', name: target.name });
      state.deleteBusy = false;
      renderModalControls();
      closeModal(dom.deleteDialog, { fallbackId: 'backupsTitle', forceFallback: true });
      showMessage('success', '备份已删除', `已删除备份：${textValue(target.name, '未命名备份')}。`);
      await loadBackups({ quiet: true });
    } catch (error) {
      state.deleteBusy = false;
      if (handleAuthError(error)) return;
      renderModalControls();
      const message = error && error.message ? error.message : '删除备份失败，请稍后重试。';
      setAlert(dom.deleteModalError, message);
      showMessage('error', '删除备份失败', message);
    }
  }

  /* ---------------------------------------------------------------------
     更新列表
     --------------------------------------------------------------------- */
  function updateUpdatesToolbar() {
    if (!dom.refreshUpdates || !dom.updateCurrentVersion || !dom.pendingCount) return;
    fillButton(dom.refreshUpdates, { label: '刷新', icon: 'refresh', busy: state.updatesLoading });
    dom.refreshUpdates.disabled = state.updatesLoading;
    dom.updateCurrentVersion.textContent = state.currentVersion || '—';
    if (state.updatesLoading) dom.pendingCount.textContent = '加载中';
    else if (state.updatesError) dom.pendingCount.textContent = '—';
    else dom.pendingCount.textContent = `${state.pending.length} 个`;
  }

  function makeTableMessageRow(colspan, emptyState) {
    return make('tr', { class: 'empty-row' }, make('td', { colspan }, emptyState));
  }

  function renderHistory() {
    dom.historyBody.replaceChildren();
    const table = dom.historyBody.closest('table');
    if (table) {
      table.setAttribute('aria-busy', state.updatesLoading ? 'true' : 'false');
      table.dataset.state = state.updatesLoading ? 'loading' : state.updatesError ? 'error' : state.history.length ? 'rows' : 'empty';
    }

    if (state.updatesLoading) {
      for (let index = 0; index < 3; index += 1) {
        const row = make('tr', { class: 'skeleton-row' });
        const first = make('td');
        if (index === 0) first.append(make('span', { class: 'sr-only', text: '正在加载更新历史…' }));
        first.append(make('span', { class: 'skeleton sk-md', 'aria-hidden': 'true' }));
        row.append(first, skeletonCell('sk-md'), skeletonCell('sk-sm'), skeletonCell('sk-md'), skeletonCell('sk-sm'), skeletonCell('sk-sm'));
        dom.historyBody.append(row);
      }
      return;
    }

    if (state.updatesError) {
      dom.historyBody.append(makeTableMessageRow(6, makeEmptyState({
        icon: 'alert',
        title: '更新历史加载失败',
        text: state.updatesError
      })));
      return;
    }

    if (!state.history.length) {
      dom.historyBody.append(makeTableMessageRow(6, makeEmptyState({
        icon: 'clock',
        title: '暂无更新历史',
        text: '成功应用更新后，这里会记录版本、状态与备份信息。'
      })));
      return;
    }

    for (const item of state.history) {
      if (!isObject(item)) continue;
      const timeCell = make('td', null, make('span', { class: 'history-time', text: formatDateTime(item.time) }));

      const versionCell = make('td');
      const change = make('div', { class: 'version-change' });
      change.append(
        make('span', { text: textValue(item.previous_version) }),
        make('span', { class: 'arrow', text: '→', 'aria-hidden': 'true' }),
        make('span', { text: textValue(item.version) })
      );
      versionCell.append(change);
      if (item.notes !== null && item.notes !== undefined && String(item.notes).trim() !== '') {
        versionCell.append(make('div', { class: 'history-sub', text: String(item.notes) }));
      }

      const statusCell = make('td');
      const statusWrap = make('div', { class: 'history-status' });
      statusWrap.append(makeHistoryStatusBadge(item));
      if (item.error !== null && item.error !== undefined && String(item.error).trim() !== '') {
        statusWrap.append(make('div', { class: 'history-error', text: String(item.error) }));
      }
      statusCell.append(statusWrap);

      const backupCell = make('td');
      backupCell.append(make('span', { class: 'history-backup', text: textValue(item.backup) }));

      const changeCell = make('td', { class: 'cell-nowrap' });
      changeCell.append(
        make('div', { text: item.file_count === null || item.file_count === undefined ? '— 个文件' : `${formatCount(item.file_count)} 个文件` }),
        make('div', { class: 'history-sub', text: item.migration_count === null || item.migration_count === undefined ? '— 项迁移' : `${formatCount(item.migration_count)} 项迁移` })
      );

      const actorCell = make('td');
      actorCell.append(make('span', { class: 'history-actor', text: textValue(item.by_email) }));

      dom.historyBody.append(make('tr', null, timeCell, versionCell, statusCell, backupCell, changeCell, actorCell));
    }
  }

  function makeHistoryStatusBadge(item) {
    const rolledBack = item.rolled_back === true;
    const rawStatus = typeof item.status === 'string' ? item.status.trim() : '';
    const normalized = rawStatus.toLowerCase();
    let label = '状态未知';
    let kind = 'muted';

    if (rolledBack && item.success !== true) {
      label = '失败已回滚';
      kind = 'danger';
    } else if (item.success === true) {
      label = '成功';
      kind = 'ok';
    } else if (item.success === false) {
      label = '失败';
      kind = 'danger';
    } else if (normalized === 'success' || normalized === 'ok' || normalized === 'completed') {
      label = '成功';
      kind = 'ok';
    } else if (normalized === 'failed' || normalized === 'fail' || normalized === 'error') {
      label = '失败';
      kind = 'danger';
    } else if (rawStatus) {
      label = rawStatus;
      kind = 'muted';
    }

    const badge = make('span', { class: `badge badge-${kind}` });
    if (kind === 'ok') badge.append(svgIcon('check', 11));
    else if (kind === 'danger') badge.append(svgIcon('alert', 11));
    badge.append(document.createTextNode(label));
    return badge;
  }

  function sortedPending() {
    return [...state.pending].sort((left, right) => {
      const versionCompare = compareVersions(right.version, left.version);
      if (versionCompare !== 0) return versionCompare;
      const timeCompare = parseTimeForSort(right.uploaded_at) - parseTimeForSort(left.uploaded_at);
      if (timeCompare !== 0) return timeCompare;
      return 0;
    });
  }

  function countOf(value, fallbackValue) {
    if (typeof value === 'number' && Number.isFinite(value)) return value;
    if (Array.isArray(fallbackValue)) return fallbackValue.length;
    return null;
  }

  function appendMeta(dl, label, value, mono = false) {
    const wrap = make('div');
    wrap.append(make('dt', { text: label }), make('dd', { class: mono ? 'mono' : '', text: value }));
    dl.append(wrap);
  }

  function buildFileGroup(title, items, emptyText) {
    const group = make('div', { class: 'file-group' });
    group.append(make('h6', { text: `${title}（${items.length}）` }));
    if (!items.length) {
      group.append(make('div', { class: 'file-empty', text: emptyText }));
      return group;
    }
    const list = make('ul', { class: 'file-list' });
    for (const item of items) {
      if (!isObject(item)) continue;
      list.append(make('li', null,
        make('span', { class: 'file-path', text: textValue(item.path, '（未提供路径）') }),
        make('span', { class: 'file-size', text: formatBytes(item.size) })
      ));
    }
    if (!list.children.length) group.append(make('div', { class: 'file-empty', text: emptyText }));
    else group.append(list);
    return group;
  }

  function buildPendingCard(pkg) {
    pendingTitleSeq += 1;
    const titleId = `pendingTitle-${pendingTitleSeq}`;
    const card = make('article', { class: 'update-card', 'aria-labelledby': titleId });

    const top = make('div', { class: 'update-card-top' });
    const titleWrap = make('div', { class: 'update-card-title' });
    titleWrap.append(make('h4', { id: titleId }, '更新至 ', make('span', { class: 'mono', text: textValue(pkg.version, '未知版本') })));

    const badges = make('div', { class: 'badge-row' });
    if (isHigherThanCurrent(pkg.version)) {
      badges.append(make('span', { class: 'badge badge-accent', text: '高于当前版本' }));
    } else if (pkg.version && state.currentVersion) {
      badges.append(make('span', { class: 'badge badge-muted', text: '不高于当前版本' }));
    }
    const signatureValid = pkg.signature_valid === true;
    if (signatureValid) {
      const badge = make('span', { class: 'badge badge-ok' });
      badge.append(svgIcon('check', 11), document.createTextNode('签名校验通过'));
      badges.append(badge);
    } else if (pkg.signature_valid === false) {
      const badge = make('span', { class: 'badge badge-danger' });
      badge.append(svgIcon('alert', 11), document.createTextNode('签名校验失败'));
      badges.append(badge);
    } else {
      badges.append(make('span', { class: 'badge badge-muted', text: '签名状态未知' }));
    }
    titleWrap.append(badges);

    const actions = make('div', { class: 'update-card-actions' });
    const blockedReason = updateBlockedReason();
    const actionBlocked = Boolean(blockedReason) || state.uploading || state.applyBusy || state.discardBusy;
    const applyDisabled = actionBlocked || !signatureValid;
    let applyTitle = '';
    if (!signatureValid) applyTitle = '签名校验未通过，不能应用此更新。';
    else if (blockedReason) applyTitle = blockedReason;
    const applyBtn = actionButton({
      label: '应用此更新',
      icon: 'check',
      variant: 'btn-primary',
      size: 'btn-sm',
      disabled: applyDisabled,
      title: applyTitle,
      onClick: () => { openApplyDialog(pkg); }
    });
    const discardBtn = actionButton({
      label: '丢弃',
      icon: 'trash',
      variant: 'btn-secondary',
      size: 'btn-sm',
      disabled: state.uploading || state.applyBusy || state.discardBusy,
      onClick: () => { openDiscardDialog(pkg); }
    });
    actions.append(applyBtn, discardBtn);
    top.append(titleWrap, actions);

    const files = Array.isArray(pkg.files) ? pkg.files.filter(isObject) : [];
    const migrations = Array.isArray(pkg.migrations) ? pkg.migrations.filter(isObject) : [];
    const fileCount = countOf(pkg.file_count, files);
    const migrationCount = countOf(pkg.migration_count, migrations);

    const meta = make('dl', { class: 'package-meta' });
    appendMeta(meta, '原始文件名', textValue(pkg.filename, '—'), true);
    appendMeta(meta, '发布日期', formatDate(pkg.released));
    appendMeta(meta, '上传时间', formatDateTime(pkg.uploaded_at));
    appendMeta(meta, '更新包大小', formatBytes(pkg.size));
    appendMeta(meta, '最低可更新版本', textValue(pkg.min_version, '—'));
    const filesText = fileCount === null ? '文件数未知' : `${formatCount(fileCount)} 个文件`;
    const migrationsText = migrationCount === null ? '迁移数未知' : `${formatCount(migrationCount)} 项迁移`;
    appendMeta(meta, '改动规模', `${filesText} · ${migrationsText}`);

    const notesWrap = make('div', { class: 'package-notes' });
    notesWrap.append(
      make('h5', { text: '更新说明' }),
      make('div', { class: 'notes-text', text: textValue(pkg.notes, '未提供更新说明。') })
    );

    const details = make('details', { class: 'files-details' });
    details.append(make('summary', {
      text: `查看改动文件（${fileCount === null ? '—' : formatCount(fileCount)} 个文件，${migrationCount === null ? '—' : formatCount(migrationCount)} 项迁移）`
    }));
    const groups = make('div', { class: 'file-groups' });
    groups.append(
      buildFileGroup('代码文件', files, '没有文件改动记录。'),
      buildFileGroup('数据库迁移', migrations, '没有数据库迁移。')
    );
    details.append(groups);

    card.append(top, meta, notesWrap, details);
    return card;
  }

  function renderPending() {
    dom.pendingList.replaceChildren();
    if (state.updatesLoading) {
      dom.pendingList.append(make('div', { class: 'pending-loading', role: 'status' },
        make('span', { class: 'spinner', 'aria-hidden': 'true' }),
        make('span', { text: '正在加载待应用更新…' })
      ));
      return;
    }
    if (state.updatesError) {
      dom.pendingList.append(makeEmptyState({
        icon: 'alert',
        title: '更新信息加载失败',
        text: state.updatesError,
        actionLabel: '重新加载',
        actionIcon: 'refresh',
        onAction: () => { loadUpdates(); }
      }));
      return;
    }
    const items = sortedPending();
    if (!items.length) {
      dom.pendingList.append(makeEmptyState({
        icon: 'package',
        title: '暂无待应用更新',
        text: '上传签名更新包并通过校验后，会显示在这里。'
      }));
      return;
    }
    for (const pkg of items) dom.pendingList.append(buildPendingCard(pkg));
  }

  async function loadUpdates({ quiet = false } = {}) {
    if (!state.admin) return false;
    const requestId = ++state.reqUpdates;
    state.updatesLoading = true;
    if (!quiet) {
      state.updatesError = '';
      renderPending();
      renderHistory();
    }
    updateUpdatesToolbar();

    try {
      const data = await requestJson({ action: 'updates_list' });
      if (requestId !== state.reqUpdates || !state.admin) return false;
      state.pending = Array.isArray(data.pending) ? data.pending.filter(isObject) : [];
      state.history = Array.isArray(data.history) ? data.history.filter(isObject) : [];
      state.updatesLoaded = true;
      state.updatesError = '';
      state.updatesLoading = false;
      if (data.current_version !== null && data.current_version !== undefined && String(data.current_version).trim() !== '') {
        state.currentVersion = String(data.current_version);
        if (isObject(state.session)) state.session.current_version = state.currentVersion;
        renderOverview();
        renderUpdateEnvironment();
      }
      renderPending();
      renderHistory();
      updateUpdatesToolbar();
      return true;
    } catch (error) {
      if (requestId !== state.reqUpdates) return false;
      if (handleAuthError(error)) return false;
      state.updatesLoading = false;
      state.updatesError = error && error.message ? error.message : '更新信息加载失败，请稍后重试。';
      state.updatesLoaded = true;
      renderPending();
      renderHistory();
      updateUpdatesToolbar();
      if (!quiet) showMessage('error', '更新信息加载失败', state.updatesError);
      return false;
    }
  }

  /* ---------------------------------------------------------------------
     更新上传
     --------------------------------------------------------------------- */
  function applyUploadProgressUI() {
    if (!state.uploading) return;
    dom.uploadStatus.hidden = false;
    dom.uploadStatusText.textContent = state.uploadStatusText || '正在上传并校验签名与文件哈希…';
    dom.uploadProgressBar.classList.toggle('is-indeterminate', state.uploadIndeterminate);
    if (state.uploadIndeterminate) {
      dom.uploadProgressBar.style.width = '';
      dom.uploadProgress.removeAttribute('aria-valuenow');
      dom.uploadPercent.textContent = '';
    } else {
      const percent = Math.max(0, Math.min(100, Math.round(Number(state.uploadProgress) || 0)));
      dom.uploadProgressBar.style.width = `${percent}%`;
      dom.uploadProgress.setAttribute('aria-valuenow', String(percent));
      dom.uploadPercent.textContent = `${percent}%`;
    }
  }

  function renderUploadControls() {
    if (!dom.updateDropzone) return;
    const blockedReason = updateBlockedReason();
    const maxMb = getMaxUploadMb();
    dom.updateMaxSize.textContent = formatMb(maxMb);
    dom.updateDropzone.disabled = Boolean(blockedReason) || state.uploading;
    dom.updateDropzone.title = blockedReason || '';
    dom.updateDropzone.classList.toggle('is-dragover', false);
    dom.updateFileInput.disabled = Boolean(blockedReason) || state.uploading;

    dom.selectedFile.hidden = !state.selectedFile;
    if (state.selectedFile) {
      dom.selectedFileName.textContent = textValue(state.selectedFile.name, '未命名文件');
      dom.selectedFileSize.textContent = formatBytes(state.selectedFile.size);
    } else {
      dom.selectedFileName.textContent = '';
      dom.selectedFileSize.textContent = '';
    }
    dom.clearFile.disabled = state.uploading;

    dom.fileError.hidden = !state.fileError;
    dom.fileError.textContent = state.fileError || '';
    dom.uploadError.hidden = !state.uploadError;
    dom.uploadError.textContent = state.uploadError || '';

    fillButton(dom.uploadUpdate, {
      label: state.uploading ? '正在上传并校验…' : '上传并校验',
      icon: 'upload',
      busy: state.uploading
    });
    dom.uploadUpdate.disabled = Boolean(blockedReason) || state.uploading || !state.selectedFile;
    dom.uploadStatus.hidden = !state.uploading;
    if (state.uploading) applyUploadProgressUI();
  }

  function validateSelectedFile(file) {
    if (!file) return '请选择更新包文件。';
    const fileName = typeof file.name === 'string' ? file.name : '';
    if (!/\.zip$/i.test(fileName)) return '仅支持单个 .zip 更新包，请重新选择。';
    const maxBytes = getMaxUploadMb() * 1024 * 1024;
    if (Number(file.size) > maxBytes) return `文件大小 ${formatBytes(file.size)} 超过 ${formatMb(getMaxUploadMb())} 上限。`;
    if (Number(file.size) <= 0) return '更新包文件为空，请重新选择。';
    return '';
  }

  function selectFile(file) {
    if (state.uploading) return;
    state.uploadError = '';
    state.uploadProgress = 0;
    state.uploadIndeterminate = false;
    state.uploadStatusText = '正在上传并校验签名与文件哈希…';
    const validationError = validateSelectedFile(file);
    if (validationError) {
      state.selectedFile = null;
      state.fileError = validationError;
      dom.updateFileInput.value = '';
    } else {
      state.selectedFile = file;
      state.fileError = '';
    }
    renderUploadControls();
  }

  function clearSelectedFile() {
    if (state.uploading) return;
    state.selectedFile = null;
    state.fileError = '';
    state.uploadError = '';
    state.uploadProgress = 0;
    state.uploadIndeterminate = false;
    dom.updateFileInput.value = '';
    renderUploadControls();
  }

  function failUpload(sequence, message) {
    if (sequence !== state.uploadSeq) return;
    state.uploading = false;
    state.uploadXhr = null;
    state.uploadStatusText = '';
    state.uploadIndeterminate = false;
    state.uploadError = message || '上传失败，请稍后重试。';
    renderUploadControls();
    renderPending();
    showMessage('error', '更新包上传失败', state.uploadError);
  }

  function handleUploadLoad(xhr, sequence) {
    if (sequence !== state.uploadSeq) return;
    let data = null;
    try { data = xhr.responseText ? JSON.parse(xhr.responseText) : null; } catch (_error) { data = null; }
    const status = xhr.status;

    if (status >= 200 && status < 300 && isObject(data) && data.ok === true && isObject(data.package)) {
      const pkg = data.package;
      state.uploading = false;
      state.uploadXhr = null;
      state.uploadProgress = 100;
      state.uploadIndeterminate = false;
      state.uploadStatusText = '';
      state.uploadError = '';
      state.fileError = '';
      state.selectedFile = null;
      dom.updateFileInput.value = '';
      const packageId = pkg.id;
      const remaining = packageId === undefined || packageId === null
        ? state.pending.slice()
        : state.pending.filter((item) => item.id !== packageId);
      state.pending = [pkg, ...remaining];
      state.updatesLoaded = true;
      state.updatesError = '';
      state.updatesLoading = false;
      renderUploadControls();
      renderPending();
      updateUpdatesToolbar();
      const filenameText = pkg.filename ? `：${textValue(pkg.filename)}` : '';
      showMessage(
        'success',
        '更新包已上传并通过校验',
        `版本 ${textValue(pkg.version)} 已加入待应用列表${filenameText}。请核对更新说明与改动文件后再应用。`
      );
      loadUpdates({ quiet: true });
      return;
    }

    const errorMessage = isObject(data) && typeof data.error === 'string' && data.error.trim()
      ? data.error
      : status === 0
        ? '无法连接服务器，上传失败，请检查网络后重试。'
        : `上传失败（HTTP ${status || '网络错误'}）。`;
    if ((isObject(data) && (data.login_required === true || data.not_admin === true)) || status === 401 || status === 403) {
      const authError = new ApiError(errorMessage, isObject(data) ? data : null, status);
      if (handleAuthError(authError)) return;
    }
    failUpload(sequence, errorMessage);
  }

  function startUpload() {
    if (state.uploading || !state.selectedFile) return;
    if (updateBlockedReason()) return;
    const file = state.selectedFile;
    const sequence = ++state.uploadSeq;

    state.uploading = true;
    state.uploadProgress = 0;
    state.uploadIndeterminate = false;
    state.uploadStatusText = '正在上传并校验签名与文件哈希…';
    state.uploadError = '';
    state.fileError = '';
    renderUploadControls();
    renderPending();

    const form = new FormData();
    form.append('action', 'update_upload');
    form.append('package', file, file.name);

    let xhr;
    try {
      xhr = new XMLHttpRequest();
    } catch (_error) {
      failUpload(sequence, '无法创建上传请求，请更换浏览器后重试。');
      return;
    }
    state.uploadXhr = xhr;
    xhr.open('POST', API_URL, true);
    xhr.withCredentials = true;
    if (state.csrf) xhr.setRequestHeader('X-CSRF-Token', state.csrf);
    xhr.setRequestHeader('Accept', 'application/json');

    xhr.upload.addEventListener('progress', (event) => {
      if (sequence !== state.uploadSeq || !state.uploading) return;
      if (event.lengthComputable && event.total > 0) {
        state.uploadIndeterminate = false;
        state.uploadProgress = Math.min(100, Math.round((event.loaded / event.total) * 100));
        state.uploadStatusText = state.uploadProgress >= 100 ? '正在校验签名与文件哈希…' : '正在上传并校验签名与文件哈希…';
      } else {
        state.uploadIndeterminate = true;
      }
      applyUploadProgressUI();
    });
    xhr.upload.addEventListener('load', () => {
      if (sequence !== state.uploadSeq || !state.uploading) return;
      state.uploadProgress = 100;
      state.uploadIndeterminate = false;
      state.uploadStatusText = '正在校验签名与文件哈希…';
      applyUploadProgressUI();
    });
    xhr.addEventListener('load', () => { handleUploadLoad(xhr, sequence); });
    xhr.addEventListener('error', () => {
      failUpload(sequence, '无法连接服务器，上传失败，请检查网络后重试。');
    });
    xhr.addEventListener('timeout', () => {
      failUpload(sequence, '上传超时，请检查网络后重试。');
    });
    xhr.addEventListener('abort', () => {
      if (sequence === state.uploadSeq && state.uploading) failUpload(sequence, '上传已取消。');
    });

    try {
      xhr.send(form);
    } catch (_error) {
      failUpload(sequence, '上传请求发送失败，请稍后重试。');
    }
  }

  /* ---------------------------------------------------------------------
     丢弃待应用更新
     --------------------------------------------------------------------- */
  function openDiscardDialog(pkg) {
    if (!pkg || state.discardBusy) return;
    state.discardTarget = pkg;
    dom.discardPackageName.textContent = textValue(pkg.filename, '未命名更新包');
    dom.discardPackageMeta.textContent = `版本 ${textValue(pkg.version)} · 上传于 ${formatDateTime(pkg.uploaded_at)}`;
    setAlert(dom.discardModalError, '');
    renderModalControls();
    openModal(dom.discardDialog, 'refreshUpdates');
  }

  async function confirmDiscard() {
    const target = state.discardTarget;
    if (!target || state.discardBusy) return;
    state.discardBusy = true;
    setAlert(dom.discardModalError, '');
    renderModalControls();
    renderPending();
    try {
      await requestJson({ action: 'update_discard', id: target.id });
      state.discardBusy = false;
      renderModalControls();
      closeModal(dom.discardDialog, { fallbackId: 'updatesTitle', forceFallback: true });
      showMessage('success', '待应用更新已丢弃', `已丢弃更新包：${textValue(target.filename, '未命名更新包')}（版本 ${textValue(target.version)}）。`);
      await loadUpdates({ quiet: true });
    } catch (error) {
      state.discardBusy = false;
      if (handleAuthError(error)) return;
      renderModalControls();
      renderPending();
      const message = error && error.message ? error.message : '丢弃更新包失败，请稍后重试。';
      setAlert(dom.discardModalError, message);
      showMessage('error', '丢弃更新包失败', message);
    }
  }

  /* ---------------------------------------------------------------------
     应用更新
     --------------------------------------------------------------------- */
  function openApplyDialog(pkg) {
    if (!pkg || state.applyBusy) return;
    if (updateBlockedReason() || pkg.signature_valid !== true) return;
    state.applyTarget = pkg;
    dom.applyCurrentVersion.textContent = state.currentVersion || '—';
    dom.applyNewVersion.textContent = textValue(pkg.version, '—');
    dom.applyPackageName.textContent = textValue(pkg.filename, '—');
    dom.applyNotes.textContent = textValue(pkg.notes, '未提供更新说明。');
    dom.applyConfirmCheck.checked = false;
    clearAlert(dom.applyModalError);
    renderModalControls();
    openModal(dom.applyDialog, 'updatesTitle');
  }

  function applyFailureInfo(error) {
    const data = isObject(error && error.data) ? error.data : null;
    const details = data && isObject(data.details) ? data.details : null;
    let rollback = '后端未返回回滚状态';
    let backup = '后端未返回备份名';
    let stage = '';
    let rolledBack;
    if (details) {
      rolledBack = details.rolled_back;
      if (details.rolled_back === true) rollback = '已自动回滚';
      else if (details.rolled_back === false) rollback = '未自动回滚';
      if (typeof details.backup === 'string' && details.backup.trim()) backup = details.backup;
      else if (typeof details.backup === 'number') backup = String(details.backup);
      else if (details.backup !== null && details.backup !== undefined && String(details.backup).trim() && typeof details.backup !== 'object') backup = String(details.backup);
      if (typeof details.stage === 'string' && details.stage.trim()) stage = details.stage;
      else if (details.stage !== null && details.stage !== undefined && String(details.stage).trim() && typeof details.stage !== 'object') stage = String(details.stage);
    }
    return {
      message: error && error.message ? error.message : '更新失败，请稍后重试。',
      rollback,
      backup,
      stage,
      rolledBack,
      hasDetails: Boolean(details)
    };
  }

  function renderApplyFailure(error) {
    const info = applyFailureInfo(error);
    dom.applyModalError.replaceChildren();
    dom.applyModalError.hidden = false;
    dom.applyModalError.append(
      make('strong', { class: 'failure-title', text: '更新未完成' }),
      make('p', { class: 'failure-message', text: info.message })
    );
    const grid = make('dl', { class: 'failure-grid' });
    grid.append(
      make('dt', { text: '自动回滚' }),
      make('dd', { text: info.rollback }),
      make('dt', { text: '可恢复备份' }),
      make('dd', { text: info.backup })
    );
    if (info.stage) grid.append(make('dt', { text: '失败阶段' }), make('dd', { text: info.stage }));
    if (info.rolledBack !== true && info.backup !== '后端未返回备份名') {
      grid.append(make('dt', { text: '后续操作' }), make('dd', { text: '可前往“备份管理”使用该备份恢复站点。' }));
    }
    dom.applyModalError.append(grid);
  }

  function formatApplyFailureBanner(error) {
    const info = applyFailureInfo(error);
    const lines = [
      info.message,
      `自动回滚：${info.rollback}`,
      `可恢复备份：${info.backup}`
    ];
    if (info.stage) lines.push(`失败阶段：${info.stage}`);
    return lines.join('\n');
  }

  async function confirmApply() {
    const target = state.applyTarget;
    if (!target || state.applyBusy || !dom.applyConfirmCheck.checked) return;
    state.applyBusy = true;
    clearAlert(dom.applyModalError);
    renderModalControls();
    renderPending();
    try {
      const data = await requestJson({
        action: 'update_apply',
        id: target.id,
        confirm: '应用更新'
      });
      state.applyBusy = false;
      renderModalControls();
      closeModal(dom.applyDialog, { fallbackId: 'updatesTitle', forceFallback: true });
      const newVersion = textValue(data.version, state.currentVersion || '—');
      const previousVersion = textValue(data.previous_version, state.currentVersion || '—');
      const backupName = textValue(data.backup, '未返回');
      const filesWritten = formatCount(data.files_written);
      const migrationsRun = formatCount(data.migrations_run);
      showMessage(
        'success',
        '网站更新已应用',
        `版本已更新为 ${newVersion}（原版本 ${previousVersion}）。\n更新前备份：${backupName}\n写入文件：${filesWritten} 个；执行迁移：${migrationsRun} 项。`
      );
      await Promise.allSettled([
        loadBackups({ quiet: true }),
        loadUpdates({ quiet: true }),
        refreshSessionData()
      ]);
    } catch (error) {
      state.applyBusy = false;
      if (handleAuthError(error)) return;
      dom.applyConfirmCheck.checked = false;
      renderApplyFailure(error);
      renderModalControls();
      showMessage('error', '更新应用失败', formatApplyFailureBanner(error));
      renderPending();
      await Promise.allSettled([
        loadBackups({ quiet: true }),
        loadUpdates({ quiet: true }),
        refreshSessionData()
      ]);
    }
  }

  /* ---------------------------------------------------------------------
     事件绑定与初始化
     --------------------------------------------------------------------- */
  function bindEvents() {
    dom.bannerClose.addEventListener('click', hideMessage);
    dom.forbiddenRetry.addEventListener('click', () => { initialize(); });
    dom.viewErrorRetry.addEventListener('click', () => { initialize(); });

    dom.refreshBackups.addEventListener('click', () => { loadBackups(); });
    dom.createBackup.addEventListener('click', () => { createBackup(); });
    dom.refreshUpdates.addEventListener('click', () => { loadUpdates(); });
    dom.restoreResultClose.addEventListener('click', () => {
      dom.restoreResult.hidden = true;
      dom.restoreResultSummary.textContent = '';
      dom.restoreResultSnapshot.textContent = '';
      dom.restoreResultNote.textContent = '';
      dom.restoreResultNote.hidden = true;
    });

    dom.restoreConfirmCheck.addEventListener('change', renderModalControls);
    dom.applyConfirmCheck.addEventListener('change', renderModalControls);
    dom.restoreConfirmBtn.addEventListener('click', () => { confirmRestore(); });
    dom.deleteConfirmBtn.addEventListener('click', () => { confirmDelete(); });
    dom.discardConfirmBtn.addEventListener('click', () => { confirmDiscard(); });
    dom.applyConfirmBtn.addEventListener('click', () => { confirmApply(); });

    for (const dialog of [dom.restoreDialog, dom.deleteDialog, dom.discardDialog, dom.applyDialog]) {
      dialog.addEventListener('cancel', (event) => {
        event.preventDefault();
        if (!isDialogBusy(dialog)) closeModal(dialog);
      });
      dialog.addEventListener('click', (event) => {
        if (event.target === dialog && !isDialogBusy(dialog)) closeModal(dialog);
      });
      for (const btn of dialog.querySelectorAll('[data-dismiss]')) {
        btn.addEventListener('click', (event) => {
          event.preventDefault();
          if (!isDialogBusy(dialog)) closeModal(dialog);
        });
      }
    }

    dom.updateDropzone.addEventListener('click', () => {
      if (!dom.updateDropzone.disabled) dom.updateFileInput.click();
    });
    dom.updateFileInput.addEventListener('change', () => {
      const files = dom.updateFileInput.files;
      if (!files || files.length === 0) return;
      selectFile(files[0]);
    });
    dom.clearFile.addEventListener('click', clearSelectedFile);
    dom.uploadUpdate.addEventListener('click', startUpload);

    dom.updateDropzone.addEventListener('dragenter', (event) => {
      event.preventDefault();
      if (dom.updateDropzone.disabled) return;
      dom.updateDropzone.classList.add('is-dragover');
    });
    dom.updateDropzone.addEventListener('dragover', (event) => {
      event.preventDefault();
      if (dom.updateDropzone.disabled) return;
      if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
      dom.updateDropzone.classList.add('is-dragover');
    });
    dom.updateDropzone.addEventListener('dragleave', () => {
      dom.updateDropzone.classList.remove('is-dragover');
    });
    dom.updateDropzone.addEventListener('dragend', () => {
      dom.updateDropzone.classList.remove('is-dragover');
    });
    dom.updateDropzone.addEventListener('drop', (event) => {
      event.preventDefault();
      dom.updateDropzone.classList.remove('is-dragover');
      if (dom.updateDropzone.disabled) return;
      const files = event.dataTransfer && event.dataTransfer.files ? Array.from(event.dataTransfer.files) : [];
      if (!files.length) return;
      if (files.length > 1) {
        state.selectedFile = null;
        state.uploadError = '';
        state.fileError = '一次只能上传一个 .zip 更新包。';
        dom.updateFileInput.value = '';
        renderUploadControls();
        return;
      }
      selectFile(files[0]);
    });

    window.addEventListener('dragover', (event) => {
      const types = event.dataTransfer && event.dataTransfer.types ? Array.from(event.dataTransfer.types) : [];
      if (types.includes('Files')) event.preventDefault();
    });
    window.addEventListener('drop', (event) => {
      const target = event.target;
      if (dom.updateDropzone.contains(target)) return;
      const types = event.dataTransfer && event.dataTransfer.types ? Array.from(event.dataTransfer.types) : [];
      if (types.includes('Files')) event.preventDefault();
    });
  }

  function init() {
    bindEvents();
    renderModalControls();
    updateBackupToolbar();
    updateUpdatesToolbar();
    renderUploadControls();
    initialize();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, { once: true });
  else init();
})();
