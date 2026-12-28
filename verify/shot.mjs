// 无头截图 + 导出长图验证：Edge headless 打开桌面 HTML（?uid= 直查），截 .miao 面板与整页，
// 并在页内跑 html2canvas 导出管线，落盘 PNG 供目视核对。
// 用法：node verify/shot.mjs [uid] [html路径]
import puppeteer from 'puppeteer-core'
import fs from 'node:fs'
import path from 'node:path'

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'))
const uid = process.argv[2] || '351327816'
const base = process.argv[3] || 'http://127.0.0.1:8765/圣遗物诊断台.html'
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
    dmgRows: card.querySelectorAll('.dmg.tr').length - 1,
    pieces: card.querySelectorAll('.artis .item.arti').length,
    hasSplash: !!card.querySelector('.main-pic') && getComputedStyle(card.querySelector('.main-pic')).backgroundImage.length > 30,
    talents: Array.from(card.querySelectorAll('.char-talents strong')).map((x) => x.textContent),
    attrRows: Array.from(card.querySelectorAll('.char-attr li')).map((li) => li.querySelector('.title').textContent + '=' + li.querySelector('.value').textContent + ' (' + li.querySelector('.value2').textContent + ')'),
    weapon: (card.querySelector('.weapon .head strong') || {}).textContent,
    dmgFirst: Array.from(card.querySelectorAll('.dmg.tr')).slice(1, 4).map((r) => Array.from(r.children).map((c) => c.textContent.trim()).join(' | '))
  }
})
console.log(JSON.stringify(info, null, 1))

const card = await page.$('.miao')
await card.screenshot({ path: path.join(HERE, 'shot_panel.png') })
await page.screenshot({ path: path.join(HERE, 'shot_full.png'), fullPage: true })

const exportLen = await page.evaluate(async () => {
  const el = document.querySelector('.miao')
  const canvas = await html2canvas(el, { scale: 2, backgroundColor: '#0c1520', useCORS: true, logging: false })
  const url = canvas.toDataURL('image/png')
  window.__exportUrl = url
  return url.length
})
const b64 = await page.evaluate(() => window.__exportUrl.split(',')[1])
fs.writeFileSync(path.join(HERE, 'shot_export.png'), Buffer.from(b64, 'base64'))
console.log('export png bytes:', Buffer.from(b64, 'base64').length, '| dataUrl len:', exportLen)
console.log(errs.length ? 'PAGE ERRORS:\n' + errs.join('\n') : 'no page errors')
await browser.close()