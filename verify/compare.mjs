// Oracle check: run the REAL AxiuCN/miao-plugin ArtisMark.js / ArtisMarkCfg.js (with stubbed deps)
// against the ported implementation inside app.template.html.
import { registerHooks } from 'node:module'
import { pathToFileURL } from 'node:url'
import fs from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'))
const TOOL = path.resolve(HERE, '..')
const REPO = process.env.MIAO_REPO || path.resolve(TOOL, 'miao-plugin')
if (!fs.existsSync(path.join(REPO, 'models/artis/ArtisMark.js'))) {
  console.error('未找到 miao-plugin 仓库：' + REPO + '\n请先 git clone https://github.com/AxiuCN/miao-plugin.git miao-plugin，或用环境变量 MIAO_REPO 指定路径')
  process.exit(2)
}
const url = (p) => pathToFileURL(p).href

registerHooks({
  resolve (specifier, context, nextResolve) {
    if (specifier === 'lodash') return { url: url(path.join(HERE, 'stub-lodash.mjs')), shortCircuit: true }
    if (specifier === '#miao') return { url: url(path.join(HERE, 'stub-miao.mjs')), shortCircuit: true }
    if (specifier === '#miao.models') return { url: url(path.join(HERE, 'stub-miao.mjs')), shortCircuit: true }
    return nextResolve(specifier, context)
  }
})

const { default: ArtisMark } = await import(url(path.join(REPO, 'models/artis/ArtisMark.js')))
const { default: ArtisMarkCfg } = await import(url(path.join(REPO, 'models/artis/ArtisMarkCfg.js')))

// ---------- load the port in a vm ----------
const tpl = fs.readFileSync(path.join(TOOL, 'app.template.html'), 'utf8')
const cut = tpl.indexOf('* 4. 有效词条与毕业档位')
if (cut < 0) throw new Error('marker not found')
let app = tpl.slice(tpl.indexOf('(function(){'), tpl.lastIndexOf('/* ====', cut))
app = app.replace('(function(){', '').replace("'use strict';", '')
app += '\nglobalThis.__P = { evaluateArtifacts, computePanel, MIAO, CHAR_MANUAL, WEAPON_BY_NAME, SET_BY_NAME, MANUAL_BY_NAME, TRAVELER, miaoCharArtisCfg };'

const dataTxt = fs.readFileSync(path.join(TOOL, 'data.json'), 'utf8')
const rulesTxt = fs.readFileSync(path.join(TOOL, 'rules.js'), 'utf8')
const sandbox = { console }
vm.createContext(sandbox)
vm.runInContext('var DATA = ' + dataTxt + '; var usefulAttr = DATA.weights;\n' + rulesTxt + '\n' + app, sandbox, { filename: 'port.js' })
const P = sandbox.__P

// ---------- helpers ----------
const ELEM_KEY_BY_CN = { 火: 'pyro', 水: 'hydro', 冰: 'cryo', 雷: 'electro', 风: 'anemo', 岩: 'geo', 草: 'dendro' }
const SET_ABBR = {}
for (const s of P.SET_BY_NAME ? Object.values(P.SET_BY_NAME) : []) SET_ABBR[s.name] = s.abbr

async function ruleFor (charName) {
  const dir = path.join(REPO, 'resources/meta-gs/character', charName)
  const file = path.join(dir, 'artis.js')
  if (!fs.existsSync(file)) return false
  const mod = await import(url(file))
  return mod.default
}

function makeOracleProfile ({ charName, elem, weapon, attr, cons, sets, oracleArts }) {
  const dataChar = JSON.parse(dataTxt).chars.find((c) => c.name === charName) || JSON.parse(dataTxt).chars.find((c) => c.name === '旅行者')
  const raw = JSON.parse(dataTxt)
  const ch = raw.chars.find((c) => c.name === charName) || raw.chars.find((c) => c.name === '旅行者')
  const char = {
    name: charName, abbr: ch ? ch.abbr : charName, game: 'gs', isGs: true,
    baseAttr: ch ? ch.baseAttr : raw.chars.find((c) => c.name === '旅行者').baseAttr,
    _rule: ruleForCache[charName] || false,
    getArtisCfg () { return this._rule }
  }
  const setCounts = {}
  for (const a of oracleArts) setCounts[a.set] = (setCounts[a.set] || 0) + 1
  const abbrs = []
  for (const nm of Object.keys(setCounts)) {
    if (setCounts[nm] < 2) continue
    const cnt = setCounts[nm] >= 4 ? 4 : 2
    const ab = SET_ABBR[nm] || nm
    abbrs.push(ab + cnt, nm + cnt)
  }
  const artis = oracleArts.slice()
  artis.getSetData = () => ({ abbrs, sets: setCounts })
  artis.is = function (check, pos = '') {
    if (pos) {
      const main = {}
      this.forEach((a, i) => { main[i + 1] = a.main.key })
      let ok = true
      const attrs = String(check).split(',')
      for (const p of String(pos).split(',')) {
        const pa = main[p]
        if (!attrs.includes(pa)) {
          if (p === '4' && attrs.includes('dmg') && ['pyro', 'hydro', 'cryo', 'electro', 'anemo', 'geo', 'dendro'].includes(pa)) continue
          ok = false
        }
      }
      return ok
    }
    return String(check).split(',').some((s) => abbrs.includes(s))
  }
  return { isProfile: true, game: 'gs', char, elem, weapon, attr, cons, artis }
}

const ruleForCache = {}
for (const n of fs.readdirSync(path.join(REPO, 'resources/meta-gs/character'))) {
  if (fs.existsSync(path.join(REPO, 'resources/meta-gs/character', n, 'artis.js'))) {
    ruleForCache[n] = (await import(url(path.join(REPO, 'resources/meta-gs/character', n, 'artis.js')))).default
  }
}

function oracleEval ({ oracleProfile, oracleArts }) {
  const charCfg = ArtisMarkCfg.getCfg(oracleProfile)
  const { elem } = oracleProfile
  const marks = oracleArts.map((arti, i) => ArtisMark.getMark({ charCfg, idx: i + 1, arti, elem, game: 'gs', id: oracleProfile.char.id }))
  const total = marks.reduce((a, b) => a + b, 0)
  const cfgInfo = ArtisMarkCfg.getCharArtisCfg(oracleProfile)
  return { marks, total, title: cfgInfo.title, weight: cfgInfo.attrWeight, attrs: charCfg.attrs }
}

function portEval ({ charName, elem, weapon, elemKey, cons, set: setObj, setCount, portArts, attrOverride }) {
  const char = P.MANUAL_BY_NAME[charName] || P.TRAVELER
  const state = {
    char, weapon, level: 80, wlevel: 80, affix: weapon.affix, cons, elem: elemKey,
    set: setObj, setCount, fourPc: false, dual: false, arts: portArts, extra: {}, setName: setObj.name
  }
  const panel = P.computePanel(state)
  const attr = Object.assign({ cpct: panel.cpct, cdmg: panel.cdmg, mastery: panel.mastery, recharge: panel.recharge, hp: panel.hp, atk: panel.atk, def: panel.def, dmg: panel.dmg }, attrOverride || {})
  const weaponCtx = { name: weapon.name, affix: weapon.affix, bonusKey: weapon.bonusKey || '' }
  const setCounts = {}
  if (setCount) setCounts[setObj.name] = setCount
  const res = P.evaluateArtifacts(portArts, char, weaponCtx, attr, elemKey, cons, setCounts)
  return { marks: res.rows.map((r) => r.mark), total: res.total, title: res.cfgInfo.title, weight: res.cfgInfo.attrWeight, panel, res }
}

// ---------- test cases ----------
const raw = JSON.parse(dataTxt)
const setOf = (name) => raw.sets.find((s) => s.name === name)
const weaponByName = (name) => P.WEAPON_BY_NAME[name]

function mkArts (spec, setInfo) {
  // spec: { flower:{main:[key,val], subs:{...}}, ... }
  const order = ['flower', 'plume', 'sands', 'goblet', 'circlet']
  const portArts = []
  const oracleArts = []
  order.forEach((slot, i) => {
    const sp = spec[slot]
    const setName = (i < setInfo.count) ? setInfo.name : '散件'
    const mainKey = sp.main[0]
    const mainVal = sp.main[1]
    portArts.push({ slot, set: setName, main: { key: mainKey === 'dmg' && slot === 'goblet' ? 'dmg' : mainKey, value: mainVal }, subs: Object.entries(sp.subs).map(([k, v]) => ({ key: k, value: v })) })
    const oracleMainKey = (slot === 'goblet' && mainKey === 'dmg') ? setInfo._elemKey : mainKey
    oracleArts.push({
      set: setName,
      main: { key: oracleMainKey, value: mainVal },
      attrs: Object.entries(sp.subs).map(([k, v]) => ({ key: k, value: v }))
    })
  })
  return { portArts, oracleArts }
}

const A = {
  flower: { main: ['hpPlus', 4780], subs: { cpct: 3.5, recharge: 17.5 } },
  plume: { main: ['atkPlus', 311], subs: { cpct: 3.5, cdmg: 20.2, atk: 4.1, mastery: 53.6 } },
  sands: { main: ['atk', 46.6], subs: { cdmg: 11.7, recharge: 16.8 } },
  goblet: { main: ['dmg', 46.6], subs: { cpct: 7.0, cdmg: 7.0, atk: 7.2, atkPlus: 13.6 } },
  circlet: { main: ['cpct', 31.1], subs: { atk: 8.7, atkPlus: 52.5 } }
}
const B = {
  flower: { main: ['hpPlus', 4780], subs: { cpct: 7.0, cdmg: 20.2, recharge: 11.0, atk: 4.1 } },
  plume: { main: ['atkPlus', 311], subs: { cpct: 3.5, cdmg: 13.2, atk: 9.3, mastery: 21.0 } },
  sands: { main: ['recharge', 51.8], subs: { cpct: 6.6, cdmg: 12.4, atk: 4.7, def: 39.0 } },
  goblet: { main: ['dmg', 46.6], subs: { cpct: 3.9, cdmg: 14.0, atk: 9.9, hpPlus: 299 } },
  circlet: { main: ['cdmg', 62.2], subs: { cpct: 10.1, atk: 5.3, recharge: 5.2, hp: 4.7 } }
}

const cases = []

// Case 1: 安娜丝塔夏 preset
{
  const setName = '影中沉凝的幻灭'
  const set = { name: setName, count: 5, _elemKey: 'cryo' }
  const { portArts, oracleArts } = mkArts(A, set)
  cases.push({ label: '安娜丝塔夏/银昼精1/幻灭5', charName: '安娜丝塔夏', elem: 'cryo', elemKey: 'cryo', cons: 0,
    weapon: { name: '银昼', affix: 1, bonusKey: 'cdmg' }, set: setOf(setName), setCount: 5, portArts, oracleArts })
}
// Case 2: 雷电将军 绝缘4 + 薙刀精1
{
  const setName = '绝缘之旗印'
  const set = { name: setName, count: 5, _elemKey: 'electro' }
  const { portArts, oracleArts } = mkArts(B, set)
  cases.push({ label: '雷电将军/薙草之稻光精1/绝缘5', charName: '雷电将军', elem: 'electro', elemKey: 'electro', cons: 2,
    weapon: { name: '薙草之稻光', affix: 1, bonusKey: 'recharge' }, set: setOf(setName), setCount: 5, portArts, oracleArts })
}
// Case 3: 雷电将军 绝缘4 + 薙刀精5
{
  const setName = '绝缘之旗印'
  const set = { name: setName, count: 4, _elemKey: 'electro' }
  const { portArts, oracleArts } = mkArts(B, set)
  cases.push({ label: '雷电将军/薙草之稻光精5/绝缘4', charName: '雷电将军', elem: 'electro', elemKey: 'electro', cons: 6,
    weapon: { name: '薙草之稻光', affix: 5, bonusKey: 'recharge' }, set: setOf(setName), setCount: 4, portArts, oracleArts })
}
// Case 4: 八重神子 幻灭4 + 散件（自定义规则 artis.is）
{
  const setName = '影中沉凝的幻灭'
  const set = { name: setName, count: 4, _elemKey: 'electro' }
  const { portArts, oracleArts } = mkArts(B, set)
  cases.push({ label: '八重神子/西风秘典精3/幻灭4', charName: '八重神子', elem: 'electro', elemKey: 'electro', cons: 0,
    weapon: { name: '西风秘典', affix: 3, bonusKey: 'recharge' }, set: setOf(setName), setCount: 4, portArts, oracleArts })
}
// Case 5: 旅行者(风) + 西风剑精1
{
  const setName = '翠绿之影'
  const set = { name: setName, count: 4, _elemKey: 'anemo' }
  const { portArts, oracleArts } = mkArts(B, set)
  cases.push({ label: '旅行者(风)/西风剑精1/翠绿4', charName: '旅行者', elem: 'anemo', elemKey: 'anemo', cons: 6,
    weapon: { name: '西风剑', affix: 1, bonusKey: 'recharge' }, set: setOf(setName), setCount: 4, portArts, oracleArts })
}
// Case 6: 钟离 磐岩结绿精5（hp weaponCheck）
{
  const setName = '千岩牢固'
  const set = { name: setName, count: 4, _elemKey: 'geo' }
  const { portArts, oracleArts } = mkArts(B, set)
  cases.push({ label: '钟离/磐岩结绿精5/千岩4', charName: '钟离', elem: 'geo', elemKey: 'geo', cons: 0,
    weapon: { name: '磐岩结绿', affix: 5, bonusKey: 'cpct' }, set: setOf(setName), setCount: 4, portArts, oracleArts })
}
// Case 7: 胡桃 护摩之杖精1 + 额外生命（attr override hp）
{
  const setName = '炽烈的炎之魔女'
  const set = { name: setName, count: 4, _elemKey: 'pyro' }
  const { portArts, oracleArts } = mkArts(B, set)
  cases.push({ label: '胡桃/护摩之杖精1/魔女4', charName: '胡桃', elem: 'pyro', elemKey: 'pyro', cons: 1,
    weapon: { name: '护摩之杖', affix: 1, bonusKey: 'cdmg' }, set: setOf(setName), setCount: 4, portArts, oracleArts })
}

// 爱可菲 recharge 阈值：单独跑（attr override recharge）
{
  const setName = '影中沉凝的幻灭'
  const set = { name: setName, count: 2, _elemKey: 'cryo' }
  const { portArts, oracleArts } = mkArts(A, set)
  for (const [wn, rc] of [['薙草之稻光', 230], ['薙草之稻光', 200]]) {
    const weapon = weaponByName(wn)
    cases.push({ label: `爱可菲/${wn}精1/充能${rc}`, charName: '爱可菲', elem: 'cryo', elemKey: 'cryo', cons: 2,
      weapon: { name: wn, affix: 1, bonusKey: weapon ? weapon.bonusKey : '' }, set: setOf(setName), setCount: 2, portArts, oracleArts,
      attrOverride: { recharge: rc } })
  }
}

// ---------- run ----------
let bad = 0
for (const c of cases) {
  const oracleProfile = makeOracleProfile({
    charName: c.charName, elem: c.elem, weapon: c.weapon, cons: c.cons, sets: null, oracleArts: c.oracleArts,
    attr: null
  })
  // port first (to get attr for oracle; override attr doesn't affect attrs for rules except custom attr checks)
  const port = portEval(c)
  // rebuild oracle with attr = port's attr (plus override)
  const panel = port.panel
  const attr = Object.assign({ cpct: panel.cpct, cdmg: panel.cdmg, mastery: panel.mastery, recharge: panel.recharge, hp: panel.hp, atk: panel.atk, def: panel.def, dmg: panel.dmg }, c.attrOverride || {})
  oracleProfile.attr = attr
  const o = oracleEval({ oracleProfile, oracleArts: c.oracleArts })
  const wPort = JSON.stringify(port.weight)
  const wOra = JSON.stringify(o.weight)
  const markDiffs = o.marks.map((m, i) => Math.abs(m - port.marks[i]))
  const maxDiff = Math.max(...markDiffs)
  const okTitle = o.title === port.title
  const okWeight = wPort === wOra
  const ok = maxDiff < 1e-9 && okTitle && okWeight
  if (!ok) bad++
  console.log(`${ok ? 'OK  ' : 'DIFF'} ${c.label}\n      title port=${port.title} | oracle=${o.title}\n      total port=${port.total.toFixed(3)} oracle=${o.total.toFixed(3)} maxDiff=${maxDiff.toExponential(2)} weightEq=${okWeight}`)
  if (!ok) {
    console.log('      port marks  ', port.marks.map((x) => x.toFixed(3)).join(' '))
    console.log('      oracle marks', o.marks.map((x) => x.toFixed(3)).join(' '))
    if (!okWeight) console.log('      port w  ', wPort, '\n      oracle w', wOra)
  }
}
console.log(bad ? `\n${bad} case(s) differ` : '\nall oracle cases match')

// ---------- all-character smoke test (every RULES entry + traveler elements) ----------
let smokeErr = 0
let smokeCount = 0
const smokeArts = [
  { slot: 'flower', set: '', main: { key: 'hpPlus', value: 4780 }, subs: [{ key: 'cpct', value: 3.5 }, { key: 'cdmg', value: 7.0 }, { key: 'atk', value: 4.1 }] },
  { slot: 'plume', set: '', main: { key: 'atkPlus', value: 311 }, subs: [{ key: 'cpct', value: 3.5 }, { key: 'cdmg', value: 14.0 }, { key: 'recharge', value: 11.0 }] },
  { slot: 'sands', set: '', main: { key: 'recharge', value: 51.8 }, subs: [{ key: 'cpct', value: 6.6 }, { key: 'cdmg', value: 13.2 }, { key: 'hp', value: 9.9 }] },
  { slot: 'goblet', set: '', main: { key: 'dmg', value: 46.6 }, subs: [{ key: 'cpct', value: 3.9 }, { key: 'cdmg', value: 14.0 }, { key: 'mastery', value: 40.0 }] },
  { slot: 'circlet', set: '', main: { key: 'cpct', value: 31.1 }, subs: [{ key: 'cdmg', value: 12.4 }, { key: 'atk', value: 5.3 }, { key: 'hp', value: 4.7 }] }
]
// add a second pass with 绝缘 4 active to hit `artis.is('绝缘4')`
const smokeArts2 = smokeArts.map((a, i) => Object.assign({}, a, { set: i < 4 ? '绝缘之旗印' : '' }))
for (const ch of P.CHAR_MANUAL) {
  const wtype = ch.weapon || 'sword'
  const w = raw.weapons.find((x) => x.type === wtype && x.star === 5) || raw.weapons.find((x) => x.type === wtype)
  const elems = ch.isTraveler ? ['anemo', 'geo', 'electro', 'dendro', 'hydro', 'pyro', 'cryo'] : [ch.elem]
  for (const el of elems) {
    smokeCount++
    const wc = { name: w.name, affix: 1, bonusKey: w.bonusKey || '' }
    const attr = { atk: 1500, hp: 16000, def: 800, cpct: 50, cdmg: 100, mastery: 60, recharge: 150, dmg: 46.6 }
    try {
      for (const [arts, sc] of [[smokeArts, {}], [smokeArts2, { 绝缘之旗印: 4 }]]) {
        const res = P.evaluateArtifacts(arts, ch, wc, attr, el, 6, sc)
        if (!isFinite(res.total) || res.rows.some((r) => !isFinite(r.mark))) {
          smokeErr++
          console.log('NaN', ch.name, el, res.total, res.rows.map((r) => r.mark))
        }
      }
    } catch (e) {
      smokeErr++
      console.log('ERR', ch.name, el, e.message)
    }
  }
}
console.log(`smoke: ${smokeCount} char/elem runs, ${smokeErr} errors`)
process.exit(bad || smokeErr ? 1 : 0)
