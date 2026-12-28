# -*- coding: utf-8 -*-
"""预生成 miao 1:1 面板所需全部图像/字体资产 assets.json。
- chars: splash 背景（contain 裁切，左侧全身+右侧特写，与 miao main-pic 同几何）+ 6 命座图标 + e/q 天赋图标
- trav: 旅行者各元素命座/天赋图标
- weapons: 武器 icon；artis: 每套 5 件部件 icon
- ui: 属性图标雪碧图 / 强化箭头 / 卡片底纹 / 皇冠 / 元素天赋框 / 元素背景 / 普攻图标
- fonts: Number 数字体 + NZBZ 名字体（子集化）+ HYWH 正文（子集化）
用法：MIAO_REPO=<miao仓库> python build_assets.py
"""
import os, io, json, base64, re, glob

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
RES = os.path.join(REPO, 'resources')
META = os.path.join(RES, 'meta-gs')
CHAR = os.path.join(META, 'character')

from PIL import Image

SPLASH_W, SPLASH_Q = 1000, 40
CONS_PX, CONS_Q = 64, 60
TALENT_PX, TALENT_Q = 96, 60
WEAP_PX, WEAP_Q = 160, 50
ARTI_PX, ARTI_Q = 128, 50

data = json.load(open(os.path.join(HERE, 'data.json'), encoding='utf-8'))
names = sorted({c['name'] for c in data['chars']})
CHAR_BY_NAME = {c['name']: c for c in data['chars']}
ELEMS = ['pyro', 'hydro', 'cryo', 'electro', 'anemo', 'geo', 'dendro']
WTYPES = ['sword', 'claymore', 'polearm', 'bow', 'catalyst']


def b64(buf, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(buf).decode('ascii')


def webp(im, px, q, mode=None):
    w, h = im.size
    if px and w > px:
        im = im.resize((px, max(1, round(h * px / w))), Image.LANCZOS)
    if mode == 'RGB':
        im = im.convert('RGB')
    buf = io.BytesIO()
    im.save(buf, format='WEBP', quality=q, method=4)
    return b64(buf.getvalue(), 'image/webp'), len(buf.getvalue())


def raw_url(path, mime):
    b = open(path, 'rb').read()
    return b64(b, mime), len(b)


total = 0
def add(size):
    global total
    total += size


out = {'chars': {}, 'trav': {}, 'weapons': {}, 'artis': {}, 'ui': {}, 'fonts': {}}

# ---------------- 角色 ----------------
missing = []
for ni, nm in enumerate(names):
    if ni % 20 == 0:
        print('chars progress', ni, '/', len(names), flush=True)
    folder = '旅行者' if nm in ('旅行者', '空', '荧') else nm
    imgs = os.path.join(CHAR, folder, 'imgs')
    icons = os.path.join(CHAR, folder, 'icons')
    sp = os.path.join(imgs, 'splash.webp')
    if not os.path.exists(sp):
        sp = os.path.join(imgs, 'gacha.webp')
    if not os.path.exists(sp):
        missing.append(nm)
        continue
    url, sz = webp(Image.open(sp).convert('RGBA'), SPLASH_W, SPLASH_Q)
    add(sz)
    entry = {'splash': url}
    if nm not in ('旅行者', '空', '荧'):
        tc = CHAR_BY_NAME.get(nm, {}).get('talentCons') or {}
        cons = []
        for i in range(1, 7):
            p = os.path.join(icons, 'cons-%d.webp' % i)
            if os.path.exists(p):
                u, s = webp(Image.open(p).convert('RGBA'), CONS_PX, CONS_Q)
                add(s)
            else:
                u = ''
            cons.append(u)
        entry['cons'] = cons
        for key in ('e', 'q'):
            idx = tc.get(key) or 0
            p = os.path.join(icons, 'cons-%d.webp' % idx) if idx > 0 else os.path.join(icons, 'talent-%s.webp' % key)
            if not os.path.exists(p):
                p = os.path.join(icons, 'talent-%s.webp' % key)
            if os.path.exists(p):
                u, s = webp(Image.open(p).convert('RGBA'), TALENT_PX, TALENT_Q)
                add(s)
                entry[key] = u
    out['chars'][nm] = entry

# 旅行者各元素图标
for el in ELEMS:
    icons = os.path.join(CHAR, '旅行者', el, 'icons')
    entry = {}
    cons = []
    for i in range(1, 7):
        p = os.path.join(icons, 'cons-%d.webp' % i)
        if os.path.exists(p):
            u, s = webp(Image.open(p).convert('RGBA'), CONS_PX, CONS_Q)
            add(s)
        else:
            u = ''
        cons.append(u)
    entry['cons'] = cons
    for key in ('e', 'q'):
        p = os.path.join(icons, 'talent-%s.webp' % key)
        if os.path.exists(p):
            u, s = webp(Image.open(p).convert('RGBA'), TALENT_PX, TALENT_Q)
            add(s)
            entry[key] = u
    out['trav'][el] = entry
print('chars:', len(out['chars']), 'missing splash:', missing)

# ---------------- 武器 icon ----------------
seen = set()
for wi, w in enumerate(data['weapons']):
    if wi % 40 == 0:
        print('weapons progress', wi, '/', len(data['weapons']), flush=True)
    if w['name'] in seen:
        continue
    seen.add(w['name'])
    p = os.path.join(META, 'weapon', w['type'], w['name'], 'icon.webp')
    if os.path.exists(p):
        u, s = webp(Image.open(p).convert('RGBA'), WEAP_PX, WEAP_Q)
        add(s)
        out['weapons'][w['name']] = u
print('weapons:', len(out['weapons']))

# ---------------- 圣遗物部件 icon ----------------
for si, st in enumerate(data['sets']):
    if si % 10 == 0:
        print('artis progress', si, '/', len(data['sets']), flush=True)
    folder = os.path.join(META, 'artifact', 'imgs', st['name'])
    arr = []
    for i in range(1, 6):
        p = os.path.join(folder, '%d.webp' % i)
        if os.path.exists(p):
            u, s = webp(Image.open(p).convert('RGBA'), ARTI_PX, ARTI_Q)
            add(s)
        else:
            u = ''
        arr.append(u)
    out['artis'][st['name']] = arr
print('artis sets:', len(out['artis']))

# ---------------- 通用 UI 资产 ----------------
ui = out['ui']
u, s = raw_url(os.path.join(RES, 'character', 'imgs', 'icon.png'), 'image/png'); ui['icon'] = u; add(s)
for k in ('0', '1', '2'):
    u, s = raw_url(os.path.join(RES, 'character', 'imgs', 'up-num-icon%s.png' % k), 'image/png'); ui['up' + k] = u; add(s)
u, s = raw_url(os.path.join(RES, 'common', 'cont', 'card-bg.png'), 'image/png'); ui['cardBg'] = u; add(s)
u, s = raw_url(os.path.join(RES, 'character', 'imgs', 'crown.png'), 'image/png'); ui['crown'] = u; add(s)
ui['frames'] = {}
ui['bgs'] = {}
for el in ELEMS:
    u, s = raw_url(os.path.join(RES, 'common', 'bg', 'talent-%s.webp' % el), 'image/webp'); ui['frames'][el] = u; add(s)
    u, s = raw_url(os.path.join(RES, 'common', 'bg', 'bg-%s.webp' % el), 'image/webp'); ui['bgs'][el] = u; add(s)
ui['atk'] = {}
for wt in WTYPES:
    p = os.path.join(RES, 'common', 'item', 'atk-%s.webp' % wt)
    if os.path.exists(p):
        u, s = raw_url(p, 'image/webp'); ui['atk'][wt] = u; add(s)
print('ui assets ok')

# ---------------- 字体 ----------------
from fontTools.ttLib import TTFont
from fontTools import subset

FONT = os.path.join(RES, 'common', 'font')

def subset_font(path, text, flavor='woff2'):
    font = TTFont(path)
    opts = subset.Options()
    opts.flavor = flavor
    opts.notdef_outline = True
    sub = subset.Subsetter(options=opts)
    sub.populate(text=text)
    sub.subset(font)
    font.flavor = flavor
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()

# Number 数字体：全量（10KB）
u, s = raw_url(os.path.join(FONT, 'tttgbnumber.woff'), 'font/woff'); out['fonts']['number'] = u; add(s)

# NZBZ 名字体：仅角色名用字
name_text = ''.join(sorted(set(''.join(names) + 'UIDLv命·空格荧')))
print('subsetting nzbz...', flush=True)
try:
    b = subset_font(os.path.join(FONT, 'NZBZ.ttf'), name_text)
    out['fonts']['nzbz'] = b64(b, 'font/woff2'); add(len(b))
    print('nzbz subset KB:', round(len(b) / 1024, 1))
except Exception as e:
    print('nzbz subset fail:', e)
    u, s = raw_url(os.path.join(FONT, 'NZBZ.woff'), 'font/woff'); out['fonts']['nzbz'] = u; add(s)

# HYWH 正文：面板全部文案用字
texts = []
texts.append('生命值攻击力防御力元素精通暴击率暴击伤害元素充能伤害加成圣遗物总分评级评分规则通用伤害计算期望类型目标为级小宝使用命令可指定等级来源数据源面板变换暂无未装备武器散件生之花死之羽时之沙空之杯理之冠普攻战技爆发精炼命座方向建议核对一致偏差最大服务器精确值悬浮查看毕业判定及格小大极限未参考双暴分有效词条距下一档还差拖累最明显部位五件分值较平均差距主要来自整体词条档位不高只认角色权重低不计反映副词条质量而非面板错误进战溢出上限百分点配平良好相对偏低下同词条数换成更划算优先补直到接近理想非输出模板培养副看高方向重刷收益最高已达到线循环卡手自行取舍触发条件层数可能影响实际结果供参考娱乐喵喵版规则详情创建者冰翼墨痕 Aluxes Created By Miao-Plugin Yunzai TR55 &·%+-><#「」『』：，。、（）()[]0123456789.-')
for c in data['chars']:
    texts.append(c['name'] + (c.get('abbr') or ''))
for st in data['sets']:
    texts.append(st['name'] + (st.get('abbr') or ''))
    for piece in (data.get('artiPieces') or {}).get(st['name'], {}).values():
        texts.append(piece)
for w in data['weapons']:
    texts.append(w['name'])
    texts.append((w.get('affix') or {}).get('text') or '')
texts.extend((data.get('descFix') or {}).values())
for f in glob.glob(os.path.join(META, 'character', '*', 'calc.js')) + glob.glob(os.path.join(META, 'character', '旅行者', '*', 'calc.js')) + glob.glob(os.path.join(META, 'weapon', '*', 'calc.js')) + [os.path.join(META, 'artifact', 'calc.js')]:
    txt = open(f, encoding='utf-8').read()
    texts.extend(re.findall(r"title:\s*'([^']*)'", txt))
    texts.extend(re.findall(r'title:\s*`([^`]*)`', txt))
for v in (data.get('attrMap') or {}).values():
    texts.append(v.get('title') or '')
hy_text = ''.join(sorted(set(''.join(texts))))
print('hywh charset:', len(hy_text), '| subsetting hywh...', flush=True)
try:
    b = subset_font(os.path.join(FONT, 'HYWH-65W.ttf'), hy_text)
    out['fonts']['hywh'] = b64(b, 'font/woff2'); add(len(b))
    print('hywh subset KB:', round(len(b) / 1024, 1))
except Exception as e:
    print('hywh subset fail:', e)

json.dump(out, open(os.path.join(HERE, 'assets.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('assets.json MB:', round(os.path.getsize(os.path.join(HERE, 'assets.json')) / 1024 / 1024, 2), '| raw total KB:', round(total / 1024, 1))