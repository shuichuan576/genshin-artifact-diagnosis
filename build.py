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

data_js = 'var DATA = ' + data_txt + ';\nvar LOC = ' + loc_txt + ';\nvar usefulAttr = DATA.weights;'
# 防止脚本闭合
for name, js in (('DATA', data_js), ('RULES', rules_txt)):
    if '</script' in js.lower():
        raise SystemExit('%s contains </script' % name)

html = tpl.replace('/*__DATA_JS__*/', data_js).replace('/*__RULES_JS__*/', rules_txt)
os.makedirs(OUT_DIR, exist_ok=True)
tmp = OUT_FILE + '.tmp'
open(tmp, 'w', encoding='utf-8').write(html)
os.replace(tmp, OUT_FILE)
print('built', OUT_FILE, len(html), 'chars')
