# -*- coding: utf-8 -*-
"""生成金色展示框（武器 / 圣遗物图标底座）PNG，写入 assets.json 的 ui.goldFrame。
   框体含：金渐变边框 + 深蓝玻璃内胆 + 顶部暖光 + 高光，整张图直接作为 .ico / .wico 背景，
   浏览器与 html2canvas 导出长图渲染一致（不依赖 CSS 渐变 / border-radius / inset 阴影）。
   用法：python build_frame.py
"""
import base64, io, json, os
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
N = 576          # 绘制分辨率
OUT = 288        # 输出分辨率（2x）


def lerp_stops(stops, t):
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]; p1, c1 = stops[i + 1]
        if t <= p1:
            k = 0 if p1 == p0 else (t - p0) / (p1 - p0)
            k = max(0.0, min(1.0, k))
            return tuple(int(c0[j] + (c1[j] - c0[j]) * k) for j in range(4))
    return stops[-1][1]


def diagonal_gradient(n, stops):
    img = Image.new('RGBA', (n, n))
    px = img.load()
    denom = 2.0 * (n - 1)
    for y in range(n):
        for x in range(n):
            px[x, y] = lerp_stops(stops, (x + y) / denom)
    return img


def vertical_gradient(w, h, stops):
    img = Image.new('RGBA', (w, h))
    px = img.load()
    for y in range(h):
        col = lerp_stops(stops, y / max(1, h - 1))
        for x in range(w):
            px[x, y] = col
    return img


def rounded_mask(size, radius):
    m = Image.new('L', (size, size), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return m


def make_frame():
    n = N
    R = int(n * 0.30)
    inset = int(n * 0.036)
    ir = max(2, int(R - inset * 0.75))

    canvas = Image.new('RGBA', (n, n), (0, 0, 0, 0))

    # 外圈金渐变
    gold = diagonal_gradient(n, [
        (0.00, (255, 240, 200, 255)),
        (0.20, (232, 188, 108, 255)),
        (0.44, (134, 96, 40, 255)),
        (0.62, (201, 151, 63, 255)),
        (0.84, (255, 226, 166, 255)),
        (1.00, (255, 243, 210, 255)),
    ])
    mask_outer = rounded_mask(n, R)
    canvas.paste(gold, (0, 0), mask_outer)

    # 内胆：深蓝玻璃 + 顶部暖光
    inner = n - inset * 2
    panel = vertical_gradient(inner, inner, [
        (0.00, (34, 42, 66, 255)),
        (0.42, (19, 25, 45, 255)),
        (1.00, (9, 14, 26, 255)),
    ])
    glow = Image.new('RGBA', (inner, inner), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([int(inner * 0.10), -int(inner * 0.20), int(inner * 0.90), int(inner * 0.62)], fill=(250, 214, 144, 86))
    glow = glow.filter(ImageFilter.GaussianBlur(int(inner * 0.10)))
    panel = Image.alpha_composite(panel, glow)

    # 顶部高光（玻璃反光）
    gloss = Image.new('RGBA', (inner, inner), (0, 0, 0, 0))
    gp = gloss.load()
    gh = int(inner * 0.46)
    for y in range(gh):
        a = int(64 * (1 - y / gh) ** 1.6)
        for x in range(inner):
            gp[x, y] = (255, 255, 255, a)
    panel = Image.alpha_composite(panel, gloss)

    mask_inner = rounded_mask(inner, ir)
    canvas.paste(panel, (inset, inset), mask_inner)

    # 内胆描边（亮边 + 暗边）
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([inset, inset, n - 1 - inset, n - 1 - inset], radius=ir, outline=(255, 240, 210, 70), width=2)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=R, outline=(30, 18, 4, 120), width=2)

    out = canvas.resize((OUT, OUT), Image.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def main():
    raw = make_frame()
    p = os.path.join(HERE, 'assets.json')
    assets = json.load(open(p, encoding='utf-8'))
    assets.setdefault('ui', {})['goldFrame'] = 'data:image/png;base64,' + base64.b64encode(raw).decode('ascii')
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(assets, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, p)
    print('goldFrame PNG KB:', round(len(raw) / 1024, 1), '| assets.json MB:', round(os.path.getsize(p) / 1048576, 2))

if __name__ == '__main__':
    main()
