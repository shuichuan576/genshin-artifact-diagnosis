# -*- coding: utf-8 -*-
"""从 AxiuCN/miao-plugin 仓库抽取本工具需要的全部静态数据，输出 data.json 与 rules.js"""
import json, os, re, glob, io, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# miao-plugin 仓库位置：环境变量 MIAO_REPO 优先，缺省为脚本旁的 miao-plugin/
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
META = os.path.join(REPO, 'resources', 'meta-gs')
OUT = HERE

ELEM_CN = {'pyro': '火', 'hydro': '水', 'cryo': '冰', 'electro': '雷', 'anemo': '风', 'geo': '岩', 'dendro': '草'}
WEAPON_CN = {'sword': '单手剑', 'claymore': '双手剑', 'polearm': '长柄武器', 'bow': '弓', 'catalyst': '法器'}


def read(p):
    return open(p, encoding='utf-8').read()


# ---------------------------------------------------------------- characters
chars = []
for d in sorted(glob.glob(os.path.join(META, 'character', '*', 'data.json'))):
    j = json.load(open(d, encoding='utf-8'))
    name = j.get('name') or os.path.basename(os.path.dirname(d))
    attr = j.get('attr') or {}
    chars.append({
        'id': str(j.get('id', '')),
        'name': name,
        'abbr': j.get('abbr') or name[:2],
        'elem': j.get('elem') or '',
        'weapon': j.get('weapon') or '',
        'star': j.get('star') or 5,
        'baseAttr': j.get('baseAttr') or {'hp': 14000, 'atk': 230, 'def': 700},
        'keys': attr.get('keys') or ['hpBase', 'atkBase', 'defBase', 'atkPct'],
        'details': attr.get('details') or {},
        'grow': j.get('growAttr') or {},
        'talentCons': j.get('talentCons') or {},
        'talentId': j.get('talentId') or {},
        'talentData': j.get('talentData') or {},
    })
print('chars', len(chars))

# 特殊角色自带属性（models/attr/Attr.js）
CHAR_BUFFS = [
    {'ids': ['10000119'], 'attrs': {'mastery': 200}},
    {'ids': ['10000122'], 'attrs': {'mastery': 100}},
    {'ids': ['10000136'], 'attrs': {'mastery': 100}},
    {'ids': ['10000005', '10000007'], 'attrs': {'mastery': 15, 'hpBase': 50, 'atkBase': 7, 'cpct': 10, 'cdmg': 20, 'recharge': 20, 'hpPct': 20, 'atkPct': 20, 'defPct': 20}},
]

# ---------------------------------------------------------------- usefulAttr
am = read(os.path.join(META, 'artifact', 'artis-mark.js'))
m = re.search(r'export const usefulAttr = \{(.*?)\n\}', am, re.S)
body = m.group(1)
weights = {}
for line in body.splitlines():
    mm = re.match(r'\s*([^\s:]+):\s*\{(.*)\},?\s*$', line)
    if not mm:
        continue
    nm = mm.group(1).strip()
    obj = {}
    for kv in mm.group(2).split(','):
        if ':' not in kv:
            continue
        k, v = kv.split(':')
        obj[k.strip()] = float(v.strip())
    weights[nm] = obj
print('weights', len(weights))

# ---------------------------------------------------------------- rules (artis.js -> JS)
rules_src = []
rule_names = []
for f in sorted(glob.glob(os.path.join(META, 'character', '*', 'artis*.js'))):
    nm = os.path.basename(os.path.dirname(f))
    src = read(f)
    src = re.sub(r'^\s*import[^\n]*\n', '', src, flags=re.M)
    src = re.sub(r'export\s+default\s+function', 'function', src)
    src = src.strip()
    if src.endswith(';'):
        src = src[:-1]
    rules_src.append('%s: %s' % (json.dumps(nm, ensure_ascii=False), src))
    rule_names.append(nm)
print('rules', len(rules_src))

rules_js = 'var RULES = {\n' + ',\n'.join(rules_src) + '\n};\n'
open(os.path.join(OUT, 'rules.js'), 'w', encoding='utf-8').write(rules_js)

# ---------------------------------------------------------------- weapons
weapons = {}
for wtype in ['sword', 'claymore', 'polearm', 'bow', 'catalyst']:
    base = os.path.join(META, 'weapon', wtype)
    dl = json.load(open(os.path.join(base, 'data.json'), encoding='utf-8'))
    if isinstance(dl, list):
        dl = {str(x['id']): x for x in dl}
    # staticStep: key -> [v1..v5]
    calc_txt = read(os.path.join(base, 'calc.js')) if os.path.exists(os.path.join(base, 'calc.js')) else ''
    cur = None
    static_map = {}
    for line in calc_txt.splitlines():
        mm = re.match(r"^    (['\"]?)(.+?)\1:\s*(.*)$", line)
        if mm and not mm.group(2).isdigit():
            cur = mm.group(2)
        if cur and 'staticStep(' in line:
            for sm in re.finditer(r"staticStep\('(\w+)',\s*([\d.]+)(?:,\s*([\d.]+))?\)", line):
                key, start = sm.group(1), float(sm.group(2))
                step = float(sm.group(3)) if sm.group(3) else start / 4
                static_map.setdefault(cur, {})
                static_map[cur][key] = [round(start + step * i, 4) for i in range(5)]
    for wid, w in dl.items():
        wd = os.path.join(base, w['name'], 'data.json')
        if not os.path.exists(wd):
            continue
        j = json.load(open(wd, encoding='utf-8'))
        a = j.get('attr') or {}
        if not a.get('atk'):
            continue
        weapons[str(wid)] = {
            'id': str(wid), 'name': j.get('name') or w['name'], 'type': wtype,
            'star': w.get('star') or j.get('star') or 4,
            'bonusKey': a.get('bonusKey') or '',
            'atk': a.get('atk') or {},
            'bonus': a.get('bonusData') or {},
            'static': static_map.get(w['name'], {}),
            'affix': j.get('affixData') or {},
            'tables': (j.get('skill') or {}).get('tables') or {},
        }
    # 有些 calc.js 的键带「」或空格，static_map 已按行匹配
print('weapons', len(weapons), 'static', sum(1 for w in weapons.values() if w['static']))
weapon_map = {w['id']: w['name'] for w in weapons.values()}

# ---------------------------------------------------------------- artifact sets
adata = json.load(open(os.path.join(META, 'artifact', 'data.json'), encoding='utf-8'))
arti_map = {}
arti_set_index = {}
set_order = []
for k, v in adata.items():
    set_order.append(v['name'])
    for idx, x in (v.get('idxs') or {}).items():
        arti_map[str(x['id'] // 10)] = v['name']
        arti_set_index[str(x['id'] // 1000)] = v['name']

# 部件名（每套 5 件的物品名，面板部件卡标题用）
arti_pieces = {}
for k, v in adata.items():
    arti_pieces[v['name']] = {str(idx): x.get('name') or '' for idx, x in (v.get('idxs') or {}).items()}

# abbr
alias_txt = read(os.path.join(META, 'artifact', 'alias.js'))
set_abbr = {}
body2 = re.search(r'export const setAbbr = \{(.*?)\n\}', alias_txt, re.S).group(1)
for line in body2.splitlines():
    mm = re.match(r"\s*([^:\s]+):\s*['\"]([^'\"]+)['\"]", line)
    if mm:
        set_abbr[mm.group(1).strip()] = mm.group(2)

# buffs from calc.js
calc_txt = read(os.path.join(META, 'artifact', 'calc.js'))
set_buffs = {}
cur = None
in4 = False
for line in calc_txt.splitlines():
    mm = re.match(r"^  ([^\s:][^:]*?):\s*\{\s*$", line)
    if mm and not re.match(r'^\d+$', mm.group(1)):
        cur = mm.group(1).strip()
        set_buffs.setdefault(cur, {})
        in4 = False
        continue
    if not cur:
        continue
    mm2 = re.match(r'^    ([24]):\s*(.*)$', line)
    if mm2:
        in4 = mm2.group(1) == '4'
        m2 = re.search(r"attr\('(\w+)',\s*([\d.]+)(?:,\s*'([^']*)')?", line)
        if m2 and not in4:
            set_buffs[cur]['p2'] = {'key': m2.group(1), 'val': float(m2.group(2)), 'elem': m2.group(3) or ''}
        continue
    if re.match(r'^  \},?\s*$', line):
        cur = None
        in4 = False
        continue
    if in4:
        mm = re.match(r'^\s+(\w+):\s*(-?[\d.]+)\s*,?\s*$', line)
        if mm and mm.group(1) not in ('sort',):
            set_buffs[cur][mm.group(1)] = float(mm.group(2))

sets = []
for nm in set_order:
    b = set_buffs.get(nm, {})
    s4 = {}
    for k in ('cpct', 'atkPct', 'recharge', 'mastery', 'hpPct', 'defPct', 'dmg'):
        if isinstance(b.get(k), (int, float)):
            s4[k] = b[k]
    sets.append({
        'name': nm,
        'abbr': set_abbr.get(nm, ''),
        'p2': b.get('p2') or None,
        'p4': s4,
    })
print('sets', len(sets))
for nm in ['影中沉凝的幻灭', '肇史之遗', '炉火融炼之心', '血红之证', '绝缘之旗印', '冰风迷途的勇士', '昔日宗室之仪', '翠绿之影']:
    print('  ', nm, next((s for s in sets if s['name'] == nm), None))

# ---------------------------------------------------------------- 精确词条值表（extra.js）
extra_txt = read(os.path.join(META, 'artifact', 'extra.js'))

def parse_obj_block(txt, name):
    m = re.search(r'export const %s = \{(.*?)\n\}' % name, txt, re.S)
    return m.group(1) if m else ''

# attrIdMap: 501021: { key: 'hpPlus', value: 209.13 },
attr_id_map = {}
for mm in re.finditer(r"(\d+):\s*\{\s*key:\s*'(\w+)',\s*value:\s*([\d.eE+-]+)\s*\}", parse_obj_block(extra_txt, 'attrIdMap')):
    attr_id_map[mm.group(1)] = {'key': mm.group(2), 'value': float(mm.group(3))}

# mainIdMap: 14001: 'hpPlus',
main_id_map = {}
for mm in re.finditer(r"(\d+):\s*'(\w+)'", parse_obj_block(extra_txt, 'mainIdMap')):
    main_id_map[mm.group(1)] = mm.group(2)

# basicNum / attrPct / attrMap.format
basic_num = float(re.search(r'export const basicNum = ([\d.]+)', extra_txt).group(1))
attr_pct = {}
for mm in re.finditer(r"(\w+):\s*([\d./* ]+?),?\s*\n", parse_obj_block(extra_txt, 'attrPct')):
    expr = mm.group(2).strip().rstrip(',')
    try:
        attr_pct[mm.group(1)] = eval(expr, {'__builtins__': {}}, {})
    except Exception:
        pass
attr_map = {}
for mm in re.finditer(r"(\w+):\s*\{([^}]*)\}", parse_obj_block(extra_txt, 'attrMap')):
    body3 = mm.group(2)
    fmt_ = re.search(r"format:\s*'(\w+)'", body3)
    title = re.search(r"title:\s*'([^']*)'", body3)
    calc = re.search(r"calc:\s*'(\w+)'", body3)
    if not fmt_:
        continue
    attr_map[mm.group(1)] = {
        'format': fmt_.group(1),
        'title': title.group(1) if title else mm.group(1),
        'calc': calc.group(1) if calc else 'plus',
        'value': basic_num * attr_pct.get(mm.group(1), 0),
    }
print('attrIdMap', len(attr_id_map), 'mainIdMap', len(main_id_map), 'attrMap', len(attr_map))

# ---------------------------------------------------------------- 角色 calc.js 静态 buff
char_calc_static = {}
calc_files = glob.glob(os.path.join(META, 'character', '*', 'calc.js')) + \
             glob.glob(os.path.join(META, 'character', '旅行者', '*', 'calc.js'))
for f in calc_files:
    txt = read(f)
    if 'isStatic' not in txt:
        continue
    parts = f.replace('\\', '/').split('/')
    if parts[-2] in ('anemo', 'cryo', 'dendro', 'electro', 'geo', 'hydro', 'pyro'):
        nm = '旅行者/' + parts[-2]
    else:
        nm = parts[-2]
    buffs = []
    for mm in re.finditer(r'isStatic:\s*true\s*,\s*data:\s*\{([^{}]+)\}', txt):
        data = {}
        for kv in re.finditer(r"(\w+):\s*(-?[\d.]+)", mm.group(1)):
            data[kv.group(1)] = float(kv.group(2))
        if data:
            buffs.append(data)
    for mm in re.finditer(r'data:\s*\{([^{}]+)\}\s*,\s*isStatic:\s*true', txt):
        data = {}
        for kv in re.finditer(r"(\w+):\s*(-?[\d.]+)", mm.group(1)):
            data[kv.group(1)] = float(kv.group(2))
        if data:
            buffs.append(data)
    if buffs:
        char_calc_static[nm] = buffs
print('charCalcStatic', char_calc_static)

# 旅行者技能 -> 元素
trav_elem = {}
tj = json.load(open(os.path.join(META, 'character', '旅行者', 'data.json'), encoding='utf-8'))
trav_elem = tj.get('talentElem') or {}

# 旅行者各元素成长表（精确面板用）
traveler_elems = {}
for el in ['anemo', 'geo', 'electro', 'dendro', 'hydro', 'pyro', 'cryo']:
    p = os.path.join(META, 'character', '旅行者', el, 'data.json')
    if not os.path.exists(p):
        continue
    j = json.load(open(p, encoding='utf-8'))
    a = j.get('attr') or {}
    traveler_elems[el] = {
        'keys': a.get('keys') or ['hpBase', 'atkBase', 'defBase', 'atkPct'],
        'details': a.get('details') or {},
        'baseAttr': j.get('baseAttr') or {},
        'grow': j.get('growAttr') or {},
        'talentData': j.get('talentData') or {},
        'talentId': j.get('talentId') or {},
    }
print('travelerElems', list(traveler_elems.keys()))

# ---------------------------------------------------------------- 武器描述（descFix 简化文案）
desc_txt = read(os.path.join(META, 'weapon', 'desc.js'))
desc_fix = {}
for mm in re.finditer(r"^\s*([^\s:]+):\s*'((?:[^'\\]|\\.)*)'\s*,?\s*$", desc_txt, re.M):
    desc_fix[mm.group(1)] = mm.group(2).replace("\\'", "'")
print('descFix', len(desc_fix))

# ---------------------------------------------------------------- output
# 角色 + 权重/rules 的键是否一致
missing_w = [c['name'] for c in chars if c['name'] not in weights]
print('chars without weights:', missing_w)
print('rules without char:', [r for r in rule_names if r not in {c['name'] for c in chars}])

out = {
    'meta': {
        'repo': 'AxiuCN/miao-plugin',
        'commit': os.popen('git -C "%s" rev-parse --short HEAD' % REPO).read().strip(),
        'date': os.popen('git -C "%s" log -1 --format=%%cd --date=short' % REPO).read().strip(),
    },
    'chars': chars,
    'weights': weights,
    'weapons': list(weapons.values()),
    'weaponMap': weapon_map,
    'sets': sets,
    'artiMap': arti_map,
    'artiSetIndex': arti_set_index,
    'artiPieces': arti_pieces,
    'descFix': desc_fix,
    'charBuffs': CHAR_BUFFS,
    'attrIdMap': attr_id_map,
    'mainIdMap': main_id_map,
    'attrMap': attr_map,
    'charCalcStatic': char_calc_static,
    'travelerTalentElem': trav_elem,
    'travelerElems': traveler_elems,
    'elemCN': ELEM_CN,
    'weaponCN': WEAPON_CN,
    'ruleNames': rule_names,
}
json.dump(out, open(os.path.join(OUT, 'data.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('data.json bytes', os.path.getsize(os.path.join(OUT, 'data.json')), 'rules.js bytes', os.path.getsize(os.path.join(OUT, 'rules.js')))
