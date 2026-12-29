# -*- coding: utf-8 -*-
"""只重建 assets.json 的 weapons / artis 图标（高分辨率重编码，不重抓角色图/字体）：
   源图来自 miao-plugin 资源目录（MIAO_REPO 环境变量或 ../miao-plugin）
   武器保留到 256px、圣遗物保留到 256px（源图多大就多大，不做放大），webp 质量 84
用法：MIAO_REPO=<miao仓库> python build_icons.py
"""
import os, io, json, base64
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('MIAO_REPO') or os.path.join(HERE, 'miao-plugin')
META = os.path.join(REPO, 'resources', 'meta-gs')

WEAP_PX, WEAP_Q = 256, 84
ARTI_PX, ARTI_Q = 256, 84

data = json.load(open(os.path.join(HERE, 'data.json'), encoding='utf-8'))


def b64(buf, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(buf).decode('ascii')


def webp(im, px, q):
    w, h = im.size
    if px and w > px:
        im = im.resize((px, max(1, round(h * px / w))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format='WEBP', quality=q, method=6)
    return b64(buf.getvalue(), 'image/webp'), len(buf.getvalue())


assets_path = os.path.join(HERE, 'assets.json')
assets = json.load(open(assets_path, encoding='utf-8'))

weapons = {}
seen = set()
wtotal = 0
for w in data['weapons']:
    if w['name'] in seen:
        continue
    seen.add(w['name'])
    p = os.path.join(META, 'weapon', w['type'], w['name'], 'icon.webp')
    if os.path.exists(p):
        u, s = webp(Image.open(p).convert('RGBA'), WEAP_PX, WEAP_Q)
        weapons[w['name']] = u
        wtotal += s
print('weapons:', len(weapons), 'KB:', round(wtotal / 1024, 1), flush=True)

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

assets['weapons'] = weapons
assets['artis'] = artis
tmp = assets_path + '.tmp'
with open(tmp, 'w', encoding='utf-8') as f:
    json.dump(assets, f, ensure_ascii=False, separators=(',', ':'))
os.replace(tmp, assets_path)
print('assets.json updated, MB:', round(os.path.getsize(assets_path) / 1048576, 2))
