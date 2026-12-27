// 真实 Enka 数据端到端验证：
// 1) 移植版 buildEnkaAvatar + computePanel 的面板 vs fightPropMap（游戏服务器实测）
// 2) 移植版评分 vs 原版 AxiuCN ArtisMark.js / ArtisMarkCfg.js（同输入 oracle）
// 用法：node verify/enka_check.mjs <9位UID | enka.json路径>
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
    if (specifier === '#miao' || specifier === '#miao.models') return { url: url(path.join(HERE, 'stub-miao.mjs')), shortCircuit: true }
    return nextResolve(specifier, context)
  }
})
const { default: ArtisMark } = await import(url(path.join(REPO, 'models/artis/ArtisMark.js')))
const { default: ArtisMarkCfg } = await import(url(path.join(REPO, 'models/artis/ArtisMarkCfg.js')))

// ---------- load port (sections 1-4 + Enka block) ----------
const tpl = fs.readFileSync(path.join(TOOL, 'app.template.html'), 'utf8')
const cutA = tpl.indexOf('/* ---------- 0/1/2 元信息渲染')
const cutB = tpl.indexOf('var ENKA = {')
const cutC = tpl.indexOf('* 8. 初始化与事件')
if (cutA < 0 || cutB < 0 || cutC < 0) throw new Error('markers not found')
let app = tpl.slice(tpl.indexOf('(function(){'), cutA)
app += tpl.slice(cutB, tpl.lastIndexOf('/* ====', cutC))
app = app.replace('(function(){', '').replace("'use strict';", '')
app += '\nglobalThis.__P = { computePanel, evaluateAll, evaluateArtifacts, buildEnkaAvatar, enkaState, verifyPanel, exactSubsFromIds, WEAPON_BY_NAME, SET_BY_NAME, CHARS_BY_ID };'

const dataTxt = fs.readFileSync(path.join(TOOL, 'data.json'), 'utf8')
const rulesTxt = fs.readFileSync(path.join(TOOL, 'rules.js'), 'utf8')
const sandbox = { console, localStorage: { getItem: () => '', setItem: () => {}, removeItem: () => {} } }
vm.createContext(sandbox)
vm.runInContext('var DATA = ' + dataTxt + '; var LOC = {}; var usefulAttr = DATA.weights;\n' + rulesTxt + '\n' + app, sandbox, { filename: 'port.js' })
const P = sandbox.__P

const arg = process.argv[2]
if (!arg) { console.error('用法：node verify/enka_check.mjs <9位UID | enka.json路径>'); process.exit(2) }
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
const raw = JSON.parse(dataTxt)

// ---------- oracle helpers ----------
const ruleForCache = {}
for (const n of fs.readdirSync(path.join(REPO, 'resources/meta-gs/character'))) {
  if (fs.existsSync(path.join(REPO, 'resources/meta-gs/character', n, 'artis.js'))) {
    ruleForCache[n] = (await import(url(path.join(REPO, 'resources/meta-gs/character', n, 'artis.js')))).default
  }
}
const ELEM_KEYS = ['pyro', 'hydro', 'cryo', 'electro', 'anemo', 'geo', 'dendro']

function makeOracleProfile (d, portPanel) {
  const ruleName = d.isTraveler ? '旅行者' : d.rawName
  const ch = raw.chars.find((c) => c.name === d.rawName) || raw.chars.find((c) => c.name === '空')
  const char = {
    id: d.id, name: ruleName, abbr: ch ? ch.abbr : ruleName, game: 'gs', isGs: true,
    baseAttr: d.charObj.baseAttr || ch.baseAttr,
    _rule: ruleForCache[ruleName] || false,
    getArtisCfg () { return this._rule }
  }
  const setCounts = d.setCounts
  const abbrs = []
  for (const nm of Object.keys(setCounts)) {
    if (setCounts[nm] < 2) continue
    const cnt = setCounts[nm] >= 4 ? 4 : 2
    const st = P.SET_BY_NAME[nm]
    const ab = st && st.abbr ? st.abbr : nm
    abbrs.push(ab + cnt, nm + cnt)
  }
  // oracle arts：杯用原始元素 key（getMainKey 内部按 sameElem 归一）
  const oracleArts = d.arts.map((a) => {
    let mk = a.main.key
    if (a.slot === 4 && mk === 'dmg') mk = d.elem
    return { set: a.setName, main: { key: mk, value: a.main.value }, attrs: a.subs.map((s) => ({ key: s.key, value: s.value })) }
  })
  oracleArts.getSetData = () => ({ abbrs, sets: setCounts })
  oracleArts.is = function (check, pos = '') {
    if (pos) {
      const main = {}
      this.forEach((a, i) => { main[i + 1] = a.main.key })
      let ok = true
      const attrs = String(check).split(',')
      for (const p of String(pos).split(',')) {
        const pa = main[p]
        if (!attrs.includes(pa)) {
          if (p === '4' && attrs.includes('dmg') && ELEM_KEYS.includes(pa)) continue
          ok = false
        }
      }
      return ok
    }
    return String(check).split(',').some((s) => abbrs.includes(s))
  }
  const weapon = d.weapon ? { name: d.weapon.name, affix: d.weapon.affix, bonusKey: d.weapon.bonusKey || '' } : { name: '', affix: 1 }
  return { profile: { isProfile: true, game: 'gs', isGs: true, char, elem: d.elem, weapon, attr: portPanel, cons: d.cons, artis: oracleArts, id: d.id }, oracleArts }
}

let fail = 0
for (const av of ENKA.avatarInfoList) {
  const d = P.buildEnkaAvatar(av)
  const s = P.enkaState(d)
  const r = P.evaluateAll(s)
  const v = P.verifyPanel(r.panel, d.ref)
  console.log(`\n=== ${d.name} Lv.${d.level} P${d.promote} C${d.cons} ${d.elem} · ${d.weapon ? d.weapon.name + ' R' + d.weapon.affix + ' Lv' + d.weapon.level + ' P' + d.weapon.promote : '无武器'}`)
  console.log('  套装:', JSON.stringify(d.setCounts))
  // 面板核对
  for (const it of v.items) {
    if (!it.ok) fail++
    console.log(`  ${it.ok ? 'OK ' : 'BAD'} ${it.k}: port=${it.got.toFixed(4)} game=${it.want.toFixed(4)} diff=${it.diff.toFixed(4)}`)
  }
  // 评分 oracle
  const { profile, oracleArts } = makeOracleProfile(d, r.panel)
  const charCfg = ArtisMarkCfg.getCfg(profile)
  const marks = oracleArts.map((arti, i) => ArtisMark.getMark({ charCfg, idx: i + 1, arti, elem: d.elem, game: 'gs', id: d.id }))
  const total = marks.reduce((a, b) => a + b, 0)
  const cfgInfo = ArtisMarkCfg.getCharArtisCfg(profile)
  const portMarks = r.artis.rows.map((x) => x.mark)
  const maxDiff = Math.max(...marks.map((m, i) => Math.abs(m - portMarks[i])))
  const okTitle = cfgInfo.title === r.artis.cfgInfo.title
  const okWeight = JSON.stringify(cfgInfo.attrWeight) === JSON.stringify(r.artis.cfgInfo.attrWeight)
  const ok = maxDiff < 1e-9 && Math.abs(total - r.artis.total) < 1e-9 && okTitle && okWeight
  if (!ok) fail++
  console.log(`  ${ok ? 'OK ' : 'BAD'} score: port=${r.artis.total.toFixed(3)} oracle=${total.toFixed(3)} maxPieceDiff=${maxDiff.toExponential(2)} title=${r.artis.cfgInfo.title} weightEq=${okWeight}`)
  console.log('  pieces port:', portMarks.map((m) => m.toFixed(1)).join('/'), ' oracle:', marks.map((m) => m.toFixed(1)).join('/'))
}

// 精确值 vs Enka 显示值示例（首个角色的花）
const firstAv = P.buildEnkaAvatar(ENKA.avatarInfoList[0])
const flower = firstAv.arts.find((a) => a.slot === 1)
const enkaSubs = ENKA.avatarInfoList[0].equipList.find((e) => e.flat.equipType === 'EQUIP_BRACER').flat.reliquarySubstats
console.log('\n示例 ' + firstAv.name + '·花 副词条：Enka 显示值', JSON.stringify(enkaSubs.map((x) => [x.appendPropId, x.statValue])))
console.log('             roll 精确还原', JSON.stringify(flower.subs.map((x) => [x.key, +x.value.toFixed(4)])))
console.log(fail ? `\n${fail} CHECK(S) FAILED` : '\nALL ENKA CHECKS PASS（面板零误差 + 评分与原版一致）')
process.exit(fail ? 1 : 0)