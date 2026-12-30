# -*- coding: utf-8 -*-
"""
查询角色面板工具 · 打包 Windows 单文件 exe
==========================================
把 launcher.py + 成品 查询角色面板工具.html 打成一个独立 exe（无控制台窗口）：
    python build_exe.py [--out 输出目录] [--no-icon] [--keep-temp]

要求：
- Python 3.9+（当前 3.13 验证）、PyInstaller（pip install pyinstaller）
- Pillow（可选：从成品 HTML 内嵌的品牌 logo 生成 exe 图标；没有则用默认图标）
产物：
- <输出目录>/查询角色面板工具.exe（默认输出到脚本所在目录；--out 可指定，如桌面工具目录）
说明：
- exe 为无控制台窗口（--windowed）的单文件程序：双击不弹黑框，直接打开浏览器页面；
- exe 内嵌 Python 运行环境与页面，目标电脑无需安装 Python / 浏览器插件；
- 图标直接取成品 HTML 里 ASSETS.stickers.logo（与网页 favicon、面板署名同一品牌标）。
"""
import base64
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP_NAME = '查询角色面板工具'
HTML_NAME = '查询角色面板工具.html'
VERSION = (1, 2, 7, 0)

VERSION_TEMPLATE = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=%(fv)r,
    prodvers=%(fv)r,
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '080404b0',
        [
          StringStruct('CompanyName', '%(app)s'),
          StringStruct('FileDescription', '%(app)s · 本地查询服务（双击启动，自动打开页面，关闭页面后自动退出）'),
          StringStruct('FileVersion', '%(ver)s'),
          StringStruct('InternalName', '%(app)s'),
          StringStruct('OriginalFilename', '%(app)s.exe'),
          StringStruct('ProductName', '%(app)s'),
          StringStruct('ProductVersion', '%(ver)s'),
        ],
      )
    ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])]),
  ],
)
"""


def make_icon(html_path, ico_path):
    """从成品 HTML 里取出内嵌品牌 logo（PNG/WEBP data URI）生成多尺寸 ico。"""
    try:
        from PIL import Image
    except Exception:
        return False
    try:
        html = open(html_path, 'r', encoding='utf-8', errors='ignore').read()
        m = re.search(r'"logo"\s*:\s*"data:image/(?:png|webp);base64,([A-Za-z0-9+/=]+)"', html)
        if not m:
            return False
        im = Image.open(io.BytesIO(base64.b64decode(m.group(1)))).convert('RGBA')
        im.save(ico_path, format='ICO', sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
        return True
    except Exception as e:  # noqa
        sys.stdout.write('生成图标失败（将使用默认图标）：%s\n' % e)
        return False


def md5_of(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def main(argv):
    out_dir = HERE
    use_icon = True
    keep_temp = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--out' and i + 1 < len(argv):
            out_dir = os.path.abspath(argv[i + 1])
            i += 1
        elif a == '--no-icon':
            use_icon = False
        elif a == '--keep-temp':
            keep_temp = True
        i += 1

    html_path = os.path.join(HERE, HTML_NAME)
    if not os.path.isfile(html_path):
        sys.stdout.write('缺少成品页面 %s，请先执行 python build.py 生成。\n' % HTML_NAME)
        return 1
    if subprocess.call([sys.executable, '-c', 'import PyInstaller'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
        sys.stdout.write('未安装 PyInstaller，请先执行：python -m pip install pyinstaller\n')
        return 1

    work = os.path.join(HERE, 'build', 'exe')
    dist = os.path.join(HERE, 'build', 'dist')
    if os.path.isdir(work):
        shutil.rmtree(work, ignore_errors=True)
    if os.path.isdir(dist):
        shutil.rmtree(dist, ignore_errors=True)
    os.makedirs(work, exist_ok=True)

    ico = os.path.join(work, 'app.ico')
    has_icon = make_icon(html_path, ico) if use_icon else False

    fv = VERSION
    vinfo = os.path.join(work, 'version_info.txt')
    with open(vinfo, 'w', encoding='utf-8', newline='\n') as f:
        f.write(VERSION_TEMPLATE % {'fv': fv, 'app': APP_NAME, 'ver': '%d.%d.%d.%d' % fv})

    cmd = [
        sys.executable, '-m', 'PyInstaller',
        '--noconfirm', '--clean', '--onefile', '--windowed', '--noupx',
        '--name', APP_NAME,
        '--add-data', '%s%s.' % (html_path, os.pathsep),
        '--distpath', dist,
        '--workpath', work,
        '--specpath', work,
        '--version-file', vinfo,
    ]
    if has_icon:
        # 内嵌品牌图标，同时用于 exe 图标与本地服务的 /favicon.ico（应用窗口标题栏 / 任务栏图标）
        cmd += ['--add-data', '%s%s.' % (ico, os.pathsep), '--icon', ico]
    cmd += [
        '--exclude-module', 'tkinter',
        '--exclude-module', 'unittest',
        '--exclude-module', 'doctest',
        '--exclude-module', 'pydoc',
        '--exclude-module', 'setuptools',
        '--exclude-module', 'pip',
        '--exclude-module', 'lib2to3',
        os.path.join(HERE, 'launcher.py'),
    ]

    sys.stdout.write('开始打包 %s.exe …（内嵌 %.1f MB 页面，通常 1-2 分钟）\n' % (
        APP_NAME, os.path.getsize(html_path) / 1048576.0))
    sys.stdout.flush()
    r = subprocess.call(cmd, cwd=HERE)
    if r != 0:
        sys.stdout.write('PyInstaller 打包失败（退出码 %d）。\n' % r)
        return r

    src_exe = os.path.join(dist, APP_NAME + '.exe')
    if not os.path.isfile(src_exe):
        sys.stdout.write('未找到打包产物：%s\n' % src_exe)
        return 1
    os.makedirs(out_dir, exist_ok=True)
    dst_exe = os.path.join(out_dir, APP_NAME + '.exe')
    if os.path.abspath(dst_exe) != os.path.abspath(src_exe):
        shutil.copy2(src_exe, dst_exe)

    size = os.path.getsize(dst_exe)
    sys.stdout.write('\n打包完成：%s\n' % dst_exe)
    sys.stdout.write('文件大小：%.2f MB\n' % (size / 1048576.0))
    sys.stdout.write('MD5：%s\n' % md5_of(dst_exe))
    sys.stdout.write('图标：%s\n' % ('内嵌品牌 logo' if has_icon else '默认图标'))

    if not keep_temp:
        for d in (work, dist, os.path.join(HERE, 'build')):
            if d == out_dir or out_dir.startswith(d + os.sep):
                continue  # 输出目录在临时目录里时不要把它删掉
            shutil.rmtree(d, ignore_errors=True)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
