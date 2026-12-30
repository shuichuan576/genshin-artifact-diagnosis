# -*- coding: utf-8 -*-
"""为 assets.json 的每个角色 splash 生成一张 2:1 柔和模糊底图 chars[name].bg。

前景仍是完整清晰、不裁切的 splash；底图把同一张图拉伸后强模糊并提亮，
只保留角色的色彩氛围，填掉横幅两侧的空白，且与前景轮廓对齐、无重影。
html2canvas 只渲染普通 <img>，网页与导出长图表现一致。

用法：python build_banner.py [assets.json 路径]
"""
import os, io, sys, json, base64
from PIL import Image, ImageFilter, ImageChops


def b64(buf, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(buf).decode('ascii')


def make_bg(splash_im, size=(480, 240), blur=22):
    """splash RGBA -> 2:1 柔和色彩底图 WebP。"""
    im = splash_im.convert('RGBA').resize(size, Image.LANCZOS)
    # 透明区用浅灰白合成，避免模糊后发黑
    base = Image.new('RGBA', size, (238, 240, 246, 255))
    base.alpha_composite(im)
    rgb = base.convert('RGB').filter(ImageFilter.GaussianBlur(blur))
    # 与白色轻混，保证底图是氛围而不抢前景
    rgb = Image.blend(rgb, Image.new('RGB', size, (255, 255, 255)), 0.24)
    buf = io.BytesIO()
    rgb.save(buf, format='WEBP', quality=62, method=4)
    return b64(buf.getvalue(), 'image/webp'), len(buf.getvalue())


def patch_assets(path):
    assets = json.load(open(path, encoding='utf-8'))
    chars = assets.get('chars') or {}
    total = 0
    miss = 0
    for nm, entry in chars.items():
        sp = entry.get('splash')
        if not sp or not sp.startswith('data:'):
            miss += 1
            continue
        im = Image.open(io.BytesIO(base64.b64decode(sp.split(',', 1)[1])))
        u, s = make_bg(im)
        entry['bg'] = u
        total += s
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(assets, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path)
    print('banner bg:', len(chars) - miss, '/', len(chars), 'KB:', round(total / 1024, 1),
          '| assets.json MB:', round(os.path.getsize(path) / 1048576, 2))


if __name__ == '__main__':
    patch_assets(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets.json'))
