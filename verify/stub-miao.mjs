// Stub for '#miao' / '#miao.models' — reproduces the parts of Meta / Format / Data
// that ArtisMark.js and ArtisMarkCfg.js touch, using values from the real repo metadata.
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const HERE = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'))
const REPO = process.env.MIAO_REPO || path.resolve(HERE, '..', 'miao-plugin')
const { usefulAttr } = await import(pathToFileURL(path.join(REPO, 'resources/meta-gs/artifact/artis-mark.js')).href)

const basicNum = 3.885
const attrPct = {
  atk: 1.5, atkPlus: 5, def: 1.875, defPlus: 6, hp: 1.5, hpPlus: 1.875 * 41,
  cpct: 1, cdmg: 2, mastery: 6, recharge: 1 / 0.6, dmg: 1.5, phy: 1.875, heal: 1.5 / 1.3
}
const baseOf = { hpPlus: 'hp', atkPlus: 'atk', defPlus: 'def' }
const attrMap = {}
for (const key of Object.keys(attrPct)) {
  attrMap[key] = { value: basicNum * attrPct[key], base: baseOf[key], key, title: key }
}
const mainAttr = {
  3: 'atk,def,hp,mastery,recharge'.split(','),
  4: 'atk,def,hp,mastery,dmg,phy'.split(','),
  5: 'atk,def,hp,mastery,heal,cpct,cdmg'.split(',')
}
const subAttr = 'atk,atkPlus,def,defPlus,hp,hpPlus,mastery,recharge,cpct,cdmg'.split(',')
const elems = ['pyro', 'hydro', 'cryo', 'electro', 'anemo', 'geo', 'dendro']

export const Meta = {
  getMeta (game, type, key) {
    if (type === 'arti') {
      const o = { attrMap, mainAttr, subAttr, usefulAttr }
      return key ? o[key] : o
    }
    return {}
  }
}
export const Format = {
  comma (n, d = 0) { return Number(n).toFixed(d) },
  isElem (k) { return elems.includes(k) },
  sameElem (a, b) { return a === b },
  eachElem (cb) { for (const k of elems) cb(k, k) }
}
export const Data = {
  eachStr (str, cb) {
    for (const s of String(str).split(',')) { if (cb(s) === false) break }
  }
}
export const Artifact = {}
export const ArtifactSet = { get () { return { name: '', abbr: '', img: '' } } }
