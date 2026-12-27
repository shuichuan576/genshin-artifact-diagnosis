// Minimal lodash subset used by ArtisMark.js / ArtisMarkCfg.js
const lodash = {
  forEach (coll, fn) {
    if (Array.isArray(coll)) {
      for (let i = 0; i < coll.length; i++) fn(coll[i], i, coll)
    } else if (coll && typeof coll === 'object') {
      for (const k of Object.keys(coll)) fn(coll[k], k, coll)
    }
    return coll
  },
  sortBy (arr, key) {
    const get = typeof key === 'function' ? key : (x) => x[key]
    return [...arr].sort((a, b) => {
      const av = get(a); const bv = get(b)
      return av > bv ? 1 : av < bv ? -1 : 0
    })
  },
  extend (target, ...src) { return Object.assign(target, ...src) },
  mapValues (obj, fn) {
    const o = {}
    for (const k of Object.keys(obj || {})) o[k] = fn(obj[k], k)
    return o
  },
  isEmpty (o) { return !o || Object.keys(o).length === 0 }
}
export default lodash
