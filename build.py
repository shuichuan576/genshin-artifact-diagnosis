# -*- coding: utf-8 -*-
"""拼装单文件 HTML：模板 + data.json + rules.js + loc.json + engine.js + assets.json -> 查询角色面板工具.html
用法：python build.py [输出目录]   （缺省输出到本脚本所在目录）"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else HERE
OUT_FILE = os.path.join(OUT_DIR, '查询角色面板工具.html')

tpl = open(os.path.join(HERE, 'app.template.html'), encoding='utf-8').read()
data_txt = open(os.path.join(HERE, 'data.json'), encoding='utf-8').read().strip()
rules_txt = open(os.path.join(HERE, 'rules.js'), encoding='utf-8').read().strip()
loc_txt = open(os.path.join(HERE, 'loc.json'), encoding='utf-8').read().strip()

# 角色官方背景图资产（旧版手动区用，预生成，见 build_char_imgs.py）；缺失则不垫图
imgs_path = os.path.join(HERE, 'char_imgs.json')
char_imgs_txt = open(imgs_path, encoding='utf-8').read().strip() if os.path.exists(imgs_path) else '{}'
# html2canvas（面板一键导出长图）；缺失则导出按钮提示不可用
h2c_path = os.path.join(HERE, 'html2canvas.min.js')
h2c_txt = open(h2c_path, encoding='utf-8').read().strip() if os.path.exists(h2c_path) else ''
# miao 伤害引擎（build_engine.py 产物）；缺失则面板不显示伤害计算表
engine_path = os.path.join(HERE, 'engine.js')
engine_txt = open(engine_path, encoding='utf-8').read().strip() if os.path.exists(engine_path) else ''
# 抽卡分析（祈愿记录）样式与脚本
gacha_css = open(os.path.join(HERE, 'gacha.css'), encoding='utf-8').read()
gacha_js = open(os.path.join(HERE, 'gacha.js'), encoding='utf-8').read()
# miao 1:1 面板图像/字体资产（build_assets.py 产物）；缺失则面板无图无专用字体
assets_path = os.path.join(HERE, 'assets.json')
assets = json.load(open(assets_path, encoding='utf-8')) if os.path.exists(assets_path) else None

data_js = 'var DATA = ' + data_txt + ';\nvar LOC = ' + loc_txt + ';\nvar usefulAttr = DATA.weights;\nvar CHAR_IMGS = ' + char_imgs_txt + ';'
assets_js = ('var ASSETS = ' + json.dumps(assets, ensure_ascii=False, separators=(',', ':')) + ';') if assets else ''

# 防止脚本闭合
for name, js in (('DATA', data_js), ('RULES', rules_txt), ('H2C', h2c_txt), ('ENGINE', engine_txt), ('ASSETS', assets_js), ('GACHA', gacha_js)):
    if '</script' in js.lower():
        raise SystemExit('%s contains </script' % name)

h2c_tag = '<script>' + h2c_txt + '</script>' if h2c_txt else ''
engine_tag = '<script>' + engine_txt + '</script>' if engine_txt else ''
assets_tag = '<script>' + assets_js + '</script>' if assets_js else ''

html = (tpl.replace('/*__DATA_JS__*/', data_js)
           .replace('/*__RULES_JS__*/', rules_txt)
           .replace('<!--__ENGINE_JS__-->', engine_tag)
           .replace('<!--__ASSETS_JS__-->', assets_tag)
           .replace('<!--__H2C_JS__-->', h2c_tag)
           .replace('/*__GACHA_CSS__*/', gacha_css)
           .replace('<!--__GACHA_JS__-->', '<script>' + gacha_js + '</script>'))

# CSS 内嵌字体 / UI 图占位符（assets.json 提供 data URI）
fonts = (assets or {}).get('fonts') or {}
ui = (assets or {}).get('ui') or {}
css_map = {
    '__FONT_TITLE__': fonts.get('title', ''),
    '__FONT_BODY__': fonts.get('body', ''),
    '__FONT_BODY_M__': fonts.get('bodyM', ''),
    '__FONT_BODY_B__': fonts.get('bodyB', ''),
    '__FONT_NUM__': fonts.get('num', ''),
    '__UI_CROWN__': ui.get('crown', ''),
    '__UI_ICON__': ui.get('icon', ''),
    '__UI_CARDBG__': ui.get('cardBg', ''),
    '__UI_GOLDFRAME__': ui.get('goldFrame', ''),
    '__UI_ARTIPLATE__': ui.get('artiPlate', ''),
    '__UI_WEAPONAURA__': ui.get('weapAura', ''),
    '__UI_WEAPONAURA_P__': ui.get('weapAuraP', ''),
    '__UI_WEAPCARD__': ui.get('weapCard', ''),
    '__UI_WEAPCARD_P__': ui.get('weapCardP', ''),
    '__UI_UP0__': ui.get('up0', ''),
    '__UI_UP1__': ui.get('up1', ''),
    '__UI_UP2__': ui.get('up2', ''),
}
for ph, val in css_map.items():
    html = html.replace(ph, val)
left = re.findall(r'__(?:FONT|UI)_[A-Z0-9]+__', html)
if left:
    raise SystemExit('unresolved placeholders: %s' % sorted(set(left)))

os.makedirs(OUT_DIR, exist_ok=True)
tmp = OUT_FILE + '.tmp'
open(tmp, 'w', encoding='utf-8').write(html)
os.replace(tmp, OUT_FILE)
print('built', OUT_FILE, len(html), 'chars', '| assets:', bool(assets), '| engine:', bool(engine_txt))