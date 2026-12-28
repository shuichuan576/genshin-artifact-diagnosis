# -*- coding: utf-8 -*-
"""预生成角色名片图资产 char_imgs.json（角色名 -> 压缩 webp data URL）。
图片来源：miao-plugin resources/meta-gs/character/<名>/imgs/（官方图）。
兜底链 card->splash->gacha->face->side->banner，保证全部角色都有图。
一次性生成后作为数据资产提交，build.py 直接内嵌；extract.py 不依赖本脚本。
用法：MIAO_REPO=<miao仓库> python build_char_imgs.py
"""
import os, io, json, base64, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
CHAR = os.path.join(REPO, 'resources', 'meta-gs', 'character')
MAXW = 640      # 背景显示宽度上限（半透明垫底，640 足够）
QUALITY = 50    # webp 质量
CHAIN = ['card', 'splash', 'gacha', 'face', 'side', 'banner']

from PIL import Image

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
    buf = io.BytesIO()
    im.save(buf, format='WEBP', quality=QUALITY, method=6)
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