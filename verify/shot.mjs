// 无头截图 + 导出长图验证：Edge headless 打开桌面 HTML（?uid= 直查），截 .miao 面板与整页，
// 并在页内跑 html2canvas 导出管线，落盘 PNG 供目视核对。
// 用法：node verify/shot.mjs [uid] [html路径]
import puppeteer from 'puppeteer-core'
import fs from 'node:fs'
import path from 'node:path'

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'))
const uid = process.argv[2] || '351327816'
const base = process.argv[3] || 'http://127.0.0.1:8765/查询角色面板工具.html'
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'

const browser = await puppeteer.launch({ executablePath: EDGE, headless: 'new', args: ['--no-sandbox', '--disable-gpu', '--allow-file-access-from-files'] })
const page = await browser.newPage()
await page.setViewport({ width: 1280, height: 1000, deviceScaleFactor: 1 })
const errs = []
page.on('pageerror', (e) => errs.push('pageerror: ' + e.message))
page.on('console', (m) => { if (m.type() === 'error') errs.push('console: ' + m.text()) })
await page.goto(base + '?uid=' + uid, { waitUntil: 'domcontentloaded', timeout: 60000 })
try {
  await page.waitForSelector('.miao', { timeout: 45000 })
} catch (e) {
  const diag = await page.evaluate(() => ({
    qmsg: (document.getElementById('qmsg') || {}).textContent,
    autoWrapLen: (document.getElementById('autoWrap') || {}).innerHTML?.length,
    bodyHead: document.body.innerText.slice(0, 400),
    hasMiao: typeof MIAO_DMG, hasData: typeof DATA, hasAssets: typeof ASSETS
  }))
  console.log('DIAG', JSON.stringify(diag, null, 1))
  console.log(errs.length ? 'PAGE ERRORS:\n' + errs.join('\n') : 'no page errors')
  await browser.close()
  process.exit(1)
}
await new Promise((r) => setTimeout(r, 2500))
const wantName = process.argv[4]
if (wantName) {
  await page.evaluate((nm) => {
    const sel = document.getElementById('charPick')
    const opt = Array.from(sel.options).find((o) => o.textContent.startsWith(nm + ' '))
    if (opt) { sel.value = opt.value; sel.dispatchEvent(new Event('change')) }
  }, wantName)
  await new Promise((r) => setTimeout(r, 1200))
}

const info = await page.evaluate(() => {
  const card = document.querySelector('.miao')
  return {
    name: card.getAttribute('data-name'),
    total: card.getAttribute('data-total'),
    dmgRows: card.querySelectorAll('.dmg.tr').length,
    pieces: card.querySelectorAll('.artis .item.arti').length,
    hasSplash: !!card.querySelector('.xf-hero-art') && getComputedStyle(card.querySelector('.xf-hero-art')).backgroundImage.length > 30,
    consBadge: (card.querySelector('.cons-badge') || {}).textContent || '',
    talents: Array.from(card.querySelectorAll('.char-talents strong')).map((x) => x.textContent),
    attrRows: Array.from(card.querySelectorAll('.char-attr li')).map((li) => li.querySelector('.title').textContent + '=' + li.querySelector('.value').textContent + ' (' + li.querySelector('.value2').textContent + ')'),
    weapon: (card.querySelector('.weapon .head strong') || {}).textContent,
    dmgFirst: Array.from(card.querySelectorAll('.dmg.tr')).slice(1, 4).map((r) => Array.from(r.children).map((c) => c.textContent.trim()).join(' | ')),
    pinfo: (card.querySelector('.pinfo') ? card.querySelector('.pinfo').innerText.replace(/\s+/g, ' ') : ''),
    flowChip: (card.querySelector('.flow-chip') || {}).textContent || '',
    avatarImg: !!(card.querySelector('.pava img') && card.querySelector('.pava img').src.length > 100),
    brandLogo: !!(card.querySelector('.copyright .brand-logo') && card.querySelector('.copyright .brand-logo').src.length > 100),
    ruleTitle: (card.querySelector('.arti-class-title') || {}).textContent || '',
    flowSelOpts: Array.from((document.getElementById('flowSel') || { options: [] }).options).map((o) => o.textContent)
  }
})
console.log(JSON.stringify(info, null, 1))

const card = await page.$('.miao')
await card.screenshot({ path: path.join(HERE, 'shot_panel.png') })
await page.screenshot({ path: path.join(HERE, 'shot_full.png'), fullPage: true })

const exportLen = await page.evaluate(async () => {
  const el = document.querySelector('.miao')
  const canvas = await html2canvas(el, { scale: 2, backgroundColor: '#070b15', useCORS: true, logging: false })
  const url = canvas.toDataURL('image/png')
  window.__exportUrl = url
  return url.length
})
const b64 = await page.evaluate(() => window.__exportUrl.split(',')[1])
fs.writeFileSync(path.join(HERE, 'shot_export.png'), Buffer.from(b64, 'base64'))
console.log('export png bytes:', Buffer.from(b64, 'base64').length, '| dataUrl len:', exportLen)

// 流派切换验证：点玩家头流派胶囊循环 推荐→输出→辅助→生存→推荐
const flowLog = []
for (let k = 0; k < 4; k++) {
  flowLog.push(await page.evaluate(() => {
    const c = document.querySelector('.miao')
    const cls = c.querySelector('.arti-stat-ret strong:last-child')
    return c.querySelector('.flow-chip').textContent + ' -> total=' + c.getAttribute('data-total') + ' ' + (cls ? cls.textContent : '') + ' | ' + c.querySelector('.arti-class-title').textContent
  }))
  await page.evaluate(() => document.querySelector('[data-flow-next]').click())
  await new Promise((r) => setTimeout(r, 800))
  if (k === 1) {
    const cc = await page.$('.miao')
    await cc.screenshot({ path: path.join(HERE, 'shot_flow_dps.png') })
  }
}
flowLog.push(await page.evaluate(() => {
  const c = document.querySelector('.miao')
  return c.querySelector('.flow-chip').textContent + ' -> total=' + c.getAttribute('data-total')
}))
console.log('FLOW CYCLE:\n  ' + flowLog.join('\n  '))

// 工具条下拉验证
const selOk = await page.evaluate(() => {
  const s = document.getElementById('flowSel')
  if (!s) return 'no flowSel'
  s.value = 'support'; s.dispatchEvent(new Event('change'))
  return 'sel=' + s.value
})
await new Promise((r) => setTimeout(r, 800))
console.log('FLOW SELECT:', selOk, '-> chip:', await page.evaluate(() => {
  const c = document.querySelector('.miao')
  return c.querySelector('.flow-chip').textContent + ' total=' + c.getAttribute('data-total')
}))
console.log(errs.length ? 'PAGE ERRORS:\n' + errs.join('\n') : 'no page errors')
await browser.close()