/**
 * 이용승 교수님 홈페이지 — 방문·다운로드 카운터 + 관리자 작업실 API
 * 시트: https://docs.google.com/spreadsheets/d/12beSAYPwUunsRVp7uX4oiqqthxd7BcHajMSMVje5pDM/edit
 *
 * 웹 앱(GET·POST) 엔드포인트 — 배포: 실행 주체 '나', 액세스 '모든 사용자'
 *   ?action=stats                          현재 통계 { ok, visits, downloads:{key:count} }
 *   ?action=visit                          site_visits 1 증가 후 최신 통계
 *   ?action=visit&ref=<bucket>&path=<상대경로>  + 익명 유입경로 RefLog 1 증가 (ref·path는 선택)
 *   ?action=ref&ref=<bucket>&path=<상대경로>    RefLog만 1 증가 (site_visits는 그대로)
 *   ?action=refstats&days=30               RefLog 읽기 전용 요약 { ok, since, total, sources, paths }
 *   ?action=download&key=paper:<id>:<lang> 해당 논문·판본 1 증가 후 최신 통계
 *
 * 익명 유입경로(2026-12-29 추가): 쿠키·IP 주소·전체 쿼리스트링·사용자 식별자 없이
 * document.referrer의 호스트만 버킷(ref)으로, 현재 경로(pathname)만 path로 받는다.
 * ref 파라미터가 없는 예전 클라이언트는 RefLog를 건드리지 않는다(하위 호환).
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
 * 관상 분석실(/gwansang.html) 서버 프록시 — Gemini API 키를 코드·브라우저에 두지 않고 대행한다.
 *   gwansangStatus     {}                                            → { ok, key_set, key_masked?, daily_limit, used_today, remaining, date, invite_required }
 *   gwansangSetKey     { token | password, key | remove, daily_limit?, invite_code? } → { ok, key_set, key_masked?, invite_required? }
 *   gwansangAnalyze    { models?, contents | (prompt+images), generationConfig?, safetySettings?, invite_code?, token? }
 *                                                                    → { ok, model, text, finishReason, usage, tried, used_today, remaining }
 *   (키는 PropertiesService 스크립트 속성 GEMINI_API_KEY 에만 둔다. 일일 한도는 기본 50회, Asia/Seoul 날짜 기준.)
 *   (초대 코드는 스크립트 속성 GWANSANG_INVITE_CODE. 속성이 없으면 기본값 '1010', 빈 문자열로 두면 잠금 해제.)
 *   (초대 코드가 맞지 않으면 gwansangAnalyze 는 bad_invite. 유효한 관리자 token 이 함께 오면 예외로 통과한다.)
 *
 * 시트 탭
 *   Counters · DailyLog   방문·다운로드 통계 (2026-11-21부터 사용, 이번 개편에서 손대지 않음)
 *   RefLog                date · source · path · count · updated_at  (익명 유입경로, 하루×출처×경로 한 줄)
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
var REFLOG = 'RefLog';
var TZ = 'Asia/Seoul';

/* 익명 유입경로(RefLog) — 쿠키·IP·식별자 없음. 서버에서도 허용 버킷만 받는다. */
var REFLOG_HEAD = ['date', 'source', 'path', 'count', 'updated_at'];
var REF_SOURCES = ['direct', 'google', 'naver', 'daum', 'bing', 'yahoo', 'duckduckgo', 'scholar',
  'kci', 'riss', 'orcid', 'linkedin', 'youtube', 'facebook', 'x', 'instagram', 'threads',
  'kakaotalk', 'internal'];
var REF_PATH_MAX = 120;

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
    if (action === 'visit') return json(bump('site_visits', normRef_(p.ref), normPath_(p.path)));
    if (action === 'ref') return json(countRef_(normRef_(p.ref), normPath_(p.path)));
    if (action === 'refstats') return json(refStats_(p.days));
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

function bump(key, ref, path) {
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
    /* RefLog 기록이 실패해도 방문·다운로드 카운터 응답은 깨지지 않게 조용히 넘긴다 */
    try { if (ref) refLog_(ref, path); } catch (errRef) {}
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

/* ---------------- 익명 유입경로 RefLog (2026-12-29) ---------------- */

/** 클라이언트가 보낸 ref를 서버에서 한 번 더 검증한다.
 *  - 파라미터가 없으면 '' → 기록하지 않음(예전 클라이언트와 호환)
 *  - 빈 값은 direct, 허용 버킷은 그대로, 그 밖에는 안전한 'other:<host>'만 허용 */
function normRef_(raw) {
  if (raw === undefined || raw === null) return '';
  var s = String(raw).trim().toLowerCase();
  if (!s) return 'direct';
  if (REF_SOURCES.indexOf(s) > -1) return s;
  if (s.indexOf('other:') === 0) {
    var h = s.slice(6).replace(/[^a-z0-9.\-]/g, '');
    h = h.replace(/^\.+|\.+$/g, '');
    if (!h || h.length > 60 || h.indexOf('.') < 1 || h.indexOf('..') > -1) return '';
    if (/^\d{1,3}(\.\d{1,3}){3}$/.test(h)) return '';   /* IP 주소 형태는 버린다 */
    return 'other:' + h;
  }
  return '';
}

/** 경로는 상대 경로(pathname)만, 쿼리·해시를 떼고 안전한 문자만 남겨 120자로 자른다 */
function normPath_(raw) {
  var s = String(raw === undefined || raw === null ? '' : raw);
  s = s.split('#')[0].split('?')[0];
  s = s.replace(/\/{2,}/g, '/');
  if (s.charAt(0) !== '/') s = '/' + s;
  s = s.replace(/[^A-Za-z0-9._\/~%\-]/g, '');
  if (s.length > REF_PATH_MAX) s = s.slice(0, REF_PATH_MAX);
  return s || '/';
}

/** RefLog: 오늘(KST) 날짜 × source × path 한 줄의 count를 1 늘린다. 호출자가 이미 Lock을 잡고 있어야 한다. */
function refLog_(ref, path) {
  if (!ref) return false;
  path = normPath_(path);
  var sh = ensureSheet_(REFLOG, REFLOG_HEAD);
  var today = Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd');
  var v = sh.getDataRange().getValues();
  var row = 0, count = 0;
  for (var i = 1; i < v.length; i++) {
    if (dateKey(v[i][0]) === today && String(v[i][1]).trim() === ref && String(v[i][2]).trim() === path) {
      row = i + 1;
      count = Number(v[i][3]) || 0;
      break;
    }
  }
  count++;
  if (row > 0) {
    sh.getRange(row, 4, 1, 2).setValues([[count, stamp()]]);
  } else {
    var next = sh.getLastRow() + 1;
    if (next > sh.getMaxRows()) sh.insertRowsAfter(sh.getMaxRows(), 500);   /* 행이 차면 500행씩 늘린다 */
    sh.getRange(next, 1).setNumberFormat('@');
    sh.getRange(next, 1, 1, 5).setValues([[today, ref, path, count, stamp()]]);
  }
  return true;
}

/** ?action=ref — RefLog만 올린다. site_visits·DailyLog는 건드리지 않는다. */
function countRef_(ref, path) {
  if (!ref) return { ok: true, action: 'ref', skipped: true };
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    refLog_(ref, path);
  } finally {
    lock.releaseLock();
  }
  return { ok: true, action: 'ref' };
}

/** ?action=refstats — 최근 N일(기본 30일) RefLog를 읽기 전용으로 합산 */
function refStats_(daysRaw) {
  var days = Number(daysRaw) || 30;
  if (days < 1) days = 1;
  if (days > 365) days = 365;
  var since = Utilities.formatDate(new Date(Date.now() - (days - 1) * 86400000), TZ, 'yyyy-MM-dd');
  var sh = ss_().getSheetByName(REFLOG);
  var bySource = {}, byPath = {}, total = 0;
  if (sh) {
    var v = sh.getDataRange().getValues();
    for (var i = 1; i < v.length; i++) {
      var d = dateKey(v[i][0]);
      if (!d || d < since) continue;
      var source = String(v[i][1] || '').trim();
      var path = String(v[i][2] || '').trim();
      var n = Number(v[i][3]) || 0;
      if (!source || !n) continue;
      total += n;
      bySource[source] = (bySource[source] || 0) + n;
      var pk = source + ' ' + path;
      if (!byPath[pk]) byPath[pk] = { source: source, path: path, count: 0 };
      byPath[pk].count += n;
    }
  }
  var paths = [];
  for (var k in byPath) paths.push(byPath[k]);
  paths.sort(function (a, b) { return b.count - a.count; });
  return { ok: true, action: 'refstats', days: days, since: since, total: total,
           sources: bySource, paths: paths.slice(0, 50), updated_at: stamp() };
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
    admin_status: adminStatus_,
    gwansangStatus: gwansangStatus_,
    gwansangSetKey: gwansangSetKey_,
    gwansangAnalyze: gwansangAnalyze_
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

/* ====================================================================
 * 관상 분석실 — Gemini 서버 프록시 (2026-12-18 추가)
 *   방문자는 Gemini API 키 없이도 gwansangAnalyze 로 판독을 돌린다.
 *   키는 PropertiesService 스크립트 속성(GEMINI_API_KEY)에만 저장하고 응답에 절대 싣지 않는다.
 *   하루 호출 한도(기본 50회, Asia/Seoul 날짜)는 스크립트 속성 GWANSANG_USAGE 에 적는다.
 * ==================================================================== */

var GWANSANG_KEY_PROP = 'GEMINI_API_KEY';
var GWANSANG_KEY_AT_PROP = 'GEMINI_API_KEY_SET_AT';
var GWANSANG_USAGE_PROP = 'GWANSANG_USAGE';
var GWANSANG_LIMIT_PROP = 'GWANSANG_DAILY_LIMIT';
var GWANSANG_INVITE_PROP = 'GWANSANG_INVITE_CODE';
var GWANSANG_INVITE_DEFAULT = '1010';           // 스크립트 속성이 없을 때 쓰는 기본 초대 코드(빈 문자열로 두면 요구하지 않는다)
var GWANSANG_DAILY_LIMIT_DEFAULT = 50;          // 하루 공용 판독 횟수 상한(관리자가 GWANSANG_DAILY_LIMIT 또는 gwansangSetKey.daily_limit 으로 바꿀 수 있다)
var GWANSANG_DAILY_LIMIT_MAX = 500;
var GWANSANG_MODELS = ['gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash', 'gemini-flash-latest'];
var GWANSANG_MAX_MODELS = 6;
var GWANSANG_MAX_BODY_CHARS = 20 * 1024 * 1024;  // 사진 포함 요청 본문 상한(20MB)
var GWANSANG_DEADLINE_MS = 80000;                // 한 번의 대행 실행에서 Gemini 호출에 쓰는 전체 마감(80초 · 앱의 요청 상한 안쪽)
var GWANSANG_SECOND_PASS_BEFORE_MS = 40000;      // 한 바퀴 실패 뒤 혼잡 재시도는 이 시간 전에만
var GWANSANG_API_BASE = 'https://generativelanguage.googleapis.com/v1beta/models/';
var GWANSANG_DEFAULT_SAFETY = [
  { category: 'HARM_CATEGORY_HARASSMENT', threshold: 'BLOCK_ONLY_HIGH' },
  { category: 'HARM_CATEGORY_HATE_SPEECH', threshold: 'BLOCK_ONLY_HIGH' },
  { category: 'HARM_CATEGORY_SEXUALLY_EXPLICIT', threshold: 'BLOCK_ONLY_HIGH' },
  { category: 'HARM_CATEGORY_DANGEROUS_CONTENT', threshold: 'BLOCK_ONLY_HIGH' }
];

function gwansangToday_() {
  return Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd');
}

function gwansangMaskKey_(key) {
  var k = String(key || '');
  if (k.length <= 8) return k ? '••••' : '';
  return k.slice(0, 4) + '…' + k.slice(-4);
}

/** 스크립트 속성 GWANSANG_INVITE_CODE 원문 — 속성이 없으면 null, 있으면 다듬은 문자열(빈 문자열이면 잠금 해제). */
function gwansangInviteRaw_() {
  var raw = props_().getProperty(GWANSANG_INVITE_PROP);
  if (raw === null || raw === undefined) return null;
  return String(raw).trim();
}

/** 지금 적용되는 초대 코드. 속성이 없으면 기본값 '1010', 빈 문자열이면 ''(요구하지 않음). */
function gwansangInviteCode_() {
  var raw = gwansangInviteRaw_();
  return raw === null ? GWANSANG_INVITE_DEFAULT : raw;
}

function gwansangLimit_() {
  var n = Number(props_().getProperty(GWANSANG_LIMIT_PROP) || 0);
  if (!n || n < 1) n = GWANSANG_DAILY_LIMIT_DEFAULT;
  if (n > GWANSANG_DAILY_LIMIT_MAX) n = GWANSANG_DAILY_LIMIT_MAX;
  return Math.round(n);
}

function gwansangUsage_() {
  var today = gwansangToday_();
  var raw = props_().getProperty(GWANSANG_USAGE_PROP);
  var u = null;
  try { u = JSON.parse(raw || 'null'); } catch (err) { u = null; }
  if (!u || u.date !== today) return { date: today, count: 0 };
  return { date: today, count: Math.max(0, Math.floor(Number(u.count) || 0)) };
}

/** LockService 안에서 오늘 사용량을 1 늘린다. 한도를 넘으면 늘리지 않고 거절한다. */
function gwansangTake_(limit) {
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var today = gwansangToday_();
    var raw = props_().getProperty(GWANSANG_USAGE_PROP);
    var u = null;
    try { u = JSON.parse(raw || 'null'); } catch (err) { u = null; }
    if (!u || u.date !== today) u = { date: today, count: 0 };
    u.count = Math.max(0, Math.floor(Number(u.count) || 0));
    if (u.count >= limit) return { ok: false, date: today, used: u.count, limit: limit };
    u.count = u.count + 1;
    props_().setProperty(GWANSANG_USAGE_PROP, JSON.stringify({ date: today, count: u.count }));
    return { ok: true, date: today, used: u.count, limit: limit };
  } finally {
    lock.releaseLock();
  }
}

/** 실패로 끝난 호출은 오늘 사용량에서 하나 돌려준다(오늘 날짜이고 0보다 클 때만). */
function gwansangRefund_() {
  var lock = LockService.getScriptLock();
  try {
    lock.waitLock(20000);
    var today = gwansangToday_();
    var raw = props_().getProperty(GWANSANG_USAGE_PROP);
    var u = null;
    try { u = JSON.parse(raw || 'null'); } catch (err) { u = null; }
    if (u && u.date === today) {
      u.count = Math.max(0, (Math.floor(Number(u.count) || 0)) - 1);
      props_().setProperty(GWANSANG_USAGE_PROP, JSON.stringify({ date: today, count: u.count }));
    }
  } catch (err) {
  } finally {
    try { lock.releaseLock(); } catch (err2) {}
  }
}

/* ---------- 상태 · 키 등록 ---------- */

function gwansangStatus_(p) {
  var ps = props_();
  var key = String(ps.getProperty(GWANSANG_KEY_PROP) || '').trim();
  var limit = gwansangLimit_();
  var u = gwansangUsage_();
  var out = {
    ok: true, action: 'gwansangStatus',
    key_set: !!key,
    invite_required: !!gwansangInviteCode_(),
    daily_limit: limit,
    used_today: u.count,
    remaining: Math.max(0, limit - u.count),
    date: u.date,
    models: GWANSANG_MODELS.slice(),
    server_time: stamp()
  };
  /* 관리자 토큰이 살아 있으면 마스킹된 키와 설정 시각을 덧붙인다(키 원문은 어느 경우에도 싣지 않는다). */
  var t = String((p && p.token) || '').trim();
  if (t && !needToken_({ token: t })) {
    out.admin = true;
    out.limit_default = GWANSANG_DAILY_LIMIT_DEFAULT;
    out.limit_max = GWANSANG_DAILY_LIMIT_MAX;
    out.key_updated_at = String(ps.getProperty(GWANSANG_KEY_AT_PROP) || '');
    out.invite_default = gwansangInviteRaw_() === null;
    if (key) out.key_masked = gwansangMaskKey_(key);
  }
  return out;
}

function gwansangSetKey_(p) {
  p = p || {};
  var authed = false;

  var t = String(p.token || '').trim();
  if (t) {
    if (needToken_({ token: t })) {
      return { ok: false, error: 'unauthorized', message: '관리자 로그인이 필요합니다. 다시 로그인해 주세요.' };
    }
    authed = true;
  } else if (p.password !== undefined && p.password !== null) {
    var pw = String(p.password);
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
    authed = true;
  }
  if (!authed) {
    return { ok: false, error: 'unauthorized', message: '관리자 로그인이 필요합니다.' };
  }

  var ps = props_();
  var now = stamp();

  /* 지우기 */
  if (p.remove === true || p.clear === true || String(p.mode || '') === 'clear') {
    ps.deleteProperty(GWANSANG_KEY_PROP);
    ps.deleteProperty(GWANSANG_KEY_AT_PROP);
    return { ok: true, action: 'gwansangSetKey', key_set: false, removed: true, updated_at: now, invite_required: !!gwansangInviteCode_() };
  }

  /* 초대 코드 변경(선택) — 미전달이면 기존 값 유지, 빈 문자열이면 초대 코드 요구를 끈다. */
  var inviteTouched = false;
  var inviteVal = '';
  if (p.invite_code !== undefined && p.invite_code !== null) {
    inviteVal = String(p.invite_code).trim();
    if (inviteVal.length > 40 || /\s/.test(inviteVal)) {
      return { ok: false, error: 'bad_invite_code', message: '초대 코드는 공백 없이 40자 이하로 정해 주세요.' };
    }
    inviteTouched = true;
  }

  var key = String(p.key == null ? '' : p.key).replace(/\s+/g, '');
  if (!key) {
    /* 키 없이 초대 코드만 바꾸는 요청 */
    if (inviteTouched) {
      ps.setProperty(GWANSANG_INVITE_PROP, inviteVal);
      return {
        ok: true, action: 'gwansangSetKey', invite_updated: true,
        key_set: !!String(ps.getProperty(GWANSANG_KEY_PROP) || '').trim(),
        invite_required: !!gwansangInviteCode_(), invite_default: gwansangInviteRaw_() === null,
        updated_at: now, daily_limit: gwansangLimit_()
      };
    }
    return { ok: false, error: 'no_key', message: '저장할 Gemini API 키를 입력해 주세요.' };
  }
  if (key.length < 20 || key.length > 200 || !/^[A-Za-z0-9_.\-]+$/.test(key)) {
    return { ok: false, error: 'bad_key', message: 'Gemini API 키 형식이 아닙니다. AI Studio에서 복사한 키를 넣어 주세요.' };
  }
  if (/^(AIza|AQ\.)/i.test(key) === false && key.length < 30) {
    return { ok: false, error: 'bad_key', message: 'Gemini API 키 형식이 아닙니다. AI Studio에서 복사한 키를 넣어 주세요.' };
  }

  var lim = null;
  if (p.daily_limit !== undefined && p.daily_limit !== null && p.daily_limit !== '') {
    lim = Math.round(Number(p.daily_limit));
    if (!(lim >= 1 && lim <= GWANSANG_DAILY_LIMIT_MAX)) {
      return { ok: false, error: 'bad_limit', message: '하루 한도는 1~' + GWANSANG_DAILY_LIMIT_MAX + '회 사이로 정해 주세요.' };
    }
  }

  ps.setProperty(GWANSANG_KEY_PROP, key);
  ps.setProperty(GWANSANG_KEY_AT_PROP, now);
  if (lim !== null) ps.setProperty(GWANSANG_LIMIT_PROP, String(lim));
  if (inviteTouched) ps.setProperty(GWANSANG_INVITE_PROP, inviteVal);

  return {
    ok: true, action: 'gwansangSetKey', key_set: true,
    key_masked: gwansangMaskKey_(key), updated_at: now, daily_limit: gwansangLimit_(),
    invite_required: !!gwansangInviteCode_(), invite_default: gwansangInviteRaw_() === null
  };
}

/* ---------- 대행 판독 ---------- */

function gwansangJson_(text) {
  try { var v = JSON.parse(String(text || '')); return (v && typeof v === 'object') ? v : null; } catch (err) { return null; }
}

function gwansangModelList_(asked) {
  var list = [];
  if (asked instanceof Array) {
    for (var i = 0; i < asked.length; i++) {
      var m = String(asked[i] || '').trim();
      if (!m || m.length > 60) continue;
      if (!/^[A-Za-z0-9._\-]+$/.test(m)) continue;
      if (list.indexOf(m) < 0) list.push(m);
    }
  } else if (typeof asked === 'string' && asked) {
    return gwansangModelList_([asked]);
  }
  if (!list.length) list = GWANSANG_MODELS.slice();
  return list.slice(0, GWANSANG_MAX_MODELS);
}

/** 프론트에서 받은 contents(또는 prompt+images)를 Gemini 요청 모양으로 정리한다. */
function gwansangContents_(p) {
  var out = [];
  if (p.contents instanceof Array && p.contents.length) {
    for (var i = 0; i < p.contents.length && i < 4; i++) {
      var c = p.contents[i] || {};
      var src = c.parts instanceof Array ? c.parts : [];
      var parts = [];
      for (var j = 0; j < src.length && parts.length < 12; j++) {
        var pt = src[j] || {};
        if (typeof pt.text === 'string' && pt.text) {
          parts.push({ text: pt.text });
        } else if (pt.inline_data && pt.inline_data.data) {
          var d = String(pt.inline_data.data).replace(/\s+/g, '');
          if (d) parts.push({ inline_data: { mime_type: String(pt.inline_data.mime_type || 'image/jpeg'), data: d } });
        }
      }
      if (parts.length) out.push({ role: c.role === 'model' ? 'model' : 'user', parts: parts });
    }
    return out;
  }
  if (typeof p.prompt === 'string' && p.prompt) {
    var parts2 = [{ text: p.prompt }];
    var imgs = p.images instanceof Array ? p.images : [];
    for (var k = 0; k < imgs.length && k < 8; k++) {
      if (imgs[k] && imgs[k].data) {
        var dd = String(imgs[k].data).replace(/\s+/g, '');
        if (dd) parts2.push({ inline_data: { mime_type: String(imgs[k].mime || imgs[k].mime_type || 'image/jpeg'), data: dd } });
      }
    }
    out.push({ role: 'user', parts: parts2 });
  }
  return out;
}

function gwansangHasImage_(contents) {
  for (var i = 0; i < contents.length; i++) {
    var ps = (contents[i] && contents[i].parts) || [];
    for (var j = 0; j < ps.length; j++) {
      if (ps[j] && ps[j].inline_data && ps[j].inline_data.data) return true;
    }
  }
  return false;
}

function gwansangGenConfig_(p) {
  var src = (p.generationConfig && typeof p.generationConfig === 'object') ? p.generationConfig : {};
  var gc = {};
  var allow = ['temperature', 'topP', 'topK', 'candidateCount', 'maxOutputTokens', 'responseMimeType', 'responseSchema', 'thinkingConfig', 'stopSequences'];
  for (var i = 0; i < allow.length; i++) {
    var k = allow[i];
    if (src[k] !== undefined && src[k] !== null) gc[k] = src[k];
  }
  if (!gc.temperature && gc.temperature !== 0) gc.temperature = 0.55;
  if (!gc.topP) gc.topP = 0.95;
  if (!gc.maxOutputTokens) gc.maxOutputTokens = 4096;
  if (Number(gc.maxOutputTokens) > 16384) gc.maxOutputTokens = 16384;
  if (!gc.responseMimeType) gc.responseMimeType = 'application/json';
  return gc;
}

function gwansangSafety_(p) {
  var src = (p.safetySettings instanceof Array) ? p.safetySettings : null;
  if (!src || !src.length) return GWANSANG_DEFAULT_SAFETY;
  var out = [];
  for (var i = 0; i < src.length && i < 8; i++) {
    var s = src[i] || {};
    if (s.category && s.threshold) out.push({ category: String(s.category), threshold: String(s.threshold) });
  }
  return out.length ? out : GWANSANG_DEFAULT_SAFETY;
}

function gwansangCapsGet_(model) {
  try {
    if (typeof CacheService === 'undefined') return {};
    var raw = CacheService.getScriptCache().get('gwansang:cap:' + model);
    if (!raw) return {};
    var o = JSON.parse(raw);
    return (o && typeof o === 'object') ? o : {};
  } catch (err) { return {}; }
}

function gwansangCapsSet_(model, opt) {
  try {
    if (typeof CacheService === 'undefined') return;
    CacheService.getScriptCache().put('gwansang:cap:' + model,
      JSON.stringify({ s: !!opt.schema, t: !!opt.thinking, h: !!opt.temp1 }), 21600);
  } catch (err) {}
}

function gwansangPost_(key, model, body) {
  var url = GWANSANG_API_BASE + encodeURIComponent(model) + ':generateContent';
  try {
    var res = UrlFetchApp.fetch(url, {
      method: 'post',
      contentType: 'application/json',
      headers: { 'x-goog-api-key': key },
      payload: JSON.stringify(body),
      muteHttpExceptions: true,
      followRedirects: true
    });
    var code = 0, text = '';
    try { code = Number(res.getResponseCode()) || 0; } catch (err) { code = 0; }
    try { text = String(res.getContentText() || ''); } catch (err) { text = ''; }
    return { status: code, text: text };
  } catch (err) {
    return { status: 0, text: '', error: String((err && err.message) || err) };
  }
}

function gwansangBodyWith_(base, opt) {
  var gc = {};
  for (var k in base.gc) gc[k] = base.gc[k];
  if (opt.temp1) gc.temperature = 1;
  if (!opt.schema) delete gc.responseSchema;
  if (!opt.thinking) delete gc.thinkingConfig;
  var body = { contents: base.contents, generationConfig: gc };
  if (base.safety && base.safety.length) body.safetySettings = base.safety;
  return body;
}

function gwansangCandidateText_(cand) {
  if (!cand || !cand.content || !(cand.content.parts instanceof Array)) return '';
  var txt = '';
  for (var i = 0; i < cand.content.parts.length; i++) {
    var pt = cand.content.parts[i];
    if (!pt || pt.thought === true) continue;
    if (typeof pt.text === 'string' && pt.text) txt += pt.text;
  }
  return txt;
}

/**
 * 모델 하나를 시도한다. 400이 오면 거절당한 옵션(thinkingConfig·responseSchema·temperature)을
 * 하나씩 떼고 다시 보내고, 503·429·끊김·빈 응답은 그 모델을 접고 다음 모델로 넘긴다.
 */
function gwansangTryModel_(key, model, base, started) {
  var caps = gwansangCapsGet_(model);
  var opt = { schema: caps.s !== false, thinking: caps.t !== false, temp1: caps.h === true };
  var seen = {};
  var out = { model: model, status: 0, reason: '', error: '', attempts: 0 };
  for (var round = 0; round < 5; round++) {
    if (Date.now() - started > GWANSANG_DEADLINE_MS) { out.reason = out.reason || 'deadline'; return out; }
    var tag = (opt.schema ? 'S' : '-') + (opt.thinking ? 'T' : '-') + (opt.temp1 ? 'H' : '-');
    if (seen[tag]) break;
    seen[tag] = true;
    out.attempts++;
    var r = gwansangPost_(key, model, gwansangBodyWith_(base, opt));
    out.status = r.status;

    if (r.status === 200) {
      var d = gwansangJson_(r.text);
      if (!d) { out.reason = 'bad_response'; out.error = '응답을 읽지 못했습니다.'; return out; }
      var blockReason = d.promptFeedback && d.promptFeedback.blockReason ? String(d.promptFeedback.blockReason) : '';
      var cand = d.candidates && d.candidates[0];
      if (blockReason && !cand) { out.reason = 'blocked'; out.blocked = blockReason; return out; }
      var finish = cand && cand.finishReason ? String(cand.finishReason) : '';
      if (finish === 'SAFETY' || finish === 'PROHIBITED_CONTENT') { out.reason = 'blocked'; out.blocked = finish; return out; }
      var txt = gwansangCandidateText_(cand);
      if (!txt.trim()) { out.reason = 'empty'; out.error = '빈 응답'; return out; }
      out.reason = 'ok';
      out.text = txt;
      out.finishReason = finish;
      out.usage = d.usageMetadata || null;
      out.opt = opt;
      gwansangCapsSet_(model, opt);
      return out;
    }

    if (r.status === 0) { out.reason = 'network'; out.error = r.error || '연결하지 못했습니다.'; return out; }

    var ed = gwansangJson_(r.text);
    var emsg = String((ed && ed.error && ed.error.message) || r.text || '').slice(0, 400);
    out.error = emsg;

    if (r.status === 401 || r.status === 403 ||
        /API_KEY_INVALID|API key not valid|API key expired|API key is invalid|PERMISSION_DENIED/i.test(emsg)) {
      out.reason = 'key';
      return out;
    }
    if (r.status === 400) {
      var next = null;
      if (/thinking/i.test(emsg) && opt.thinking) {
        next = { schema: opt.schema, thinking: false, temp1: opt.temp1 };
      } else if (/schema|payload|Unknown name|Invalid value|invalid argument/i.test(emsg) && opt.schema) {
        next = { schema: false, thinking: opt.thinking, temp1: opt.temp1 };
      } else if (/temperature/i.test(emsg) && !opt.temp1) {
        next = { schema: opt.schema, thinking: opt.thinking, temp1: true };
      } else if (opt.schema || opt.thinking) {
        next = { schema: false, thinking: false, temp1: opt.temp1 };
      }
      if (next) {
        var ntag = (next.schema ? 'S' : '-') + (next.thinking ? 'T' : '-') + (next.temp1 ? 'H' : '-');
        if (!seen[ntag]) {
          opt = next;
          gwansangCapsSet_(model, opt);
          continue;
        }
      }
      out.reason = 'bad_request';
      return out;
    }
    if (r.status === 404) { out.reason = 'not_found'; return out; }
    if (r.status === 429) { out.reason = 'rate_limit'; return out; }
    if (r.status >= 500) { out.reason = 'server_busy'; return out; }
    out.reason = 'http_' + r.status;
    return out;
  }
  out.reason = out.reason || 'failed';
  return out;
}

function gwansangAnalyze_(p) {
  p = p || {};
  /* 초대 코드 — 적용 중인 코드가 있으면 요청의 invite_code 와 같아야 한다.
     유효한 관리자 토큰이 함께 오면 예외로 통과한다. */
  var expectedInvite = gwansangInviteCode_();
  if (expectedInvite) {
    var suppliedInvite = String(p.invite_code == null ? '' : p.invite_code).trim();
    if (suppliedInvite !== expectedInvite) {
      var admToken = String(p.token || '').trim();
      if (!admToken || !!needToken_({ token: admToken })) {
        return { ok: false, error: 'bad_invite', message: '초대 코드가 올바르지 않습니다.' };
      }
    }
  }

  var key = String(props_().getProperty(GWANSANG_KEY_PROP) || '').trim();
  if (!key) {
    return {
      ok: false, error: 'no_server_key',
      message: '서버 공용 키가 아직 등록되지 않았습니다. 관리자가 공용 키를 등록하거나, 아래에 본인 Gemini 키를 입력해 주세요.'
    };
  }

  var contents = gwansangContents_(p);
  if (!contents.length) return { ok: false, error: 'no_input', message: '판독할 사진과 내용이 비어 있습니다.' };
  if (!gwansangHasImage_(contents)) return { ok: false, error: 'no_image', message: '판독할 사진이 없습니다. 정면 사진이나 동영상을 넣어 주세요.' };

  var base = {
    contents: contents,
    gc: gwansangGenConfig_(p),
    safety: gwansangSafety_(p)
  };
  try {
    if (JSON.stringify(base).length > GWANSANG_MAX_BODY_CHARS) {
      return { ok: false, error: 'too_large', message: '사진 용량이 너무 큽니다. 사진 수를 줄여 다시 시도해 주세요.' };
    }
  } catch (err) {}

  var models = gwansangModelList_(p.models);
  var limit = gwansangLimit_();
  var q = gwansangTake_(limit);
  if (!q.ok) {
    return {
      ok: false, error: 'daily_limit',
      message: '오늘의 공용 판독 한도(' + limit + '회)를 다 썼습니다. 내일 다시 이용하시거나, 설정에서 본인 Gemini API 키를 넣어 사용해 주세요.',
      daily_limit: limit, used_today: q.used, remaining: 0, date: q.date
    };
  }

  var started = Date.now();
  var tried = [];
  var pass = 0;
  var hard = null, blocked = null, last = null, transient = false;

  while (pass < 2) {
    var anyTransient = false;
    for (var i = 0; i < models.length; i++) {
      if (Date.now() - started > GWANSANG_DEADLINE_MS) break;
      var m = models[i];
      var t = gwansangTryModel_(key, m, base, started);
      if (t.reason === 'ok') {
        return {
          ok: true, action: 'gwansangAnalyze',
          model: m, text: t.text,
          finishReason: t.finishReason || '',
          truncated: t.finishReason === 'MAX_TOKENS',
          usage: t.usage || null,
          used: { schema: !!t.opt.schema, thinking: !!t.opt.thinking, temp1: !!t.opt.temp1 },
          tried: tried, elapsed_ms: Date.now() - started,
          daily_limit: limit, used_today: q.used, remaining: Math.max(0, limit - q.used), date: q.date
        };
      }
      tried.push({ model: m, status: t.status, reason: t.reason });
      if (t.reason === 'key') { hard = t; break; }
      if (t.reason === 'blocked') { blocked = t; break; }
      if (t.reason === 'network' || t.reason === 'rate_limit' || t.reason === 'server_busy' ||
          t.reason === 'empty' || t.reason === 'bad_response' || t.reason === 'deadline') {
        anyTransient = true;
        transient = true;
      }
      last = t;
      if (t.reason === 'deadline') break;
    }
    if (hard || blocked) break;
    if (pass === 0 && anyTransient && (Date.now() - started) < GWANSANG_SECOND_PASS_BEFORE_MS) {
      pass++;
      try { Utilities.sleep(1200); } catch (errSleep) {}
      continue;
    }
    break;
  }

  /* 실패로 끝나면 오늘 사용량을 돌려준다. */
  gwansangRefund_();
  var q2 = gwansangUsage_();

  if (hard) {
    return {
      ok: false, error: 'server_key_invalid',
      message: '서버에 저장된 공용 Gemini 키가 올바르지 않습니다. 관리자가 새 키를 등록해 주세요.',
      tried: tried, daily_limit: limit, used_today: q2.count, remaining: Math.max(0, limit - q2.count)
    };
  }
  if (blocked) {
    return {
      ok: false, error: 'blocked',
      message: '사진이 안전 필터에 걸렸습니다(' + (blocked.blocked || 'SAFETY') + '). 다른 사진으로 해 보시고, 계속되면 설정에서 다른 모델로 바꿔 보세요.',
      tried: tried, daily_limit: limit, used_today: q2.count, remaining: Math.max(0, limit - q2.count)
    };
  }
  var detail = '';
  try { detail = String((last && last.error) || '').slice(0, 200); } catch (errDetail) { detail = ''; }
  return {
    ok: false, error: 'upstream_failed',
    message: '지금 Gemini 응답이 원활하지 않습니다. 잠시 뒤 다시 시도해 주세요.',
    detail: detail,
    tried: tried, elapsed_ms: Date.now() - started,
    daily_limit: limit, used_today: q2.count, remaining: Math.max(0, limit - q2.count)
  };
}
