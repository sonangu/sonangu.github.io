/**
 * 이용승 교수님 홈페이지 — 방문·다운로드 카운터 + 관리자 작업실 API
 * 시트: https://docs.google.com/spreadsheets/d/12beSAYPwUunsRVp7uX4oiqqthxd7BcHajMSMVje5pDM/edit
 *
 * 웹 앱(GET·POST) 엔드포인트 — 배포: 실행 주체 '나', 액세스 '모든 사용자'
 *   ?action=stats                          현재 통계 { ok, visits, downloads:{key:count} }
 *   ?action=visit                          site_visits 1 증가 후 최신 통계
 *   ?action=download&key=paper:<id>:<lang> 해당 논문·판본 1 증가 후 최신 통계
 *
 * 관리자 작업실(/admin.html)은 같은 주소로 POST(Content-Type: text/plain, JSON 본문)한다.
 *   admin_login        { password }                                  → { ok, token, expires_at }
 *   admin_logout       { token }                                     → { ok }
 *   admin_pw_change    { token, current, next }                      → { ok }
 *   admin_notes_list   { token }                                     → { ok, items[] }
 *   admin_notes_save   { token, id?, title, category, status, starred, content }
 *   admin_notes_delete { token, id }
 *   admin_order_get    { token }                                     → { ok, order:{key:{data,updated_at}} }
 *   admin_order_save   { token, key, data }                          → { ok, key, updated_at }
 *   admin_files_list   { token }                                     → { ok, items[] }  (최신순)
 *   admin_files_upload { token, name, mime, data_base64, note }      → { ok, item }      (15MB까지)
 *   admin_files_delete { token, id }                                 → { ok, id, drive_removed }
 *   admin_status       { token? }                                    → { ok, admin, files, server_time }
 *
 * 시트 탭
 *   Counters · DailyLog   방문·다운로드 통계 (2026-11-21부터 사용, 이번 개편에서 손대지 않음)
 *   AdminConfig           key · value · updated_at   (pw_hash · files_folder_id 등)
 *   AdminNotes            id · title · category · status · starred · content · updated_at
 *   AdminOrderDrafts      key · data(JSON) · updated_at  (publications / curations / drafts)
 *   AdminFiles            id · name · mime · size · drive_id · drive_url · note · updated_at
 * 위 네 탭은 처음 요청이 들어올 때 없으면 머리글과 함께 자동으로 만든다.
 *
 * 파일 보관함은 교수님 구글 드라이브의 「이용승_작업실_파일」 폴더에 올린다.
 * (2026-12-04 추가 — 위 액션과 탭이 없으면 이 파일이 예전 버전이다.)
 *
 * CORS 프리플라이트를 피하려고 GET 단일 엔드포인트로 시작했고, 관리자 쓰기는
 * POST + text/plain으로 보낸다. 숫자가 유실되지 않게 LockService로 잠근다.
 */

var SHEET_ID = '12beSAYPwUunsRVp7uX4oiqqthxd7BcHajMSMVje5pDM';
var COUNTERS = 'Counters';
var DAILY = 'DailyLog';
var TZ = 'Asia/Seoul';

/* ---------------- 관리자 탭 · 상수 ---------------- */
var A_CONFIG = 'AdminConfig';
var A_NOTES = 'AdminNotes';
var A_ORDER = 'AdminOrderDrafts';
var A_FILES = 'AdminFiles';

var CONFIG_HEAD = ['key', 'value', 'updated_at'];
var NOTES_HEAD = ['id', 'title', 'category', 'status', 'starred', 'content', 'updated_at'];
var ORDER_HEAD = ['key', 'data', 'updated_at'];
var FILES_HEAD = ['id', 'name', 'mime', 'size', 'drive_id', 'drive_url', 'note', 'updated_at'];

var FILES_FOLDER_NAME = '이용승_작업실_파일';   // 드라이브에 없으면 루트에 만든다
var MAX_FILE_BYTES = 15 * 1024 * 1024;          // 15MB
var MAX_FILE_NOTE = 300;                        // 메모 길이

var DEFAULT_PW = 'yslee2026';          // 첫 로그인 뒤 /admin.html 설정에서 바꾼다
var SESSION_MS = 12 * 60 * 60 * 1000;  // 로그인 유지 12시간
var MAX_NOTE_LEN = 20000;
var MAX_ORDER_LEN = 45000;             // 구글 시트 한 칸 한도(50,000자) 아래로
var MAX_FAIL = 5;                      // 연속 실패 5회면
var LOCK_MS = 5 * 60 * 1000;           // 5분 잠금

/* ---------------- 진입점 ---------------- */

function doGet(e) {
  var p = (e && e.parameter) || {};
  var action = String(p.action || 'stats');
  try {
    if (action === 'stats') return json(stats('stats'));
    if (action === 'visit') return json(bump('site_visits'));
    if (action === 'download') {
      var key = String(p.key || '').trim();
      if (!/^paper:[a-z0-9_-]+:(ko|en|zh)$/.test(key)) return json({ ok: false, error: 'bad_key' });
      return json(bump(key));
    }
    var res = adminDispatch_(action, p);
    if (res) return json(res);
    return json({ ok: false, error: 'unknown_action' });
  } catch (err) {
    return json({ ok: false, error: String((err && err.message) || err) });
  }
}

/**
 * 관리자 작업실용 POST. 본문은 JSON 문자열(text/plain)이며,
 * 혹시 폼 인코딩으로 와도 읽도록 둔다. 기존 통계는 GET만 쓴다.
 */
function doPost(e) {
  var p = {};
  try {
    var body = (e && e.postData && e.postData.contents) || '';
    if (body) {
      try {
        p = JSON.parse(body);
      } catch (errJson) {
        p = parseForm_(body);
      }
    }
  } catch (err) {
    p = {};
  }
  if (!p || typeof p !== 'object') p = {};
  var action = String(p.action || '');
  try {
    var res = adminDispatch_(action, p);
    if (res) return json(res);
    return json({ ok: false, error: 'unknown_action' });
  } catch (err) {
    return json({ ok: false, error: String((err && err.message) || err) });
  }
}

function json(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

/* ---------------- 기존 카운터 (2026-11-21 그대로) ---------------- */

function countersSheet() {
  return SpreadsheetApp.openById(SHEET_ID).getSheetByName(COUNTERS);
}

function stamp() {
  return Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss');
}

function stats(action) {
  var rows = countersSheet().getDataRange().getValues();
  var visits = 0, downloads = {};
  for (var i = 1; i < rows.length; i++) {
    var key = String(rows[i][0]).trim();
    if (!key) continue;
    var n = Number(rows[i][1]) || 0;
    if (key === 'site_visits') visits = n;
    else if (key.indexOf('paper:') === 0) downloads[key] = n;
  }
  return { ok: true, action: action || 'stats', visits: visits, downloads: downloads, updated_at: stamp() };
}

function bump(key) {
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  var count = 0;
  try {
    var sh = countersSheet();
    var values = sh.getDataRange().getValues();
    var row = 0;
    for (var i = 1; i < values.length; i++) {
      if (String(values[i][0]).trim() === key) {
        row = i + 1;
        count = Number(values[i][1]) || 0;
        break;
      }
    }
    count = count + 1;
    if (row > 0) sh.getRange(row, 2, 1, 2).setValues([[count, stamp()]]);
    else sh.appendRow([key, count, stamp()]);
    logDaily(key);
  } finally {
    lock.releaseLock();
  }
  var out = stats(key === 'site_visits' ? 'visit' : 'download');
  out.key = key;
  out.count = count;
  return out;
}

/** 날짜 셀이 날짜형·숫자·문자열 어느 쪽으로 저장돼도 yyyy-MM-dd로 맞춘다 */
function dateKey(v) {
  if (v === null || v === '') return '';
  if (Object.prototype.toString.call(v) === '[object Date]') {
    return Utilities.formatDate(new Date(v.getTime()), TZ, 'yyyy-MM-dd');
  }
  if (typeof v === 'number') {
    return Utilities.formatDate(new Date(Math.round((v - 25569) * 86400000)), 'UTC', 'yyyy-MM-dd');
  }
  var s = String(v).trim();
  var digits = '';
  for (var i = 0; i < s.length; i++) {
    var c = s.charAt(i);
    if (c >= '0' && c <= '9') digits += c;
  }
  if (digits.length >= 8) return digits.slice(0, 4) + '-' + digits.slice(4, 6) + '-' + digits.slice(6, 8);
  return '';
}

/** DailyLog: 하루 한 줄(date · site_visits · downloads · updated_at · note)에 누적 */
function logDaily(key) {
  var sh = SpreadsheetApp.openById(SHEET_ID).getSheetByName(DAILY);
  if (!sh) return;
  var today = Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd');
  var values = sh.getDataRange().getValues();
  var row = 0, visits = 0, dls = 0;
  for (var i = 1; i < values.length; i++) {
    if (dateKey(values[i][0]) === today) {
      row = i + 1;
      visits = Number(values[i][1]) || 0;
      dls = Number(values[i][2]) || 0;
      break;
    }
  }
  if (key === 'site_visits') visits++; else dls++;
  if (row > 0) {
    sh.getRange(row, 2, 1, 3).setValues([[visits, dls, stamp()]]);
  } else {
    // 새 줄의 날짜 칸은 텍스트로 고정해 시트가 날짜로 바꿔 읽지 않게 한다
    var next = sh.getLastRow() + 1;
    sh.getRange(next, 1).setNumberFormat('@');
    sh.getRange(next, 1, 1, 5).setValues([[today, visits, dls, stamp(), '']]);
  }
}

/* ====================================================================
 * 관리자 작업실
 * ==================================================================== */

function adminDispatch_(action, p) {
  var table = {
    admin_login: adminLogin_,
    admin_logout: adminLogout_,
    admin_pw_change: adminPwChange_,
    admin_notes_list: adminNotesList_,
    admin_notes_save: adminNotesSave_,
    admin_notes_delete: adminNotesDelete_,
    admin_order_get: adminOrderGet_,
    admin_order_save: adminOrderSave_,
    admin_files_list: adminFilesList_,
    admin_files_upload: adminFilesUpload_,
    admin_files_delete: adminFilesDelete_,
    admin_status: adminStatus_
  };
  var fn = table[action];
  if (!fn) return null;
  return fn(p || {});
}

/* ---------- 시트·값 도우미 ---------- */

var __ss = null;
function ss_() {
  if (!__ss) __ss = SpreadsheetApp.openById(SHEET_ID);
  return __ss;
}

var __sheets = {};
function ensureSheet_(name, head) {
  if (__sheets[name]) return __sheets[name];
  var sh = ss_().getSheetByName(name);
  if (!sh) sh = ss_().insertSheet(name);
  if (sh.getLastRow() === 0) {
    sh.getRange(1, 1, 1, head.length).setValues([head]);
    sh.getRange(1, 1, 1, head.length).setFontWeight('bold').setBackground('#EDF1EC');
    sh.setFrozenRows(1);
  } else {
    var first = sh.getRange(1, 1, 1, head.length).getValues()[0];
    var blank = true;
    for (var i = 0; i < head.length; i++) {
      if (String(first[i]).trim()) { blank = false; break; }
    }
    if (blank) sh.getRange(1, 1, 1, head.length).setValues([head]);
  }
  __sheets[name] = sh;
  return sh;
}

function readRows_(name, head) {
  var sh = ensureSheet_(name, head);
  var v = sh.getDataRange().getValues();
  var out = [];
  for (var i = 1; i < v.length; i++) {
    var o = {}, any = false;
    for (var j = 0; j < head.length; j++) {
      o[head[j]] = v[i][j];
      if (String(v[i][j]).trim() !== '') any = true;
    }
    if (any) {
      o._row = i + 1;
      out.push(o);
    }
  }
  return out;
}

/** 시트가 문자열을 날짜·숫자로 바꿔 읽어도 화면에는 늘 같은 모양으로 보이게 */
function cellText_(v) {
  if (v === null || v === '') return '';
  if (Object.prototype.toString.call(v) === '[object Date]') {
    return Utilities.formatDate(new Date(v.getTime()), TZ, 'yyyy-MM-dd HH:mm:ss');
  }
  if (typeof v === 'boolean') return v ? 'TRUE' : 'FALSE';
  return String(v);
}

function boolOf_(v) {
  if (v === true) return true;
  var s = String(v === null || v === undefined ? '' : v).trim().toLowerCase();
  return s === 'true' || s === '1' || s === 'yes' || s === 'y' || s === '★';
}

function parseForm_(body) {
  var out = {};
  String(body).split('&').forEach(function (pair) {
    if (!pair) return;
    var i = pair.indexOf('=');
    var k = i < 0 ? pair : pair.slice(0, i);
    var v = i < 0 ? '' : pair.slice(i + 1);
    try {
      out[decodeURIComponent(k.replace(/\+/g, ' '))] = decodeURIComponent(v.replace(/\+/g, ' '));
    } catch (err) {
      out[k] = v;
    }
  });
  return out;
}

/* ---------- 설정(AdminConfig) ---------- */

function cfgGet_(key) {
  var rows = readRows_(A_CONFIG, CONFIG_HEAD);
  for (var i = 0; i < rows.length; i++) {
    if (String(rows[i].key).trim() === key) return cellText_(rows[i].value);
  }
  return '';
}

function cfgSet_(key, value) {
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sh = ensureSheet_(A_CONFIG, CONFIG_HEAD);
    var v = sh.getDataRange().getValues();
    for (var i = 1; i < v.length; i++) {
      if (String(v[i][0]).trim() === key) {
        sh.getRange(i + 1, 2, 1, 2).setValues([[value, stamp()]]);
        return;
      }
    }
    sh.appendRow([key, value, stamp()]);
  } finally {
    lock.releaseLock();
  }
}

/* ---------- 비밀번호 · 세션 ---------- */

function sha256_(text) {
  var bytes = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, String(text), Utilities.Charset.UTF_8);
  var out = '';
  for (var i = 0; i < bytes.length; i++) {
    var b = bytes[i];
    if (b < 0) b += 256;
    out += (b < 16 ? '0' : '') + b.toString(16);
  }
  return out;
}

/** 처음 호출 때 비어 있으면 초기 비밀번호 해시로 채운다 */
function pwHash_() {
  var h = cfgGet_('pw_hash');
  if (!h) {
    h = sha256_(DEFAULT_PW);
    cfgSet_('pw_hash', h);
    cfgSet_('pw_set_at', stamp());
  }
  return h;
}

function ensureAdminTabs_() {
  ensureSheet_(A_CONFIG, CONFIG_HEAD);
  ensureSheet_(A_NOTES, NOTES_HEAD);
  ensureSheet_(A_ORDER, ORDER_HEAD);
  ensureSheet_(A_FILES, FILES_HEAD);
}

function props_() {
  return PropertiesService.getScriptProperties();
}

function newToken_() {
  var a = Utilities.getUuid().replace(/-/g, '');
  var b = Utilities.getUuid().replace(/-/g, '');
  return a + b.slice(0, 12);
}

function purgeSessions_() {
  var ps = props_();
  var all = ps.getProperties();
  var now = Date.now(), drop = [];
  for (var k in all) {
    if (k.indexOf('session:') === 0 && Number(all[k] || 0) < now) drop.push(k);
  }
  for (var i = 0; i < drop.length; i++) ps.deleteProperty(drop[i]);
}

function needToken_(p) {
  var t = String((p && p.token) || '').trim();
  if (!t) return { ok: false, error: 'unauthorized', message: '로그인이 필요합니다.' };
  var until = Number(props_().getProperty('session:' + t) || 0);
  if (!until) return { ok: false, error: 'unauthorized', message: '로그인이 필요합니다.' };
  if (until < Date.now()) {
    props_().deleteProperty('session:' + t);
    return { ok: false, error: 'session_expired', message: '로그인이 만료되었습니다. 다시 로그인해 주세요.' };
  }
  return null;
}

function failState_() {
  var ps = props_();
  var until = Number(ps.getProperty('fail_until') || 0);
  return { blocked: until > Date.now(), until: until };
}

function noteFail_() {
  var ps = props_();
  var n = Number(ps.getProperty('fail_count') || 0) + 1;
  ps.setProperty('fail_count', String(n));
  if (n >= MAX_FAIL) {
    ps.setProperty('fail_until', String(Date.now() + LOCK_MS));
    ps.setProperty('fail_count', '0');
  }
}

function clearFails_() {
  var ps = props_();
  ps.deleteProperty('fail_count');
  ps.deleteProperty('fail_until');
}

/* ---------- 로그인 · 로그아웃 · 비밀번호 변경 ---------- */

function adminLogin_(p) {
  var pw = String(p.password || '');
  if (!pw) return { ok: false, error: 'no_password', message: '비밀번호를 입력해 주세요.' };

  var gate = failState_();
  if (gate.blocked) {
    return {
      ok: false, error: 'too_many_attempts',
      retry_after_ms: Math.max(0, gate.until - Date.now()),
      message: '시도가 너무 많습니다. 잠시 뒤 다시 시도해 주세요.'
    };
  }

  if (sha256_(pw) !== pwHash_()) {
    noteFail_();
    return { ok: false, error: 'bad_password', message: '비밀번호가 맞지 않습니다.' };
  }

  clearFails_();
  ensureAdminTabs_();          // 첫 로그인 때 세 탭이 시트에 보이도록 미리 만든다
  purgeSessions_();
  var token = newToken_();
  var until = Date.now() + SESSION_MS;
  props_().setProperty('session:' + token, String(until));
  return { ok: true, token: token, expires_at: until, ttl_ms: SESSION_MS };
}

function adminLogout_(p) {
  var t = String(p.token || '').trim();
  if (t) props_().deleteProperty('session:' + t);
  return { ok: true };
}

function adminPwChange_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var current = String(p.current || '');
  var next = String(p.next || '');
  if (!current) return { ok: false, error: 'no_current', message: '지금 쓰는 비밀번호를 입력해 주세요.' };
  if (next.length < 8) return { ok: false, error: 'too_short', message: '새 비밀번호는 8자 이상으로 정해 주세요.' };
  if (sha256_(current) !== pwHash_()) {
    return { ok: false, error: 'bad_current', message: '지금 쓰는 비밀번호가 맞지 않습니다.' };
  }
  if (sha256_(next) === sha256_(current)) {
    return { ok: false, error: 'same_password', message: '지금 쓰는 비밀번호와 다르게 정해 주세요.' };
  }

  cfgSet_('pw_hash', sha256_(next));
  cfgSet_('pw_set_at', stamp());

  // 지금 쓰는 세션만 남기고 모두 끊는다
  var keep = String(p.token || '').trim();
  var ps = props_();
  var all = ps.getProperties();
  for (var k in all) {
    if (k.indexOf('session:') === 0 && k !== 'session:' + keep) ps.deleteProperty(k);
  }
  return { ok: true, changed_at: stamp() };
}

/* ---------- 작업 · 기록 · 아이디어 보드 (AdminNotes) ---------- */

function noteOut_(r) {
  return {
    id: cellText_(r.id),
    title: cellText_(r.title),
    category: cellText_(r.category),
    status: cellText_(r.status),
    starred: boolOf_(r.starred),
    content: cellText_(r.content),
    updated_at: cellText_(r.updated_at)
  };
}

function adminNotesList_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var items = readRows_(A_NOTES, NOTES_HEAD).map(noteOut_);
  items.sort(function (a, b) {
    if (a.starred !== b.starred) return a.starred ? -1 : 1;
    var d = String(b.updated_at).localeCompare(String(a.updated_at));
    if (d !== 0) return d;
    return String(b.id).localeCompare(String(a.id));
  });
  return { ok: true, items: items, count: items.length, server_time: stamp() };
}

function adminNotesSave_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var title = String(p.title == null ? '' : p.title).trim();
  var content = String(p.content == null ? '' : p.content);
  if (!title && !content.trim()) {
    return { ok: false, error: 'empty', message: '제목이나 내용을 적어 주세요.' };
  }
  if (title.length > 200) title = title.slice(0, 200);
  if (content.length > MAX_NOTE_LEN) {
    return { ok: false, error: 'too_long', message: '내용이 너무 깁니다. 20,000자 안으로 나눠 적어 주세요.' };
  }

  var category = String(p.category || '').trim().slice(0, 40);
  var status = String(p.status || '').trim().slice(0, 40);
  var starred = !!p.starred;
  var id = String(p.id || '').trim();
  var now = stamp();

  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sh = ensureSheet_(A_NOTES, NOTES_HEAD);
    var v = sh.getDataRange().getValues();
    var row = 0;
    if (id) {
      for (var i = 1; i < v.length; i++) {
        if (String(v[i][0]).trim() === id) { row = i + 1; break; }
      }
    }
    if (row > 0) {
      sh.getRange(row, 2, 1, 5).setValues([[title, category, status, starred, content]]);
      sh.getRange(row, 7).setValue(now);
      return { ok: true, id: id, updated_at: now, created: false };
    }
    id = newToken_().slice(0, 12);
    sh.appendRow([id, title, category, status, starred, content, now]);
    return { ok: true, id: id, updated_at: now, created: true };
  } finally {
    lock.releaseLock();
  }
}

function adminNotesDelete_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var id = String(p.id || '').trim();
  if (!id) return { ok: false, error: 'no_id', message: '지울 기록을 찾지 못했습니다.' };

  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sh = ensureSheet_(A_NOTES, NOTES_HEAD);
    var v = sh.getDataRange().getValues();
    for (var i = 1; i < v.length; i++) {
      if (String(v[i][0]).trim() === id) {
        sh.deleteRow(i + 1);
        return { ok: true, id: id };
      }
    }
    return { ok: false, error: 'not_found', message: '이미 지워졌거나 없는 기록입니다.' };
  } finally {
    lock.releaseLock();
  }
}

/* ---------- 글·논문 순서 · 노출 · 초안 (AdminOrderDrafts) ---------- */

function adminOrderGet_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var rows = readRows_(A_ORDER, ORDER_HEAD);
  var out = {};
  for (var i = 0; i < rows.length; i++) {
    var key = String(rows[i].key).trim();
    if (!key) continue;
    var raw = rows[i].data;
    var data = raw;
    if (typeof raw === 'string' && raw) {
      try { data = JSON.parse(raw); } catch (err) { data = raw; }
    }
    out[key] = { data: data, updated_at: cellText_(rows[i].updated_at) };
  }
  return { ok: true, order: out, server_time: stamp() };
}

function adminOrderSave_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var key = String(p.key || '').trim();
  if (!/^[a-z][a-z0-9_-]{0,40}$/.test(key)) {
    return { ok: false, error: 'bad_key', message: '저장할 항목 이름이 올바르지 않습니다.' };
  }
  var data = p.data;
  if (data === undefined || data === null) {
    return { ok: false, error: 'no_data', message: '저장할 내용이 비어 있습니다.' };
  }
  var text = typeof data === 'string' ? data : JSON.stringify(data);
  if (text.length > MAX_ORDER_LEN) {
    return { ok: false, error: 'too_long', message: '저장할 내용이 너무 큽니다. 새 글 초안을 나눠 저장해 주세요.' };
  }

  var now = stamp();
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sh = ensureSheet_(A_ORDER, ORDER_HEAD);
    var v = sh.getDataRange().getValues();
    for (var i = 1; i < v.length; i++) {
      if (String(v[i][0]).trim() === key) {
        sh.getRange(i + 1, 1).setNumberFormat('@');
        sh.getRange(i + 1, 2, 1, 2).setNumberFormat('@').setValues([[text, now]]);
        return { ok: true, key: key, updated_at: now };
      }
    }
    var next = sh.getLastRow() + 1;
    sh.getRange(next, 1).setNumberFormat('@');
    sh.getRange(next, 1, 1, 3).setNumberFormat('@').setValues([[key, text, now]]);
    return { ok: true, key: key, updated_at: now };
  } finally {
    lock.releaseLock();
  }
}

/* ---------- 파일 보관함 (AdminFiles + 드라이브 폴더) ---------- */

/**
 * 저장 폴더를 찾는다. AdminConfig의 files_folder_id → 같은 이름의 폴더 → 없으면 루트에 만든다.
 * cfgSet_이 자체적으로 잠그므로 이 함수는 LockService 없이 먼저 부를 것.
 */
function filesFolder_() {
  var id = cfgGet_('files_folder_id');
  if (id) {
    try { return DriveApp.getFolderById(id); } catch (err) { /* 지워졌으면 다시 찾는다 */ }
  }
  var folder = null;
  try {
    var it = DriveApp.getFoldersByName(FILES_FOLDER_NAME);
    if (it.hasNext()) folder = it.next();
  } catch (err) { folder = null; }
  if (!folder) folder = DriveApp.createFolder(FILES_FOLDER_NAME);
  try { cfgSet_('files_folder_id', folder.getId()); } catch (err) {}
  return folder;
}

function fileOut_(r) {
  var size = Number(r.size);
  return {
    id: cellText_(r.id),
    name: cellText_(r.name),
    mime: cellText_(r.mime),
    size: isNaN(size) ? 0 : size,
    drive_id: cellText_(r.drive_id),
    drive_url: cellText_(r.drive_url),
    note: cellText_(r.note),
    updated_at: cellText_(r.updated_at)
  };
}

function adminFilesList_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var rows = readRows_(A_FILES, FILES_HEAD);
  var items = rows.map(fileOut_);
  // 최신순 — 같은 초에 올린 파일은 시트의 아래 줄(나중에 올린 것)이 위로
  var order = {};
  for (var k = 0; k < rows.length; k++) order[items[k].id] = rows[k]._row || 0;
  items.sort(function (a, b) {
    var d = String(b.updated_at).localeCompare(String(a.updated_at));
    if (d !== 0) return d;
    if (order[a.id] !== order[b.id]) return order[b.id] - order[a.id];
    return String(b.id).localeCompare(String(a.id));
  });
  var total = 0;
  for (var i = 0; i < items.length; i++) total += items[i].size;
  return { ok: true, items: items, count: items.length, total_bytes: total, server_time: stamp() };
}

function adminFilesUpload_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var name = String(p.name == null ? '' : p.name).trim().replace(/[\/\\]/g, '-');
  if (!name) return { ok: false, error: 'no_name', message: '파일 이름을 읽지 못했습니다. 다시 골라 주세요.' };
  if (name.length > 180) name = name.slice(0, 180);
  var mime = String(p.mime || '').trim() || 'application/octet-stream';
  if (mime.length > 120) mime = mime.slice(0, 120);
  var note = String(p.note == null ? '' : p.note).trim().slice(0, MAX_FILE_NOTE);

  var data = String(p.data_base64 == null ? '' : p.data_base64);
  var cut = data.indexOf('base64,');
  if (data.slice(0, 5) === 'data:' && cut > 0) data = data.slice(cut + 7);
  data = data.replace(/[\s]/g, '');
  if (!data) return { ok: false, error: 'no_data', message: '파일 내용이 비어 있습니다.' };

  // 디코딩 전에 크기를 어림한다(15MB 넘으면 메모리부터 아낀다)
  var pad = 0;
  if (data.charAt(data.length - 1) === '=') pad++;
  if (data.length > 1 && data.charAt(data.length - 2) === '=') pad++;
  var bytes = Math.floor(data.length * 3 / 4) - pad;
  if (bytes > MAX_FILE_BYTES) {
    return {
      ok: false, error: 'file_too_large',
      size: bytes, limit: MAX_FILE_BYTES,
      message: '15MB를 넘는 파일은 올릴 수 없습니다. (이 파일 약 ' + Math.round(bytes / 1048576) + 'MB)'
    };
  }

  var blob;
  try {
    blob = Utilities.newBlob(Utilities.base64Decode(data), mime, name);
  } catch (err) {
    return { ok: false, error: 'bad_data', message: '파일 내용을 읽지 못했습니다. 다시 시도해 주세요.' };
  }

  var folder;
  try {
    folder = filesFolder_();
  } catch (err) {
    return { ok: false, error: 'drive_unavailable', message: '구글 드라이브 폴더를 열지 못했습니다. 드라이브 권한을 한 번 허용해 주세요.' };
  }

  var file;
  try {
    file = folder.createFile(blob);
  } catch (err) {
    return { ok: false, error: 'drive_failed', message: '드라이브에 저장하지 못했습니다. ' + String((err && err.message) || err) };
  }

  var id = newToken_().slice(0, 12);
  var now = stamp();
  var size = 0;
  try { size = Number(file.getSize()) || bytes; } catch (err) { size = bytes; }
  var url = '';
  try { url = file.getUrl(); } catch (err) { url = 'https://drive.google.com/file/d/' + file.getId() + '/view'; }

  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sh = ensureSheet_(A_FILES, FILES_HEAD);
    sh.appendRow([id, name, mime, size, file.getId(), url, note, now]);
  } finally {
    lock.releaseLock();
  }

  return {
    ok: true,
    item: { id: id, name: name, mime: mime, size: size, drive_id: file.getId(), drive_url: url, note: note, updated_at: now }
  };
}

function adminFilesDelete_(p) {
  var bad = needToken_(p);
  if (bad) return bad;

  var id = String(p.id || '').trim();
  if (!id) return { ok: false, error: 'no_id', message: '지울 파일을 찾지 못했습니다.' };

  var driveId = '';
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sh = ensureSheet_(A_FILES, FILES_HEAD);
    var v = sh.getDataRange().getValues();
    var row = 0;
    for (var i = 1; i < v.length; i++) {
      if (String(v[i][0]).trim() === id) { row = i + 1; driveId = String(v[i][4] || '').trim(); break; }
    }
    if (!row) return { ok: false, error: 'not_found', message: '이미 지워졌거나 없는 파일입니다.' };
    sh.deleteRow(row);
  } finally {
    lock.releaseLock();
  }

  // 드라이브 파일은 휴지통으로. 실패해도 목록 삭제는 끝난 것으로 본다.
  var trashed = false, driveError = '';
  if (driveId) {
    try {
      DriveApp.getFileById(driveId).setTrashed(true);
      trashed = true;
    } catch (err) {
      driveError = String((err && err.message) || err);
    }
  }
  return { ok: true, id: id, drive_removed: trashed, drive_error: driveError };
}

/* ---------- 연동 상태 ---------- */

function adminStatus_(p) {
  var out = { ok: true, admin: true, files: true, server_time: stamp(), tz: TZ, sheet_id: SHEET_ID };
  if (needToken_(p)) return out;   // 토큰 없이도 '이 버전이 관리자를 아는지'만 알려 준다

  ensureAdminTabs_();
  var notes = readRows_(A_NOTES, NOTES_HEAD);
  var order = readRows_(A_ORDER, ORDER_HEAD);
  var keys = order.map(function (r) { return String(r.key).trim(); });
  out.notes = notes.length;
  out.starred = notes.filter(function (r) { return boolOf_(r.starred); }).length;
  out.order_keys = keys;
  out.files_count = readRows_(A_FILES, FILES_HEAD).length;
  out.pw_set_at = cfgGet_('pw_set_at');
  out.sessions = 0;
  var all = props_().getProperties();
  for (var k in all) if (k.indexOf('session:') === 0) out.sessions++;
  return out;
}
