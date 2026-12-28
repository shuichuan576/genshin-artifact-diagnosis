# -*- coding: utf-8 -*-
"""预生成角色立绘图资产 char_imgs.json（角色名 -> 压缩 webp data URL）。
图片来源：miao-plugin resources/meta-gs/character/<名>/imgs/（官方图）。
优先 gacha 全身立绘（竖版）；资产 baked 面板同款渐变底 + 底部渐隐，
页面以 cover 铺满整张卡片背景、底部自然过渡到渐变，角色清晰可辨。
兜底链 gacha->card->splash->face->side->banner，保证全部角色都有图。
一次性生成后作为数据资产提交，build.py 直接内嵌；extract.py 不依赖本脚本。
用法：MIAO_REPO=<miao仓库> python build_char_imgs.py
"""
import os, io, json, base64, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
CHAR = os.path.join(REPO, 'resources', 'meta-gs', 'character')
MAXW = 640      # 宽度上限（gacha 立绘原生 320 宽，不放大）
QUALITY = 45    # webp 质量（背景全不透明展示，45 保证清晰度）
# 透明区合成到与面板卡一致的竖向渐变底（.mp 背景 160deg 近似），消除矩形色带
GRAD = [(0.0, (10, 22, 38)), (0.45, (14, 34, 54)), (1.0, (18, 48, 73))]
CHAIN = ['gacha', 'card', 'splash', 'face', 'side', 'banner']

from PIL import Image, ImageChops

_fade_cache = {}

data = json.load(open(os.path.join(HERE, 'data.json'), encoding='utf-8'))
names = sorted({c['name'] for c in data['chars']})

def folder_of(nm):
    return '旅行者' if nm in ('旅行者', '空', '荧') else nm

out = {}
stats = {}
for nm in names:
    folder = folder_of(nm)
    imgs = os.path.join(CHAR, folder, 'imgs')
    pick = None
    for k in CHAIN:
        p = os.path.join(imgs, k + '.webp')
        if os.path.exists(p):
            pick = (k, p)
            break
    if not pick:
        raise SystemExit('角色 %s 无任何可用图片' % nm)
    kind, path = pick
    im = Image.open(path).convert('RGBA')
    w, h = im.size
    if w > MAXW:
        im = im.resize((MAXW, max(1, round(h * MAXW / w))), Image.LANCZOS)
    # 透明区合成到面板同款渐变底再转 RGB：角色本体颜色不变，体积比 RGBA 小一半以上
    # 并 baked 底部渐隐（t<0.32 全显，0.32~0.56 渐隐到 0）：cover 铺满整卡时底部自然过渡到渐变
    flat = Image.new('RGB', im.size)
    px = flat.load()
    w2, h2 = flat.size
    for y in range(h2):
        t = y / max(1, h2 - 1)
        for i in range(len(GRAD) - 1):
            t0, c0 = GRAD[i]
            t1, c1 = GRAD[i + 1]
            if t <= t1 or i == len(GRAD) - 2:
                k = min(1.0, max(0.0, (t - t0) / (t1 - t0)))
                col = tuple(round(c0[j] + (c1[j] - c0[j]) * k) for j in range(3))
                break
        for x in range(w2):
            px[x, y] = col
    key = (w2, h2)
    if key not in _fade_cache:
        g = Image.linear_gradient('L').resize((1, h2), Image.LANCZOS)
        g = g.point(lambda v: 255 if v / 255.0 < 0.32 else (0 if v / 255.0 >= 0.56 else round(255 * (0.56 - v / 255.0) / 0.24)))
        _fade_cache[key] = g.resize((w2, h2))
    mask = ImageChops.multiply(im.split()[3], _fade_cache[key])
    flat.paste(im, mask=mask)
    buf = io.BytesIO()
    flat.save(buf, format='WEBP', quality=QUALITY, method=6)
    b = buf.getvalue()
    out[nm] = 'data:image/webp;base64,' + base64.b64encode(b).decode('ascii')
    stats[nm] = (kind, len(b))

assert len(out) == len(names), '覆盖不全'
json.dump(out, open(os.path.join(HERE, 'char_imgs.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
total = sum(v[1] for v in stats.values())
kinds = {}
for k, _ in stats.values():
    kinds[k] = kinds.get(k, 0) + 1
print('roles:', len(out), '| total KB:', round(total / 1024, 1), '| avg KB:', round(total / len(out) / 1024, 1))
print('kinds:', kinds)
print('max:', max(stats.items(), key=lambda x: x[1][1]))
print('奇偶 fallback:', {k: stats[k] for k in stats if '奇偶' in k})