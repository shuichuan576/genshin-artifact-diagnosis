# -*- coding: utf-8 -*-
"""只重建 assets.json 的 fonts 字段（不重新抓取图片）：
   body  = Noto Sans SC 变量字体（中文正文/标题，wght 100-900）
   num   = Rajdhani SemiBold(600)（数字与英文小标）
   title = Rajdhani Bold(700)（数字与英文强调）
用法：python build_fonts.py
"""
import io, json, os, re, string, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, 'fonts_dl')
FONT_BODY = os.path.join(FONT_DIR, 'NotoSansSC-VF.ttf')
FONT_NUM = os.path.join(FONT_DIR, 'Rajdhani-SemiBold.ttf')
FONT_TITLE = os.path.join(FONT_DIR, 'Rajdhani-Bold.ttf')

from fontTools.ttLib import TTFont
from fontTools import subset


def subset_font(path, text, flavor='woff2', variations=None):
    font = TTFont(path)
    if variations:
        from fontTools.varLib.instancer import instantiateVariableFont
        instantiateVariableFont(font, variations, inplace=True)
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


def b64(raw, mime):
    import base64
    return 'data:' + mime + ';base64,' + base64.b64encode(raw).decode('ascii')


assets_path = os.path.join(HERE, 'assets.json')
assets = json.load(open(assets_path, encoding='utf-8'))
fonts = assets.get('fonts') or {}

# 中文字符集：模板（页面全部文案）+ loc.json + data.json 的全部非 ASCII 字符，加 ASCII 可见字符与常用符号
chars = set()
for fn in ('app.template.html', 'loc.json', 'data.json'):
    txt = open(os.path.join(HERE, fn), encoding='utf-8').read()
    for ch in txt:
        o = ord(ch)
        if 0x7f < o < 0x10000:
            chars.add(ch)
ascii_txt = ''.join(chr(c) for c in range(0x20, 0x7f))
sym = '·×→←↑↓▲▼●○★☆…—–「」『』、。，；：？！（）【】《》“”‘’±％'
body_text = ''.join(sorted(set(''.join(chars) + ascii_txt + sym)))
print('cn charset:', len(body_text), flush=True)
raw = subset_font(FONT_BODY, body_text)
fonts['body'] = b64(raw, 'font/woff2')
print('body (Noto Sans SC VF) subset KB:', round(len(raw) / 1024, 1), flush=True)

num_text = ''.join(sorted(set(string.ascii_letters + string.digits + string.punctuation + ' ·×→←↑↓▲▼★%')))
raw = subset_font(FONT_NUM, num_text)
fonts['num'] = b64(raw, 'font/woff2')
print('num (Rajdhani SemiBold) subset KB:', round(len(raw) / 1024, 1), flush=True)

raw = subset_font(FONT_TITLE, num_text)
fonts['title'] = b64(raw, 'font/woff2')
print('title (Rajdhani Bold) subset KB:', round(len(raw) / 1024, 1), flush=True)

assets['fonts'] = fonts
tmp = assets_path + '.tmp'
with open(tmp, 'w', encoding='utf-8') as f:
    json.dump(assets, f, ensure_ascii=False, separators=(',', ':'))
os.replace(tmp, assets_path)
print('assets.json updated, MB:', round(os.path.getsize(assets_path) / 1048576, 2))
