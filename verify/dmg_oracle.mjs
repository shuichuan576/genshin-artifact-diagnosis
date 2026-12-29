// 真 oracle：直接运行原版 miao-plugin 的 dmg 核心（DmgAttr/DmgCalc/DmgBuffs/Weapon/ArtifactSet/Meta/Format）
// + 真实 lodash + 原版 meta 注册，镜像 ProfileDmg.calcData(mode=profile, enemyLv=103)。
// 与移植版 engine.js 逐行比对伤害表，验证「内容一致」。
// 用法：MIAO_REPO=<miao仓库> node verify/dmg_oracle.mjs <enka.json路径 | 9位UID>
import { registerHooks } from 'node:module'
import { pathToFileURL } from 'node:url'
import fs from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import os from 'node:os'

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'))
const TOOL = path.resolve(HERE, '..')
const REPO = process.env.MIAO_REPO
if (!REPO || !fs.existsSync(path.join(REPO, 'models/dmg/DmgCalc.js'))) {
  console.error('需 MIAO_REPO 指向 miao-plugin 仓库'); process.exit(2)
}
const url = (p) => pathToFileURL(p).href

// 运行时生成 stub 到临时目录（静态 re-export，避免循环依赖中的 TLA 死锁；仓库内 stub 保持中性）
const GEN = fs.mkdtempSync(path.join(os.tmpdir(), 'miao-oracle-'))
const REPO_URL = url(REPO).replace(/\/$/, '')
fs.writeFileSync(path.join(GEN, 'oracle-stub-miao.mjs'), `// 自动生成（dmg_oracle.mjs）：'#miao' stub，Meta/Format 原版实现，Data 仅替换 IO 根
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
const REPO = ${JSON.stringify(REPO)}
export const Data = {
  readJSON (rel) { return JSON.parse(fs.readFileSync(path.join(REPO, rel), 'utf8')) },
  read (rel) { return fs.readFileSync(path.join(REPO, rel), 'utf8') },
  isPromise () { return false },
  getRoot () { return REPO + '/' },
  eachStr (txt, fn) { String(txt).split(',').forEach((t) => fn(t.trim())) },
  async importDefault (rel) { return (await import(pathToFileURL(path.join(REPO, rel)).href)).default }
}
export const Cfg = { get: () => null, isSr: () => false, isGs: () => true }
export const Common = { cfg: () => false, sleep: () => Promise.resolve() }
export class MiaoError extends Error {}
export { default as Meta } from '${REPO_URL}/components/Meta.js'
export { default as Format } from '${REPO_URL}/components/Format.js'
`)
fs.writeFileSync(path.join(GEN, 'oracle-stub-models-index.mjs'), `// 自动生成（dmg_oracle.mjs）：models/index.js 与 '#miao.models' stub
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
const REPO = ${JSON.stringify(REPO)}
export { default as Weapon } from '${REPO_URL}/models/Weapon.js'
export { default as ArtifactSet } from '${REPO_URL}/models/ArtifactSet.js'
export const Artifact = {}
export const Character = {}
export const Data = {
  readJSON (rel) { return JSON.parse(fs.readFileSync(path.join(REPO, rel), 'utf8')) },
  read (rel) { return fs.readFileSync(path.join(REPO, rel), 'utf8') },
  isPromise () { return false },
  getRoot () { return REPO + '/' },
  eachStr (txt, fn) { String(txt).split(',').forEach((t) => fn(t.trim())) },
  async importDefault (rel) { return (await import(pathToFileURL(path.join(REPO, rel)).href)).default }
}
`)
fs.writeFileSync(path.join(GEN, 'oracle-stub-path.mjs'), `// 自动生成（dmg_oracle.mjs）
export const miaoPath = ${JSON.stringify(REPO)}
export const rootPath = ${JSON.stringify(REPO)}
`)

registerHooks({
  resolve (specifier, context, nextResolve) {
    if (specifier === 'lodash') return { url: url(path.join(HERE, 'node_modules/lodash/lodash.js')), shortCircuit: true }
    if (specifier === '#miao') return { url: url(path.join(GEN, 'oracle-stub-miao.mjs')), shortCircuit: true }
    if (specifier === '#miao.path') return { url: url(path.join(GEN, 'oracle-stub-path.mjs')), shortCircuit: true }
    if (specifier === '#miao.models') return { url: url(path.join(GEN, 'oracle-stub-models-index.mjs')), shortCircuit: true }
    if (specifier === './index.js' || specifier === '../index.js' || specifier === '../../index.js') {
      const parent = context.parentURL || ''
      if (parent.includes('/components/')) return { url: url(path.join(HERE, 'oracle-stub-components-index.mjs')), shortCircuit: true }
      if (specifier === './index.js' && parent.endsWith('/Weapon.js')) return { url: url(path.join(HERE, 'oracle-stub-artifact-only.mjs')), shortCircuit: true }
      return { url: url(path.join(GEN, 'oracle-stub-models-index.mjs')), shortCircuit: true }
    }
    return nextResolve(specifier, context)
  }
})

// 注册原版 meta（武器 / 圣遗物套装 / attrMap / buffs）
await import(url(path.join(REPO, 'resources/meta-gs/weapon/index.js')))
await import(url(path.join(REPO, 'resources/meta-gs/artifact/index.js')))
const lodash = (await import(url(path.join(HERE, 'node_modules/lodash/lodash.js')))).default
const DmgAttr = (await import(url(path.join(REPO, 'models/dmg/DmgAttr.js')))).default
const DmgCalc = (await import(url(path.join(REPO, 'models/dmg/DmgCalc.js')))).default
const DmgBuffs = (await import(url(path.join(REPO, 'models/dmg/DmgBuffs.js')))).default

// ---------- 移植版（app 面板 + engine.js） ----------
const tpl = fs.readFileSync(path.join(TOOL, 'app.template.html'), 'utf8')
const cutA = tpl.indexOf('/* ---------- 0/1/2 元信息渲染')
const cutB = tpl.indexOf('var ENKA = {')
const cutC = tpl.indexOf('* 8. 初始化与事件')
let app = tpl.slice(tpl.indexOf('(function(){'), cutA)
app += tpl.slice(cutB, tpl.lastIndexOf('/* ====', cutC))
app = app.replace('(function(){', '').replace("'use strict';", '')
app += '\nglobalThis.__P = { evaluateAll, buildEnkaAvatar, enkaState, CHARS_BY_NAME };'
const dataTxt = fs.readFileSync(path.join(TOOL, 'data.json'), 'utf8')
const rulesTxt = fs.readFileSync(path.join(TOOL, 'rules.js'), 'utf8')
const engineTxt = fs.readFileSync(path.join(TOOL, 'engine.js'), 'utf8')
const sandbox = { console, localStorage: { getItem: () => '', setItem: () => {}, removeItem: () => {} } }
vm.createContext(sandbox)
vm.runInContext('var window = globalThis;\nvar DATA = ' + dataTxt + '; var LOC = {}; var usefulAttr = DATA.weights;\n' + rulesTxt + '\n' + app + '\n' + engineTxt, sandbox, { filename: 'port.js' })
const P = sandbox.__P
sandbox.DATA.charsByName = P.CHARS_BY_NAME

// ---------- oracle 编排（镜像 ProfileDmg.calcData / talent） ----------
function talentOf (p, talentData) {
  const ret = { talentLevel: p.talent || {} }
  for (const key of ['a', 'e', 'q']) {
    const level = (p.talent || {})[key] || 1
    const map = {}
    lodash.forEach((talentData || {})[key] || {}, (ds, k) => { map[k] = ds[level - 1] })
    ret[key] = map
  }
  return ret
}
async function oracleDmg (p, ruleName, talentData) {
  const rule = await import(url(path.join(REPO, 'resources/meta-gs/character', ruleName, 'calc.js')))
  const { buffs, details, defParams, enemyName, createdBy } = rule
  const talent = talentOf(p, talentData)
  const meta = { characterName: p.name, uid: p.uid, level: p.level, cons: p.cons * 1, exCons: 0, talent, trees: {}, weapon: p.weapon }
  const originalAttr = DmgAttr.getAttr({ id: p.id, weapon: p.weapon, attr: p.attr, char: { weaponTypeName: p.weaponTypeName, elem: p.elem }, game: 'gs' })
  const allBuffs = DmgBuffs.getBuffs({ weapon: p.weapon, artis: p.setCounts }, buffs || [], 'gs')
  const dp = lodash.isFunction(defParams) ? defParams(meta) : (defParams || {})
  const ret = []
  lodash.forEach(details, (detail) => {
    if (lodash.isFunction(detail)) {
      const { attr } = DmgAttr.calcAttr({ originalAttr, artis: p.setCounts, buffs: allBuffs, meta })
      const ds = lodash.merge({ talent }, DmgAttr.getDs(attr, meta))
      detail = detail({ ...ds, attr, profile: p })
    }
    if (!detail || detail.isStatic) return true
    if (detail.cons && meta.cons < detail.cons * 1) return true
    const params = lodash.merge({}, dp, lodash.isFunction(detail.params) ? detail.params(meta) : (detail.params || {}))
    const { attr } = DmgAttr.calcAttr({ originalAttr, buffs: allBuffs, artis: p.setCounts, meta, params, talent: detail.talent || '', game: 'gs' })
    const ds = lodash.merge({ talent }, DmgAttr.getDs(attr, meta, params))
    ds.artis = p.setCounts
    if (detail.check && !detail.check(ds)) return true
    const dmg = DmgCalc.getDmgFn({ ds, attr, level: p.level, enemyLv: 103, game: 'gs' })
    if (detail.dmg) {
      const r = detail.dmg(ds, dmg)
      ret.push({ title: typeof detail.title === 'function' ? detail.title(ds) : detail.title, ...r })
    }
  })
  return { ret, enemyLv: 103, enemyName: enemyName || '小宝', createdBy }
}

const arg = process.argv[2]
if (!arg) { console.error('用法：MIAO_REPO=... node verify/dmg_oracle.mjs <enka.json | UID>'); process.exit(2) }
let ENKA
if (/^\d{9}$/.test(arg)) {
  const resp = await fetch('https://enka.network/api/uid/' + arg, { headers: { 'User-Agent': 'miao-artifact-verify/1.0' } })
  ENKA = await resp.json()
} else {
  ENKA = JSON.parse(fs.readFileSync(arg, 'utf8'))
}

let fail = 0
for (const av of ENKA.avatarInfoList) {
  const d = P.buildEnkaAvatar(av)
  const r = P.evaluateAll(P.enkaState(d))
  const p = r.panel
  const ruleName = d.isTraveler ? '旅行者/' + d.elem : d.rawName
  const tdPath = d.isTraveler ? `resources/meta-gs/character/旅行者/${d.elem}/data.json` : `resources/meta-gs/character/${d.rawName}/data.json`
  let talentData = {}
  try { talentData = (JSON.parse(fs.readFileSync(path.join(REPO, tdPath), 'utf8'))).talentData || {} } catch (e) {}
  const callArgs = {
    name: d.rawName, ruleName, isTraveler: d.isTraveler, elem: d.elem, level: d.level, cons: d.cons,
    talent: d.talent || {}, uid: '', weapon: d.weapon ? { name: d.weapon.name, affix: d.weapon.affix, level: d.weapon.level } : { name: '', affix: 1 },
    weaponTypeName: sandbox.DATA.weaponCN[d.charObj.weapon] || '', attr: p, setCounts: d.setCounts
  }
  const port = sandbox.window.MIAO_DMG.calcProfileDmg(callArgs)
  const oracle = await oracleDmg({ ...callArgs, id: d.id, attr: p }, ruleName, talentData)
  console.log(`\n=== ${d.name} · ${ruleName}`)
  if (!port && !oracle) { console.log('  两侧均无伤害规则 OK'); continue }
  if (!port || !oracle || port.ret.length !== oracle.ret.length) {
    fail++
    console.log(`  BAD 行数不一致 port=${port ? port.ret.length : 'null'} oracle=${oracle ? oracle.ret.length : 'null'}`)
    continue
  }
  for (let i = 0; i < oracle.ret.length; i++) {
    const a = port.ret[i], b = oracle.ret[i]
    const isNum = (v) => typeof v === 'number' && isFinite(v)
    const fmt = (v) => (v == null ? '—' : (isNum(v) ? v.toFixed(1) : String(v)))
    let ok, diffTxt
    if (a.type === 'text' || b.type === 'text' || typeof a.avg === 'string' || typeof b.avg === 'string') {
      // 文本行（如「E攻击力提升 40.0%」）：avg 是格式化字符串，按字符串一致比对
      const sa = a.avg == null ? '—' : String(a.avg), sb = b.avg == null ? '—' : String(b.avg)
      ok = sa === sb && a.title === b.title
      diffTxt = `text ${ok ? 'eq' : 'DIFF'}`
    } else {
      const dDmg = (a.dmg == null || isNaN(a.dmg)) ? (b.dmg == null ? 0 : Infinity) : Math.abs(a.dmg - b.dmg)
      const dAvg = Math.abs((a.avg || 0) - (b.avg || 0))
      ok = dDmg < 0.51 && dAvg < 0.51 && a.title === b.title
      diffTxt = `diff ${dDmg.toFixed(3)}/${dAvg.toFixed(3)}`
    }
    if (!ok) fail++
    console.log(`  ${ok ? 'OK ' : 'BAD'} ${b.title} | port ${fmt(a.dmg)}/${fmt(a.avg)} oracle ${fmt(b.dmg)}/${fmt(b.avg)} ${diffTxt}`)
  }
}
console.log(fail ? `\n${fail} ROW(S) FAILED` : '\nALL DMG ROWS MATCH ORIGINAL MIAO ENGINE（内容一致）')
process.exit(fail ? 1 : 0)