// oracle 用 components/index.js stub（Elem 顶层即访问 Data，必须自含、不能 re-export 造成 TDZ）
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'
const REPO = process.env.MIAO_REPO
export const Data = {
  readJSON (rel) { return JSON.parse(fs.readFileSync(path.join(REPO, rel), 'utf8')) },
  read (rel) { return fs.readFileSync(path.join(REPO, rel), 'utf8') },
  isPromise () { return false },
  getRoot () { return REPO + '/' },
  eachStr (txt, fn) { String(txt).split(',').forEach((t) => fn(t.trim())) },
  async importDefault (rel) { return (await import(pathToFileURL(path.join(REPO, rel)).href)).default }
}