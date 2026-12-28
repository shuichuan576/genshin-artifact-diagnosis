// 伤害引擎端到端验证：移植版 engine.js（miao 原版 dmg 模型逐行打包）+ 移植版面板
// 对真实 Enka 缓存数据计算伤害表，与 miao 原版面板参考值核对。
// 用法：node verify/dmg_check.mjs <enka.json路径 | 9位UID>
import fs from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'))
const TOOL = path.resolve(HERE, '..')

const tpl = fs.readFileSync(path.join(TOOL, 'app.template.html'), 'utf8')
const cutA = tpl.indexOf('/* ---------- 0/1/2 元信息渲染')
const cutB = tpl.indexOf('var ENKA = {')
const cutC = tpl.indexOf('* 8. 初始化与事件')
if (cutA < 0 || cutB < 0 || cutC < 0) throw new Error('markers not found')
let app = tpl.slice(tpl.indexOf('(function(){'), cutA)
app += tpl.slice(cutB, tpl.lastIndexOf('/* ====', cutC))
app = app.replace('(function(){', '').replace("'use strict';", '')
app += '\nglobalThis.__P = { computePanel, evaluateAll, buildEnkaAvatar, enkaState, verifyPanel, weaponStats, WEAPON_BY_NAME, CHARS_BY_NAME };'

const dataTxt = fs.readFileSync(path.join(TOOL, 'data.json'), 'utf8')
const rulesTxt = fs.readFileSync(path.join(TOOL, 'rules.js'), 'utf8')
const engineTxt = fs.readFileSync(path.join(TOOL, 'engine.js'), 'utf8')
const sandbox = { console, localStorage: { getItem: () => '', setItem: () => {}, removeItem: () => {} } }
vm.createContext(sandbox)
vm.runInContext('var window = globalThis;\nvar DATA = ' + dataTxt + '; var LOC = {}; var usefulAttr = DATA.weights;\n' + rulesTxt + '\n' + app + '\n' + engineTxt, sandbox, { filename: 'dmgport.js' })
const P = sandbox.__P
const DATA = sandbox.DATA
DATA.charsByName = P.CHARS_BY_NAME

const arg = process.argv[2]
if (!arg) { console.error('用法：node verify/dmg_check.mjs <enka.json路径 | 9位UID>'); process.exit(2) }
let ENKA
if (/^\d{9}$/.test(arg)) {
  const resp = await fetch('https://enka.network/api/uid/' + arg, { headers: { 'User-Agent': 'miao-artifact-verify/1.0' } })
  if (!resp.ok) { console.error('Enka HTTP ' + resp.status); process.exit(2) }
  ENKA = await resp.json()
} else {
  ENKA = JSON.parse(fs.readFileSync(arg, 'utf8'))
}

const comma0 = (n) => Math.round(n).toLocaleString('en-US')
for (const av of ENKA.avatarInfoList) {
  const d = P.buildEnkaAvatar(av)
  const s = P.enkaState(d)
  const r = P.evaluateAll(s)
  const p = r.panel
  console.log(`\n=== ${d.name} Lv.${d.level} C${d.cons} ${d.elem} · ${d.weapon ? d.weapon.name + ' R' + d.weapon.affix : '无武器'}`)
  console.log(`  圣遗物总分 ${r.artis.total.toFixed(1)} / ${r.artis.cls} · 规则：${r.artis.cfgInfo.title}`)
  console.log(`  面板 base/plus: hp ${p.base.hp.toFixed(0)}+${(p.hp - p.base.hp).toFixed(0)} atk ${p.base.atk.toFixed(1)}+${(p.atk - p.base.atk).toFixed(1)} def ${p.base.def.toFixed(1)}+${(p.def - p.base.def).toFixed(1)}`)
  const dmg = sandbox.window.MIAO_DMG.calcProfileDmg({
    name: d.rawName, ruleName: d.isTraveler ? '旅行者/' + d.elem : d.rawName, isTraveler: d.isTraveler,
    elem: d.elem, level: d.level, cons: d.cons, talent: d.talent || {}, uid: '',
    weapon: d.weapon ? { name: d.weapon.name, affix: d.weapon.affix, level: d.weapon.level } : { name: '', affix: 1 },
    weaponTypeName: DATA.weaponCN[d.charObj.weapon] || '', attr: p, setCounts: d.setCounts
  })
  if (!dmg) { console.log('  （无伤害规则）'); continue }
  console.log(`  伤害表（enemyLv ${dmg.enemyLv} ${dmg.enemyName}，来源 ${dmg.createdBy}）：`)
  for (const x of dmg.ret) {
    const crit = (x.dmg === undefined || x.dmg === null || isNaN(x.dmg)) ? '—' : comma0(x.dmg)
    console.log(`    ${x.title.padEnd(24, '　')} 暴击 ${String(crit).padStart(8)} 期望 ${comma0(x.avg).padStart(8)}`)
  }
}
console.log('\nDMG CHECK DONE')