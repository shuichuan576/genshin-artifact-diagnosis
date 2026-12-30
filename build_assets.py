# -*- coding: utf-8 -*-
"""预生成 miao 1:1 面板所需全部图像/字体资产 assets.json。
- chars: splash 背景（contain 裁切，左侧全身+右侧特写，与 miao main-pic 同几何）+ 6 命座图标 + e/q 天赋图标
- trav: 旅行者各元素命座/天赋图标
- weapons: 武器 icon；artis: 每套 5 件部件 icon
- ui: 属性图标雪碧图 / 强化箭头 / 卡片底纹 / 皇冠 / 元素天赋框 / 元素背景 / 普攻图标
- stickers: 自有手账贴纸（和纸胶带 / 星星 / 猫爪，Pillow 绘制）
- fonts: MiSans Regular/Semibold/Bold（中文）+ Manrope 600/800（数字与英文），全部子集化 woff2
- ui: 圣遗物玻璃底板 / 武器氛围光环 PNG（build_plates.py），与网页 / 导出长图渲染一致
用法：MIAO_REPO=<miao仓库> python build_assets.py
"""
import os, io, json, base64, re, glob, math, string
from PIL import Image, ImageDraw, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
RES = os.path.join(REPO, 'resources')
META = os.path.join(RES, 'meta-gs')
CHAR = os.path.join(META, 'character')

from PIL import Image
from build_banner import make_bg

SPLASH_W, SPLASH_Q = 1000, 40
CONS_PX, CONS_Q = 64, 60
TALENT_PX, TALENT_Q = 96, 60
WEAP_PX, WEAP_Q = 256, 84
ARTI_PX, ARTI_Q = 256, 84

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


out = {'chars': {}, 'trav': {}, 'weapons': {}, 'artis': {}, 'ui': {}, 'fonts': {}, 'stickers': {}}
FONTS_ONLY = os.environ.get('FONTS_ONLY') == '1'
if FONTS_ONLY and os.path.exists(os.path.join(HERE, 'assets.json')):
    _prev = json.load(open(os.path.join(HERE, 'assets.json'), encoding='utf-8'))
    for _k in ('chars', 'trav', 'weapons', 'artis', 'ui', 'stickers'):
        out[_k] = _prev.get(_k, {})
    print('FONTS_ONLY: reuse existing images/stickers', flush=True)

if not FONTS_ONLY:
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
        sp_im = Image.open(sp).convert('RGBA')
        url, sz = webp(sp_im, SPLASH_W, SPLASH_Q)
        add(sz)
        bg_url, bg_sz = make_bg(sp_im)
        add(bg_sz)
        entry = {'splash': url, 'bg': bg_url}
        fp = os.path.join(imgs, 'face.webp')
        if os.path.exists(fp):
            u, s = webp(Image.open(fp).convert('RGBA'), 96, 65); add(s); entry['face'] = u
        gp = os.path.join(imgs, 'gacha.webp')
        if os.path.exists(gp):
            u, s = webp(Image.open(gp).convert('RGBA'), 240, 55); add(s); entry['art'] = u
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

    # 旅行者各元素图标（天赋 E/Q 与 miao CharImg.getImgs 同规则：取 talentCons 指向的 icons/cons-N.webp）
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
        tc = {}
        try:
            _ed = json.load(open(os.path.join(CHAR, '旅行者', el, 'data.json'), encoding='utf-8'))
            tc = _ed.get('talentCons') or {}
        except Exception:
            tc = {}
        for key, fallback in (('e', 5), ('q', 3)):
            idx = tc.get(key) or fallback
            p = os.path.join(icons, 'cons-%d.webp' % idx)
            if not os.path.exists(p):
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


# ---------------- 自有手账贴纸（Pillow 绘制，导出安全 PNG） ----------------
SL = 4  # 超采样倍数

def _stk_png(im, w, h):
    im = im.resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format='PNG', optimize=True)
    return b64(buf.getvalue(), 'image/png'), len(buf.getvalue())

def make_tape(w, h, base, stripe, alpha=205):
    W, H = w * SL, h * SL
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, H], fill=base + (alpha,))
    st = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(st)
    step = 16 * SL
    sw = max(2, step // 3)
    for x in range(-H, W + step, step):
        sd.polygon([(x, H), (x + sw, H), (x + sw + H, 0), (x + H, 0)], fill=stripe + (95,))
    im = Image.alpha_composite(im, st)
    sh = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    shy = ImageDraw.Draw(sh)
    shy.rectangle([0, 0, W, int(H * 0.07)], fill=(255, 255, 255, 42))
    shy.rectangle([0, int(H * 0.93), W, H], fill=(0, 0, 0, 32))
    im = Image.alpha_composite(im, sh)
    mask = Image.new('L', (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.rectangle([0, 0, W, H], fill=255)
    n = 6
    th = H / n
    for i in range(n):
        cy = (i + 0.5) * th
        md.polygon([(0, cy - th * 0.34), (5 * SL, cy), (0, cy + th * 0.34)], fill=0)
        md.polygon([(W, cy - th * 0.34), (W - 5 * SL, cy), (W, cy + th * 0.34)], fill=0)
    r, g, b, a = im.split()
    im.putalpha(ImageChops.multiply(a, mask))
    return _stk_png(im, w, h)

def make_sparkle(size, color):
    S = size * SL
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = S / 2
    R = S * 0.47
    r = R * 0.20
    pts = []
    for i in range(8):
        ang = -math.pi / 2 + i * math.pi / 4
        rad = R if i % 2 == 0 else r
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(pts, fill=color + (255,))
    d.ellipse([cx - S * 0.07, cy - S * 0.07, cx + S * 0.07, cy + S * 0.07], fill=(255, 255, 255, 255))
    return _stk_png(im, size, size)

def make_paw(size):
    S = size * SL
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pads = [(0.50, 0.66, 0.23, 0.19), (0.22, 0.43, 0.095, 0.12), (0.39, 0.28, 0.10, 0.13), (0.61, 0.28, 0.10, 0.13), (0.78, 0.43, 0.095, 0.12)]
    edge = 3.4 / size
    for col, pad in (((12, 21, 32, 255), 0.0), ((255, 238, 200, 255), edge)):
        for (px, py, rx, ry) in pads:
            d.ellipse([S * (px - rx - pad), S * (py - ry - pad), S * (px + rx + pad), S * (py + ry + pad)], fill=col)
    return _stk_png(im, size, size)

stk = out['stickers']
u, s = make_tape(168, 40, (46, 196, 176), (255, 255, 255)); stk['tapeTeal'] = u; add(s)
u, s = make_tape(168, 40, (255, 208, 124), (255, 255, 255)); stk['tapeGold'] = u; add(s)
u, s = make_tape(120, 28, (255, 138, 122), (255, 255, 255)); stk['tapeCoral'] = u; add(s)
u, s = make_sparkle(64, (255, 226, 140)); stk['sparkleGold'] = u; add(s)
u, s = make_sparkle(64, (126, 232, 246)); stk['sparkleBlue'] = u; add(s)
u, s = make_paw(96); stk['paw'] = u; add(s)

def make_logo(size=192):
    S = size * SL
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = S * 0.26
    grad = Image.new('RGBA', (S, S))
    gd = ImageDraw.Draw(grad)
    top = (46, 214, 192); bot = (10, 96, 112)
    for y in range(S):
        t = y / (S - 1)
        col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,)
        gd.line([(0, y), (S, y)], fill=col)
    mask = Image.new('L', (S, S), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([2 * SL, 2 * SL, S - 2 * SL, S - 2 * SL], radius=r, fill=255)
    im.paste(grad, (0, 0), mask)
    d.rounded_rectangle([6 * SL, 6 * SL, S - 6 * SL, S - 6 * SL], radius=r - 4 * SL, outline=(255, 255, 255, 76), width=max(1, S // 64))
    cx, cy = S * 0.50, S * 0.47
    R = S * 0.335; r2 = R * 0.24
    pts = []
    for i in range(8):
        ang = -math.pi / 2 + i * math.pi / 4
        rad = R if i % 2 == 0 else r2
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(pts, fill=(255, 222, 136, 255))
    pts2 = []
    for i in range(8):
        ang = -math.pi / 2 + i * math.pi / 4
        rad = R * 0.55 if i % 2 == 0 else r2 * 0.55
        pts2.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(pts2, fill=(255, 246, 212, 255))
    bx, by, br = S * 0.72, S * 0.73, S * 0.165
    d.ellipse([bx - br - 3.5 * SL, by - br - 3.5 * SL, bx + br + 3.5 * SL, by + br + 3.5 * SL], fill=(255, 255, 255, 255))
    d.ellipse([bx - br, by - br, bx + br, by + br], fill=(12, 107, 116, 255))
    lw = max(2, int(S * 0.055))
    d.line([(bx - br * 0.44, by + br * 0.04), (bx - br * 0.08, by + br * 0.38), (bx + br * 0.52, by - br * 0.32)], fill=(255, 255, 255, 255), width=lw, joint='curve')
    return _stk_png(im, size, size)

def make_lock(size=64):
    S = size * SL
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([1 * SL, 1 * SL, S - 1 * SL, S - 1 * SL], fill=(8, 12, 18, 140), outline=(214, 202, 168, 110), width=int(1.4 * SL))
    col = (236, 228, 204, 235)
    w = int(3.4 * SL)
    d.arc([S * 0.32, S * 0.22, S * 0.68, S * 0.58], 180, 360, fill=col, width=w)
    d.rectangle([S * 0.32, S * 0.40, S * 0.32 + w, S * 0.52], fill=col)
    d.rectangle([S * 0.68 - w, S * 0.40, S * 0.68, S * 0.52], fill=col)
    d.rounded_rectangle([S * 0.27, S * 0.48, S * 0.73, S * 0.79], radius=S * 0.055, fill=col)
    d.ellipse([S * 0.455, S * 0.555, S * 0.545, S * 0.645], fill=(58, 48, 30, 255))
    d.rectangle([S * 0.482, S * 0.61, S * 0.518, S * 0.705], fill=(58, 48, 30, 255))
    return _stk_png(im, size, size)

def make_dust(size=220, seed=7):
    import random
    rnd = random.Random(seed)
    S = size * SL
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for _ in range(120):
        x = rnd.uniform(0, S); y = rnd.uniform(0, S); rr = rnd.choice([0.6, 0.8, 1.0, 1.3]) * SL
        a = rnd.randint(22, 80)
        col = rnd.choice([(255, 226, 150), (255, 255, 255), (140, 225, 210)])
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=col + (a,))
    for _ in range(9):
        x = rnd.uniform(0, S); y = rnd.uniform(0, S); rr = rnd.uniform(2.0, 3.6) * SL
        a = rnd.randint(38, 78)
        d.polygon([(x, y - rr), (x + rr * 0.28, y - rr * 0.28), (x + rr, y), (x + rr * 0.28, y + rr * 0.28), (x, y + rr), (x - rr * 0.28, y + rr * 0.28), (x - rr, y), (x - rr * 0.28, y - rr * 0.28)], fill=(255, 235, 180, a))
    return _stk_png(im, size, size)

u, s = make_logo(192); stk['logo'] = u; add(s)
u, s = make_lock(64); stk['lock'] = u; add(s)
u, s = make_dust(220, 7); stk['dust'] = u; add(s)
print('stickers ok:', len(stk), flush=True)

# ---------------- 字体（MiSans 免费商用：Regular / Semibold / Bold；Manrope（OFL）：600 / 800） ----------------
from fontTools.ttLib import TTFont
from fontTools import subset

FONT_DIR = os.path.join(HERE, 'fonts_dl')
FONT_BODY = os.path.join(FONT_DIR, 'MiSans-Regular.ttf')
FONT_BODY_M = os.path.join(FONT_DIR, 'MiSans-Semibold.ttf')
FONT_BODY_B = os.path.join(FONT_DIR, 'MiSans-Bold.ttf')
FONT_NUM = os.path.join(FONT_DIR, 'Manrope-VF.ttf')
FONT_TITLE = os.path.join(FONT_DIR, 'Manrope-VF.ttf')

def subset_font(path, text, flavor='woff2', variations=None):
    font = TTFont(path)
    if variations:
        try:
            from fontTools.varLib.instancer import instantiateVariableFont
            instantiateVariableFont(font, variations, inplace=True)
        except Exception as e:
            print('instancer skip:', e, flush=True)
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

# 正文：面板全部文案用字（原 miao 文案 + 新贴纸文案）
texts = []
texts.append('生命值攻击力防御力元素精通暴击率暴击伤害元素充能伤害加成圣遗物总分评级评分规则通用伤害计算期望类型目标为级小宝使用命令可指定等级来源数据源面板变换暂无未装备武器散件生之花死之羽时之沙空之杯理之冠普攻战技爆发精炼命座方向建议核对一致偏差最大服务器精确值悬浮查看毕业判定及格小大极限未参考双暴分有效词条距下一档还差拖累最明显部位五件分值较平均差距主要来自整体词条档位不高只认角色权重低不计反映副词条质量而非面板错误进战溢出上限百分点配平良好相对偏低下同词条数换成更划算优先补直到接近理想非输出模板培养副看高方向重刷收益最高已达到线循环卡手自行取舍触发条件层数可能影响实际结果供参考娱乐喵喵版规则详情创建者冰翼墨痕 Aluxes Created By Miao-Plugin Yunzai TR55 &·%+-><#「」『』：，。、（）()[]0123456789.-')
texts.append('手账版认证查询角色面板工具已校准原版引擎传家宝极品优等良小毕业大毕业极限未及格敌人等级目标伤害来源★玩家个性签名当前深渊层数未挑战世界等级这个人很懒什么都没写好 感技能元素伤害加成物理暴击输出平均类型套选择流派遣散件评分总数据原神')
texts.append('推荐输出辅助生存阳性查询角色面板工具分析结果查看手动' )
for _fn in ('app.template.html', 'loc.json'):
    try:
        texts.append(open(os.path.join(HERE, _fn), encoding='utf-8').read())
    except Exception:
        pass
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
    texts.extend(re.findall(r"title:/s*'([^']*)'", txt))
    texts.extend(re.findall(r'title:/s*`([^`]*)`', txt))
for v in (data.get('attrMap') or {}).values():
    texts.append(v.get('title') or '')
body_text = ''.join(sorted(set(''.join(texts) + string.ascii_letters + string.digits + string.punctuation + ' ·×→←↑↓▲▼●○★☆…—–「」『』、。，；：？！（）【】《》“”‘’±％')))
print('body charset:', len(body_text), '| subsetting body (MiSans Regular / Semibold / Bold)...', flush=True)
for key, path, label in (('body', FONT_BODY, 'MiSans Regular'),
                          ('bodyM', FONT_BODY_M, 'MiSans Semibold'),
                          ('bodyB', FONT_BODY_B, 'MiSans Bold')):
    b = subset_font(path, body_text)
    out['fonts'][key] = b64(b, 'font/woff2'); add(len(b))
    print(key + ' (' + label + ') subset KB:', round(len(b) / 1024, 1), flush=True)

# 数字 / 英文：Manrope 600 / 800 子集到 ASCII
num_text = ''.join(sorted(set(string.ascii_letters + string.digits + string.punctuation + ' ·×→←↑↓▲▼★%')))
print('subsetting num (Manrope 600 / 800)...', flush=True)
b = subset_font(FONT_NUM, num_text, variations={'wght': 600})
out['fonts']['num'] = b64(b, 'font/woff2'); add(len(b))
print('num subset KB:', round(len(b) / 1024, 1), flush=True)
b = subset_font(FONT_TITLE, num_text, variations={'wght': 800})
out['fonts']['title'] = b64(b, 'font/woff2'); add(len(b))
print('title subset KB:', round(len(b) / 1024, 1), flush=True)

try:
    from build_frame import make_frame
    _gf = 'data:image/png;base64,' + base64.b64encode(make_frame()).decode('ascii')
    out['ui']['goldFrame'] = _gf; add(len(_gf))
    print('goldFrame KB:', round(len(_gf) / 1024, 1), flush=True)
except Exception as e:
    print('goldFrame fail:', e, flush=True)
try:
    from build_plates import make_arti_plate, make_weapon_aura, png_b64
    for _k, _im in (('artiPlate', make_arti_plate()),
                    ('weapAura', make_weapon_aura(accent=(255, 206, 128))),
                    ('weapAuraP', make_weapon_aura(accent=(192, 164, 255)))):
        _u, _s = png_b64(_im)
        out['ui'][_k] = _u; add(_s)
        print(_k, 'KB:', round(_s / 1024, 1), flush=True)
except Exception as e:
    print('plates fail:', e, flush=True)

json.dump(out, open(os.path.join(HERE, 'assets.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('assets.json MB:', round(os.path.getsize(os.path.join(HERE, 'assets.json')) / 1024 / 1024, 2), '| raw total KB:', round(total / 1024, 1))
