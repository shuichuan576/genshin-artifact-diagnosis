# -*- coding: utf-8 -*-
"""拼装单文件 HTML：模板 + data.json + rules.js + loc.json -> 圣遗物诊断台.html
用法：python build.py [输出目录]   （缺省输出到本脚本所在目录）"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else HERE
OUT_FILE = os.path.join(OUT_DIR, '圣遗物诊断台.html')

tpl = open(os.path.join(HERE, 'app.template.html'), encoding='utf-8').read()
data_txt = open(os.path.join(HERE, 'data.json'), encoding='utf-8').read().strip()
rules_txt = open(os.path.join(HERE, 'rules.js'), encoding='utf-8').read().strip()
loc_txt = open(os.path.join(HERE, 'loc.json'), encoding='utf-8').read().strip()

# 角色官方背景图资产（预生成，见 build_char_imgs.py）；缺失则不垫图
imgs_path = os.path.join(HERE, 'char_imgs.json')
char_imgs_txt = open(imgs_path, encoding='utf-8').read().strip() if os.path.exists(imgs_path) else '{}'
# html2canvas（面板一键导出长图）；缺失则导出按钮提示不可用
h2c_path = os.path.join(HERE, 'html2canvas.min.js')
h2c_txt = open(h2c_path, encoding='utf-8').read().strip() if os.path.exists(h2c_path) else ''

data_js = 'var DATA = ' + data_txt + ';\nvar LOC = ' + loc_txt + ';\nvar usefulAttr = DATA.weights;\nvar CHAR_IMGS = ' + char_imgs_txt + ';'
# 防止脚本闭合
for name, js in (('DATA', data_js), ('RULES', rules_txt), ('H2C', h2c_txt)):
    if '</script' in js.lower():
        raise SystemExit('%s contains </script' % name)

h2c_tag = '<script>' + h2c_txt + '</script>' if h2c_txt else ''
html = (tpl.replace('/*__DATA_JS__*/', data_js)
           .replace('/*__RULES_JS__*/', rules_txt)
           .replace('<!--__H2C_JS__-->', h2c_tag))
os.makedirs(OUT_DIR, exist_ok=True)
tmp = OUT_FILE + '.tmp'
open(tmp, 'w', encoding='utf-8').write(html)
os.replace(tmp, OUT_FILE)
print('built', OUT_FILE, len(html), 'chars')
