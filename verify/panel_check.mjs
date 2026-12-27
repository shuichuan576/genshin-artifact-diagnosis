// 用真实 Enka 数据验证面板计算：目标 = fightPropMap 零误差
// 用法：node verify/panel_check.mjs <9位UID | enka.json路径>
import fs from 'node:fs'

const D = JSON.parse(fs.readFileSync(new URL('../data.json', import.meta.url), 'utf8'))
const arg = process.argv[2]
if (!arg) { console.error('用法：node verify/panel_check.mjs <9位UID | enka.json路径>'); process.exit(2) }
let ENKA
if (/^\d{9}$/.test(arg)) {
  const resp = await fetch('https://enka.network/api/uid/' + arg, { headers: { 'User-Agent': 'miao-artifact-verify/1.0' } })
  if (!resp.ok) { console.error('Enka 返回 HTTP ' + resp.status); process.exit(2) }
  ENKA = await resp.json()
} else {
  ENKA = JSON.parse(fs.readFileSync(arg, 'utf8'))
}
if (ENKA.error || !ENKA.avatarInfoList || !ENKA.avatarInfoList.length) {
  console.error('无展柜角色数据：' + (ENKA.error || 'avatarInfoList 为空（需在游戏内公开角色展柜）'))
  process.exit(2)
}

const ELEM_CN = D.elemCN
const CHARS_BY_ID = {}; D.chars.forEach(c => CHARS_BY_ID[c.id] = c)
const W_BY_NAME = {}; D.weapons.forEach(w => { if (!W_BY_NAME[w.name]) W_BY_NAME[w.name] = w })
const SET_BY_NAME = {}; D.sets.forEach(s => SET_BY_NAME[s.name] = s)
const SLOT = { EQUIP_BRACER: 1, EQUIP_NECKLACE: 2, EQUIP_SHOES: 3, EQUIP_RING: 4, EQUIP_DRESS: 5 }
const ELEM_KEYS = ['pyro', 'hydro', 'cryo', 'electro', 'anemo', 'geo', 'dendro']
const DMG_FP = { pyro: '40', hydro: '42', cryo: '46', electro: '41', anemo: '44', geo: '45', dendro: '43' }
const CHAR_BUFFS = {}
D.charBuffs.forEach(b => b.ids.forEach(id => CHAR_BUFFS[id] = Object.assign({}, CHAR_BUFFS[id] || {}, b.attrs)))

function calcPromote (lv, steps) {
  let p = 0
  for (let i = 0; i < steps.length - 1; i++) {
    if (lv >= steps[i] && lv <= steps[i + 1]) return p
    p++
  }
  return p
}

function charBase (c, level, promote) {
  const lvStep = [1, 20, 40, 50, 60, 70, 80, 90, 100]
  if (promote === undefined || promote === null) promote = calcPromote(level, lvStep)
  let lvLeft = 1, lvRight = 20, curr = 0
  for (let idx = 0; idx < lvStep.length - 1; idx++) {
    if (curr === promote && level >= lvStep[idx] && level <= lvStep[idx + 1]) { lvLeft = lvStep[idx]; lvRight = lvStep[idx + 1]; break }
    curr++
  }
  const det = c.details || {}
  const left = det[lvLeft + '+'] || det[lvLeft] || []
  const right = det[lvRight] || []
  const lin = i => +left[i] + (+right[i] - +left[i]) * (level - lvLeft) / (lvRight - lvLeft)
  const step = i => +left[i] + (+right[i] - +left[i]) * Math.floor((level - lvLeft) / 5) / Math.round((lvRight - lvLeft) / 5)
  return { hpBase: lin(0), atkBase: lin(1), defBase: lin(2), asc: step(3), ascKey: (c.keys || [])[3] || 'atkPct' }
}

function weaponBase (w, level, promote) {
  const lvStep = [1, 20, 40, 50, 60, 70, 80, 90]
  if (promote === undefined || promote === null) promote = calcPromote(level, lvStep)
  let lvLeft = 1, lvRight = 20, curr = 0
  for (let idx = 0; idx < lvStep.length - 1; idx++) {
    if (curr === promote && level >= lvStep[idx] && level <= lvStep[idx + 1]) { lvLeft = lvStep[idx]; lvRight = lvStep[idx + 1]; break }
    curr++
  }
  const wa = w.atk || {}, wb = w.bonus || {}
  const vl = wa[lvLeft + '+'] !== undefined ? wa[lvLeft + '+'] : (wa[lvLeft] || 0)
  const vr = wa[lvRight] || 0
  const atkBase = vl + (vr - vl) * (level - lvLeft) / (lvRight - lvLeft)
  const bl = wb[lvLeft + '+'] !== undefined ? wb[lvLeft + '+'] : (wb[lvLeft] || 0)
  const br = wb[lvRight] || 0
  const stepCount = Math.ceil((lvRight - lvLeft) / 5)
  const valueStep = (br - bl) / stepCount
  const bonus = bl + (stepCount - Math.ceil((lvRight - level) / 5)) * valueStep
  return { atkBase, bonus }
}

// 副词条按 roll ID 精确还原（miao ArtisAttr.getAttr）
function exactSubs (ids) {
  const agg = {}
  for (const id of ids) {
    const cfg = D.attrIdMap[String(id)]
    if (!cfg) { console.log('  !! unknown sub id', id); continue }
    const mul = D.attrMap[cfg.key] && D.attrMap[cfg.key].format === 'pct' ? 100 : 1
    agg[cfg.key] = (agg[cfg.key] || 0) + cfg.value * mul
  }
  return Object.entries(agg).map(([key, value]) => ({ key, value }))
}

function parseAvatar (av) {
  const id = String(av.avatarId)
  const raw = CHARS_BY_ID[id]
  const isTrav = id === '10000005' || id === '10000007'
  let elem = raw ? raw.elem : 'anemo'
  if (isTrav) {
    elem = 'anemo'
    for (const sid of Object.keys(av.skillLevelMap || {})) {
      if (D.travelerTalentElem[sid]) { elem = D.travelerTalentElem[sid]; break }
    }
  }
  const level = +(av.propMap['4001'].val || av.propMap['4001'].ival)
  const promote = +(av.propMap['1002'].val || av.propMap['1002'].ival || 0)
  const cons = (av.talentIdList || []).length
  const eq = av.equipList || []
  const wEq = eq.find(e => e.flat && e.flat.itemType === 'ITEM_WEAPON')
  let weapon = null
  if (wEq) {
    const name = D.weaponMap[String(wEq.itemId)] || ''
    const wd = W_BY_NAME[name]
    const am = wEq.weapon.affixMap || {}
    const affix = (Object.values(am)[0] || 0) + 1
    weapon = { name, wd, level: wEq.weapon.level, promote: wEq.weapon.promoteLevel, affix }
  }
  const arts = []
  for (const e of eq) {
    if (!e.flat || e.flat.itemType !== 'ITEM_RELIQUARY') continue
    const idx = SLOT[e.flat.equipType]
    const re = e.reliquary || {}
    const level2 = Math.min(20, (re.level || 1) - 1)
    const mainKeyRaw = D.mainIdMap[String(re.mainPropId)] || ''
    let mainKey = mainKeyRaw
    if (ELEM_KEYS.includes(mainKeyRaw)) mainKey = (mainKeyRaw === elem) ? 'dmg' : mainKeyRaw
    const mainVal = +e.flat.reliquaryMainstat.statValue
    const subs = exactSubs(re.appendPropIdList || [])
    const setName = (D.artiSetIndex || {})[String(Math.floor(e.itemId / 1000))] || D.artiMap[String(Math.floor(e.itemId / 10))] || ''
    arts.push({ idx, mainKey, mainKeyRaw, mainVal, subs, level: level2, setName, itemId: e.itemId })
  }
  arts.sort((a, b) => a.idx - b.idx)
  const setCounts = {}
  arts.forEach(a => { if (a.setName) setCounts[a.setName] = (setCounts[a.setName] || 0) + 1 })
  return { id, name: raw ? raw.name : id, raw, isTrav, elem, level, promote, cons, weapon, arts, setCounts, fp: av.fightPropMap || {} }
}

function computePanel (d) {
  const c = d.raw
  const cb = charBase(c, d.level, d.promote)
  const A = { hpBase: cb.hpBase, atkBase: cb.atkBase, defBase: cb.defBase,
    hpPct: 0, atkPct: 0, defPct: 0, hpPlus: 0, atkPlus: 0, defPlus: 0,
    cpct: 5, cdmg: 50, recharge: 100, mastery: 0, dmg: 0, phy: 0, heal: 0 }
  const add = (k, v) => {
    if (!v) return
    if (k === 'atk') k = 'atkPct'
    else if (k === 'hp') k = 'hpPct'
    else if (k === 'def') k = 'defPct'
    if (A[k] !== undefined) A[k] += v
  }
  // 突破属性（miao: keys[3]，flat hp/atk/def 按 plus，其余按 key 本身）
  if (['hp', 'atk', 'def'].includes(cb.ascKey)) add(cb.ascKey + 'Plus', cb.asc)
  else add(cb.ascKey, cb.asc)
  // 特殊角色自带
  const cbuff = CHAR_BUFFS[d.id] || (d.isTrav ? CHAR_BUFFS['10000005'] : null)
  if (cbuff) for (const [k, v] of Object.entries(cbuff)) add(k, v)
  // 角色 calc.js 静态 buff
  const statics = D.charCalcStatic[d.name] || []
  for (const data of statics) for (const [k, v] of Object.entries(data)) add(k, v)
  // 武器
  if (d.weapon && d.weapon.wd) {
    const w = d.weapon.wd
    const ws = weaponBase(w, d.weapon.level, d.weapon.promote)
    A.atkBase += ws.atkBase
    if (w.bonusKey) add(w.bonusKey, ws.bonus)
    for (const [k, arr] of Object.entries(w.static || {})) {
      if (k === 'shield') continue
      add(k, arr[Math.min(4, d.weapon.affix - 1)])
    }
  }
  // 圣遗物（主词条取 Enka 精确值；副词条按 roll 还原；异色杯不计入面板）
  for (const a of d.arts) {
    if (ELEM_KEYS.includes(a.mainKey)) {
      if (a.mainKey === d.elem) add('dmg', a.mainVal)
      // 异色杯：miao 计 coloringDmg 或忽略，不影响面板
    } else add(a.mainKey, a.mainVal)
    for (const s of a.subs) add(s.key, s.value)
  }
  // 2 件套静态（元素校验）
  for (const [nm, cnt] of Object.entries(d.setCounts)) {
    if (cnt < 2) continue
    const st = SET_BY_NAME[nm]
    if (st && st.p2 && (!st.p2.elem || st.p2.elem === ELEM_CN[d.elem])) add(st.p2.key, st.p2.val)
  }
  return {
    hp: A.hpBase * (1 + A.hpPct / 100) + A.hpPlus,
    atk: A.atkBase * (1 + A.atkPct / 100) + A.atkPlus,
    def: A.defBase * (1 + A.defPct / 100) + A.defPlus,
    cpct: A.cpct, cdmg: A.cdmg, recharge: A.recharge, mastery: A.mastery, dmg: A.dmg, phy: A.phy, heal: A.heal,
    _A: A, _cb: cb
  }
}

let allOk = true
for (const av of ENKA.avatarInfoList) {
  const d = parseAvatar(av)
  const p = computePanel(d)
  const fp = d.fp
  const checks = [
    ['HP', p.hp, fp['2000'], 0.1],
    ['ATK', p.atk, fp['2001'], 0.1],
    ['DEF', p.def, fp['2002'], 0.1],
    ['CR', p.cpct, (fp['20'] || 0) * 100, 0.01],
    ['CD', p.cdmg, (fp['22'] || 0) * 100, 0.01],
    ['ER', p.recharge, (fp['23'] || 0) * 100, 0.01],
    ['EM', p.mastery, fp['28'] || 0, 0.01],
    ['PHY', p.phy, (fp['30'] || 0) * 100, 0.01],
    ['DMG', p.dmg, (fp[DMG_FP[d.elem]] || 0) * 100, 0.01]
  ]
  console.log(`\n=== ${d.name} Lv.${d.level} P${d.promote} C${d.cons} ${d.elem} 武器:${d.weapon ? d.weapon.name + ' Lv' + d.weapon.level + ' P' + d.weapon.promote + ' R' + d.weapon.affix : '无'}`)
  console.log('  套装:', JSON.stringify(d.setCounts), ' 突破:', d._cb ? '' : '', p._cb.ascKey, p._cb.asc)
  console.log('  atkPct构成:', p._A.atkPct.toFixed(2), 'atkBase:', p._A.atkBase.toFixed(2), 'atkPlus:', p._A.atkPlus.toFixed(2))
  for (const [nm, got, want, tol] of checks) {
    const diff = got - want
    const ok = Math.abs(diff) <= tol
    if (!ok) allOk = false
    console.log(`  ${ok ? 'OK ' : 'BAD'} ${nm}: computed=${got.toFixed(4)} game=${want.toFixed(4)} diff=${diff.toFixed(4)}`)
  }
}
console.log(allOk ? '\nALL PANEL CHECKS PASS' : '\nPANEL CHECKS FAILED')
process.exit(allOk ? 0 : 1)