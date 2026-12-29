# -*- coding: utf-8 -*-
"""只重建 assets.json 的部分图标（不重抓角色立绘/字体）：
   源图来自 miao-plugin 资源目录（MIAO_REPO 环境变量或 ../miao-plugin）

   武器：源图 256px 原图 → 预处理成「可直接叠在光环上的高清居中立绘」
     1) 清掉源图 alpha<24 的半透明底噪（避免深色残块）
     2) 按 alpha 外接框裁切 → 居中放入正方形画布（本体最长边占 74%，四周 13% 为羽化留白带）
     3) 预乘 alpha 下 LANCZOS 放大到 448px + 轻微 USM 锐化（182px 显示 / 2× 导出 364px 都清晰）
     4) 外圈柔边羽化：本体范围内 alpha 不变（不发雾），仅外围留白带从 0.73 平滑淡出到画布边界归零，
        四角额外削弱，再对 alpha 做小半径高斯模糊，形成真正的「模糊渐变」边缘
     输出 webp q84（method=4，编码快 50 倍）
   圣遗物：源图 256px 原分辨率重编码 webp q84
   旅行者：七元素 icons/cons-1..6 + 天赋 e/q（与 miao CharImg.getImgs 同规则：取 data.json 的
        talentCons 指向的 cons-N.webp）——修掉 e/q 图标缺失导致天赋圆圈空白的问题

用法：MIAO_REPO=<miao仓库> python build_icons.py [weapons|artis|trav|all]
"""
import os, io, json, base64, sys, math
from PIL import Image, ImageChops, ImageFilter, ImageMath

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
META = os.path.join(REPO, 'resources', 'meta-gs')

WEAP_PX, WEAP_Q = 448, 84
ARTI_PX, ARTI_Q = 256, 84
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


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def feather_mask(n, art=0.74):
    """外圈柔边羽化：本体范围（<=art）内保持不透明、不发雾；只有外围留白带从 art 到
    画布边界平滑淡出到 0，四角额外削弱，整幅图不会出现任何方形底色或直边。"""
    m = Image.new('L', (n, n), 0)
    mp = m.load()
    f0 = art - 0.01
    for y in range(n):
        ny = abs((y + 0.5) / n * 2.0 - 1.0)
        for x in range(n):
            nx = abs((x + 0.5) / n * 2.0 - 1.0)
            edge = nx if nx > ny else ny
            rad = math.hypot(nx, ny) / 1.41421356
            f = 1.0 - smoothstep(f0, 0.995, edge)
            f *= 1.0 - 0.62 * smoothstep(art - 0.02, 1.0, rad)
            mp[x, y] = int(round(255 * f))
    return m


FEATHER_CACHE = {}


def prep_weapon(im, out_px=WEAP_PX, art=0.74):
    im = im.convert('RGBA')
    r, g, b, a = im.split()
    # 1) 清掉半透明底噪（源图四角 alpha 1..21 的暗色残留）
    a = a.point(lambda v: 0 if v < 24 else v)
    bb = a.getbbox()
    if not bb:
        return im
    im = Image.merge('RGBA', (r, g, b, a)).crop(bb)
    r, g, b, a = im.split()
    w, h = im.size
    # 2) 居中放入正方形画布，本体最长边占 art，四周留渐隐带
    side = int(round(max(w, h) / art))
    sq = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    sq.paste(Image.merge('RGBA', (r, g, b, a)), ((side - w) // 2, (side - h) // 2))
    # 3) 预乘 alpha 下 LANCZOS 放大（避免透明边发黑），再反算回直通 alpha
    rr, gg, bb2, aa = sq.split()
    pm = Image.merge('RGBA', (ImageChops.multiply(rr, aa), ImageChops.multiply(gg, aa), ImageChops.multiply(bb2, aa), aa))
    pm = pm.resize((out_px, out_px), Image.LANCZOS)
    r2, g2, b2, a2 = pm.split()

    def unpre(c):
        return ImageMath.lambda_eval(
            lambda ar: ar['convert'](ar['min'](ar['c'] * 255.0 / ar['max'](ar['a'], 1), 255), 'L'), c=c, a=a2)

    r2, g2, b2 = unpre(r2), unpre(g2), unpre(b2)
    # 4) 轻微锐化（只作用于 RGB，不动 alpha）
    rgb = Image.merge('RGB', (r2, g2, b2)).filter(ImageFilter.UnsharpMask(radius=1.1, percent=55, threshold=2))
    r2, g2, b2 = rgb.split()
    # 5) 边界 + 四角柔和渐隐
    key = (out_px, art)
    if key not in FEATHER_CACHE:
        FEATHER_CACHE[key] = feather_mask(out_px, art)
    a3 = ImageChops.multiply(a2, FEATHER_CACHE[key])
    # 6) alpha 再走一层小半径高斯模糊 → 真正的柔边过渡（RGB 不动，内部保持清晰）
    a3 = a3.filter(ImageFilter.GaussianBlur(radius=max(1.0, out_px * 0.014)))
    return Image.merge('RGBA', (r2, g2, b2, a3))


assets_path = os.path.join(HERE, 'assets.json')
assets = json.load(open(assets_path, encoding='utf-8'))

if ONLY in ('all', 'weapons'):
    weapons = {}
    seen = set()
    wtotal = 0
    for w in data['weapons']:
        if w['name'] in seen:
            continue
        seen.add(w['name'])
        p = os.path.join(META, 'weapon', w['type'], w['name'], 'icon.webp')
        if os.path.exists(p):
            ico = prep_weapon(Image.open(p).convert('RGBA'))
            u, s = webp(ico, WEAP_PX, WEAP_Q)
            weapons[w['name']] = u
            wtotal += s
    print('weapons:', len(weapons), 'KB:', round(wtotal / 1024, 1), flush=True)
    assets['weapons'] = weapons

if ONLY in ('all', 'artis'):
    artis = {}
    atotal = 0
    for st in data['sets']:
        folder = os.path.join(META, 'artifact', 'imgs', st['name'])
        arr = []
        for i in range(1, 6):
            p = os.path.join(folder, '%d.webp' % i)
            if os.path.exists(p):
                u, s = webp(Image.open(p).convert('RGBA'), ARTI_PX, ARTI_Q)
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
