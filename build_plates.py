# -*- coding: utf-8 -*-
"""生成 V7 视觉底板 PNG，写入 assets.json 的 ui：
   - artiPlate   : 圣遗物图标玻璃底板（暖金渐变 + 中心柔光 + 玻璃高光 + 金边 + 外发光，含透明留边）
   - weapAura    : 武器 5★ 金色氛围光环（柔光 + 细环 + 弧光刻度 + 星点）
   - weapAuraP   : 武器 4★ 紫色氛围光环
   整张 PNG 直接作为 CSS 背景，浏览器与 html2canvas 导出长图渲染完全一致。
用法：python build_plates.py
"""
import base64, io, json, math, os
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))


def lerp_stops(stops, t):
    t = max(0.0, min(1.0, t))
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        if t <= p1:
            k = 0 if p1 == p0 else (t - p0) / (p1 - p0)
            return tuple(int(c0[j] + (c1[j] - c0[j]) * k) for j in range(4))
    return stops[-1][1]


def rr_mask(size, box, radius):
    m = Image.new('L', (size, size), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle(box, radius=radius, fill=255)
    return m


def make_arti_plate(out=384, accent=(255, 206, 132)):
    n = out
    pad = 22
    x0 = y0 = pad
    x1 = y1 = n - 1 - pad
    r = int((x1 - x0) * 0.255)
    span = (x1 - x0) + (y1 - y0)

    # 1) 外发光（两层模糊）
    glow = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([x0, y0, x1, y1], radius=r, fill=accent + (95,))
    canvas = Image.alpha_composite(Image.new('RGBA', (n, n), (0, 0, 0, 0)), glow.filter(ImageFilter.GaussianBlur(13)))
    canvas = Image.alpha_composite(canvas, glow.filter(ImageFilter.GaussianBlur(6)))

    # 2) 底板填充：斜向暖金 → 深墨紫，叠加中心柔光 + 左上高光 + 底部压暗
    fill = Image.new('RGBA', (n, n))
    px = fill.load()
    stops = [
        (0.00, (150, 106, 52, 255)),
        (0.22, (94, 65, 38, 255)),
        (0.50, (46, 33, 38, 255)),
        (0.78, (22, 18, 30, 255)),
        (1.00, (10, 9, 20, 255)),
    ]
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    rad = (x1 - x0) * 0.52
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            c = list(lerp_stops(stops, ((x - x0) + (y - y0)) / span))
            # 中心柔光（艺术本体背后）
            d = math.hypot(x - cx, y - cy * 1.02) / rad
            g = max(0.0, 1.0 - d) ** 2.0
            c[0] = min(255, int(c[0] + accent[0] * 0.50 * g))
            c[1] = min(255, int(c[1] + accent[1] * 0.50 * g))
            c[2] = min(255, int(c[2] + accent[2] * 0.50 * g))
            # 左上玻璃高光
            t = ((x - x0) + (y - y0)) / (span * 0.55)
            hg = max(0.0, 1.0 - t) ** 1.7
            c[0] = min(255, int(c[0] + 255 * 0.40 * hg))
            c[1] = min(255, int(c[1] + 248 * 0.40 * hg))
            c[2] = min(255, int(c[2] + 235 * 0.40 * hg))
            # 底部内阴影
            bt = (y - (y0 + (y1 - y0) * 0.62)) / ((y1 - y0) * 0.38)
            if bt > 0:
                f = min(1.0, bt) ** 1.4
                c[0] = int(c[0] * (1 - 0.52 * f))
                c[1] = int(c[1] * (1 - 0.52 * f))
                c[2] = int(c[2] * (1 - 0.52 * f))
            px[x, y] = (c[0], c[1], c[2], 255)
    canvas.paste(fill, (0, 0), rr_mask(n, [x0, y0, x1, y1], r))

    # 3) 顶部玻璃反光边（仅上半部可见）
    hi = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    ImageDraw.Draw(hi).rounded_rectangle([x0 + 5, y0 + 5, x1 - 5, y1 - 5], radius=r - 4, outline=(255, 250, 238, 120), width=3)
    hm = Image.new('L', (n, n), 0)
    hp = hm.load()
    for y in range(n):
        k = 1.0 - max(0.0, (y - y0) / ((y1 - y0) * 0.50))
        a = int(255 * max(0.0, min(1.0, k)) ** 1.3)
        for x in range(n):
            hp[x, y] = a
    hi.putalpha(Image.composite(hi.getchannel('A'), Image.new('L', (n, n), 0), hm))
    canvas = Image.alpha_composite(canvas, hi)

    # 4) 金边（斜向渐变），宽度 5px
    gold = Image.new('RGBA', (n, n))
    gp = gold.load()
    gstops = [
        (0.00, (255, 244, 214, 255)),
        (0.22, (236, 196, 122, 255)),
        (0.46, (150, 106, 48, 255)),
        (0.66, (206, 158, 74, 255)),
        (0.86, (255, 228, 168, 255)),
        (1.00, (255, 244, 212, 255)),
    ]
    for y in range(n):
        for x in range(n):
            gp[x, y] = lerp_stops(gstops, (x + y) / (2.0 * (n - 1)))
    outer = rr_mask(n, [x0, y0, x1, y1], r)
    inner = rr_mask(n, [x0 + 5, y0 + 5, x1 - 5, y1 - 5], max(1, r - 5))
    rim = Image.new('L', (n, n), 0)
    rim.paste(outer, (0, 0))
    rim = Image.composite(rim, Image.new('L', (n, n), 0), outer)
    # rim = outer - inner
    rim_px = rim.load(); in_px = inner.load()
    for y in range(n):
        for x in range(n):
            rim_px[x, y] = max(0, rim_px[x, y] - in_px[x, y])
    canvas.paste(gold, (0, 0), rim)

    # 5) 星点
    d = ImageDraw.Draw(canvas)

    def star(x, y, s, a):
        d.polygon([(x, y - s), (x + s * 0.26, y - s * 0.26), (x + s, y), (x + s * 0.26, y + s * 0.26),
                   (x, y + s), (x - s * 0.26, y + s * 0.26), (x - s, y), (x - s * 0.26, y - s * 0.26)],
                  fill=(255, 250, 236, a))
    star(x0 + (x1 - x0) * 0.82, y0 + (y1 - y0) * 0.18, 9, 175)
    star(x0 + (x1 - x0) * 0.16, y0 + (y1 - y0) * 0.80, 7, 130)
    star(x0 + (x1 - x0) * 0.87, y0 + (y1 - y0) * 0.74, 5, 110)

    return canvas.resize((out, out), Image.LANCZOS)


def make_weapon_aura(out=480, accent=(255, 206, 128)):
    ss = 2
    n = out * ss
    cx = cy = n / 2.0

    # 1) 柔光底（在低分辨率算好再放大，平滑）
    small = out
    grad = Image.new('RGBA', (small, small))
    gp = grad.load()
    sc = small / 2.0
    for y in range(small):
        for x in range(small):
            r = math.hypot(x - sc, y - sc) / sc
            a1 = max(0.0, 1.0 - r) ** 2.3 * 142
            a2 = max(0.0, 1.0 - r) ** 4.2 * 72
            a = min(255, int(a1 + a2))
            if a <= 0:
                gp[x, y] = (0, 0, 0, 0)
            else:
                gp[x, y] = (accent[0], accent[1], accent[2], a)
    grad = grad.resize((n, n), Image.BICUBIC)
    canvas = Image.alpha_composite(Image.new('RGBA', (n, n), (0, 0, 0, 0)), grad)

    # 2) 底部承托光斑
    base = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    bd = ImageDraw.Draw(base)
    by = cy + n * 0.305
    bd.ellipse([cx - n * 0.215, by - n * 0.022, cx + n * 0.215, by + n * 0.022], fill=accent + (120,))
    base = base.filter(ImageFilter.GaussianBlur(n * 0.014))
    canvas = Image.alpha_composite(canvas, base)

    # 3) 细环 + 弧光 + 刻度
    lay = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r1 = n * 0.372
    r2 = n * 0.445
    for rr, w, a in ((r1, 2.6 * ss, 138), (r2, 1.6 * ss, 72)):
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=accent + (a,), width=max(1, int(w)))
    # 两段高亮弧（右上 / 左下）
    for a0, a1 in ((-74, -12), (106, 168)):
        d.arc([cx - r1, cy - r1, cx + r1, cy + r1], a0, a1, fill=accent + (240,), width=max(1, int(3.6 * ss)))
    # 外环短弧（左上 / 右下）
    for a0, a1 in ((198, 232), (18, 52)):
        d.arc([cx - r2, cy - r2, cx + r2, cy + r2], a0, a1, fill=accent + (140,), width=max(1, int(2.0 * ss)))
    # 四角刻度菱形
    for ang in (45, 135, 225, 315):
        ar = math.radians(ang)
        px_, py_ = cx + math.cos(ar) * r2, cy + math.sin(ar) * r2
        s = 5.0 * ss
        d.polygon([(px_, py_ - s), (px_ + s * 0.7, py_), (px_, py_ + s), (px_ - s * 0.7, py_)], fill=accent + (190,))
    canvas = Image.alpha_composite(canvas, lay)

    # 4) 星点
    stars = [(0.74, 0.20, 8, 200), (0.22, 0.70, 6, 150), (0.83, 0.64, 5, 140), (0.30, 0.28, 4, 120), (0.63, 0.84, 4, 110)]
    sp = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sp)
    for fx, fy, s, a in stars:
        x, y, s2 = fx * n, fy * n, s * ss
        sd.polygon([(x, y - s2), (x + s2 * 0.24, y - s2 * 0.24), (x + s2, y), (x + s2 * 0.24, y + s2 * 0.24),
                    (x, y + s2), (x - s2 * 0.24, y + s2 * 0.24), (x - s2, y), (x - s2 * 0.24, y - s2 * 0.24)],
                   fill=(255, 250, 238, a))
    canvas = Image.alpha_composite(canvas, sp)

    return canvas.resize((out, out), Image.LANCZOS)


def make_weapon_card(out_w=1660, out_h=442, four=False):
    """武器卡背景底图（替代 CSS 线性渐变：html2canvas 会把多段半透明渐变按元素框重绘出方块）。
    100deg 方向、4 段半透明色带，预乘 alpha 插值，带 alpha 通道，与网页渐变视觉一致。"""
    stops = ([(0.0, (40, 35, 68, 0.78)), (0.30, (18, 22, 40, 0.93)), (0.58, (12, 19, 35, 0.96)), (1.0, (9, 14, 27, 0.98))]
             if four else
             [(0.0, (46, 38, 28, 0.78)), (0.30, (18, 23, 38, 0.93)), (0.58, (12, 19, 35, 0.96)), (1.0, (9, 14, 27, 0.98))])
    N = 1024
    lut = []
    for i in range(N):
        t = i / (N - 1)
        prev = stops[0]
        for cur in stops[1:]:
            if t <= cur[0]:
                f = (t - prev[0]) / (cur[0] - prev[0])
                r0, g0, b0, a0 = prev[1]
                r1, g1, b1, a1 = cur[1]
                w0, w1 = 1 - f, f
                a = a0 * w0 + a1 * w1
                r = (r0 * a0 * w0 + r1 * a1 * w1) / a
                g = (g0 * a0 * w0 + g1 * a1 * w1) / a
                b = (b0 * a0 * w0 + b1 * a1 * w1) / a
                lut.append((int(round(r)), int(round(g)), int(round(b)), int(round(a * 255))))
                break
            prev = cur
        else:
            r, g, b, a = stops[-1][1]
            lut.append((r, g, b, int(round(a * 255))))
    ang = math.radians(100.0)
    ux, uy = math.sin(ang), -math.cos(ang)
    denom = out_w * ux + out_h * uy
    im = Image.new('RGBA', (out_w, out_h))
    px = im.load()
    for y in range(out_h):
        base = y * uy
        for x in range(out_w):
            t = (x * ux + base) / denom
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
            px[x, y] = lut[int(t * (N - 1))]
    return im


def png_b64(im):
    buf = io.BytesIO()
    im.save(buf, format='PNG', optimize=True)
    raw = buf.getvalue()
    return 'data:image/png;base64,' + base64.b64encode(raw).decode('ascii'), len(raw)


def main():
    p = os.path.join(HERE, 'assets.json')
    assets = json.load(open(p, encoding='utf-8'))
    ui = assets.setdefault('ui', {})
    for key, im in (('artiPlate', make_arti_plate()),
                    ('weapAura', make_weapon_aura(accent=(255, 206, 128))),
                    ('weapAuraP', make_weapon_aura(accent=(192, 164, 255))),
                    ('weapCard', make_weapon_card(four=False)),
                    ('weapCardP', make_weapon_card(four=True))):
        uri, sz = png_b64(im)
        ui[key] = uri
        print(key, 'PNG KB:', round(sz / 1024, 1), flush=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(assets, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, p)
    print('assets.json MB:', round(os.path.getsize(p) / 1048576, 2))


if __name__ == '__main__':
    main()
