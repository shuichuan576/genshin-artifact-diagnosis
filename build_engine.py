# -*- coding: utf-8 -*-
"""把 miao-plugin 的伤害计算引擎（DmgCalcMeta/DmgMastery/AttrItem/DmgAttr/DmgCalc/DmgBuffs
+ 武器/圣遗物/角色 calc.js）原样打包为浏览器可用的 engine.js。
仅剥离 import/export 并注入 lodash/Format/Meta/Weapon/ArtifactSet  shim，计算逻辑逐行保留。
用法：MIAO_REPO=<miao仓库> python build_engine.py
"""
import os, re, json, glob

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
META = os.path.join(REPO, 'resources', 'meta-gs')
DMG = os.path.join(REPO, 'models', 'dmg')


def read(p):
    return open(p, encoding='utf-8').read()


def strip_imports(src):
    return re.sub(r'^\s*import[^\n]*\n', '', src, flags=re.M)


def constify(src):
    return re.sub(r'export\s+const\s+', 'const ', src)


def iife(src, ret):
    return '(function(){\n' + src + '\nreturn ' + ret + ';\n})()'


parts = []

# ---------------- lodash / Format / Meta shim ----------------
parts.append(r'''
/* ---- lodash 子集（稳定排序 / 深合并，与原版行为一致） ---- */
var lodash = (function(){
  function isObj(o){ return o && typeof o === 'object' && !Array.isArray(o); }
  function forEach(coll, fn){
    if (Array.isArray(coll)){ for (var i=0;i<coll.length;i++){ if (fn(coll[i], i, coll) === false) break; } }
    else if (isObj(coll)){ for (var k of Object.keys(coll)){ if (fn(coll[k], k, coll) === false) break; } }
    return coll;
  }
  function sortBy(arr, keys){
    var ks = Array.isArray(keys) ? keys : [keys];
    var get = function(x, k){ return typeof k === 'function' ? k(x) : x[k]; };
    return arr.slice().sort(function(a,b){
      for (var i=0;i<ks.length;i++){
        var av = get(a, ks[i]), bv = get(b, ks[i]);
        if (av > bv) return 1; if (av < bv) return -1;
      }
      return 0;
    });
  }
  function merge(target){
    for (var i=1;i<arguments.length;i++){
      var src = arguments[i];
      if (!isObj(src)) continue;
      for (var k of Object.keys(src)){
        var sv = src[k];
        if (isObj(sv)){
          if (!isObj(target[k])) target[k] = {};
          merge(target[k], sv);
        } else if (Array.isArray(sv)){
          target[k] = sv.slice();
        } else if (sv !== undefined){
          target[k] = sv;
        }
      }
    }
    return target;
  }
  return {
    forEach: forEach,
    sortBy: sortBy,
    merge: merge,
    concat: function(){ var r=[]; for (var i=0;i<arguments.length;i++){ var a=arguments[i]; if (Array.isArray(a)) r=r.concat(a); else if (a!==undefined&&a!==null&&a!==false) r.push(a); } return r; },
    filter: function(arr, fn){ return (arr||[]).filter(fn); },
    map: function(arr, fn){ return (arr||[]).map(fn); },
    values: function(o){ return Object.keys(o||{}).map(function(k){ return o[k]; }); },
    mapValues: function(o, fn){ var r={}; for (var k of Object.keys(o||{})) r[k]=fn(o[k],k); return r; },
    slice: function(arr, a, b){ return (arr||[]).slice(a,b); },
    isFunction: function(f){ return typeof f === 'function'; },
    isUndefined: function(v){ return v === undefined; },
    isPlainObject: isObj,
    isString: function(s){ return typeof s === 'string'; },
    isNumber: function(n){ return typeof n === 'number'; },
    isArray: Array.isArray,
    isEmpty: function(o){ return !o || Object.keys(o).length === 0; },
    trim: function(s){ return String(s).trim(); },
    extend: Object.assign
  };
})();
/* ---- Format shim（与 miao components Format 同口径） ---- */
var Format = {
  comma: function(n, d){
    n = Number(n); if (!isFinite(n)) return '0';
    d = d || 0;
    return n.toLocaleString('en-US', {minimumFractionDigits:d, maximumFractionDigits:d});
  },
  pct: function(n, d){ d = (d === undefined) ? 1 : d; return (Number(n)||0).toFixed(d) + '%'; },
  percent: function(n, d){ d = (d === undefined) ? 1 : d; return (Number(n) * 100 || 0).toFixed(d) + '%'; },
  elemName: function(el){ return (DATA.elemCN||{})[el] || el; },
  isElem: function(key){ return ['pyro','hydro','cryo','electro','anemo','geo','dendro'].indexOf(key) >= 0; },
  sameElem: function(a, b){ return a === b || (DATA.elemCN||{})[a] === (DATA.elemCN||{})[b]; },
  eachElem: function(fn){ ['pyro','hydro','cryo','electro','anemo','geo','dendro'].forEach(function(k){ fn(k, (DATA.elemCN||{})[k]); }); }
};
var Meta = { getMeta: function(game, kind){ return { attrMap: DATA.attrMap }; } };
''')

# ---------------- DmgCalcMeta ----------------
src = constify(strip_imports(read(os.path.join(DMG, 'DmgCalcMeta.js'))))
names = re.findall(r'export\s+const\s+(\w+)', read(os.path.join(DMG, 'DmgCalcMeta.js')))
parts.append('var DmgCalcMeta = ' + iife(src, '{' + ','.join(names) + '}') + ';\n'
             + 'var erType = DmgCalcMeta.erType, erTitle = DmgCalcMeta.erTitle, eleBaseDmg = DmgCalcMeta.eleBaseDmg,\n'
             + '    cryBaseDmg = DmgCalcMeta.cryBaseDmg, breakBaseDmg = DmgCalcMeta.breakBaseDmg, elationBaseDmg = DmgCalcMeta.elationBaseDmg,\n'
             + '    stellarConductFactor = DmgCalcMeta.stellarConductFactor;')

# ---------------- DmgMastery / AttrItem ----------------
src = strip_imports(read(os.path.join(DMG, 'DmgMastery.js'))).replace('export default DmgMastery', '')
parts.append('var DmgMastery = ' + iife(src, 'DmgMastery') + ';')
src = strip_imports(read(os.path.join(DMG, 'AttrItem.js'))).replace('export default class', 'class')
parts.append('var AttrItem = ' + iife(src, 'AttrItem') + ';')

# ---------------- Weapon / ArtifactSet shim ----------------
parts.append(r'''
/* ---- step / staticStep（武器精炼表） ---- */
function wStep(start, inc){
  if (inc === undefined) inc = start / 4;
  var r = []; for (var i=0;i<5;i++) r.push(Math.round((start + inc*i)*10000)/10000);
  return r;
}
function wStaticStep(key, start, inc){ return { isStatic: true, refine: (function(){ var o={}; o[key]=wStep(start,inc); return o; })() }; }
var WEAPON_BUFFS = {};
var ARTI_BUFFS = {};
var Weapon = {
  get: function(name){
    var w = null;
    for (var i=0;i<DATA.weapons.length;i++) if (DATA.weapons[i].name === name){ w = DATA.weapons[i]; break; }
    if (!w) return false;
    return {
      name: w.name, type: w.type,
      getWeaponAffixBuffs: function(affix, isStatic){
        var fn = WEAPON_BUFFS[w.type];
        if (!fn) return [];
        var map = fn(wStep, wStaticStep);
        var buffs = map[w.name];
        if (!buffs) return [];
        if (lodash.isPlainObject(buffs) || lodash.isFunction(buffs)) buffs = [buffs];
        var tables = {};
        lodash.forEach(w.tables || {}, function(ds, idx){ tables[idx] = ds[affix-1]; });
        var ret = [];
        lodash.forEach(buffs, function(ds){
          if (lodash.isFunction(ds)) ds = ds(tables);
          if (!ds) return true;
          if (!!ds.isStatic !== !!isStatic) return true;
          if (ds.isStatic){
            var tmp = {};
            if (ds.idx && ds.key){ if (!tables[ds.idx]) return true; tmp[ds.key] = tables[ds.idx]; }
            if (ds.refine) lodash.forEach(ds.refine, function(r, key){ tmp[key] = r[affix-1] * (ds.buffCount || 1); });
            if (!lodash.isEmpty(tmp)) ret.push({ isStatic: true, data: tmp });
            return true;
          }
          if (!/：/.test(ds.title)) ds.title = w.name + '：' + ds.title;
          ds.data = ds.data || {};
          if (ds.idx && ds.key){
            if (!tables[ds.idx]) return true;
            ds.data[ds.key] = tables[ds.idx];
          } else if (ds.refine){
            lodash.forEach(ds.refine, function(r, key){
              ds.data[key] = function(ds2){ return r[ds2.refine] * (ds.buffCount || 1); };
            });
          }
          ret.push(ds);
        });
        return ret;
      }
    };
  }
};
var ArtifactSet = {
  eachSet: function(counts, fn){
    lodash.forEach(counts || {}, function(v, k){
      if (v >= 4) fn({ name: k }, 2);
      fn({ name: k }, v);
    });
  },
  getArtisSetBuff: function(name, num){
    var ret = (ARTI_BUFFS[name] && ARTI_BUFFS[name][num]) || ARTI_BUFFS[name + num];
    if (!ret) return false;
    if (lodash.isPlainObject(ret)) return [ret];
    return ret;
  }
};
''')

# ---------------- DmgAttr / DmgCalc / DmgBuffs（逻辑原样） ----------------
for fn in ['DmgAttr', 'DmgCalc', 'DmgBuffs']:
    src = strip_imports(read(os.path.join(DMG, fn + '.js')))
    src = src.replace('export default ' + fn, '')
    parts.append('var ' + fn + ' = ' + iife(src, fn) + ';')

# ---------------- 武器 calc.js ×5 ----------------
for wt in ['sword', 'claymore', 'polearm', 'bow', 'catalyst']:
    src = read(os.path.join(META, 'weapon', wt, 'calc.js'))
    src = src.replace('export default function', 'function', 1)
    parts.append('WEAPON_BUFFS[' + json.dumps(wt) + '] = ' + src + ';')

# ---------------- 圣遗物 calc.js ----------------
src = read(os.path.join(META, 'artifact', 'calc.js'))
src = src.replace('export default buffs', '')
parts.append('ARTI_BUFFS = ' + iife(src, 'buffs') + ';')

# ---------------- 角色 calc.js ----------------
rule_files = sorted(glob.glob(os.path.join(META, 'character', '*', 'calc.js'))) + \
             sorted(glob.glob(os.path.join(META, 'character', '旅行者', '*', 'calc.js')))
n_rules = 0
for f in rule_files:
    parts_path = f.replace('\\', '/').split('/')
    if parts_path[-2] in ('anemo', 'cryo', 'dendro', 'electro', 'geo', 'hydro', 'pyro'):
        nm = '旅行者/' + parts_path[-2]
    else:
        nm = parts_path[-2]
    raw = read(f)
    names = re.findall(r'export\s+const\s+(\w+)', raw)
    if not names:
        continue
    src = constify(strip_imports(raw))
    ret = '{' + ','.join(n + ': (typeof ' + n + ' !== "undefined" ? ' + n + ' : undefined)' for n in names) + '}'
    parts.append('DMG_RULES[' + json.dumps(nm, ensure_ascii=False) + '] = ' + iife(src, ret) + ';')
    n_rules += 1
print('dmg rules:', n_rules)

# ---------------- ProfileDmg 编排（mode=profile, enemyLv=103，与原版一致） ----------------
parts.append(r'''
function dmgTalentMaps(p){
  var td = p.isTraveler ? ((DATA.travelerElems||{})[p.elem]||{}).talentData : ((DATA.charsByName||{})[p.name]||{}).talentData;
  td = td || {};
  var ret = { talentLevel: p.talent || {} };
  ['a','e','q'].forEach(function(key){
    var level = (p.talent && p.talent[key]) || 1;
    var map = {};
    lodash.forEach(td[key] || {}, function(ds, k){ map[k] = ds[level-1]; });
    ret[key] = map;
  });
  return ret;
}
function calcProfileDmg(p){
  var rule = DMG_RULES[p.ruleName];
  if (!rule || !rule.details) return null;
  var talent = dmgTalentMaps(p);
  var meta = {
    characterName: p.name, uid: p.uid, level: p.level, cons: p.cons * 1,
    talent: talent, trees: {}, weapon: p.weapon
  };
  var originalAttr = DmgAttr.getAttr({ attr: p.attr, weapon: p.weapon, char: { weaponTypeName: p.weaponTypeName, elem: p.elem }, game: 'gs' });
  var buffs = DmgBuffs.getBuffs({ weapon: p.weapon, artis: p.setCounts }, rule.buffs || [], 'gs');
  var defParams = lodash.isFunction(rule.defParams) ? rule.defParams(meta) : (rule.defParams || {});
  // 目标等级默认 103（与原版 profile 口径一致）；页面「目标」下拉可传 enemyLv 覆盖
  var enemyLv = (p && p.enemyLv) ? (+p.enemyLv || 103) : 103;
  var ret = [];
  lodash.forEach(rule.details, function(detail){
    if (lodash.isFunction(detail)){
      var a0 = DmgAttr.calcAttr({ originalAttr: originalAttr, buffs: buffs, artis: p.setCounts, meta: meta }).attr;
      var ds0 = lodash.merge({ talent: talent }, DmgAttr.getDs(a0, meta));
      detail = detail(lodash.merge({}, ds0, { attr: a0, profile: p }));
    }
    if (!detail || detail.isStatic) return true;
    if (detail.cons && meta.cons < detail.cons * 1) return true;
    var params = lodash.merge({}, defParams, lodash.isFunction(detail.params) ? detail.params(meta) : (detail.params || {}));
    var cr = DmgAttr.calcAttr({ originalAttr: originalAttr, buffs: buffs, artis: p.setCounts, meta: meta, params: params, talent: detail.talent || '', game: 'gs' });
    var ds = lodash.merge({ talent: talent }, DmgAttr.getDs(cr.attr, meta, params));
    ds.artis = p.setCounts;
    if (detail.check && !detail.check(ds)) return true;
    var dmg = DmgCalc.getDmgFn({ ds: ds, attr: cr.attr, level: p.level, enemyLv: enemyLv, game: 'gs' });
    if (detail.dmg){
      var r = detail.dmg(ds, dmg);
      ret.push({ title: lodash.isFunction(detail.title) ? detail.title(ds) : detail.title, dmg: r.dmg, avg: r.avg });
    }
  });
  if (!ret.length) return null;
  return { ret: ret, enemyLv: enemyLv, enemyName: rule.enemyName || '小宝', createdBy: (rule.createdBy || '喵喵').slice(0, 15) };
}
''')

body = '\n'.join(parts)
out = '/* miao-plugin 伤害引擎打包（AxiuCN/miao-plugin，MIT） */\nvar DMG_RULES = {};\n(function(){\n' + body + '\nwindow.MIAO_DMG = { calcProfileDmg: calcProfileDmg, DmgAttr: DmgAttr, DmgCalc: DmgCalc, lodash: lodash, Format: Format };\n})();\n'
open(os.path.join(HERE, 'engine.js'), 'w', encoding='utf-8').write(out)
print('engine.js bytes', os.path.getsize(os.path.join(HERE, 'engine.js')))