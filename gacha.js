/* ============================================================
 * 抽卡分析 · 祈愿记录（GACHA / WISH ANALYTICS）
 * 数据来源：本机原神缓存的祈愿链接 / 手动粘贴祈愿链接 / UIGF & 本工具备份 JSON
 * 记录只保存在本机浏览器 IndexedDB，不上传任何服务器
 * ============================================================ */
(function(){
'use strict';

/* ---------- 0. 基础工具 ---------- */
function $(id){ return document.getElementById(id); }
function esc(s){ return String(s == null ? '' : s).replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function nf(n, d){ d = d == null ? 1 : d; n = Number(n); if (!isFinite(n)) return '—'; return n.toFixed(d); }
function intf(n){ return String(Math.round(Number(n) || 0)); }
function withComma(n){ n = Number(n) || 0; return n.toLocaleString('en-US'); }
function delay(ms){ return new Promise(function(r){ setTimeout(r, ms); }); }
function simpleHash(str){ var h = 0; for (var i = 0; i < str.length; i++){ h = (h * 31 + str.charCodeAt(i)) | 0; } return Math.abs(h); }

/* ---------- 1. 常量 ---------- */
var POOLS = [
  { id:'character',  types:['301'], name:'限定池', sub:'角色活动祈愿', hard:90, accent:'#f0cf8e' },
  { id:'weapon',     types:['302'], name:'武器池', sub:'武器活动祈愿', hard:80, accent:'#a996ff' },
  { id:'chronicled', types:['500'], name:'集录池', sub:'集录祈愿',     hard:90, accent:'#5fe6ff' },
  { id:'standard',   types:['200'], name:'常驻池', sub:'常驻祈愿',     hard:90, accent:'#86a8dd' }
];
var POOL_BY_ID = {};
POOLS.forEach(function(p){ POOL_BY_ID[p.id] = p; });
var RAW_TO_POOL = {'301':'character','400':'character','302':'weapon','500':'chronicled','200':'standard'};
var POOL_LABEL = {character:'角色活动祈愿', weapon:'武器活动祈愿', chronicled:'集录祈愿', standard:'常驻祈愿'};

var STD_CHARS = {'迪卢克':1,'琴':1,'莫娜':1,'七七':1,'刻晴':1,'提纳里':1,'迪希雅':1,'梦见月瑞希':1};
var STD_WEAPONS = {'阿莫斯之弓':1,'天空之翼':1,'四风原典':1,'天空之卷':1,'狼的末路':1,'天空之傲':1,'和璞鸢':1,'天空之脊':1,'风鹰剑':1,'天空之刃':1};

/* 欧非评分：按 5★ 平均出货抽数（样本越少越接近「薛定谔」状态） */
var RATINGS = [
  { max:35,   label:'欧皇',           cls:'r-gold',  tip:'5★ 平均 ≤ 35 抽' },
  { max:50,   label:'薛定谔的欧洲人', cls:'',        tip:'5★ 平均 35–50 抽（很欧但样本 / 歪率尚有变数）' },
  { max:62.5, label:'欧洲人',         cls:'r-cyan',  tip:'5★ 平均 50–62.5 抽（优于期望）' },
  { max:75,   label:'亚洲人',         cls:'r-gray',  tip:'5★ 平均 62.5–75 抽（接近期望）' },
  { max:90,   label:'小非酋',         cls:'r-red',   tip:'5★ 平均 75–90 抽（偏非）' },
  { max:1e9,  label:'非洲大酋长',     cls:'r-red',   tip:'5★ 平均 > 90 抽（吃满保底）' }
];
var RATING_HELP = '按 5★ 平均出货抽数评定：≤35 欧皇 · ≤50 薛定谔的欧洲人 · ≤62.5 欧洲人 · ≤75 亚洲人 · ≤90 小非酋 · >90 非洲大酋长。「版本评分」只统计最近 42 天内的五星。';

var SNAP_KEY = 'gi_gacha_settings_v1';
var IDB_NAME = 'gi_gacha_v1';
var IDB_STORE = 'kv';
var DATASET_KEY = 'dataset';

function defaultSettings(){
  return { hideInfo:false, show4:true, showDate:true, defaultUpdate:'cache', layout:'dual', selected:['character','weapon'] };
}
function loadSettings(){
  var s = defaultSettings();
  try {
    var o = JSON.parse(localStorage.getItem(SNAP_KEY) || 'null');
    if (o && typeof o === 'object'){
      ['hideInfo','show4','showDate'].forEach(function(k){ if (typeof o[k] === 'boolean') s[k] = o[k]; });
      if (o.defaultUpdate === 'cache' || o.defaultUpdate === 'link') s.defaultUpdate = o.defaultUpdate;
      if (o.layout === 'single' || o.layout === 'dual') s.layout = o.layout;
      if (Array.isArray(o.selected)){
        var sel = o.selected.filter(function(x){ return !!POOL_BY_ID[x]; });
        if (sel.length <= 2) s.selected = sel;
      }
    }
  } catch (e) {}
  return s;
}
function saveSettings(){
  try { localStorage.setItem(SNAP_KEY, JSON.stringify(G.settings)); } catch (e) {}
}

/* ---------- 2. 状态 & 本机存储 ---------- */
var G = {
  records: [],
  meta: { uid:'', player:null, updatedAt:0, createdAt:0, source:'' },
  settings: loadSettings(),
  analysis: null,
  loaded: false,
  loading: false,
  view: 'panel',
  lastUpdateFail: '',
  pendingImportName: ''
};

function idbOpen(){
  return new Promise(function(resolve, reject){
    if (!window.indexedDB){ reject(new Error('no indexedDB')); return; }
    var req = indexedDB.open(IDB_NAME, 1);
    req.onupgradeneeded = function(){
      var db = req.result;
      if (!db.objectStoreNames.contains(IDB_STORE)) db.createObjectStore(IDB_STORE);
    };
    req.onsuccess = function(){ resolve(req.result); };
    req.onerror = function(){ reject(req.error || new Error('indexedDB open failed')); };
  });
}
function idbGet(key){
  return idbOpen().then(function(db){
    return new Promise(function(resolve, reject){
      var tx = db.transaction(IDB_STORE, 'readonly');
      var req = tx.objectStore(IDB_STORE).get(key);
      req.onsuccess = function(){ resolve(req.result); };
      req.onerror = function(){ reject(req.error); };
    });
  });
}
function idbSet(key, val){
  return idbOpen().then(function(db){
    return new Promise(function(resolve, reject){
      var tx = db.transaction(IDB_STORE, 'readwrite');
      var req = tx.objectStore(IDB_STORE).put(val, key);
      req.onsuccess = function(){ resolve(true); };
      req.onerror = function(){ reject(req.error); };
    });
  });
}
function idbDel(key){
  return idbOpen().then(function(db){
    return new Promise(function(resolve, reject){
      var tx = db.transaction(IDB_STORE, 'readwrite');
      var req = tx.objectStore(IDB_STORE).delete(key);
      req.onsuccess = function(){ resolve(true); };
      req.onerror = function(){ reject(req.error); };
    });
  });
}

var LS_DATASET = 'gi_gacha_dataset_fallback';
function loadDataset(){
  return idbGet(DATASET_KEY).then(function(d){
    if (d && d.records) return d;
    try { var s = localStorage.getItem(LS_DATASET); return s ? JSON.parse(s) : null; } catch (e) { return null; }
  }).catch(function(){
    try { var s = localStorage.getItem(LS_DATASET); return s ? JSON.parse(s) : null; } catch (e) { return null; }
  });
}
var saveTimer = null;
function saveDataset(){
  var payload = { records: G.records, meta: G.meta };
  idbSet(DATASET_KEY, payload).catch(function(){
    try { localStorage.setItem(LS_DATASET, JSON.stringify(payload)); } catch (e) {}
  });
}

/* ---------- 3. 抽卡记录归一化 / 合并 ---------- */
function idDigits(id){ return String(id == null ? '' : id).replace(/\D/g, ''); }
function idCmp(a, b){
  a = idDigits(a); b = idDigits(b);
  if (a.length !== b.length) return a.length - b.length;
  if (a === b) return 0;
  return a < b ? -1 : 1;
}
function recKey(r){ return r.id ? ('i:' + r.id) : ('t:' + r.time + '|' + r.name + '|' + r.rank + '|' + r.gacha_type); }
function recCmp(a, b){
  if (a.time !== b.time) return a.time < b.time ? -1 : 1;
  return idCmp(a.id, b.id);
}
function normRecord(r){
  if (!r || typeof r !== 'object') return null;
  var rank = String(r.rank_type != null ? r.rank_type : (r.rank != null ? r.rank : '')).trim();
  if (rank !== '5' && rank !== '4' && rank !== '3') return null;
  var gtype = String(r.gacha_type != null ? r.gacha_type : (r.uigf_gacha_type != null ? r.uigf_gacha_type : (r.gachaType != null ? r.gachaType : ''))).trim();
  // UIGF v4 可能只有 uigf_gacha_type
  var pool = RAW_TO_POOL[gtype] || RAW_TO_POOL[String(r.uigf_gacha_type != null ? r.uigf_gacha_type : '')];
  if (!pool) return null;
  var name = String(r.name || '').trim();
  if (!name) return null;
  var itemType = String(r.item_type || r.itemType || '').trim();
  if (itemType !== '角色' && itemType !== '武器'){
    var isWeapon = !!(typeof ASSETS !== 'undefined' && ASSETS && ASSETS.weapons && ASSETS.weapons[name]);
    itemType = isWeapon ? '武器' : '角色';
  }
  var time = String(r.time || '').trim();
  if (!time) return null;
  return {
    id: String(r.id != null ? r.id : ''),
    uid: String(r.uid != null ? r.uid : ''),
    gacha_type: gtype || (pool === 'character' ? '301' : pool === 'weapon' ? '302' : pool === 'chronicled' ? '500' : '200'),
    pool: pool,
    item_type: itemType,
    rank: rank,
    name: name,
    item_id: String(r.item_id != null ? r.item_id : ''),
    count: String(r.count != null ? r.count : '1'),
    time: time
  };
}
function mergeRecords(a, b){
  var map = {}, keys = [];
  (a || []).concat(b || []).forEach(function(r){
    if (!r) return;
    var k = recKey(r);
    if (!map[k]){ map[k] = r; keys.push(k); }
  });
  var arr = keys.map(function(k){ return map[k]; });
  arr.sort(recCmp);
  return arr;
}
function parseUigfJson(json){
  var raw = [];
  if (Array.isArray(json)) raw = json;
  else if (json && Array.isArray(json.hk4e)){
    json.hk4e.forEach(function(bucket){
      var uid = bucket && bucket.uid != null ? String(bucket.uid) : '';
      (bucket.list || []).forEach(function(r){ if (r && !r.uid && uid) r.uid = uid; raw.push(r); });
    });
  } else if (json && Array.isArray(json.list)) raw = json.list;
  else if (json && Array.isArray(json.records)) raw = json.records;
  if (!raw.length) throw new Error('文件里没有找到抽卡记录列表（支持 UIGF v2/v3/v4 与本工具备份）');
  var out = [];
  raw.forEach(function(r){ var n = normRecord(r); if (n) out.push(n); });
  if (!out.length) throw new Error('文件中的记录格式无法识别（需要 gacha_type / rank_type / name / time）');
  out = mergeRecords([], out);
  if (!out.length) throw new Error('文件中没有可用的抽卡记录');
  return out;
}

/* ---------- 4. 读取祈愿记录（本机服务转发） ---------- */
function httpErr(r){
  var e = new Error('HTTP ' + r.status);
  e.code = (r.status === 404) ? 'NO_ROUTE' : 'HTTP';
  e.status = r.status;
  return e;
}
function postJson(url, body){
  return fetch(url, { method:'POST', headers:{ 'Content-Type':'application/json' }, body: JSON.stringify(body) })
    .then(function(r){
      var ct = (r.headers.get('content-type') || '');
      if (!r.ok || ct.indexOf('json') < 0) throw httpErr(r);
      return r.json();
    });
}
function getJson(url){
  return fetch(url, { headers:{ 'Accept':'application/json' } }).then(function(r){
    var ct = (r.headers.get('content-type') || '');
    if (!r.ok || ct.indexOf('json') < 0) throw httpErr(r);
    return r.json();
  });
}

/* 拉取单个卡池的全部新记录。existing 用来做增量：遇到旧 id 即停止翻页 */
function fetchFromUrl(url, existing, onProgress){
  var tasks = [
    { pool:'character',  type:'301' },
    { pool:'weapon',     type:'302' },
    { pool:'chronicled', type:'500' },
    { pool:'standard',   type:'200' }
  ];
  var stopByType = {};
  (existing || []).forEach(function(r){
    if (!r || !r.id) return;
    var t = r.gacha_type || '';
    if (!t) return;
    if (!stopByType[t] || idCmp(r.id, stopByType[t]) > 0) stopByType[t] = r.id;
  });
  var newMap = {}, pageCount = 0, totalScanned = 0;
  var idx = 0;
  function nextTask(){
    if (idx >= tasks.length) return Promise.resolve({ records: Object.keys(newMap).map(function(k){ return newMap[k]; }), pages: pageCount });
    var task = tasks[idx++];
    var page = 1, endId = '0', guard = 0, stopId = stopByType[task.type] || '';
    function loop(){
      if (guard++ > 300) return nextTask();
      if (onProgress) onProgress(task, page, totalScanned);
      return postJson('/api/gacha/page', { url:url, gacha_type:task.type, end_id:endId, page:page }).then(function(res){
        if (!res || !res.ok) throw new Error((res && res.error) || '读取祈愿记录失败');
        var list = res.list || [];
        if (!list.length) return nextTask();
        pageCount++;
        totalScanned += list.length;
        var hitOld = false;
        list.forEach(function(item){
          var rec = normRecord(item);
          if (!rec) return;
          if (rec.pool !== task.pool) rec.pool = task.pool;
          if (stopId && rec.id && idCmp(rec.id, stopId) <= 0){ hitOld = true; return; }
          var k = recKey(rec);
          if (!newMap[k]) newMap[k] = rec;
        });
        var lastId = list[list.length - 1] && list[list.length - 1].id ? String(list[list.length - 1].id) : '';
        if (hitOld || list.length < 20 || !lastId || lastId === endId) return nextTask();
        // 官方接口以 end_id 作为游标（page 固定为 1），同时送 page 递增会在部分实现里重复偏移
        endId = lastId;
        return delay(90).then(loop);
      });
    }
    return loop();
  }
  return nextTask();
}

/* ---------- 5. 分析计算 ---------- */
function upStatus(poolId, rec){
  if (poolId === 'standard') return null;
  if (rec.item_type === '武器') return STD_WEAPONS[rec.name] ? false : true;
  return STD_CHARS[rec.name] ? false : true;
}
function aggFours(names){
  var order = [], cnt = {};
  names.forEach(function(n){ if (!cnt[n]){ cnt[n] = 0; order.push(n); } cnt[n]++; });
  order.sort(function(a, b){ return cnt[b] - cnt[a] || 0; });
  return order.map(function(n){ return { name:n, count:cnt[n] }; });
}
function analysePool(poolId, allRecords){
  var pool = POOL_BY_ID[poolId];
  var list = [];
  allRecords.forEach(function(r){ if (r.pool === poolId) list.push(r); });
  list.sort(recCmp);
  var fives = [], foursSince = [], pity = 0, fourPity = 0;
  list.forEach(function(r){
    pity++; fourPity++;
    if (r.rank === '5'){
      var up = upStatus(poolId, r);
      fives.push({
        rec: r, id: r.id, name: r.name, item_type: r.item_type, time: r.time,
        pity: pity, up: up, fours: aggFours(foursSince)
      });
      pity = 0; fourPity = 0; foursSince = [];
    } else if (r.rank === '4'){
      fourPity = 0;
      if (r.item_type === '角色') foursSince.push(r.name);
    }
  });
  var upList = fives.filter(function(x){ return x.up === true; });
  var offList = fives.filter(function(x){ return x.up === false; });
  var sumPity = 0, sumUpPity = 0, sumOffPity = 0;
  fives.forEach(function(x){ sumPity += x.pity; if (x.up === true) sumUpPity += x.pity; if (x.up === false) sumOffPity += x.pity; });
  // 按年分组（倒序：最新年份在前，年内最新五星在前）
  var byYear = {};
  fives.forEach(function(x){
    var y = String(x.time).slice(0, 4) || '未知';
    if (!byYear[y]) byYear[y] = [];
    byYear[y].push(x);
  });
  var years = Object.keys(byYear).sort().reverse().map(function(y){
    var items = byYear[y].slice().reverse();
    var pulls = items.reduce(function(s, x){ return s + x.pity; }, 0);
    return { year:y, items:items, count:items.length, pulls:pulls };
  });
  var last = fives[fives.length - 1] || null;
  var guarantee = (poolId === 'character' || poolId === 'weapon') && last ? (last.up === false) : false;
  return {
    pool: pool,
    total: list.length,
    fiveCount: fives.length,
    fiveStars: fives,
    years: years,
    avgFive: fives.length ? sumPity / fives.length : null,
    upCount: upList.length,
    offCount: offList.length,
    upAvg: upList.length ? sumUpPity / upList.length : null,
    offAvg: offList.length ? sumOffPity / offList.length : null,
    currentPity: pity,
    currentFours: aggFours(foursSince),
    fourPity: fourPity,
    guarantee: guarantee,
    lastFive: last,
    recentFours: foursSince.slice(-12)
  };
}
function earliestTime(records){
  if (!records.length) return '';
  return String(records[0].time || '');
}
function parseTime(s){
  if (!s) return 0;
  var t = Date.parse(String(s).replace(' ', 'T'));
  return isNaN(t) ? 0 : t;
}
function analyseAll(){
  var pools = {};
  POOLS.forEach(function(p){ pools[p.id] = analysePool(p.id, G.records); });
  var allFives = [];
  POOLS.forEach(function(p){
    pools[p.id].fiveStars.forEach(function(f){
      allFives.push({ rec:f.rec, pool:p, pity:f.pity, up:f.up, time:f.time, name:f.name, item_type:f.item_type });
    });
  });
  allFives.sort(function(a, b){ return recCmp(a.rec, b.rec); });
  var total = G.records.length;
  var sumPity = 0;
  allFives.forEach(function(f){ sumPity += f.pity; });
  var avgFive = allFives.length ? sumPity / allFives.length : null;
  // 版本评分：最近 42 天内的五星（按记录里的最新时间往前推，而不是按系统当前时间）
  var latestTs = 0;
  allFives.forEach(function(f){ var t = parseTime(f.time); if (t > latestTs) latestTs = t; });
  if (!latestTs) G.records.forEach(function(r){ var t = parseTime(r.time); if (t > latestTs) latestTs = t; });
  var cutoff = latestTs - 42 * 86400 * 1000;
  var recentFives = allFives.filter(function(f){ return parseTime(f.time) >= cutoff; });
  var recentAvg = null;
  if (recentFives.length){ var rs = 0; recentFives.forEach(function(f){ rs += f.pity; }); recentAvg = rs / recentFives.length; }
  // 四星角色统计
  var fourCnt = {}, fourOrder = [], fourTotal = 0;
  G.records.forEach(function(r){
    if (r.rank === '4' && r.item_type === '角色'){
      fourTotal++;
      if (!fourCnt[r.name]){ fourCnt[r.name] = 0; fourOrder.push(r.name); }
      fourCnt[r.name]++;
    }
  });
  fourOrder.sort(function(a, b){ return fourCnt[b] - fourCnt[a]; });
  return {
    pools: pools,
    allFives: allFives,
    total: total,
    cost: total * 160,
    fiveCount: allFives.length,
    avgFive: avgFive,
    recentFives: recentFives,
    recentAvg: recentAvg,
    fourTotal: fourTotal,
    fourTop: fourOrder.slice(0, 4).map(function(n){ return { name:n, count:fourCnt[n] }; }),
    fourUnique: fourOrder.length
  };
}
function rateFor(avg){
  if (avg == null) return { label:'暂无样本', cls:'r-gray', tip:'还没有五星记录' };
  for (var i = 0; i < RATINGS.length; i++){
    if (avg <= RATINGS[i].max) return RATINGS[i];
  }
  return RATINGS[RATINGS.length - 1];
}

/* ---------- 6. 资源图标 ---------- */
function charFace(name){
  try { return (ASSETS && ASSETS.chars && ASSETS.chars[name] && ASSETS.chars[name].face) || ''; } catch (e) { return ''; }
}
function weaponIcon(name){
  try { return (ASSETS && ASSETS.weapons && ASSETS.weapons[name]) || ''; } catch (e) { return ''; }
}
function itemFace(rec){
  if (rec.item_type === '武器') return weaponIcon(rec.name);
  return charFace(rec.name);
}
function firstChar(name){ return String(name || '?').trim().slice(0, 1) || '?'; }
function monogram(name, extraCls){
  return '<span class="mono">' + esc(firstChar(name)) + '</span>';
}
function avaHtml(rec, sizeCls){
  var url = itemFace(rec);
  var cls = 'fs-ava' + (sizeCls ? ' ' + sizeCls : '') + (rec.item_type === '武器' ? ' weap' : '') + (rec.up === false ? ' std' : '');
  if (url) return '<div class="' + cls + '"><img src="' + url + '" alt="" loading="lazy"></div>';
  var hue = simpleHash(rec.name + rec.rank) % 360;
  return '<div class="' + cls + '" style="background:linear-gradient(135deg,hsl(' + hue + ',45%,32%),hsl(' + ((hue + 40) % 360) + ',40%,18%));color:#fff;border-color:rgba(255,255,255,.25)">' + esc(firstChar(rec.name)) + '</div>';
}
function chip4Html(x){
  var url = charFace(x.name);
  return '<span class="chip4"><span class="av">' + (url ? '<img src="' + url + '" alt="">' : esc(firstChar(x.name))) + '</span>' + esc(x.name) + (x.count > 1 ? '<em>×' + x.count + '</em>' : '') + '</span>';
}
function chips4Html(list){
  if (!list || !list.length) return '';
  return '<div class="chip4-wrap">' + list.map(chip4Html).join('') + '</div>';
}
function poolIcon(id){
  if (id === 'character') return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.4l2.9 6.1 6.7.7-5 4.5 1.4 6.6L12 17.1 6 20.3l1.4-6.6-5-4.5 6.7-.7L12 2.4z" fill="currentColor"/></svg>';
  if (id === 'weapon') return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20.6 3.4l-9.9 9.9-2-2L18.6 1.4h2v2z" fill="currentColor"/><path d="M7.4 12.2l4.4 4.4M4.3 15.3l4.4 4.4M3.2 20.8l2-2" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" fill="none"/></svg>';
  if (id === 'chronicled') return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5.6A2.6 2.6 0 0 1 7.6 3H20v15H7.6A2.6 2.6 0 0 0 5 20.6V5.6z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M5 20.4V5.6M8.6 7.4h7.6M8.6 11.2h5.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" fill="none"/></svg>';
  return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.6" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M15.6 8.4l-2.2 5.1-5 2 2.2-5.1 5-2z" fill="currentColor"/></svg>';
}

/* ---------- 7. 渲染：顶栏 ---------- */
function deriveUid(){
  for (var i = 0; i < G.records.length; i++) if (G.records[i].uid) return G.records[i].uid;
  if (G.meta && G.meta.uid) return G.meta.uid;
  try { return localStorage.getItem('sy_uid') || ''; } catch (e) { return ''; }
}
function playerInfo(){
  var p = (G.meta && G.meta.player) || {};
  return {
    nickname: p.nickname || '',
    avatar: p.avatar || '',
    level: p.level || 0
  };
}
function renderTop(){
  var an = G.analysis;
  var s = G.settings;
  var pi = playerInfo();
  var uid = deriveUid();
  var hide = !!s.hideInfo;
  var name = hide ? '旅行者' : (pi.nickname || '旅行者');
  var ava = (!hide && pi.avatar)
    ? '<img src="' + esc(pi.avatar) + '" alt="" onerror="this.style.display=\'none\'">'
    : '';
  var lifeRate = rateFor(an.avgFive);
  var verRate = rateFor(an.recentAvg);
  var since = earliestTime(G.records);
  var sinceTxt = since ? String(since).slice(0, 10).replace(/-/g, '.') : '—';
  var total = an.total;
  var cost = an.cost;
  var rateCls = 'ga-rate' + (verRate.cls ? ' ' + verRate.cls : '');
  var html = ''
    + '<div class="ga-user">'
    +   '<div class="ga-avatar">' + ava + '<span>' + (hide ? '旅' : esc(firstChar(name))) + '</span></div>'
    +   '<div><div class="nm">' + esc(name) + '</div><div class="uid">UID ' + (hide ? '********' : esc(uid || '—')) + '</div></div>'
    + '</div>'
    + '<div class="ga-stats">'
    +   '<div class="ga-stat"><b>' + intf(total) + '</b><span>总抽数</span></div>'
    +   '<div class="ga-stat"><b>' + withComma(cost) + '</b><span>总消耗</span></div>'
    +   '<div class="ga-stat gold"><b>' + intf(an.fiveCount) + '</b><span>五星</span></div>'
    +   '<div class="ga-stat"><b>' + (an.avgFive == null ? '—' : nf(an.avgFive, 1)) + '</b><span>五星平均</span></div>'
    + '</div>'
    + '<div class="' + rateCls + '" title="' + esc(RATING_HELP) + '">'
    +   '<span class="rl">版本<br>评分</span><b>「' + esc(verRate.label) + '」</b>'
    + '</div>'
    + '<div class="ga-since">记录统计自 <b>' + esc(sinceTxt) + '</b><br>生涯评分 · <b>' + esc(lifeRate.label) + '</b></div>'
    + '<div class="ga-ctrl">'
    +   '<div class="ga-seg">'
    +     '<button type="button" data-ga="layout" data-v="single" class="' + (s.layout === 'single' ? 'on' : '') + '">单列</button>'
    +     '<button type="button" data-ga="layout" data-v="dual" class="' + (s.layout === 'dual' ? 'on' : '') + '">双列</button>'
    +   '</div>'
    +   '<div class="ga-upd">'
    +     '<button type="button" class="umain" data-ga="update-main" title="按设置里的默认方式更新记录">↻ 更新</button>'
    +     '<button type="button" class="ucaret" data-ga="update-menu" title="更多更新方式">▾</button>'
    +     '<div class="ga-menu" id="gaMenu">'
    +       '<button type="button" data-ga="menu" data-act="cache">读取本机游戏缓存</button>'
    +       '<button type="button" data-ga="menu" data-act="link">输入祈愿链接</button>'
    +       '<div class="sep"></div>'
    +       '<button type="button" data-ga="menu" data-act="import">导入 UIGF / 备份 JSON</button>'
    +       '<button type="button" data-ga="menu" data-act="export">导出 UIGF 备份</button>'
    +       '<div class="sep"></div>'
    +       '<button type="button" class="danger" data-ga="menu" data-act="clear">清空本机记录</button>'
    +     '</div>'
    +   '</div>'
    +   '<button type="button" class="ga-icon-btn" data-ga="settings">⚙ 设置</button>'
    + '</div>';
  $('gaTop').innerHTML = html;
}

/* ---------- 8. 渲染：侧栏 ---------- */
function renderSide(){
  var an = G.analysis;
  var sel = G.settings.selected || [];
  var html = '<div class="ga-side-head"><span>祈愿类型</span><em id="gaSelCount">已选 ' + sel.length + '/2</em></div>';
  POOLS.forEach(function(p){
    var a = an.pools[p.id];
    var on = sel.indexOf(p.id) >= 0;
    html += '<div class="pool-item' + (on ? ' on' : '') + '" data-ga="toggle-pool" data-pool="' + p.id + '" role="button" tabindex="0" aria-pressed="' + (on ? 'true' : 'false') + '">'
      + '<div class="pi-ico">' + poolIcon(p.id) + '</div>'
      + '<div class="pi-main"><div class="pi-name"><i class="chk"></i>' + p.name + '</div>'
      + '<div class="pi-sub">' + p.sub + ' · ' + a.total + ' 抽</div></div>'
      + (a.total ? '<span class="pi-tag">垫 ' + a.currentPity + '</span>' : '')
      + '</div>';
  });
  html += '<div class="ga-side-tools">'
    + '<button type="button" data-ga="menu" data-act="import">导入 UIGF</button>'
    + '<button type="button" data-ga="menu" data-act="export">导出备份</button>'
    + '<button type="button" data-ga="menu" data-act="link">祈愿链接</button>'
    + '<button type="button" data-ga="menu" data-act="cache">游戏缓存</button>'
    + '</div>'
    + '<div class="ga-side-foot">记录只保存在本机浏览器（IndexedDB），不会上传。</div>';
  $('gaSide').innerHTML = html;
}

/* ---------- 9. 渲染：卡池列 ---------- */
function emptyStateHtml(){
  return '<div class="ga-empty">'
    + '<div class="ico"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.4l2.9 6.1 6.7.7-5 4.5 1.4 6.6L12 17.1 6 20.3l1.4-6.6-5-4.5 6.7-.7L12 2.4z" fill="currentColor"/></svg></div>'
    + '<h3>还没有抽卡记录</h3>'
    + '<p>先打开游戏里的「祈愿 → 历史记录」翻一页，再点「读取游戏缓存」；也可以直接粘贴祈愿链接，或导入 UIGF / 本工具导出的 JSON 备份。记录只保存在本机浏览器。</p>'
    + '<div class="acts">'
    +   '<button type="button" class="btn primary" data-ga="menu" data-act="cache">读取游戏缓存</button>'
    +   '<button type="button" class="btn" data-ga="menu" data-act="link">粘贴祈愿链接</button>'
    +   '<button type="button" class="btn" data-ga="menu" data-act="import">导入 UIGF / 备份</button>'
    + '</div>'
    + '<div class="ga-note-inline">需要先通过「启动服务.bat」打开本页，才能读取本机游戏缓存与祈愿接口。手动导入 JSON 不依赖服务。</div>'
    + '</div>';
}
function metricHtml(val, label){
  return '<div class="pc-m"><b>' + val + '</b><span>' + label + '</span></div>';
}
function poolMetricsHtml(pool, a){
  if (pool.id === 'standard'){
    return metricHtml(intf(a.total), '合计抽数')
      + metricHtml(intf(a.fiveCount), '五星')
      + metricHtml(a.avgFive == null ? '—' : nf(a.avgFive, 1), '五星平均');
  }
  if (pool.id === 'chronicled'){
    return metricHtml(intf(a.total), '合计抽数')
      + metricHtml(intf(a.fiveCount), '五星')
      + metricHtml(a.upAvg == null ? '—' : nf(a.upAvg, 1), 'UP平均');
  }
  var slash = '<b>' + intf(a.fiveCount) + '<i>/</i><em' + (a.offCount ? '' : ' class="zero"') + '>' + intf(a.offCount) + '</em></b>';
  return metricHtml(intf(a.total), '合计抽数')
    + slash + '<span class="sr-only"></span>'
    + metricHtml(a.upAvg == null ? '—' : nf(a.upAvg, 1), 'UP平均');
}
/* 上面的 slash 已经带 <b>，确保标签结构正确 */
function poolMetricsFixed(pool, a){
  if (pool.id === 'standard' || pool.id === 'chronicled'){
    return poolMetricsHtml(pool, a);
  }
  var slash = intf(a.fiveCount) + '<i>/</i><em' + (a.offCount ? '' : ' class="zero"') + '>' + intf(a.offCount) + '</em>';
  return metricHtml(intf(a.total), '合计抽数')
    + metricHtml(slash, '五星 / 歪')
    + metricHtml(a.upAvg == null ? '—' : nf(a.upAvg, 1), 'UP平均');
}
function pityCardHtml(pool, a){
  var hard = pool.hard;
  var pity = Math.max(0, Math.min(a.currentPity, hard));
  var rem = Math.max(0, hard - a.currentPity);
  var pct = hard ? Math.max(0, Math.min(100, a.currentPity / hard * 100)) : 0;
  var guar = '';
  var nextTxt = '';
  if (pool.id === 'character'){
    if (a.guarantee){ guar = '<span class="pity-guar">大保底</span>'; nextTxt = '下个五星必为 UP'; }
    else { guar = '<span class="pity-guar small">小保底</span>'; nextTxt = '下个五星有 50% 概率为 UP'; }
  } else if (pool.id === 'weapon'){
    if (a.guarantee){ guar = '<span class="pity-guar">大保底</span>'; nextTxt = '下个五星必为 UP'; }
    else { guar = '<span class="pity-guar small">小保底</span>'; nextTxt = '下个五星有 75% 概率为 UP'; }
  } else if (pool.id === 'chronicled'){
    nextTxt = '下个五星为自选 UP';
  } else {
    nextTxt = '常驻池不设 UP';
  }
  var bubStyle = pct <= 7 ? 'left:2px;transform:none' : 'left:' + pct.toFixed(2) + '%';
  var html = '<div class="pity-card">'
    + '<div class="pity-top"><span class="pt-label">当前已垫 <b class="pt-n">' + intf(a.currentPity) + '</b> 抽</span>'
    + guar + (nextTxt ? '<span class="pity-next">' + nextTxt + '</span>' : '')
    + '<span class="pity-remain">距离保底还差 <b>' + intf(rem) + '</b> 抽</span></div>'
    + '<div class="pity-track" title="五星保底 ' + hard + ' 抽">'
    +   '<i class="pity-fill' + (pct >= 100 ? ' full' : '') + '" style="width:' + pct.toFixed(2) + '%"></i>'
    +   '<span class="pity-bubble" style="' + bubStyle + '">' + intf(a.currentPity) + '</span>'
    + '</div>'
    + '<div class="pity-sub"><span>四星已垫 <b>' + intf(a.fourPity) + '</b> / 10</span><span>五星保底 <b>' + hard + '</b> 抽</span></div>'
    + (G.settings.show4 ? chips4Html(a.currentFours) : '')
    + '</div>';
  return html;
}
function fiveRowHtml(pool, f){
  var hard = pool.hard;
  var pct = Math.max(0, Math.min(100, f.pity / hard * 100));
  var width = Math.max(6, pct);
  var cls = f.up === true ? 'up' : (f.up === false ? 'std' : 'neu');
  var tag = '';
  if (pool.id === 'standard') tag = '<span class="fs-tag neu">常驻</span>';
  else if (f.up === true) tag = '<span class="fs-tag up">限定</span>';
  else if (f.up === false) tag = '<span class="fs-tag std">常驻</span>';
  var date = G.settings.showDate ? '<span class="fs-date">' + esc(String(f.time).slice(0, 10).replace(/-/g, '.')) + '</span>' : '';
  return '<div class="fs-row">'
    + avaHtml(f.rec)
    + '<div class="fs-main">'
    +   '<div class="fs-head"><span class="fs-name" title="' + esc(f.name) + '">' + esc(f.name) + '</span>' + tag + date + '</div>'
    +   '<div class="fs-track"><div class="fs-fill ' + cls + '" style="width:' + width.toFixed(2) + '%">' + intf(f.pity) + '</div></div>'
    +   (G.settings.show4 ? '<div class="fs-fours">' + chips4Html(f.fours) + '</div>' : '')
    + '</div>'
    + '</div>';
}
function poolColHtml(pool, a){
  var html = '<div class="pool-col" data-pool="' + pool.id + '" style="--pa:' + pool.accent + '">'
    + '<div class="pc-head">'
    +   '<div class="pc-titles"><h3>' + pool.name + '</h3><span>' + pool.sub + '</span></div>'
    +   '<div class="pc-metrics">' + poolMetricsFixed(pool, a) + '</div>'
    +   '<button type="button" class="pc-close" data-ga="close-pool" data-pool="' + pool.id + '" title="从展示中移除" aria-label="从展示中移除">×</button>'
    + '</div>'
    + pityCardHtml(pool, a);
  if (!a.years.length){
    html += '<div class="pc-none">' + (a.total ? '该池已垫 ' + a.currentPity + ' 抽，还没有五星记录' : '该池暂无抽卡记录') + '</div>';
  } else {
    a.years.forEach(function(yg){
      html += '<div class="year-group">'
        + '<div class="year-head"><b>' + esc(yg.year) + '年</b><span>' + yg.count + ' 个五星 · 共 ' + yg.pulls + ' 抽</span></div>'
        + yg.items.map(function(f){ return fiveRowHtml(pool, f); }).join('')
        + '</div>';
    });
  }
  html += '</div>';
  return html;
}
function renderStage(){
  var stage = $('gaStage');
  if (!G.records.length){ stage.innerHTML = emptyStateHtml(); return; }
  var sel = (G.settings.selected || []).filter(function(x){ return !!POOL_BY_ID[x]; });
  if (!sel.length){
    stage.innerHTML = '<div class="ga-empty"><div class="ico">' + poolIcon('character') + '</div><h3>还没有选择卡池</h3><p>在左侧「祈愿类型」里勾选 1–2 个池子，查看当前垫抽水位、大保底状态与五星记录。</p></div>';
    return;
  }
  var idOrder = POOLS.map(function(p){ return p.id; });
  sel.sort(function(a, b){ return idOrder.indexOf(a) - idOrder.indexOf(b); });
  var html = '<div class="ga-grid ' + G.settings.layout + '">';
  sel.forEach(function(id){ html += poolColHtml(POOL_BY_ID[id], G.analysis.pools[id]); });
  html += '</div>';
  stage.innerHTML = html;
}

/* ---------- 10. 渲染：抽卡分析 ---------- */
function distHtml(an){
  var buckets = [
    { lb:'1-20',  min:1,  max:20 },
    { lb:'21-40', min:21, max:40 },
    { lb:'41-60', min:41, max:60 },
    { lb:'61-74', min:61, max:74 },
    { lb:'75+',   min:75, max:9999 }
  ];
  var cnts = buckets.map(function(){ return 0; });
  an.allFives.forEach(function(f){
    for (var i = 0; i < buckets.length; i++){
      if (f.pity >= buckets[i].min && f.pity <= buckets[i].max){ cnts[i]++; break; }
    }
  });
  var max = 1;
  cnts.forEach(function(c){ if (c > max) max = c; });
  var bars = buckets.map(function(b, i){
    var h = cnts[i] ? (18 + cnts[i] / max * 76) : 3;
    return '<div class="dist-col" title="' + b.lb + ' 抽：' + cnts[i] + ' 个五星">'
      + '<span class="cnt">' + cnts[i] + '</span>'
      + '<i class="bar' + (cnts[i] ? '' : ' zero') + '" style="height:' + h.toFixed(1) + 'px"></i>'
      + '<span class="lb">' + b.lb + '</span>'
      + '</div>';
  }).join('');
  var fastest = null, slowest = null;
  an.allFives.forEach(function(f){
    if (!fastest || f.pity < fastest.pity) fastest = f;
    if (!slowest || f.pity > slowest.pity) slowest = f;
  });
  return '<div class="dist-bars">' + bars + '</div>'
    + '<div class="dist-pop">'
    + '<span>平均 <b>' + (an.avgFive == null ? '—' : nf(an.avgFive, 1)) + '</b></span>'
    + '<span>最快 <b>' + (fastest ? fastest.pity : '—') + '</b></span>'
    + '<span>最慢 <b>' + (slowest ? slowest.pity : '—') + '</b></span>'
    + '</div>';
}
function waterListHtml(an){
  return '<div class="water-list">' + POOLS.map(function(p){
    var a = an.pools[p.id];
    var pct = Math.max(0, Math.min(100, a.currentPity / p.hard * 100));
    var extra = '';
    if (p.id === 'character' || p.id === 'weapon') extra = a.guarantee ? ' · 大保底' : '';
    return '<div class="water-row" data-pool="' + p.id + '">'
      + '<div class="wt"><span>' + p.name + ' <b>' + a.currentPity + '/' + p.hard + '</b></span><em>' + (a.total ? '还差 ' + Math.max(0, p.hard - a.currentPity) + ' 抽' + extra : '暂无记录') + '</em></div>'
      + '<div class="water-track"><i style="width:' + pct.toFixed(1) + '%"></i></div>'
      + '</div>';
  }).join('') + '</div>';
}
function insightsHtml(an){
  var li = [];
  var fives = an.allFives;
  if (!fives.length){
    li.push('<li><i class="dot"></i><span>还没有五星记录。更新后这里会给出最欧 / 最非、歪率与水位分析。</span></li>');
  } else {
    var fastest = fives[0], slowest = fives[0];
    fives.forEach(function(f){
      if (f.pity < fastest.pity) fastest = f;
      if (f.pity > slowest.pity) slowest = f;
    });
    li.push('<li class="gold"><i class="dot"></i><span>最欧一金：<b>' + esc(fastest.name) + '</b> · ' + fastest.pool.name + ' <em>' + fastest.pity + ' 抽</em>（' + esc(String(fastest.time).slice(0, 10)) + '）</span></li>');
    if (slowest !== fastest){
      li.push('<li class="pink"><i class="dot"></i><span>最非一金：<b>' + esc(slowest.name) + '</b> · ' + slowest.pool.name + ' <em>' + slowest.pity + ' 抽</em>（' + esc(String(slowest.time).slice(0, 10)) + '）</span></li>');
    }
    var ca = an.pools.character;
    if (ca.fiveCount){
      var cr = ca.upCount + ca.offCount ? ca.upCount / (ca.upCount + ca.offCount) * 100 : 0;
      li.push('<li><i class="dot"></i><span>角色池 50/50：<b>' + ca.upCount + ' 胜 ' + ca.offCount + ' 负</b>，不歪率 <em>' + nf(cr, 1) + '%</em>' + (ca.guarantee ? '；下个五星已是大保底' : '') + '</span></li>');
    }
    var wa = an.pools.weapon;
    if (wa.fiveCount){
      var wr = wa.upCount + wa.offCount ? wa.upCount / (wa.upCount + wa.offCount) * 100 : 0;
      li.push('<li><i class="dot"></i><span>武器池 75/25：<b>' + wa.upCount + ' 胜 ' + wa.offCount + ' 负</b>，UP 率 <em>' + nf(wr, 1) + '%</em>，UP 平均 <em>' + (wa.upAvg == null ? '—' : nf(wa.upAvg, 1)) + '</em> 抽</span></li>');
    }
    // 水位最深的池子
    var deepest = null;
    POOLS.forEach(function(p){
      var a = an.pools[p.id];
      if (!a.total) return;
      var score = a.currentPity / p.hard;
      if (!deepest || score > deepest.score) deepest = { p:p, a:a, score:score };
    });
    if (deepest && deepest.a.currentPity > 0){
      var a = deepest.a;
      li.push('<li><i class="dot"></i><span>当前最接近保底：<b>' + deepest.p.name + '</b> 已垫 <em>' + a.currentPity + '/' + deepest.p.hard + '</em>，还差 <b>' + Math.max(0, deepest.p.hard - a.currentPity) + '</b> 抽' + ((deepest.p.id === 'character' || deepest.p.id === 'weapon') && a.guarantee ? '（大保底）' : '') + '</span></li>');
    }
    if (an.fourTotal){
      var top = an.fourTop.map(function(x){ return x.name + (x.count > 1 ? '×' + x.count : ''); }).slice(0, 4).join('、');
      li.push('<li><i class="dot"></i><span>四星角色：共 <b>' + an.fourTotal + '</b> 个 / ' + an.fourUnique + ' 位，最常见 <em>' + esc(top) + '</em></span></li>');
    }
  }
  return '<ul class="ga-ins">' + li.join('') + '</ul>';
}
function renderAnalysis(){
  var box = $('gaAnalysis');
  if (!G.records.length){ box.style.display = 'none'; return; }
  box.style.display = '';
  var an = G.analysis;
  box.innerHTML = '<div class="ga-an-head"><h3>抽卡分析</h3><span>WISH INSIGHTS</span><em>按本机保存的全部记录统计 · 概率与水位仅供参考</em></div>'
    + '<div class="ga-an-grid">'
    +   '<div class="ga-an-card"><h4>关键结论</h4>' + insightsHtml(an) + '</div>'
    +   '<div class="ga-an-card"><h4>五星出货区间分布 <small>共 ' + an.fiveCount + ' 个五星</small></h4>' + distHtml(an) + '</div>'
    +   '<div class="ga-an-card"><h4>各池水位 <small>五星保底 90 / 武器 80</small></h4>' + waterListHtml(an) + '</div>'
    + '</div>';
}

function renderAll(){
  if (!G.loaded) return;
  G.analysis = analyseAll();
  renderTop();
  renderSide();
  renderStage();
  renderAnalysis();
}

/* ---------- 11. 设置弹层同步 / 加载遮罩 / 提示 ---------- */
var toastTimer = null;
function toast(msg, isErr, isOk){
  var el = $('gaToast');
  if (!el) return;
  el.textContent = msg;
  el.className = 'ga-toast on' + (isErr ? ' err' : (isOk ? ' ok' : ''));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function(){ el.className = 'ga-toast' + (isErr ? ' err' : (isOk ? ' ok' : '')); }, 3400);
}
function showMask(id){
  var el = $(id); if (el) el.classList.add('on');
}
function hideMask(id){
  var el = $(id); if (el) el.classList.remove('on');
}
function syncSettingsUi(){
  var s = G.settings;
  document.querySelectorAll('.ga-switch[data-key]').forEach(function(btn){
    var k = btn.getAttribute('data-key');
    btn.classList.toggle('on', !!s[k]);
    btn.setAttribute('aria-checked', s[k] ? 'true' : 'false');
  });
  document.querySelectorAll('[data-ga="defupd"]').forEach(function(btn){
    btn.classList.toggle('on', btn.getAttribute('data-v') === s.defaultUpdate);
  });
}
function setLoading(on, title, text){
  var el = $('gaLoading');
  if (!el) return;
  el.classList.toggle('on', !!on);
  if (title) $('gaLoadTitle').textContent = title;
  if (text != null) $('gaLoadText').textContent = text;
  if (on){ $('gaLoadCount').textContent = ''; $('gaLoadStep').textContent = ''; }
}
function setLoadingText(text, count, step){
  if ($('gaLoadText')) $('gaLoadText').textContent = text || '';
  if (count != null && $('gaLoadCount')) $('gaLoadCount').textContent = count;
  if (step != null && $('gaLoadStep')) $('gaLoadStep').textContent = step;
}

/* 说明弹层（缓存未找到 / 过期 / 本地服务未连接） */
function showHelp(kind, extra){
  var title = '', sub = '', body = '', primary = '';
  if (kind === 'cache-miss'){
    title = '未找到游戏缓存里的祈愿链接';
    sub = '游戏只会把最近一次打开的祈愿历史链接写进本机缓存。按下面步骤做一次，再点更新即可：';
    body = '<ul class="ga-help-list">'
      + '<li><i>1</i><span>打开原神 → <b>祈愿</b> → 左下角 <b>历史记录</b>，翻到第二页（或切换一次卡池）。</span></li>'
      + '<li><i>2</i><span>回到本页点 <b>更新</b>；游戏保持运行也可以，本工具以只读方式读取缓存。</span></li>'
      + '<li><i>3</i><span>如果玩的是云游戏、或缓存被清理，请改用 <b>祈愿链接</b> 或 <b>导入 UIGF / 备份 JSON</b>。</span></li>'
      + '</ul>'
      + '<div class="ga-note warn">本工具不代登录账号、不保存任何登录凭据；只读取游戏缓存的祈愿链接或你手动粘贴的链接。</div>';
    primary = '<button type="button" class="btn" data-ga="menu" data-act="link">改用祈愿链接</button><button type="button" class="btn ghost" data-ga="close-mask" data-mask="gaHelpMask">关闭</button>';
  } else if (kind === 'cache-expired'){
    title = '找到的祈愿链接已过期';
    sub = (extra ? esc(extra) + '。' : '') + '祈愿链接里的 authkey 有效期很短（约一天），过期后需要重新从游戏里拿一条新的：';
    body = '<ul class="ga-help-list">'
      + '<li><i>1</i><span>打开原神 → <b>祈愿 → 历史记录</b>，翻到第二页，让游戏用新 authkey 重新请求一次。</span></li>'
      + '<li><i>2</i><span>回到本页再点 <b>更新</b>。缓存里的旧链接会被自动跳过，只使用最新的有效链接。</span></li>'
      + '<li><i>3</i><span>也可以直接把最新的祈愿链接粘贴到 <b>祈愿链接</b> 里。</span></li>'
      + '</ul>';
    primary = '<button type="button" class="btn" data-ga="menu" data-act="link">改用祈愿链接</button><button type="button" class="btn ghost" data-ga="close-mask" data-mask="gaHelpMask">关闭</button>';
  } else if (kind === 'no-server'){
    title = '没有连接到本地服务';
    sub = (extra ? esc(extra) + '。' : '') + '读取本机游戏缓存与祈愿记录需要通过本地服务转发（仅监听 127.0.0.1）。';
    body = '<ul class="ga-help-list">'
      + '<li><i>1</i><span>关闭本页，双击桌面工具目录里的 <b>启动服务.bat</b>，用打开的页面再试。</span></li>'
      + '<li><i>2</i><span>如果只是想导入已有记录，可以直接用 <b>导入 UIGF / 备份 JSON</b>，无需服务。</span></li>'
      + '</ul>';
    primary = '<button type="button" class="btn" data-ga="menu" data-act="import">导入 JSON 备份</button><button type="button" class="btn ghost" data-ga="close-mask" data-mask="gaHelpMask">关闭</button>';
  } else if (kind === 'old-server'){
    title = '本地服务版本过旧';
    sub = '正在运行的服务没有「抽卡分析」接口（/api/gacha/cache）。用工具目录里的新版 <b>server.py</b> 重启服务即可：';
    body = '<ul class="ga-help-list">'
      + '<li><i>1</i><span>关闭原来运行服务的黑色命令行窗口（结束旧的 python 进程）。</span></li>'
      + '<li><i>2</i><span>重新双击桌面工具目录里的 <b>启动服务.bat</b>，它会用同目录下的 <b>server.py</b> 启动并打开页面。</span></li>'
      + '<li><i>3</i><span>再点一次 <b>更新</b>；也可以先用 <b>导入 UIGF / 备份 JSON</b> 离线查看。</span></li>'
      + '</ul>';
    primary = '<button type="button" class="btn ghost" data-ga="close-mask" data-mask="gaHelpMask">关闭</button>';
  } else {
    title = '提示';
    sub = extra || '';
    body = '';
    primary = '<button type="button" class="btn ghost" data-ga="close-mask" data-mask="gaHelpMask">关闭</button>';
  }
  $('gaHelpTitle').textContent = title;
  $('gaHelpSub').innerHTML = sub;
  $('gaHelpBody').innerHTML = body;
  $('gaHelpFoot').innerHTML = primary;
  showMask('gaHelpMask');
}
function openLinkModal(errMsg){
  var ta = $('gaLinkInput');
  if (ta) ta.value = '';
  var note = $('gaLinkNote');
  if (note){
    note.className = 'ga-note' + (errMsg ? ' warn' : '');
    note.innerHTML = errMsg
      ? '读取失败：' + esc(errMsg) + '。请确认链接包含 <code>authkey=</code>，且没有过期（重新在游戏里打开一次历史记录拿新链接）。'
      : '链接最省事的获取方式：在游戏里打开「祈愿 → 历史记录」后，点上方 <b>读取游戏缓存</b>，不用手动复制。手动粘贴时复制完整链接即可（需包含 <code>authkey=</code>，仅在本次读取中使用，不会保存到本机或上传）。';
  }
  showMask('gaLinkMask');
  setTimeout(function(){ if (ta) ta.focus(); }, 80);
}

/* ---------- 12. 数据写入 / 玩家信息 ---------- */
function loadPlayer(uid){
  if (!uid) return;
  fetch('/api/enka?uid=' + encodeURIComponent(uid)).then(function(r){ return r.json(); }).then(function(data){
    if (!data || data.error || !data.playerInfo) return;
    var pi = data.playerInfo;
    G.meta.player = {
      nickname: pi.nickname || '',
      avatar: pi.avatarIcon || '',
      level: pi.level || 0
    };
    if (!G.meta.uid) G.meta.uid = uid;
    saveDataset();
    if (G.view === 'gacha') renderTop();
  }).catch(function(){});
}
function applyFetched(newRecords, info){
  var before = G.records.length;
  var merged = mergeRecords(G.records, newRecords);
  var added = merged.length - before;
  G.records = merged;
  // UID：新记录里若出现 UID 就采用
  var uid = '';
  for (var i = 0; i < merged.length; i++){ if (merged[i].uid){ uid = merged[i].uid; break; } }
  if (uid && uid !== G.meta.uid){
    if (G.meta.uid && G.meta.player){
      // 换账号时清掉旧玩家的昵称 / 头像
      G.meta.player = null;
    }
    G.meta.uid = uid;
    loadPlayer(uid);
  }
  if (info && info.source) G.meta.source = info.source;
  G.meta.updatedAt = Date.now();
  saveDataset();
  renderAll();
  return added;
}

/* ---------- 13. 更新流程 ---------- */
function progressUi(task, page, total){
  setLoadingText('正在读取 ' + (POOL_LABEL[task.pool] || task.pool) + ' · 第 ' + page + ' 页', '已获取 ' + total + ' 条记录', '');
}

function doCacheUpdate(){
  if (G.loading) return;
  G.loading = true;
  setLoading(true, '正在扫描本机游戏缓存', '正在查找最近一次祈愿历史链接…');
  getJson('/api/gacha/cache').then(function(res){
    if (!res || res.ok === false){
      setLoading(false); G.loading = false;
      toast('扫描游戏缓存失败：' + ((res && res.error) || '未知错误'), true);
      return;
    }
    var items = res.items || [];
    if (!items.length){
      setLoading(false); G.loading = false;
      showHelp('cache-miss');
      return;
    }
    var idx = 0, lastErr = '';
    function tryNext(){
      if (idx >= items.length){
        setLoading(false); G.loading = false;
        if (/服务|fetch|network/i.test(lastErr) && /Failed|NetworkError/i.test(lastErr)){
          showHelp('no-server');
        } else {
          showHelp('cache-expired', lastErr || '');
        }
        return;
      }
      var it = items[idx++];
      setLoadingText('发现 ' + items.length + ' 条候选链接，正在读取 ' + it.source + '…');
      return fetchFromUrl(it.url, G.records, progressUi).then(function(out){
        var added = applyFetched(out.records, { source:'游戏缓存 · ' + it.source });
        setLoading(false); G.loading = false;
        if (added > 0) toast('更新完成：新增 ' + added + ' 条记录', false, true);
        else toast('已是最新记录，没有新增抽卡', false, true);
      }).catch(function(err){
        lastErr = (err && err.message) ? err.message : String(err);
        if (err && err.code === 'NO_ROUTE'){
          setLoading(false); G.loading = false;
          showHelp('old-server');
          return;
        }
        if (/Failed to fetch|NetworkError|Load failed/i.test(lastErr)){
          setLoading(false); G.loading = false;
          showHelp('no-server');
          return;
        }
        // 当前链接过期 / 出错：自动尝试下一条候选
        return delay(120).then(tryNext);
      });
    }
    return tryNext();
  }).catch(function(err){
    setLoading(false); G.loading = false;
    if (err && err.code === 'NO_ROUTE') showHelp('old-server');
    else showHelp('no-server');
  });
}

function doLinkUpdate(url){
  if (G.loading) return;
  if (!url || !/https?:\/\//i.test(url) || !/authkey=/i.test(url)){
    openLinkModal('链接格式不对：需要包含 authkey= 的完整祈愿链接');
    return;
  }
  G.loading = true;
  hideMask('gaLinkMask');
  setLoading(true, '正在读取祈愿记录', '正在连接祈愿接口…');
  fetchFromUrl(url, G.records, progressUi).then(function(out){
    var added = applyFetched(out.records, { source:'祈愿链接' });
    setLoading(false); G.loading = false;
    if (added > 0) toast('更新完成：新增 ' + added + ' 条记录', false, true);
    else toast('已是最新记录，没有新增抽卡', false, true);
  }).catch(function(err){
    setLoading(false); G.loading = false;
    var msg = (err && err.message) ? err.message : String(err);
    if ((err && err.code === 'NO_ROUTE') || /^NO_ROUTE$/.test(msg)){
      showHelp('old-server');
    } else if (/Failed to fetch|NetworkError|Load failed/i.test(msg)){
      showHelp('no-server');
    } else {
      openLinkModal(msg);
    }
  });
}

function doUpdateDefault(){
  if (G.settings.defaultUpdate === 'link') openLinkModal();
  else doCacheUpdate();
}

/* ---------- 14. 导入 / 导出 / 清空 ---------- */
function readFileAsText(file){
  return new Promise(function(resolve, reject){
    var fr = new FileReader();
    fr.onload = function(){ resolve(String(fr.result || '')); };
    fr.onerror = function(){ reject(new Error('读取文件失败')); };
    fr.readAsText(file, 'utf-8');
  });
}
function importFromText(text, name){
  var json;
  try { json = JSON.parse(text); }
  catch (e){ toast('JSON 解析失败：' + e.message, true); return false; }
  var recs;
  try { recs = parseUigfJson(json); }
  catch (e){ toast(e.message, true); return false; }
  var newUid = '';
  for (var i = 0; i < recs.length; i++){ if (recs[i].uid){ newUid = recs[i].uid; break; } }
  var oldUid = deriveUid();
  if (G.records.length && newUid && oldUid && newUid !== oldUid){
    if (!window.confirm('导入文件属于 UID ' + newUid + '，当前记录属于 UID ' + oldUid + '。\n\n点「确定」替换为导入文件，点「取消」放弃导入。')) return false;
    G.records = [];
    G.meta = { uid:newUid, player:null, updatedAt:0, createdAt:0, source:'' };
    loadPlayer(newUid);
  }
  var added = applyFetched(recs, { source:'导入 ' + (name || 'JSON') });
  if (added > 0) toast('导入完成：新增 ' + added + ' 条记录，共 ' + G.records.length + ' 条', false, true);
  else toast('文件中的记录本机都已存在，共 ' + G.records.length + ' 条', false, true);
  return true;
}
function triggerImport(){
  var inp = $('gaFileInput');
  if (inp){ inp.value = ''; inp.click(); }
}
function downloadText(filename, text){
  try {
    var blob = new Blob([text], { type:'application/json;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function(){ URL.revokeObjectURL(url); }, 2000);
  } catch (e) { toast('导出失败：' + e.message, true); }
}
function exportBackup(){
  if (!G.records.length){ toast('还没有记录可导出', true); return; }
  var uid = deriveUid() || 'unknown';
  var list = G.records.map(function(r){
    var uigfType = r.pool === 'weapon' ? '302' : r.pool === 'chronicled' ? '500' : r.pool === 'standard' ? '200' : '301';
    return {
      uigf_gacha_type: uigfType,
      gacha_type: r.gacha_type || uigfType,
      item_id: r.item_id || '',
      count: r.count || '1',
      time: r.time,
      name: r.name,
      item_type: r.item_type,
      rank_type: r.rank,
      id: r.id,
      uid: r.uid || uid
    };
  });
  var now = new Date();
  var stamp = now.getFullYear() + '-' + String(now.getMonth() + 1).padStart(2, '0') + '-' + String(now.getDate()).padStart(2, '0');
  var out = {
    info: {
      export_timestamp: Math.floor(Date.now() / 1000),
      export_app: 'genshin-character-panel-tool',
      export_app_version: 'V7',
      uigf_version: 'v4.0'
    },
    hk4e: [{ uid: uid, timezone: 8, lang: 'zh-cn', list: list }]
  };
  downloadText('原神抽卡记录_' + uid + '_' + stamp + '.json', JSON.stringify(out, null, 2));
  toast('已导出 UIGF 备份（' + list.length + ' 条记录）', false, true);
}
function clearAll(){
  if (!G.records.length){ toast('当前没有记录', false, true); return; }
  if (!window.confirm('确定清空本机保存的全部抽卡记录吗？\n\n共 ' + G.records.length + ' 条。此操作不可撤销，建议先「导出备份」。')) return;
  G.records = [];
  G.meta = { uid:'', player:null, updatedAt:0, createdAt:0, source:'' };
  idbDel(DATASET_KEY).catch(function(){});
  try { localStorage.removeItem(LS_DATASET); } catch (e) {}
  renderAll();
  toast('已清空本机抽卡记录', false, true);
}

/* ---------- 15. 事件绑定 ---------- */
function bindEvents(){
  document.addEventListener('click', function(e){
    var target = e.target;
    if (!target || !target.closest) return;
    // 关闭更新菜单（点击菜单外）
    var menu = $('gaMenu');
    if (menu && menu.classList.contains('on') && !target.closest('.ga-upd')){
      menu.classList.remove('on');
    }
    var tab = target.closest('.app-tab');
    if (tab){
      switchView(tab.getAttribute('data-view'));
      return;
    }
    var el = target.closest('[data-ga]');
    if (!el) return;
    var act = el.getAttribute('data-ga');
    if (act === 'layout'){
      var v = el.getAttribute('data-v');
      if (v === 'single' || v === 'dual'){
        G.settings.layout = v; saveSettings(); renderTop(); renderStage();
      }
      return;
    }
    if (act === 'toggle-pool'){
      var pid = el.getAttribute('data-pool');
      var sel = G.settings.selected || (G.settings.selected = []);
      var i = sel.indexOf(pid);
      if (i >= 0){ sel.splice(i, 1); }
      else {
        if (sel.length >= 2){
          toast('最多同时展示 2 个池子，先取消一个再选', true);
          return;
        }
        sel.push(pid);
      }
      saveSettings(); renderSide(); renderStage();
      return;
    }
    if (act === 'close-pool'){
      var cpid = el.getAttribute('data-pool');
      G.settings.selected = (G.settings.selected || []).filter(function(x){ return x !== cpid; });
      saveSettings(); renderSide(); renderStage();
      return;
    }
    if (act === 'update-main'){ doUpdateDefault(); return; }
    if (act === 'update-menu'){
      var m = $('gaMenu');
      if (m) m.classList.toggle('on');
      return;
    }
    if (act === 'settings'){
      syncSettingsUi(); showMask('gaSettingsMask');
      return;
    }
    if (act === 'close-mask'){
      var mid = el.getAttribute('data-mask');
      if (mid) hideMask(mid);
      return;
    }
    if (act === 'set'){
      var key = el.getAttribute('data-key');
      if (key === 'hideInfo' || key === 'show4' || key === 'showDate'){
        G.settings[key] = !G.settings[key];
        saveSettings(); syncSettingsUi(); renderAll();
      }
      return;
    }
    if (act === 'defupd'){
      var dv = el.getAttribute('data-v');
      if (dv === 'cache' || dv === 'link'){
        G.settings.defaultUpdate = dv; saveSettings(); syncSettingsUi();
      }
      return;
    }
    if (act === 'link-submit'){
      doLinkUpdate(($('gaLinkInput') || {}).value || '');
      return;
    }
    if (act === 'menu'){
      var mact = el.getAttribute('data-act');
      var mnu = $('gaMenu'); if (mnu) mnu.classList.remove('on');
      if (mact === 'cache') doCacheUpdate();
      else if (mact === 'link') openLinkModal();
      else if (mact === 'import') triggerImport();
      else if (mact === 'export') exportBackup();
      else if (mact === 'clear') clearAll();
      return;
    }
  });
  // 点击遮罩空白处关闭（设置 / 链接弹层）
  ['gaSettingsMask','gaLinkMask','gaHelpMask'].forEach(function(id){
    var m = $(id);
    if (!m) return;
    m.addEventListener('click', function(e){
      if (e.target === m) hideMask(id);
    });
  });
  var fileInput = $('gaFileInput');
  if (fileInput){
    fileInput.addEventListener('change', function(){
      var f = this.files && this.files[0];
      if (!f) return;
      readFileAsText(f).then(function(txt){ importFromText(txt, f.name); }).catch(function(err){ toast(err.message, true); });
    });
  }
  document.addEventListener('keydown', function(e){
    if (e.key === 'Escape'){
      ['gaSettingsMask','gaLinkMask','gaHelpMask'].forEach(hideMask);
      var m = $('gaMenu'); if (m) m.classList.remove('on');
    }
    if ((e.key === 'Enter' || e.key === ' ') && document.activeElement && document.activeElement.classList && document.activeElement.classList.contains('pool-item')){
      e.preventDefault();
      document.activeElement.click();
    }
  });
}

/* ---------- 16. 视图切换 / 启动 ---------- */
function switchView(view, skipSave){
  if (view !== 'gacha' && view !== 'panel') view = 'panel';
  G.view = view;
  var pv = $('panelView'), gv = $('gachaView');
  if (pv) pv.style.display = view === 'panel' ? '' : 'none';
  if (gv) gv.classList.toggle('on', view === 'gacha');
  document.querySelectorAll('.app-tab').forEach(function(b){
    b.classList.toggle('on', b.getAttribute('data-view') === view);
  });
  if (view === 'gacha'){
    ensureLoaded().then(function(){
      if (G.loaded) renderAll();
    });
  }
  if (!skipSave){
    try { localStorage.setItem('gi_view', view); } catch (e) {}
    try { history.replaceState(null, '', view === 'gacha' ? '#gacha' : location.pathname + location.search); } catch (e) {}
  }
}
var loadedPromise = null;
function ensureLoaded(){
  if (loadedPromise) return loadedPromise;
  loadedPromise = loadDataset().then(function(d){
    if (d && d.records){
      G.records = mergeRecords([], d.records.map(normRecord).filter(Boolean));
      G.meta = {
        uid: (d.meta && d.meta.uid) || '',
        player: (d.meta && d.meta.player) || null,
        updatedAt: (d.meta && d.meta.updatedAt) || 0,
        createdAt: (d.meta && d.meta.createdAt) || 0,
        source: (d.meta && d.meta.source) || ''
      };
    }
    G.loaded = true;
    G.analysis = analyseAll();
    if (G.records.length){
      var uid = deriveUid();
      if (uid && (!G.meta.player || G.meta.uid !== uid)) loadPlayer(uid);
      if (uid && !G.meta.uid) G.meta.uid = uid;
    }
    return true;
  }).catch(function(){ G.loaded = true; G.analysis = analyseAll(); return true; });
  return loadedPromise;
}
function bootGacha(){
  if (!$('gachaView')) return;
  bindEvents();
  syncSettingsUi();
  ensureLoaded();
  var want = '';
  try { want = localStorage.getItem('gi_view') || ''; } catch (e) {}
  if (location.hash === '#gacha') want = 'gacha';
  if (want === 'gacha') switchView('gacha', true);
  else switchView('panel', true);
}

/* 暴露给调试 / 自动化验证（不参与正常交互） */
window.__GACHA__ = {
  state: G,
  analyseAll: analyseAll,
  parseUigfJson: parseUigfJson,
  importFromText: importFromText,
  normalize: normRecord,
  refresh: function(){ renderAll(); },
  doCacheUpdate: doCacheUpdate
};

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bootGacha);
else bootGacha();

})();
