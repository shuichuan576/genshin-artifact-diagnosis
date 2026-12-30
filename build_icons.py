# -*- coding: utf-8 -*-
"""只重建 assets.json 的部分图标（不重抓角色立绘/字体）：
   源图来自 miao-plugin 资源目录（MIAO_REPO 环境变量或 ../miao-plugin）

   武器：统一使用每把武器目录下的官方完整立绘 gacha.webp（竖长、高清、无裁切，弓带完整弓弦），
        没有 gacha.webp 的少数武器回退到 icon.webp
     1) 按 alpha>2 的外接框裁切（半透明边缘、浅色弓弦一律保留；不做阈值清底、不羽化、不模糊、不过度锐化）
     2) 预乘 alpha 下 LANCZOS 等比缩放到方形画布（本体最长边占 96%，四周各留 2% 透明边，居中）
     3) 输出 webp q90（448px，166px 显示 / 2× 导出 332px 都清晰锐利）
   圣遗物：源图 256×256 但各部位四周留白不一致（0~56px），直接缩放会导致 5 个图标视觉偏位
     1) 按 alpha>2 的外接框裁切 → 居中放入方形画布（本体最长边占 92%）
     2) 输出 webp q88（192px），5 个部位视觉居中、大小统一
   旅行者：七元素 icons/cons-1..6 + 天赋 e/q（与 miao CharImg.getImgs 同规则：取 data.json 的
        talentCons 指向的 cons-N.webp）

用法：MIAO_REPO=<miao仓库> python build_icons.py [weapons|artis|trav|all]
"""
import os, io, json, base64, sys
from PIL import Image, ImageChops, ImageMath

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
META = os.path.join(REPO, 'resources', 'meta-gs')

WEAP_PX, WEAP_Q, WEAP_ART = 448, 90, 0.90
GLOW_PX = 182
ARTI_PX, ARTI_Q, ARTI_ART = 192, 88, 0.92
CONS_PX, CONS_Q = 64, 60
TALENT_PX, TALENT_Q = 96, 60
TRAV_ELEMS = ['pyro', 'hydro', 'cryo', 'electro', 'anemo', 'geo', 'dendro']
ONLY = (sys.argv[1] if len(sys.argv) > 1 else 'all').lower()

data = json.load(open(os.path.join(HERE, 'data.json'), encoding='utf-8'))


def b64(buf, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(buf).decode('ascii')


def webp(im, px, q):
    w, h = im.size
    if px and w > px:
        im = im.resize((px, max(1, round(h * px / w))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format='WEBP', quality=q, method=4)
    return b64(buf.getvalue(), 'image/webp'), len(buf.getvalue())


def png(im):
    """带平滑 alpha 的氛围光必须用 PNG：html2canvas 对 RGBA WebP 的 alpha 支持有缺陷。"""
    buf = io.BytesIO()
    im.save(buf, format='PNG', optimize=True)
    return b64(buf.getvalue(), 'image/png'), len(buf.getvalue())


def premul_resize(im, size):
    """预乘 alpha 后 LANCZOS 缩放（透明边不发黑），再反算回直通 alpha。"""
    r, g, b, a = im.split()
    pm = Image.merge('RGBA', (ImageChops.multiply(r, a), ImageChops.multiply(g, a), ImageChops.multiply(b, a), a))
    pm = pm.resize((size, size), Image.LANCZOS)
    r2, g2, b2, a2 = pm.split()

    def unpre(c):
        return ImageMath.lambda_eval(
            lambda ar: ar['convert'](ar['min'](ar['c'] * 255.0 / ar['max'](ar['a'], 1), 255), 'L'), c=c, a=a2)

    return Image.merge('RGBA', (unpre(r2), unpre(g2), unpre(b2), a2))


def visual_center(im):
    """按 alpha 投影中位线求视觉中心：左右/上下墨量各占一半。
    斜置弓、枪、剑的外接框中心与视觉中心往往差几十像素，用中位线比 bbox 居中更贴合肉眼。"""
    small = im.split()[3].resize((112, 112), Image.BOX)
    px = small.load()
    cols = [0] * 112
    rows = [0] * 112
    for y in range(112):
        for x in range(112):
            v = px[x, y]
            if v > 2:
                cols[x] += v
                rows[y] += v

    def median(arr):
        half = sum(arr) * 0.5
        acc = 0
        for i, v in enumerate(arr):
            acc += v
            if acc >= half:
                return (i + 0.5) / 112.0
        return 1.0

    return median(cols), median(rows)


def framed(im, out_px, art):
    """按 alpha 外接框裁切 → 视觉重心居中 → 等比缩放。不裁边、不羽化、不模糊。"""
    im = im.convert('RGBA')
    a = im.split()[3]
    bb = a.point(lambda v: 255 if v > 2 else 0).getbbox()
    if bb:
        im = im.crop(bb)
    w, h = im.size
    if w <= 0 or h <= 0:
        return Image.new('RGBA', (out_px, out_px), (0, 0, 0, 0))
    side = int(round(max(w, h) / art))
    pad = max(0, (side - max(w, h)) // 2)
    vx, vy = visual_center(im)
    dx = max(-pad, min(pad, int(round(w * (0.5 - vx)))))
    dy = max(-pad, min(pad, int(round(h * (0.5 - vy)))))
    sq = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - w) // 2 + dx, (side - h) // 2 + dy))
    return premul_resize(sq, out_px)


def dominant_color(im):
    """从武器立绘不透明区域按饱和度加权取主色，并适度提亮，用于展台氛围光。"""
    px = im.load()
    W, H = im.size

    def sample(min_a, min_lum, min_sat):
        sr = sg = sb = sw = 0.0
        cnt = 0
        for y in range(0, H, 4):
            for x in range(0, W, 4):
                r, g, b, a = px[x, y]
                if a < min_a:
                    continue
                mx, mn = max(r, g, b), min(r, g, b)
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                sat = (mx - mn) / max(mx, 1)
                if lum < min_lum or lum > 245 or sat < min_sat:
                    continue
                w = (sat + 0.15) * (a / 255.0)
                sr += r * w
                sg += g * w
                sb += b * w
                sw += w
                cnt += 1
        return (sr / sw, sg / sw, sb / sw) if cnt >= 30 and sw > 0 else None

    rgb = sample(140, 38, 0.12) or sample(80, 20, 0.06) or (176, 168, 150)
    r, g, b = rgb
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    if lum < 128:
        k = 128 / max(lum, 24)
        r, g, b = r * k, g * k, b * k
    # 与暖白轻微混合，避免光晕发脏
    r = min(255, int(r * 0.88 + 255 * 0.12))
    g = min(255, int(g * 0.88 + 255 * 0.12))
    b = min(255, int(b * 0.88 + 255 * 0.12))
    return (r, g, b)


_glow_mask = None


def glow_image(color):
    """生成 182px 柔和径向氛围光（中心亮、边缘完全透明，不覆盖图标像素）。"""
    global _glow_mask
    if _glow_mask is None:
        grad = Image.radial_gradient('L').resize((GLOW_PX, GLOW_PX), Image.BILINEAR)
        _glow_mask = grad.point(lambda v: int(min(255, 178 * (1 - v / 255.0) ** 1.7 + 68 * (1 - v / 255.0) ** 4.5)))
    im = Image.new('RGBA', (GLOW_PX, GLOW_PX), color + (255,))
    im.putalpha(_glow_mask)
    return im


def open_ok(path):
    try:
        im = Image.open(path)
        im.load()
        return im.convert('RGBA')
    except Exception:
        return None


def load_weapon_img(folder):
    g = open_ok(os.path.join(folder, 'gacha.webp'))
    if g is not None:
        return g, 'gacha'
    ic = open_ok(os.path.join(folder, 'icon.webp'))
    if ic is not None:
        return ic, 'icon'
    return None, None


assets_path = os.path.join(HERE, 'assets.json')
assets = json.load(open(assets_path, encoding='utf-8'))

if ONLY in ('all', 'weapons'):
    weapons = {}
    glows = {}
    seen = set()
    wtotal = gtotal = 0
    stat = {'gacha': 0, 'icon': 0, 'miss': 0}
    for w in data['weapons']:
        if w['name'] in seen:
            continue
        seen.add(w['name'])
        folder = os.path.join(META, 'weapon', w['type'], w['name'])
        src, kind = load_weapon_img(folder)
        if src is None:
            stat['miss'] += 1
            print('  weapon image missing:', w['name'])
            continue
        stat[kind] += 1
        ico = framed(src, WEAP_PX, WEAP_ART)
        u, s = webp(ico, WEAP_PX, WEAP_Q)
        weapons[w['name']] = u
        wtotal += s
        gu, gs = png(glow_image(dominant_color(ico)))
        glows[w['name']] = gu
        gtotal += gs
    print('weapons:', len(weapons), stat, 'KB:', round(wtotal / 1024, 1),
          'glow KB:', round(gtotal / 1024, 1), flush=True)
    assets['weapons'] = weapons
    assets.setdefault('ui', {})['weapGlow'] = glows

if ONLY in ('all', 'artis'):
    artis = {}
    atotal = 0
    for st in data['sets']:
        folder = os.path.join(META, 'artifact', 'imgs', st['name'])
        arr = []
        for i in range(1, 6):
            im = open_ok(os.path.join(folder, '%d.webp' % i))
            if im is not None:
                ico = framed(im, ARTI_PX, ARTI_ART)
                u, s = webp(ico, ARTI_PX, ARTI_Q)
                atotal += s
            else:
                u = ''
            arr.append(u)
        artis[st['name']] = arr
    print('artis sets:', len(artis), 'KB:', round(atotal / 1024, 1), flush=True)
    assets['artis'] = artis

if ONLY in ('all', 'trav'):
    trav = {}
    ttotal = 0
    for el in TRAV_ELEMS:
        folder = os.path.join(META, 'character', '旅行者', el)
        icons = os.path.join(folder, 'icons')
        tc = {}
        try:
            tc = (json.load(open(os.path.join(folder, 'data.json'), encoding='utf-8')).get('talentCons') or {})
        except Exception:
            tc = {}
        entry = {}
        cons = []
        for i in range(1, 7):
            p = os.path.join(icons, 'cons-%d.webp' % i)
            if os.path.exists(p):
                u, s = webp(Image.open(p).convert('RGBA'), CONS_PX, CONS_Q)
                ttotal += s
            else:
                u = ''
            cons.append(u)
        entry['cons'] = cons
        for key, fallback in (('e', 5), ('q', 3)):
            idx = tc.get(key) or fallback
            p = os.path.join(icons, 'cons-%d.webp' % idx)
            if not os.path.exists(p):
                p = os.path.join(icons, 'talent-%s.webp' % key)
            if os.path.exists(p):
                u, s = webp(Image.open(p).convert('RGBA'), TALENT_PX, TALENT_Q)
                ttotal += s
                entry[key] = u
        trav[el] = entry
    print('trav elems:', len(trav), 'KB:', round(ttotal / 1024, 1), flush=True)
    assets['trav'] = trav

tmp = assets_path + '.tmp'
with open(tmp, 'w', encoding='utf-8') as f:
    json.dump(assets, f, ensure_ascii=False, separators=(',', ':'))
os.replace(tmp, assets_path)
print('assets.json updated, MB:', round(os.path.getsize(assets_path) / 1048576, 2))
