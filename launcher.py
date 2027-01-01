# -*- coding: utf-8 -*-
"""
查询角色面板工具 · 单文件 exe 启动器（无控制台 + 独立应用窗口）
================================================================
由 build_exe.py 用 PyInstaller 打包为 查询角色面板工具.exe（--windowed，不弹黑框）：
- 内嵌成品 查询角色面板工具.html 与 Python 运行环境，目标机器无需安装 Python；
- 启动后在 127.0.0.1:8765 起一个本地服务（端口被占用则顺延 8766-8770）；
- 用 Edge / Chrome 的「应用窗口」模式（--app）打开页面：独立的桌面窗口，没有标签页、地址栏和工具栏，
  只有标题栏（查询角色面板工具）和窗口本身，任务栏是独立窗口；使用系统默认的 Edge / Chrome 配置，
  和浏览器里打开的是同一份本地数据（已保存的 UID、历史快照直接可见）；
- 关闭工具窗口（或关闭浏览器）后，本地服务约 5 秒后自动退出、不留进程（刷新、多开标签不误退）；
  页面由本服务托管时在 </body> 前注入约 0.8 KB 的在场心跳脚本（不改磁盘上的 HTML 文件）；
- 机器上没有 Edge / Chrome 时回退到默认浏览器打开页面（同样自动退出）；
- 若本工具已在运行（检测到同一套本地服务），直接把新的应用窗口指向已运行的页面，不重复起服务；
- /api/enka?uid= 转发 Enka.Network 请求，规避跨域限制；
- /__save 接收导出长图 PNG / 配装 JSON，直接写到 D 盘「查询角色面板工具\\面板图片」，
  不再走 Edge/Chrome 默认的 C 盘下载目录（可用环境变量 TOOL_EXPORT_DIR 自定义）。
- 背包自动读取（仅本机回环地址可访问）：/__bag_find 在桌面 / 下载 / 文档 / 工具目录里找 yas、天目等扫描器
  导出的 GOOD JSON 和扫描器程序；/__bag_file 读取指定的导出文件（仅限搜索目录内、能识别为圣遗物 JSON 的文件）；
  /__bag_launch 启动本机的 yas / 天目扫描器，页面轮询到新导出的文件后自动导入并分析。
- 背包一键扫描（仅本机回环地址可访问）：/__bag_scan 自动用开源扫描器 yas（github.com/1803233552/yas，
  截屏识别，不读游戏内存）：本机没有就首次从 GitHub 发布页（经国内可用的镜像）下载到 <工具目录>/tools，
  校验 sha256 后以管理员身份启动并导出 GOOD 到 <工具目录>/tools/scan/good.json，页面轮询进度并自动导入分析。
  POST /__bag_scan 支持 {"action":"start","number":N}：N 为要扫的圣遗物总件数（游戏背包右上角「X/3000」的 X，
  建议先在游戏里筛选品质 4★+5★ 再看数量）。yas 靠 OCR 认这个数量决定翻多少页，认错会导致一直翻页或缺件；
  填了 N 就传 --number N（另加 --max-row 安全网），翻够即停。/__bag_launch 也接受 number。

参数：--no-browser（或环境变量 TOOL_NO_BROWSER=1）不打开任何界面，只跑服务（自动化测试用）；
      --browser（或 TOOL_FORCE_BROWSER=1）跳过应用窗口，直接用默认浏览器打开。
环境变量：TOOL_NO_AUTOEXIT=1 禁用“页面全关自动退出”；TOOL_TIMING=1 记录启动耗时；
          TOOL_DEBUG=1 在日志里记录每个 HTTP 请求；TOOL_NO_MSGBOX=1 不弹错误提示框。
日志写在 %LOCALAPPDATA%\\GenshinArtifactTool\\launcher.log。本脚本只用标准库。
"""
import base64
import hashlib
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

APP_NAME = '查询角色面板工具'
APP_VERSION = '1.7.2'
HTML_NAME = '查询角色面板工具.html'
HOST = '127.0.0.1'
PORT = 8765
PORT_TRIES = 6
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) character-panel-tool/1.2'
ENKA = 'https://enka.network/api/uid/'

# 页面关闭后的自动退出：最后一个页面发来 /__bye 后等 BYE_GRACE 秒（刷新 / 重开页面会取消），
# 页面异常消失（窗口被强杀、浏览器崩溃）时靠心跳超过 HEARTBEAT_STALE 秒兜底。
BYE_GRACE = 5.0
HEARTBEAT_STALE = 150.0
AUTO_EXIT = (os.environ.get('TOOL_NO_AUTOEXIT') != '1')

_cache = {}
_lock = threading.Lock()

ERR_TEXT = {
    400: 'UID 格式错误或请求被 Enka 拒绝',
    404: '该 UID 不存在',
    424: '玩家数据未公开（需在游戏内开启「角色展示」）或数据尚未更新',
    429: '请求过于频繁，请稍后再试',
    500: 'Enka 数据维护中',
    503: 'Enka 服务繁忙',
}

# ---------------------------------------------------------------------------
# 页面注入：托管 HTML 时在 </body> 前加一小段脚本（不改磁盘上的 HTML 文件）
#   - 把窗口标题缩短为「查询角色面板工具」
#   - 在场心跳：/__hello、/__heartbeat、/__bye，用于关闭窗口后自动退出
# ---------------------------------------------------------------------------
INJECT_SCRIPT = (
    '<script>(function(){try{'
    "window.__TOOL_LOCAL_BAG__=1;"
    "document.title='查询角色面板工具';"
    "var id='c'+Date.now().toString(36)+Math.random().toString(36).slice(2,8);"
    "function post(p){try{if(navigator.sendBeacon){navigator.sendBeacon(p,id);}"
    "else{fetch(p,{method:'POST',body:id,keepalive:true}).catch(function(){});}}catch(e){}}"
    "var hb=null,done=false;"
    "function beat(){hb=setInterval(function(){if(!done){post('/__heartbeat');}},15000);}"
    "function hi(){done=false;post('/__hello');if(hb){clearInterval(hb);}beat();}"
    "function bye(){if(done){return;}done=true;if(hb){clearInterval(hb);hb=null;}post('/__bye');}"
    "hi();"
    "window.addEventListener('pagehide',bye);"
    "window.addEventListener('pageshow',function(e){if(e.persisted){hi();}});"
    "document.addEventListener('visibilitychange',function(){if(document.visibilityState==='visible'&&!done){post('/__heartbeat');}});"
    '}catch(e){}})();</script>'
).encode('utf-8')

_html_cache = {'body': None}
_html_lock = threading.Lock()

# 在场页面：client id -> 最近心跳时间
_ALIVE = {}
_SESSION_LOCK = threading.Lock()
_EXIT = {'at': 0.0, 'armed': False}

# ---------------------------------------------------------------------------
# 日志 / 数据目录（无控制台时写文件；有控制台时同时打印）
# ---------------------------------------------------------------------------
_LOG_DIR = None


def _data_dir():
    base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    d = os.path.join(base, 'GenshinArtifactTool')
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def _log_path():
    global _LOG_DIR
    if _LOG_DIR is None:
        _LOG_DIR = _data_dir()
    return os.path.join(_LOG_DIR, 'launcher.log')


def export_dir():
    """导出目录：优先 D 盘「查询角色面板工具\\面板图片」，无 D 盘时回退到用户主目录。
    可用环境变量 TOOL_EXPORT_DIR 指定任意绝对路径。"""
    custom = os.environ.get('TOOL_EXPORT_DIR', '').strip()
    if custom:
        d = custom
    elif os.path.isdir('D:\\'):
        d = os.path.join('D:\\', APP_NAME, '面板图片')
    else:
        d = os.path.join(os.path.expanduser('~'), APP_NAME, '面板图片')
    try:
        os.makedirs(d, exist_ok=True)
        return d
    except Exception:
        fallback = os.path.join(_data_dir(), '面板图片')
        try:
            os.makedirs(fallback, exist_ok=True)
        except Exception:
            pass
        return fallback


def safe_export_name(name, ext):
    name = os.path.basename(str(name or '').replace('\\', '/'))
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', '_', name).strip(' .')
    if not name or name in ('.', '..'):
        name = '面板'
    if not name.lower().endswith(ext):
        name += ext
    return name[:120]


def unique_export_path(base, name):
    stem, ext = os.path.splitext(name)
    p = os.path.join(base, name)
    if not os.path.exists(p):
        return p
    for i in range(1, 1000):
        p = os.path.join(base, '%s(%d)%s' % (stem, i, ext))
        if not os.path.exists(p):
            return p
    return os.path.join(base, '%s_%d%s' % (stem, int(time.time() * 1000), ext))


def note(msg):
    st = sys.stdout
    if st is not None:
        try:
            st.write(msg + '\n')
            st.flush()
        except Exception:
            pass
    try:
        p = _log_path()
        try:
            if os.path.getsize(p) > 256 * 1024:
                os.remove(p)
        except OSError:
            pass
        with open(p, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + msg + '\n')
    except Exception:
        pass


def alert(msg):
    """致命提示：有控制台就打印；无控制台（windowed exe）弹系统消息框。"""
    note(msg)
    if sys.stdout is not None:
        return
    if os.environ.get('TOOL_NO_MSGBOX') == '1':
        return
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, msg, APP_NAME, 0x40)
    except Exception:
        pass


def resource_dir():
    """打包后为 PyInstaller 的解包目录（含内嵌 HTML / 图标）；源码直跑时为脚本所在目录。"""
    return getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))


def load_html():
    """读取内嵌页面并在 </body> 前注入标题/心跳脚本（缓存在内存，只算一次）。"""
    with _html_lock:
        if _html_cache['body'] is not None:
            return _html_cache['body']
        path = os.path.join(resource_dir(), HTML_NAME)
        with open(path, 'rb') as f:
            raw = f.read()
        idx = raw.rfind(b'</body>')
        if idx < 0:
            out = raw + INJECT_SCRIPT
        else:
            out = raw[:idx] + INJECT_SCRIPT + raw[idx:]
        _html_cache['body'] = out
        return out


def fetch_enka(uid):
    now = time.time()
    with _lock:
        hit = _cache.get(uid)
        if hit and now - hit[0] < 300:
            return 200, hit[1]
    req = urllib.request.Request(ENKA + uid, headers={'User-Agent': UA, 'Accept': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        with _lock:
            _cache[uid] = (now, data)
        return 200, data
    except urllib.error.HTTPError as e:
        msg = ERR_TEXT.get(e.code, 'Enka 返回 ' + str(e.code))
        return 200, {'error': msg}
    except Exception as e:  # noqa
        return 200, {'error': '无法连接 Enka：' + str(e)}


# ---------------------------------------------------------------------------
# 背包自动读取：在本机常见目录里找扫描器（yas / 天目）导出的 GOOD JSON，并支持一键启动扫描器
#   仅允许本机回环地址访问（/__bag_find、/__bag_file、/__bag_launch）
# ---------------------------------------------------------------------------
BAG_SKIP_DIRS = {'node_modules', '.git', '__pycache__', '$recycle.bin', 'system volume information',
                 'windows', 'appdata', '.venv', 'venv', 'program files', 'program files (x86)'}
BAG_SCANNER_RE = {
    'yas': re.compile(r'^yas[_\-. ].*\.exe$|^yas\.exe$', re.I),
    'amenoma': re.compile(r'^amenoma.*\.exe$', re.I),
}


def _bag_roots():
    """扫描器导出文件 / 扫描器程序可能所在的目录。TOOL_BAG_DIRS 可用 ; 追加（测试用）。"""
    home = os.path.expanduser('~')
    cands = []
    for nm in ('Desktop', 'Downloads', 'Documents'):
        cands.append(os.path.join(home, nm))
        cands.append(os.path.join(home, 'OneDrive', nm))
    cands.append(resource_dir())
    cands.append(os.path.dirname(os.path.abspath(sys.executable)))
    cands.append(os.getcwd())
    td = _bag_tool_dir(False)  # 一键扫描下载的 yas 与导出的 good.json 所在目录
    if td:
        cands.append(td)
    for extra in os.environ.get('TOOL_BAG_DIRS', '').split(';'):
        extra = extra.strip()
        if extra:
            cands.append(extra)
    out, seen = [], set()
    for d in cands:
        try:
            d = os.path.abspath(d)
        except Exception:
            continue
        k = os.path.normcase(d)
        if k in seen or not os.path.isdir(d):
            continue
        seen.add(k)
        out.append(d)
    return out


def _bag_walk(roots, exts, max_depth=3, max_files=3000):
    """在各根目录下（最多 3 层）收集指定后缀文件，按修改时间倒序返回 [{path, mtime, size}]。"""
    files, seen = [], set()
    for root in roots:
        base = root.rstrip('\\/').count(os.sep)
        for dirpath, dirnames, filenames in os.walk(root):
            depth = dirpath.rstrip('\\/').count(os.sep) - base
            if depth >= max_depth:
                dirnames[:] = []
            else:
                dirnames[:] = [d for d in dirnames if d.lower() not in BAG_SKIP_DIRS]
            for fn in filenames:
                if not fn.lower().endswith(exts):
                    continue
                p = os.path.join(dirpath, fn)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if st.st_size <= 0 or st.st_size > 64 * 1024 * 1024:
                    continue
                k = os.path.normcase(os.path.abspath(p))
                if k in seen:
                    continue
                seen.add(k)
                files.append({'path': p, 'mtime': st.st_mtime, 'size': st.st_size})
                if len(files) >= max_files:
                    files.sort(key=lambda x: -x['mtime'])
                    return files
    files.sort(key=lambda x: -x['mtime'])
    return files


def bag_probe_json(p):
    """判断是不是圣遗物 GOOD JSON：是则返回件数，否则 -1。"""
    try:
        with open(p, 'rb') as f:
            head = f.read(4096)
            if b'"artifacts"' not in head and not head.lstrip().startswith(b'['):
                return -1
            f.seek(0)
            raw = f.read()
        obj = json.loads(raw.decode('utf-8', 'ignore'))
    except Exception:
        return -1
    if isinstance(obj, dict):
        arr = obj.get('artifacts')
        if not isinstance(arr, list) or not arr:
            return -1
    elif isinstance(obj, list):
        arr = obj
    else:
        return -1
    for it in arr[:5]:
        if not isinstance(it, dict):
            return -1
        if not any(k in it for k in ('slotKey', 'slot', 'setKey', 'set', 'mainStatKey', 'main')):
            return -1
    return len(arr)


def bag_find():
    """查找本机扫描器导出的 GOOD JSON（最新在前，最多 12 个）以及已安装的扫描器程序。"""
    roots = _bag_roots()
    files = _bag_walk(roots, ('.json',), 3, 3000)
    out = []
    probed = 0
    for it in files:
        if len(out) >= 12 or probed >= 60:
            break
        probed += 1
        n = bag_probe_json(it['path'])
        if n < 0:
            continue
        out.append({
            'path': it['path'], 'name': os.path.basename(it['path']), 'dir': os.path.dirname(it['path']),
            'mtime': it['mtime'], 'time': time.strftime('%m-%d %H:%M', time.localtime(it['mtime'])),
            'size': it['size'], 'count': n,
        })
    tools = {}
    for e in _bag_walk(roots, ('.exe',), 3, 3000):
        nm = os.path.basename(e['path'])
        low = nm.lower()
        if '_en' in low or 'cli' in low:
            continue
        for t, rx in BAG_SCANNER_RE.items():
            if t not in tools and rx.match(nm):
                tools[t] = {'path': e['path'], 'name': nm, 'dir': os.path.dirname(e['path'])}
    return {'ok': True, 'files': out, 'tools': tools}


def bag_read_file(path):
    """读取 GOOD JSON 原文：只允许搜索根目录内、且确实能识别为圣遗物 JSON 的文件（防任意文件读取）。"""
    if not path:
        raise ValueError('缺少 path')
    p = os.path.abspath(path)
    if not p.lower().endswith('.json'):
        raise ValueError('只能读取 .json 文件')
    try:
        st = os.stat(p)
    except OSError:
        raise ValueError('文件不存在或已被移动')
    if st.st_size <= 0 or st.st_size > 64 * 1024 * 1024:
        raise ValueError('文件为空或超过 64MB')
    kp = os.path.normcase(p)
    roots = [os.path.normcase(r.rstrip('\\/')) + os.sep for r in _bag_roots()]
    if not any(kp.startswith(r) for r in roots):
        raise ValueError('只能读取桌面 / 下载 / 文档 / 工具目录下的导出文件')
    if bag_probe_json(p) < 0:
        raise ValueError('这不是圣遗物扫描文件（GOOD JSON）')
    with open(p, 'rb') as f:
        return f.read()


# ---- 一键自动扫描：自动下载开源扫描器 yas（首次）→ 提权启动 → 轮询导出的 good.json ----
# yas 开源仓库：https://github.com/1803233552/yas（截屏 OCR 识别 + 自动滚页，不读游戏内存、不改游戏文件）
BAG_YAS_REPO = '1803233552/yas'
BAG_YAS_VERSION = 'v0.1.30'
BAG_YAS_ASSET = 'yas_artifact_v0.1.30.exe'
BAG_YAS_SHA256 = 'ba4ac8d9f15fa3d85cbb5336109f002c0d8b204d7d88463502739ab6fe1d42e0'
# GitHub 直连在国内经常连不上，按顺序试镜像（镜像只转发 github.com 的发布包），最后才直连
BAG_MIRRORS = ('https://ghproxy.net/', 'https://gh-proxy.com/', 'https://ghfast.top/', '')

_BAG_SCAN = {'state': 'idle', 'msg': '', 'file': None, 'tool': None, 'started': 0, 'dl': None, 'number': 0}
_BAG_SCAN_RUN = {'gen': 0, 'number': 0}
_BAG_SCAN_LOCK = threading.Lock()


class _BagCancelled(Exception):
    pass


def _bag_scan_number(v):
    """把页面传来的圣遗物总件数规整成 int（1..3000），无效/留空返回 0 = yas 自动识别。"""
    if v is None:
        return 0
    if isinstance(v, bool):
        return 0
    if isinstance(v, float):
        v = int(v) if v.is_integer() else 0
    try:
        n = int(str(v).strip())
    except (ValueError, TypeError):
        return 0
    if n <= 0:
        return 0
    return min(n, 3000)


def _bag_base_dir():
    """工具目录：打包后为 exe 所在目录，源码运行为 launcher.py 所在目录（放下载的扫描器 / 扫描结果）。
    TOOL_BAG_BASE 可覆盖（测试 / 便携用法）。"""
    custom = os.environ.get('TOOL_BAG_BASE', '').strip()
    if custom:
        return custom
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _bag_tool_dir(create=True):
    """<工具目录>/tools；不可写时退到 %LOCALAPPDATA%\\查询角色面板工具\\tools。"""
    cands = [os.path.join(_bag_base_dir(), 'tools')]
    la = os.environ.get('LOCALAPPDATA')
    if la:
        cands.append(os.path.join(la, APP_NAME, 'tools'))
    for d in cands:
        if create:
            try:
                os.makedirs(d, exist_ok=True)
                return d
            except Exception:
                continue
        elif os.path.isdir(d):
            return d
    return cands[0] if create else None


def _bag_scan_dir():
    d = os.path.join(_bag_tool_dir(True), 'scan')
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


def _bag_http_json(url, timeout=8):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'ignore'))


def _bag_yas_release():
    """查 yas 最新发布；API 不通时用内置的 v0.1.30。返回 (version, asset, url, sha256)。"""
    fallback = (BAG_YAS_VERSION, BAG_YAS_ASSET,
                'https://github.com/%s/releases/download/%s/%s' % (BAG_YAS_REPO, BAG_YAS_VERSION, BAG_YAS_ASSET),
                BAG_YAS_SHA256)
    try:
        j = _bag_http_json('https://api.github.com/repos/%s/releases/latest' % BAG_YAS_REPO)
        for a in j.get('assets') or []:
            nm = str(a.get('name') or '')
            if nm.startswith('yas_artifact') and nm.lower().endswith('.exe') and a.get('browser_download_url'):
                sha = str(a.get('digest') or '')
                sha = sha.split(':', 1)[1] if sha.lower().startswith('sha256:') else ''
                return str(j.get('tag_name') or ''), nm, a['browser_download_url'], sha
    except Exception:
        pass
    return fallback


def _bag_download(url, dest, sha, progress=None, min_size=8 * 1024 * 1024):
    """下载到 dest.part → 校验大小与 sha256 → 原子改名。progress(done, total) 可抛 _BagCancelled 中止。"""
    tmp = dest + '.part'
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    h = hashlib.sha256()
    done = 0
    try:
        with urllib.request.urlopen(req, timeout=25) as r, open(tmp, 'wb') as f:
            total = int(r.headers.get('Content-Length') or 0)
            while True:
                chunk = r.read(1 << 18)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if done < min_size:
            raise ValueError('文件太小（%d 字节）' % done)
        if sha and h.hexdigest().lower() != sha.lower():
            raise ValueError('sha256 校验不通过（文件被篡改或下载不完整）')
        os.replace(tmp, dest)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def bag_ensure_yas(progress=None):
    """确保有 yas 扫描器：本机已有直接用；否则从 GitHub 发布页（经镜像）下载到 <工具目录>/tools。"""
    info = bag_find().get('tools', {}).get('yas')
    if info:
        return info
    d = _bag_tool_dir(True)
    dest = os.path.join(d, 'yas_artifact.exe')
    if os.path.isfile(dest) and os.path.getsize(dest) >= 8 * 1024 * 1024:
        return {'path': dest, 'name': 'yas_artifact.exe', 'dir': d}
    ver, asset, url, sha = _bag_yas_release()
    errs = []
    for pre in BAG_MIRRORS:
        try:
            _bag_download(pre + url, dest, sha, progress)
        except _BagCancelled:
            raise
        except Exception as e:  # noqa
            errs.append('%s %s' % (pre or 'GitHub 直连', str(e)[:70]))
            continue
        try:
            with open(os.path.join(d, 'yas.info'), 'w', encoding='utf-8') as f:
                json.dump({'version': ver, 'asset': asset, 'sha256': sha, 'url': url, 'at': time.time()}, f)
        except Exception:
            pass
        note('已下载扫描器 yas %s：%s' % (ver, dest))
        return {'path': dest, 'name': 'yas_artifact.exe', 'dir': d}
    raise RuntimeError('yas 扫描器下载失败（镜像和 GitHub 直连都没成功）：' + '；'.join(errs[-2:]))


def _bag_spawn_scanner(exe, params, cwd):
    """以管理员身份启动扫描器（yas 要求管理员权限，会弹 UAC 窗口，用户点「是」）。返回 (ok, 错误文案)。"""
    if os.name != 'nt':
        try:
            subprocess.Popen(([exe] + params.split()) if params else [exe], cwd=cwd, close_fds=True)
            return True, ''
        except Exception as e:  # noqa
            return False, '启动失败：%s' % e
    try:
        import ctypes
        r = ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, params, cwd, 1)
    except Exception as e:  # noqa
        return False, '启动失败：%s' % e
    if int(r) > 32:
        return True, ''
    if int(r) in (5, 1223):
        return False, '没拿到管理员权限：弹出的「用户账户控制」要点「是」，点取消就没法启动扫描器。'
    return False, '启动扫描器失败（错误码 %d）' % int(r)


def _bag_scanner_running(name):
    """扫描器进程是否还在（tasklist 查不到就当作在运行，不误报）。"""
    try:
        flags = 0x08000000 if os.name == 'nt' else 0
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq %s' % name, '/NH'],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=6, creationflags=flags)
        out = (r.stdout or b'').decode('mbcs' if os.name == 'nt' else 'utf-8', 'ignore')
        return name.lower() in out.lower()
    except Exception:
        return True


def _bag_scanner_cmd(tool, scan_dir, number=0):
    """返回 (params_list, cwd)：yas 导出 GOOD 到 scan_dir；天目不带参数（cwd 用程序目录）。
    分批模式：number>0 表示单批件数（--number N --max-row 1 只扫当前一屏，扫完优雅退出，
    不翻页——yas 翻页相位检测在原神平滑滚动下会跳屏丢件，翻页改由工具 helper 自己控制）。"""
    name = os.path.basename(tool['path']).lower()
    if 'amenoma' in name:
        return [], tool.get('dir') or os.path.dirname(tool['path'])
    argv = ['--format', 'good', '--output-dir', scan_dir]
    n = _bag_scan_number(number)
    if n > 0:
        # --number N：本批件数（一屏 40）；--max-row 5：yas 的行数上限按「总行数」计，
        # 一屏 = 5 行（8 列 x 5 行），扫满一屏即优雅退出，不翻页。
        # --min-star 1：yas 默认 4，只要有一格星级采样不到（空格/动画中/视口末尾）就
        # 直接 break 整批，导致「扫了几下就停、只认 9 件」。关掉提前退出，靠合并时过滤 rarity>=4。
        argv += ['--number', str(n), '--max-row', '5', '--min-star', '1']
    if 'artifact' not in name:  # 整合版 yas.exe 需要 genshin 子命令
        argv = ['genshin'] + argv
    return argv, scan_dir


def bag_launch(tool, number=0):
    """手动启动扫描器（yas 走分批 helper；天目保持单次启动）。路径只取自 bag_find / 下载结果。"""
    t = str(tool or '')
    if t not in ('yas', 'amenoma'):
        return {'ok': False, 'error': '不支持的扫描器'}
    if t == 'yas':
        try:
            info = bag_ensure_yas()
        except Exception as e:  # noqa
            return {'ok': False, 'error': str(e)}
    else:
        info = bag_find().get('tools', {}).get('amenoma')
        if not info:
            return {'ok': False, 'error': '在本机没找到天目（Amenoma）：把 Amenoma.exe 放到桌面 / 下载 / 工具目录后再试'}
    scan_dir = _bag_scan_dir()
    argv, cwd = _bag_scanner_cmd(info, scan_dir, 40 if t == 'yas' else number)
    if t == 'yas':
        # yas 手动模式也走分批 helper（一次 UAC，扫完自动合并导出）
        return _bag_spawn_helper(info, scan_dir, number)
    params_str = ' '.join('"%s"' % a if ' ' in a else a for a in argv)
    ok, err = _bag_spawn_scanner(info['path'], params_str, cwd)
    if not ok:
        return {'ok': False, 'error': err}
    note('已启动扫描器：%s' % info['path'])
    return {'ok': True, 'tool': t, 'name': info['name'], 'started': time.time()}


def bag_scan_status():
    with _BAG_SCAN_LOCK:
        out = dict(_BAG_SCAN)
    out['ok'] = True
    return out


def bag_scan_start(opts=None):
    """开始一键扫描（后台线程：找/下载 yas → 提权启动 → 轮询 good.json）。重复点击不会重复启动。
    opts={'number': N}：手动指定要扫的圣遗物总件数（游戏背包右上角「X/3000」的 X，
    建议先筛选品质 4★+5★ 再看这个数）；0 / 缺省 = yas 自动 OCR 识别数量（识别错会一直翻页或缺件）。"""
    number = _bag_scan_number(opts.get('number') if isinstance(opts, dict) else 0)
    with _BAG_SCAN_LOCK:
        if _BAG_SCAN['state'] in ('preparing', 'downloading', 'starting', 'scanning'):
            out = dict(_BAG_SCAN)
        else:
            _BAG_SCAN_RUN['gen'] += 1
            gen = _BAG_SCAN_RUN['gen']
            _BAG_SCAN_RUN['number'] = number
            _BAG_SCAN.update(state='preparing', msg='正在查找本机扫描器…', file=None, tool=None,
                             started=time.time(), dl=None, number=number)
            out = None
    if out is not None:
        out['ok'] = True
        return out
    threading.Thread(target=_bag_scan_worker, args=(gen,), daemon=True).start()
    return bag_scan_status()


def bag_scan_stop():
    with _BAG_SCAN_LOCK:
        _BAG_SCAN_RUN['gen'] += 1
        running = _BAG_SCAN['state'] in ('preparing', 'downloading', 'starting', 'scanning')
        if running:
            _BAG_SCAN.update(state='idle', msg='已停止扫描（扫描中途点扫描按钮也可停）', dl=None)
    if running:
        try:
            with open(os.path.join(_bag_scan_dir(), 'stop.flag'), 'w') as f:
                f.write('stop')
        except Exception:
            pass
    return bag_scan_status()


def _bag_scan_set(gen, **kw):
    with _BAG_SCAN_LOCK:
        if _BAG_SCAN_RUN['gen'] != gen:
            return False
        _BAG_SCAN.update(**kw)
        return True


def _bag_scan_alive(gen):
    with _BAG_SCAN_LOCK:
        return _BAG_SCAN_RUN['gen'] == gen


def _bag_dl_tracker(gen):
    def cb(done, total):
        with _BAG_SCAN_LOCK:
            if _BAG_SCAN_RUN['gen'] != gen:
                raise _BagCancelled()
            _BAG_SCAN['dl'] = {'done': done, 'total': total}
            _BAG_SCAN['msg'] = '正在下载开源扫描器 yas：%.0f MB%s（只下这一次，约 51 MB）…' % (
                done / 1048576.0, (' / %.0f MB' % (total / 1048576.0)) if total else '')
    return cb


# ---------------------------------------------------------------------------
# 分批扫描 helper（提权子进程，全程只弹一次 UAC）
#
# 背景：yas 自带翻页靠「采样点颜色相位」判断滚了几行，原神列表是平滑滚动动画，
# 相位周期接近一屏，导致每次翻页实际跳过约一屏 → 跳过的行永远扫不到（丢件），
# 到列表尽头颜色不再变化 → 连滚 25 次「抽搐」→ 超时中止。
# 因此这里不让 yas 翻页：每批只扫当前一屏（--number 40 --max-row 1，扫完优雅退出），
# 批间由 helper 自己发滚轮翻屏、GetPixel 采样校验是否滚动/到尽头，最后合并去重导出。
# ---------------------------------------------------------------------------
_BAG_BATCH = 40        # yas 一屏最多 40 件（8 列 x 5 行）
_BAG_BATCH_MAX = 30    # 最多批数


def _bag_key(a):
    """批次去重 key：套装+部位+等级+主词条+副词条指纹。
    只用前四项会把「同套装同部位同等级同主词条」但副词条不同的两件误合并，导致漏件；
    加入副词条后，重复扫到同一件仍能去重，真正不同的两件不会被吃掉。"""
    subs = tuple(sorted((str(s.get('key')), round(float(s.get('value') or 0), 1))
                        for s in (a.get('substats') or []) if isinstance(s, dict)))
    return (str(a.get('setKey')), str(a.get('slotKey')), str(a.get('level')),
            str(a.get('mainStatKey')), subs)


def _safe_rarity(a):
    try:
        return int(a.get('rarity') or 0)
    except Exception:
        return 0


def _bag_status_write(scan_dir, obj):
    try:
        tmp = os.path.join(scan_dir, 'batch_status.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, os.path.join(scan_dir, 'batch_status.json'))
    except Exception:
        pass


def _bag_status_read(scan_dir):
    try:
        with open(os.path.join(scan_dir, 'batch_status.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def _bag_find_game_hwnd():
    """枚举顶层窗口找标题为「原神 / Genshin Impact」的可见窗口（与 yas 的查找规则一致）。
    国服「原神」优先；都叫同一个名字时有多个会让 yas 卡在选择界面，这里取第一个可见窗口。"""
    if os.name != 'nt':
        return None
    try:
        import ctypes
        user32 = ctypes.windll.user32
        found = []  # (hwnd, title)
        proto = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)

        def cb(hwnd, _lparam):
            try:
                buf = ctypes.create_unicode_buffer(64)
                user32.GetWindowTextW(hwnd, buf, 64)
                t = (buf.value or '').strip()
                if t in ('原神', 'Genshin Impact') and user32.IsWindowVisible(hwnd):
                    found.append((hwnd, t))
            except Exception:
                pass
            return 1

        _cb = proto(cb)
        user32.EnumWindows(_cb, 0)
        if not found:
            return None
        for hwnd, t in found:  # 国服窗口优先
            if t == '原神':
                return hwnd
        return found[0][0]
    except Exception:
        return None


def _bag_focus_window(hwnd):
    """把游戏窗口拉到前台（滚轮 / 点击都要落在它上面）。
    Windows 前台锁会让普通后台进程的 SetForegroundWindow 静默失败，
    所以加 Alt 键解锁 + 校验前台句柄重试，确保滚轮不会白发到别的窗口。"""
    if os.name != 'nt' or not hwnd:
        return False
    try:
        import ctypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        if user32.GetForegroundWindow() == hwnd:
            return True
        cur_tid = kernel32.GetCurrentThreadId()
        tgt_tid = user32.GetWindowThreadProcessId(hwnd, None)
        for _ in range(3):
            attached = False
            if tgt_tid and tgt_tid != cur_tid:
                attached = bool(user32.AttachThreadInput(cur_tid, tgt_tid, 1))
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.BringWindowToTop(hwnd)
            user32.keybd_event(0x12, 0x38, 0, 0)  # Alt down：解除前台锁
            user32.SetForegroundWindow(hwnd)
            user32.keybd_event(0x12, 0x38, 2, 0)  # Alt up
            if attached:
                user32.AttachThreadInput(cur_tid, tgt_tid, 0)
            if user32.GetForegroundWindow() == hwnd:
                return True
            time.sleep(0.15)
        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def _bag_move_cursor_to_list(hwnd):
    """把鼠标光标移到游戏「圣遗物列表」区域中心。
    SendInput 的滚轮消息按光标位置投递给窗口，不是按 GetForegroundWindow；
    光标若停在筛选下拉菜单/任务栏/工具窗口上，滚轮就会滚错地方甚至改筛选条件。"""
    if os.name != 'nt' or not hwnd:
        return
    try:
        import ctypes
        import ctypes.wintypes as wt
        user32 = ctypes.windll.user32
        cr = wt.RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(cr)):
            return
        w, h = cr.right, cr.bottom
        if w <= 0 or h <= 0:
            return
        pt = wt.POINT(int(w * 0.42), int(h * 0.52))
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        user32.SetCursorPos(pt.x, pt.y)
    except Exception:
        pass


def _bag_wheel(times, up=False, gap=0.12):
    """向焦点窗口发送鼠标滚轮（SendInput，gap 可缩小以批量快速翻屏）。"""
    if os.name != 'nt':
        return
    try:
        import ctypes
        import ctypes.wintypes as wt
        user32 = ctypes.windll.user32

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [('dx', wt.LONG), ('dy', wt.LONG), ('mouseData', wt.DWORD),
                        ('dwFlags', wt.DWORD), ('time', wt.DWORD), ('dwExtraInfo', ctypes.POINTER(wt.ULONG))]

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD),
                        ('time', wt.DWORD), ('dwExtraInfo', ctypes.POINTER(wt.ULONG))]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [('uMsg', wt.DWORD), ('wParamL', wt.WORD), ('wParamH', wt.WORD)]

        class _U(ctypes.Union):
            _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT), ('hi', HARDWAREINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [('type', wt.DWORD), ('u', _U)]

        inp = INPUT()
        inp.type = 0                    # INPUT_MOUSE
        inp.u.mi.dwFlags = 0x0800       # MOUSEEVENTF_WHEEL
        # Win32 MOUSEEVENTF_WHEEL：mouseData 正值 = 向前/向上滚，负值 = 向后/向下滚。
        # 与 yas(enigo mouse_scroll_y(+1) = 向下) 一致：向下必须用 2**32-120。
        inp.u.mi.mouseData = 120 if up else (2 ** 32 - 120)
        size = ctypes.sizeof(INPUT)
        for _ in range(max(1, int(times))):
            user32.SendInput(1, ctypes.byref(inp), size)
            time.sleep(gap)
    except Exception:
        pass


def _bag_slider_info(hwnd):
    """扫描列表右侧滚动条区域，找浅色滑块的亮段。
    返回 (slide_top, slide_bottom, track_top, track_bot)；找不到返回 None。
    翻一屏 = 滑块移动一个滑块高度（滑块高/轨道高 = 视口/内容）。"""
    if os.name != 'nt' or not hwnd:
        return None
    try:
        import ctypes
        import ctypes.wintypes as wt
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        rect = wt.RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return None
        w, h = rect.right, rect.bottom
        if w <= 0 or h <= 0:
            return None
        tr_top, tr_bot = int(h * 0.11), int(h * 0.90)
        x0 = int(w * 0.667)
        hdc = user32.GetDC(hwnd)
        try:
            # 快速路径：中心 5 列、y 步长 4（真机滑块宽约 10px，命中率极高，GetPixel 次数降 ~6 倍）
            # 未命中再退回全列 ±14、步长 2 精扫
            def _scan(dxs, step, min_len):
                best = None
                for dx in dxs:
                    x = x0 + dx
                    if x < 0 or x >= w:
                        continue
                    ys = ye = None
                    for y in range(tr_top, tr_bot, step):
                        c = int(gdi32.GetPixel(hdc, x, y)) & 0xFFFFFF
                        r, g, b = c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF
                        if r > 165 and g > 165 and b > 165:
                            if ys is None:
                                ys = y
                            ye = y
                        else:
                            if ys is not None and ye is not None and _good_slider(ys, ye, tr_top, tr_bot, min_len):
                                if best is None or (ye - ys) > (best[1] - best[0]):
                                    best = (ys, ye, tr_top, tr_bot)
                            ys = ye = None
                    if ys is not None and ye is not None and _good_slider(ys, ye, tr_top, tr_bot, min_len):
                        if best is None or (ye - ys) > (best[1] - best[0]):
                            best = (ys, ye, tr_top, tr_bot)
                return best

            def _good_slider(ys, ye, t_top, t_bot, min_len):
                # 排除「整条轨道都亮」的假滑块（真机归顶瞬间实测误判过 (118,970)/(118,972)）
                if ye - ys <= min_len:
                    return False
                if ys <= t_top + 6 and ye >= t_bot - 6:
                    return False
                return (ye - ys) < (t_bot - t_top) * 0.85

            fast = _scan((-6, -3, 0, 3, 6), 4, 24)
            return fast if fast else _scan(range(-14, 15, 2), 2, 24)
        finally:
            user32.ReleaseDC(hwnd, hdc)
    except Exception:
        return None


def _bag_scroll_dbg(scan_dir, line):
    """把翻屏诊断写进 tools/scan/scroll_debug.log，方便真机排查方向/尽头判定。"""
    if not scan_dir:
        return
    try:
        with open(os.path.join(scan_dir, 'scroll_debug.log'), 'a', encoding='utf-8') as f:
            f.write('%s %s\n' % (time.strftime('%H:%M:%S'), line))
    except Exception:
        pass


def _bag_scroll_to_top(hwnd, scan_dir=''):
    """扫描前把游戏列表归到最顶：用户上次可能停在中间，不归顶顶部整屏直接漏扫。"""
    t0 = time.time()
    for _ in range(20):
        _bag_focus_window(hwnd)
        _bag_move_cursor_to_list(hwnd)
        s = _bag_slider_info(hwnd)
        if not s:
            _bag_wheel(60, up=True, gap=0.03)
            time.sleep(1.0)
            fp1 = _bag_list_fingerprint(hwnd)
            _bag_wheel(20, up=True, gap=0.03)
            time.sleep(0.8)
            fp2 = _bag_list_fingerprint(hwnd)
            _bag_scroll_dbg(scan_dir, 'to-top blind stable=%s (%.1fs)' %
                            (fp1 is not None and fp1 == fp2, time.time() - t0))
            return True
        top, bot, tr_top, tr_bot = s
        if top <= tr_top + 6 and (bot - top) < (tr_bot - tr_top) * 0.85:
            _bag_scroll_dbg(scan_dir, 'to-top ok slider=%s (%.1fs)' % (s, time.time() - t0))
            time.sleep(1.5)  # 等列表异步加载/滑块尺寸稳定，避免刚归顶就开扫
            return True
        dist = top - tr_top
        n = max(12, min(90, int(dist / 5.0) + 8))
        _bag_wheel(n, up=True, gap=0.03)
        time.sleep(0.7)
    _bag_scroll_dbg(scan_dir, 'to-top max rounds (%.1fs)' % (time.time() - t0))
    return True


def _bag_screen_step(s1, total=0):
    """算出「前进一屏（5 行）」对应的滑块像素位移，以及物理底目标位置。
    真机原神滚动条滑块有最小高度（实测 268px，并不等于一屏位移！v1.7.5 按滑块高
    当一屏，实际只滚了 ~1 行，导致 55 件只扫到 41 件）。可动范围 R 线性对应可滚行数
    (ceil(total/8) - 5)，故一屏位移 = R * 5 / 可滚行数，clamp 到 [20, R]。"""
    top1, bot1, tr_top, tr_bot = s1
    slide_h = bot1 - top1
    rng = max(1, tr_bot - tr_top - slide_h)
    phys_bottom = tr_bot - slide_h
    if total > 0:
        rows = max(1, (int(total) + 7) // 8)
        scroll_rows = max(1, rows - 5)
        step = rng * 5.0 / scroll_rows
    else:
        # 未填总数：保守前进（欠了重复扫由去重兜底，宁欠勿过）
        step = max(slide_h * 1.5, rng * 0.35)
    step = max(20.0, min(float(rng), step))
    return min(phys_bottom, top1 + step), step


def _bag_scroll_one_screen(hwnd, scan_dir='', step_px=0):
    """把游戏列表向后滚动一小步（保守步长，保证相邻两批有重叠、绝不跳过中间行）。
    真机滚动条滑块高度/可动范围会随列表状态动态变化，按总数或滑块高推算「一屏」
    都可能一次滚到底跳过中间一大段（v1.7.6 实测）。改为纯闭环：每次只前进固定小步
    （默认 min(max(R*0.25,30),160) px），由调用方按相邻批重叠率自适应调整步长。
    先用 4 格测出每格实际像素位移，再按剩余距离一次发足格数，不足补发、过头回滚。
    返回 True=滚动了 / False=已到列表尽头。"""
    t0 = time.time()
    _bag_focus_window(hwnd)
    _bag_move_cursor_to_list(hwnd)
    s1 = _bag_slider_info(hwnd)
    _bag_scroll_dbg(scan_dir, 'start slider=%s' % (s1,))
    if not s1:
        # 找不到滚动条（样式差异）：退回盲滚（按批快速滚，宁欠勿过）
        _bag_wheel(32, gap=0.03)
        time.sleep(0.8)
        fp1 = _bag_list_fingerprint(hwnd)
        _bag_wheel(6, gap=0.03)
        time.sleep(0.8)
        fp2 = _bag_list_fingerprint(hwnd)
        ret = not (fp1 is not None and fp1 == fp2)
        _bag_scroll_dbg(scan_dir, 'blind ret=%s (%.1fs)' % (ret, time.time() - t0))
        return ret
    top1 = s1[0]
    rng = max(1, s1[3] - s1[2] - (s1[1] - top1))
    step = max(30.0, min(160.0, float(step_px) if step_px > 0 else rng * 0.25))
    target = min(s1[3] - (s1[1] - top1), top1 + step)
    _bag_scroll_dbg(scan_dir, 'target=%d step=%.1f slider=%s' % (target, step, s1))

    # 校准每格滚轮的像素位移（真机 ~6px/格，forge ~54px/格）
    cal = 4
    _bag_wheel(cal, gap=0.03)
    time.sleep(0.7)
    s2 = _bag_slider_info(hwnd)
    if not s2:
        _bag_scroll_dbg(scan_dir, 'slider lost after cal -> True')
        return True
    px_per_tick = (s2[0] - top1) / float(cal)
    if px_per_tick <= 0.5:
        px_per_tick = 6.0  # 真机典型值兜底
    cur = s2[0]
    moved = cur > top1
    _bag_scroll_dbg(scan_dir, 'cal %d ticks: %d -> %d (%.1f px/tick)' % (cal, top1, cur, px_per_tick))

    for i in range(8):
        # 已是前台时 _bag_focus_window 零操作；被抢走才拉回，避免反复 Alt hack 干扰
        _bag_focus_window(hwnd)
        _bag_move_cursor_to_list(hwnd)
        remain = target - cur
        if remain <= 12:
            # 已在目标位：本次期间动过 = 有效翻屏；一格没动 = 已到尽头
            ret = True if moved else False
            _bag_scroll_dbg(scan_dir, 'reached target moved=%s -> %s (%.1fs)' %
                            (moved, ret, time.time() - t0))
            return ret
        if cur > target + 12:
            # 滚过头：向上回滚，宁欠勿过（欠=重复扫会被去重；过=漏行）
            up_n = max(1, min(90, int((cur - target) / px_per_tick)))
            _bag_wheel(up_n, up=True, gap=0.03)
            time.sleep(0.7)
            s3 = _bag_slider_info(hwnd)
            _bag_scroll_dbg(scan_dir, 'overshoot rollback %d up -> %s (%.1fs)' %
                            (up_n, s3[0] if s3 else None, time.time() - t0))
            return True
        n = max(1, min(90, int(remain / px_per_tick * 0.9)))
        _bag_wheel(n, gap=0.03)
        time.sleep(0.7)
        s3 = _bag_slider_info(hwnd)
        if not s3:
            _bag_scroll_dbg(scan_dir, 'round%d slider lost -> True' % i)
            return True
        nxt = s3[0]
        if nxt > cur:
            px_per_tick = max(0.5, (nxt - cur) / float(n))
        _bag_scroll_dbg(scan_dir, 'round%d %d ticks: %d -> %d (target %d, %.1f px/tick)' %
                        (i, n, cur, nxt, target, px_per_tick))
        if nxt == cur:
            # 滑块没动：再补一次确认，仍不动才判尽头（本次动过算有效翻屏，下次不动才是尽头）
            _bag_wheel(n, gap=0.03)
            time.sleep(0.7)
            s4 = _bag_slider_info(hwnd)
            if not s4 or s4[0] == cur:
                ret = True if moved else False
                _bag_scroll_dbg(scan_dir, 'stall moved=%s -> %s (%.1fs)' % (moved, ret, time.time() - t0))
                return ret
            s3 = s4
            nxt = s3[0]
        moved = True
        cur = nxt
    _bag_scroll_dbg(scan_dir, 'max rounds -> True (%.1fs)' % (time.time() - t0))
    return True


def _bag_list_fingerprint(hwnd):
    """GDI GetPixel 采样游戏列表区域 20 个点做指纹（判断是否滚动了 / 是否到列表尽头）。"""
    if os.name != 'nt' or not hwnd:
        return None
    try:
        import ctypes
        import ctypes.wintypes as wt
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        rect = wt.RECT()
        if not user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return None
        w, h = rect.right, rect.bottom
        if w <= 0 or h <= 0:
            return None
        hdc = user32.GetDC(hwnd)
        pts = []
        for iy in range(4):
            for ix in range(5):
                x = int(w * (0.08 + 0.11 * ix))
                y = int(h * (0.16 + 0.19 * iy))
                pts.append(int(gdi32.GetPixel(hdc, x, y)) & 0xFFFFFF)
        user32.ReleaseDC(hwnd, hdc)
        return tuple(pts)
    except Exception:
        return None


def _bag_spawn_helper(tool, scan_dir, num, gen):
    """以管理员身份重启本程序为分批扫描 helper（一次 UAC；yas 由 helper 启动不再弹窗）。"""
    if os.name != 'nt':
        return False, '分屏扫描仅支持 Windows'
    os.environ['TOOL_BAG_HELPER_YAS'] = tool['path']
    os.environ['TOOL_BAG_HELPER_NUM'] = str(num)
    os.environ['TOOL_BAG_HELPER_GEN'] = str(gen)
    os.environ['TOOL_BAG_HELPER_SCAN'] = scan_dir
    try:
        import ctypes
        if getattr(sys, 'frozen', False):
            exe, arg = sys.executable, '--bag-scan-helper'
        else:
            exe = sys.executable
            arg = '"%s" --bag-scan-helper' % os.path.abspath(sys.argv[0])
        # 提权（runas）后的子进程可能不继承父进程环境变量，参数必须走命令行透传
        import subprocess
        args_txt = subprocess.list2cmdline([tool['path'], scan_dir, str(num), str(gen)])
        show = 1 if os.environ.get('TOOL_BAG_HELPER_SHOW') == '1' else 0
        r = int(ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, arg + ' ' + args_txt,
                                                    os.path.dirname(exe) or None, show))
    except Exception as e:  # noqa
        return False, '启动扫描 helper 失败：%s' % e
    if r > 32:
        return True, ''
    if r in (5, 1223):
        return False, '没拿到管理员权限：弹出的「用户账户控制」要点「是」，点取消就没法扫描。'
    return False, '启动扫描 helper 失败（错误码 %d）' % r


def _bag_helper_scan(yas_path, scan_dir, num, gen):
    """分批扫描主流程：yas 每批只扫当前一屏 → 滚屏校验 → 合并去重 → 写 tools/scan/good.json。"""
    import ctypes
    user32 = ctypes.windll.user32
    # console 最小化，避免遮挡游戏窗口（GetPixel 采样读的是屏幕像素）
    try:
        hcon = ctypes.windll.kernel32.GetConsoleWindow()
        if hcon and os.environ.get('TOOL_BAG_HELPER_SHOW') != '1':
            user32.ShowWindow(hcon, 6)  # SW_MINIMIZE
    except Exception:
        pass
    hwnd = _bag_find_game_hwnd()
    if not hwnd:
        _bag_status_write(scan_dir, {'gen': gen, 'phase': 'error',
                                     'msg': '没找到游戏窗口（「原神」/「Genshin Impact」）——请先打开游戏，停在「背包 → 圣遗物」页最顶部再点扫描。'})
        return
    _bag_focus_window(hwnd)
    time.sleep(0.6)
    # 扫描前自动归顶：用户上次可能停在列表中间，不归顶顶部整屏直接漏扫
    _bag_scroll_to_top(hwnd, scan_dir)
    time.sleep(0.5)
    batch = 0
    merged = {}
    step_px = 0   # 保守小步滑块位移，按相邻批重叠率自适应（0=用默认保守值）
    while batch < _BAG_BATCH_MAX:
        if os.path.exists(os.path.join(scan_dir, 'stop.flag')):
            return
        bdir = os.path.join(scan_dir, 'b%d' % batch)
        try:
            os.makedirs(bdir, exist_ok=True)
            for f in os.listdir(bdir):
                try:
                    os.remove(os.path.join(bdir, f))
                except Exception:
                    pass
        except Exception as e:  # noqa
            _bag_status_write(scan_dir, {'gen': gen, 'phase': 'error', 'msg': '创建扫描目录失败：%s' % e})
            return
        argv, cwd = _bag_scanner_cmd({'path': yas_path}, bdir, _BAG_BATCH)
        _bag_status_write(scan_dir, {'gen': gen, 'phase': 'scanning', 'batch': batch + 1,
                                     'merged': len(merged),
                                     'msg': '第 %d 屏扫描中（已扫 %d 件）…' % (batch + 1, len(merged))})
        try:
            logf = open(os.path.join(bdir, 'yas_log.txt'), 'w', encoding='utf-8', errors='replace')
            proc = subprocess.Popen([yas_path] + argv, cwd=bdir, stdin=subprocess.DEVNULL,
                                    stdout=logf, stderr=subprocess.STDOUT,
                                    creationflags=0x08000000 if os.name == 'nt' else 0)
        except Exception as e:  # noqa
            _bag_status_write(scan_dir, {'gen': gen, 'phase': 'error', 'msg': '启动 yas 失败：%s' % e})
            return
        gp = os.path.join(bdir, 'good.json')
        t0 = time.time()
        arts = None
        while time.time() - t0 < 120:
            if os.path.exists(os.path.join(scan_dir, 'stop.flag')):
                try:
                    proc.kill()
                except Exception:
                    pass
                return
            if os.path.exists(gp):
                time.sleep(0.4)  # 等写完
                try:
                    arts = json.load(open(gp, encoding='utf-8')).get('artifacts') or []
                except Exception:
                    arts = None
                if arts is not None:
                    break
            if proc.poll() is not None and not os.path.exists(gp):
                break
            time.sleep(0.5)
        if arts is None:
            _bag_status_write(scan_dir, {'gen': gen, 'phase': 'error',
                                         'msg': '第 %d 屏扫描没有导出结果。请确认游戏停在「背包 → 圣遗物」页'
                                                '（简体中文客户端、16:9 分辨率如 1920×1080）后重试。' % (batch + 1)})
            return
        try:
            proc.kill()  # yas 结尾有按键提示，直接收尾
        except Exception:
            pass
        new = 0
        for a in arts:
            if not isinstance(a, dict):
                continue
            # --min-star 1 关闭了 yas 的提前退出，空格/低星格可能混入垃圾，过滤掉 4★ 以下
            try:
                if int(a.get('rarity') or 0) < 4:
                    continue
            except Exception:
                continue
            key = _bag_key(a)
            if key not in merged:
                merged[key] = a
                new += 1
        _bag_status_write(scan_dir, {'gen': gen, 'phase': 'scanning', 'batch': batch + 1,
                                     'merged': len(merged), 'new': new,
                                     'msg': '第 %d 屏扫到 %d 件（新增 %d 件），累计 %d 件…' % (batch + 1, len(arts), new, len(merged))})
        batch += 1
        if num > 0 and len(merged) >= num:
            break  # 件数达标
        # 滑块已贴物理底：当前批已经扫到列表最末尾，直接结束，不再多余滚轮
        s_now = _bag_slider_info(hwnd)
        if s_now and s_now[0] >= s_now[3] - (s_now[1] - s_now[0]) - 12:
            _bag_scroll_dbg(scan_dir, 'already at bottom -> stop, no extra wheel')
            break
        # 小步保守滚动 + 按相邻批重叠率自适应步长（保证不跳过中间行）
        if not _bag_scroll_one_screen(hwnd, scan_dir, step_px=step_px):
            break
        valid = sum(1 for a in arts if isinstance(a, dict) and
                    _safe_rarity(a) >= 4)
        overlap = valid - new
        if batch > 1 and overlap <= 0:
            # 两屏完全没重叠 = 跳过中间行：向上回退半步，下一批补扫漏掉的行
            if step_px > 0:
                _bag_focus_window(hwnd)
                _bag_move_cursor_to_list(hwnd)
                _bag_wheel(max(4, int(step_px / 12.0)), up=True, gap=0.03)
                time.sleep(0.7)
            step_px = max(30, int((step_px or 100) * 0.6))
            _bag_scroll_dbg(scan_dir, 'overlap=0 -> rollback half step, step_px=%d' % step_px)
        elif new >= 24 and step_px > 0:
            step_px = min(160, int(step_px * 1.15))
        elif new <= 8 and step_px > 0:
            step_px = min(160, int(step_px * 1.4))
        _bag_scroll_dbg(scan_dir, 'batch%d valid=%d new=%d overlap=%d next_step=%d'
                        % (batch, valid, new, overlap, step_px))
    # 合并导出（写 tools/scan/good.json，主进程轮询到新文件就会自动导入）
    out = {'artifacts': list(merged.values())}
    try:
        gp = os.path.join(scan_dir, 'good.json')
        with open(gp, 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False)
    except Exception as e:  # noqa
        _bag_status_write(scan_dir, {'gen': gen, 'phase': 'error', 'msg': '导出合并结果失败：%s' % e})
        return
    msg = '扫描完成：共 %d 件圣遗物，正在导入并分析…' % len(merged)
    if num > 0 and len(merged) < num:
        msg = ('扫描到 %d 件，比你填的总数 %d 件少 %d 件：可能滚动漏行或没筛 4★+5★，'
               '可核对后重新扫描。已先按 %d 件分析…' % (len(merged), num, num - len(merged), len(merged)))
    _bag_status_write(scan_dir, {'gen': gen, 'phase': 'done', 'batch': batch,
                                 'merged': len(merged), 'msg': msg})


def _maybe_run_bag_helper():
    """exe / 脚本以 --bag-scan-helper 提权重启后的入口：跑完分批扫描即退出。"""
    if '--bag-scan-helper' not in sys.argv:
        return False
    scan_dir = ''
    try:
        # 优先读命令行参数（提权进程不保证继承环境变量）；旧调用方式回退环境变量
        i = sys.argv.index('--bag-scan-helper')
        extra = sys.argv[i + 1:]
        if len(extra) >= 4:
            yas, scan_dir = extra[0], extra[1]
            num, gen = int(extra[2]), int(extra[3])
        else:
            yas = os.environ['TOOL_BAG_HELPER_YAS']
            scan_dir = os.environ['TOOL_BAG_HELPER_SCAN']
            num = int(os.environ.get('TOOL_BAG_HELPER_NUM') or 0)
            gen = int(os.environ.get('TOOL_BAG_HELPER_GEN') or 0)
        _bag_helper_scan(yas, scan_dir, num, gen)
    except Exception as e:  # noqa
        # 必须写回状态，否则主进程只能干等 15 分钟（表现为「进游戏等半天没反应」）
        try:
            _bag_status_write(scan_dir or _bag_scan_dir(),
                              {'gen': -1, 'phase': 'error',
                               'msg': '扫描 helper 启动失败：%s' % e})
        except Exception:
            pass
    return True


def _bag_scan_worker(gen):
    try:
        tool = bag_find().get('tools', {}).get('yas')
        if not tool:
            if not _bag_scan_set(gen, state='downloading', msg='本机没有 yas 扫描器，准备下载（约 51 MB，只下这一次）…'):
                return
            try:
                tool = bag_ensure_yas(_bag_dl_tracker(gen))
            except _BagCancelled:
                return
            except Exception as e:  # noqa
                _bag_scan_set(gen, state='error', msg=str(e))
                return
        if not _bag_scan_alive(gen):
            return
        num = _BAG_SCAN_RUN.get('number', 0)
        scan_dir = _bag_scan_dir()
        try:
            sf = os.path.join(scan_dir, 'stop.flag')
            if os.path.exists(sf):
                os.remove(sf)
        except Exception:
            pass
        t0 = time.time()
        if os.name == 'nt':
            # yas 走分屏 helper：每批只扫当前一屏（不翻页，绕开 yas 翻页跳屏丢件 / 尽头抽搐），
            # 批间 helper 自己滚屏并校验，合并去重后写 tools/scan/good.json。
            _bag_scan_set(gen, state='starting', tool=tool, started=t0, dl=None,
                          msg='正在请求管理员权限：先切出游戏点「用户账户控制」的「是」'
                              '（全屏游戏可能挡住弹窗），再回游戏，全程只弹这一次…')
            ok, err = _bag_spawn_helper(tool, scan_dir, num, gen)
            if not ok:
                _bag_scan_set(gen, state='error', msg=err)
                return
            if not _bag_scan_set(gen, state='scanning',
                                 msg='扫描器已启动（分屏自动翻页）：确认游戏停在「背包 → 圣遗物」页最顶部，'
                                     '扫描时别动鼠标键盘，扫完自动导入并分析…'):
                return
        else:
            params, cwd = _bag_scanner_cmd(tool, scan_dir, num)
            _bag_scan_set(gen, state='starting', tool=tool, started=t0, dl=None,
                          msg='正在启动扫描器…')
            argv = params
            ok, err = _bag_spawn_scanner(tool['path'], ' '.join(argv), cwd)
            if not ok:
                _bag_scan_set(gen, state='error', msg=err)
                return
            if not _bag_scan_set(gen, state='scanning',
                                 msg='扫描器已启动：在游戏里打开「背包 → 圣遗物」并拉到最顶；扫描时别动鼠标，扫完自动导入并分析…'):
                return
        deadline = time.time() + 15 * 60
        checks = 0
        last_batch_msg = ''
        while time.time() < deadline:
            time.sleep(0.6)
            if not _bag_scan_alive(gen):
                return
            # 转发 helper 的分屏进度
            st = _bag_status_read(scan_dir) if os.name == 'nt' else None
            if st and st.get('gen') in (gen, -1) and st.get('msg') and st.get('msg') != last_batch_msg:
                last_batch_msg = st.get('msg')
                _bag_scan_set(gen, msg=last_batch_msg)
                if st.get('phase') == 'error':
                    _bag_scan_set(gen, state='error', msg=last_batch_msg)
                    return
            hit = None
            try:
                for it in _bag_walk([scan_dir], ('.json',), 1, 200):
                    if it['mtime'] < t0 - 2:
                        continue
                    n = bag_probe_json(it['path'])
                    if n > 0 and (not hit or it['mtime'] > hit['mtime']):
                        hit = {'path': it['path'], 'name': os.path.basename(it['path']), 'dir': scan_dir,
                               'mtime': it['mtime'], 'time': time.strftime('%m-%d %H:%M', time.localtime(it['mtime'])),
                               'size': it['size'], 'count': n}
            except Exception:
                pass
            if hit:
                _bag_scan_set(gen, state='done', file=hit,
                              msg='已扫描到 %d 件圣遗物，正在导入并分析…' % hit['count'])
                return
            checks += 1
            if os.name == 'nt' and checks % 3 == 0 and time.time() - t0 > 9 and st is None:
                # helper 一直没有写过状态文件（可能提权被拒 / 没起来）——提前报错，不干等
                _bag_scan_set(gen, state='error',
                              msg='扫描 helper 没有响应（没弹出或没通过「用户账户控制」）：'
                                  '先 Alt+Tab 切出游戏，看有没有「用户账户控制」弹窗并点「是」，再重试一次。')
                return
        _bag_scan_set(gen, state='timeout',
                      msg='等了 15 分钟还没出现导出的 good.json，已停止等待；扫完后点「重新查找导出文件」。')
    except Exception as e:  # noqa
        _bag_scan_set(gen, state='error', msg='扫描失败：%s' % e)


# ---------------------------------------------------------------------------
# 心跳会话
# ---------------------------------------------------------------------------
def _cancel_exit():
    _EXIT['at'] = 0.0


def session_hello(cid):
    with _SESSION_LOCK:
        _ALIVE[cid] = time.time()
        if AUTO_EXIT:
            _EXIT['armed'] = True
        _cancel_exit()


def session_heartbeat(cid):
    with _SESSION_LOCK:
        _ALIVE[cid] = time.time()
        if AUTO_EXIT:
            _EXIT['armed'] = True
        _cancel_exit()


def session_bye(cid):
    with _SESSION_LOCK:
        _ALIVE.pop(cid, None)
        if AUTO_EXIT and _EXIT['armed'] and not _ALIVE:
            _EXIT['at'] = time.time() + BYE_GRACE


def page_touch():
    """有新请求加载页面（刷新 / 重新打开）时取消待执行的退出。"""
    with _SESSION_LOCK:
        _cancel_exit()


def session_wake():
    """第二个实例发现服务在跑、准备再开一个窗口时调用：把待执行的自动退出推迟 30 秒，
    给浏览器启动 + 加载页面留时间（新页面一加载就会取消退出）；若窗口始终没打开，30 秒后仍会退出。"""
    with _SESSION_LOCK:
        if AUTO_EXIT and _EXIT['armed'] and not _ALIVE and _EXIT['at']:
            _EXIT['at'] = time.time() + 30.0


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=resource_dir(), **kwargs)

    def log_message(self, fmt, *args):
        if os.environ.get('TOOL_DEBUG') == '1':
            try:
                note('[http] ' + (fmt % args))
            except Exception:
                pass

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, code, ctype, data, cache='no-store'):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', cache)
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception:
            pass

    def _send_html(self):
        try:
            body = load_html()
        except Exception as e:  # noqa
            return self._send_json(404, {'error': '找不到内嵌页面：%s' % e})
        return self._send_bytes(200, 'text/html; charset=utf-8', body)

    def _bag_local(self):
        """背包自动读取相关接口只允许本机回环地址访问。"""
        try:
            return bool(self.client_address) and self.client_address[0] in ('127.0.0.1', '::1')
        except Exception:
            return False

    def _send_favicon(self):
        p = os.path.join(resource_dir(), 'app.ico')
        try:
            with open(p, 'rb') as f:
                data = f.read()
        except Exception:
            return self._send_json(404, {'error': 'no icon'})
        return self._send_bytes(200, 'image/x-icon', data, cache='max-age=86400')

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == '/api/enka':
            qs = urllib.parse.parse_qs(u.query)
            uid = (qs.get('uid') or [''])[0].strip()
            if not (uid.isdigit() and len(uid) == 9):
                return self._send_json(200, {'error': 'UID 需为 9 位数字'})
            code, data = fetch_enka(uid)
            return self._send_json(code, data)
        if u.path == '/__ping':
            return self._send_json(200, {'ok': True, 'app': APP_NAME, 'version': APP_VERSION, 'bag': True})
        if u.path == '/__bag_find':
            if not self._bag_local():
                return self._send_json(403, {'ok': False, 'error': '仅限本机访问'})
            try:
                return self._send_json(200, bag_find())
            except Exception as e:  # noqa
                return self._send_json(200, {'ok': False, 'error': '查找失败：%s' % e})
        if u.path == '/__bag_file':
            if not self._bag_local():
                return self._send_json(403, {'ok': False, 'error': '仅限本机访问'})
            qs = urllib.parse.parse_qs(u.query)
            path = (qs.get('path') or [''])[0]
            try:
                data = bag_read_file(path)
            except ValueError as e:
                return self._send_json(400, {'ok': False, 'error': str(e)})
            except Exception as e:  # noqa
                return self._send_json(500, {'ok': False, 'error': '读取失败：%s' % e})
            return self._send_bytes(200, 'application/json; charset=utf-8', data)
        if u.path == '/__bag_scan':
            if not self._bag_local():
                return self._send_json(403, {'ok': False, 'error': '仅限本机访问'})
            return self._send_json(200, bag_scan_status())
        if u.path == '/favicon.ico':
            return self._send_favicon()
        if u.path == '/' or urllib.parse.unquote(u.path) == '/' + HTML_NAME:
            page_touch()
            return self._send_html()
        return super().do_GET()

    def _save_file(self):
        """把页面导出的 PNG 长图 / 配装 JSON 直接写到 D 盘，绕开浏览器下载目录。"""
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 64 * 1024 * 1024:
            return self._send_json(413, {'ok': False, 'error': '文件过大或为空'})
        try:
            obj = json.loads(self.rfile.read(n).decode('utf-8'))
        except Exception as e:  # noqa
            return self._send_json(400, {'ok': False, 'error': '请求解析失败：%s' % e})
        data = obj.get('data') or ''
        name = str(obj.get('name') or '')
        if data.lstrip().startswith('{'):
            ext = '.json'
            blob = data.encode('utf-8')
        else:
            ext = '.png'
            s = data.strip()
            if s.startswith('data:'):
                i = s.find(',')
                if i < 0:
                    return self._send_json(400, {'ok': False, 'error': '图片数据格式错误'})
                s = s[i + 1:]
            try:
                blob = base64.b64decode(s)
            except Exception:  # noqa
                return self._send_json(400, {'ok': False, 'error': '图片解码失败'})
            if not blob.startswith(b'\x89PNG\r\n\x1a\n'):
                return self._send_json(400, {'ok': False, 'error': '不是有效的 PNG 图片'})
        path = unique_export_path(export_dir(), safe_export_name(name, ext))
        try:
            with open(path, 'wb') as f:
                f.write(blob)
        except Exception as e:  # noqa
            return self._send_json(500, {'ok': False, 'error': '写入失败：%s' % e})
        note('导出已保存：%s（%d 字节）' % (path, len(blob)))
        return self._send_json(200, {'ok': True, 'path': path})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == '/__save':
            return self._save_file()
        if u.path in ('/__bag_launch', '/__bag_scan'):
            if not self._bag_local():
                return self._send_json(403, {'ok': False, 'error': '仅限本机访问'})
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = 0
            try:
                obj = json.loads((self.rfile.read(min(max(n, 0), 4096)) or b'{}').decode('utf-8', 'ignore'))
            except Exception:  # noqa
                obj = {}
            if u.path == '/__bag_launch':
                return self._send_json(200, bag_launch(obj.get('tool'), obj.get('number')))
            return self._send_json(200, bag_scan_stop() if obj.get('action') == 'stop' else bag_scan_start(obj))
        if u.path not in ('/__hello', '/__heartbeat', '/__bye', '/__wake'):
            return self._send_json(404, {'ok': False, 'error': 'not found'})
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except Exception:
            n = 0
        raw = self.rfile.read(min(max(n, 0), 256)) if n > 0 else b''
        cid = raw.decode('utf-8', 'ignore').strip()[:64] or 'anon'
        if u.path == '/__hello':
            session_hello(cid)
        elif u.path == '/__heartbeat':
            session_heartbeat(cid)
        elif u.path == '/__wake':
            session_wake()
        else:
            session_bye(cid)
        return self._send_json(200, {'ok': True})


class ToolServer(http.server.ThreadingHTTPServer):
    # Windows 上 SO_REUSEADDR 允许两个进程绑定同一端口（旧服务不被顶掉、请求随机落到其中一个）；
    # 关闭后端口被占用会正确顺延到 8766-8770。
    allow_reuse_address = (os.name != 'nt')
    daemon_threads = True

    def handle_error(self, request, client_address):
        # 浏览器提前断开连接等情况不刷堆栈
        pass


def _reaper(httpd):
    """每秒检查一次：最后一个页面关闭（或心跳过期）后自动关掉本地服务。"""
    while True:
        time.sleep(1.0)
        if not AUTO_EXIT:
            continue
        now = time.time()
        fire = False
        with _SESSION_LOCK:
            stale = [k for k, t in _ALIVE.items() if now - t > HEARTBEAT_STALE]
            for k in stale:
                _ALIVE.pop(k, None)
            if stale and _EXIT['armed'] and not _ALIVE and not _EXIT['at']:
                _EXIT['at'] = now + 1.0
            if _EXIT['armed'] and _EXIT['at'] and now >= _EXIT['at'] and not _ALIVE:
                _EXIT['at'] = 0.0
                _EXIT['armed'] = False
                fire = True
        if fire:
            note('页面已全部关闭，本地服务自动退出')
            try:
                httpd.shutdown()
            except Exception:
                pass
            return


def _port_open(port, timeout=0.04):
    """快速判断端口是否有服务在监听（Windows 上连未监听端口要等到超时，所以超时给得很短）。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((HOST, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def probe_running():
    """探测 8765-8770 上是否已有本工具的本地服务在跑，返回端口或 0。"""
    for p in range(PORT, PORT + PORT_TRIES):
        if not _port_open(p):
            continue
        try:
            with urllib.request.urlopen('http://%s:%d/__ping' % (HOST, p), timeout=0.8) as r:
                obj = json.loads(r.read(4096).decode('utf-8', 'ignore'))
            if isinstance(obj, dict) and obj.get('ok') and obj.get('app') == APP_NAME:
                return p
        except Exception:
            pass
        try:
            # 兼容旧版 server.py（启动服务.bat 起的服务没有 /__ping）
            with urllib.request.urlopen('http://%s:%d/api/enka?uid=' % (HOST, p), timeout=0.8) as r:
                raw = r.read(4096).decode('utf-8', 'ignore')
            if raw.lstrip().startswith('{') and 'UID' in raw and 'error' in raw:
                return p
        except Exception:
            pass
    return 0


def find_app_browser():
    """定位本机 Edge / Chrome 的可执行文件（应用窗口模式用）；找不到返回 None。"""
    cands = []
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')):
        if not base:
            continue
        cands.append(os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe'))
        cands.append(os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'))
    try:
        import winreg
        for exe in ('msedge.exe', 'chrome.exe'):
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    k = winreg.OpenKey(root, r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\\' + exe)
                    p = winreg.QueryValueEx(k, '')[0].strip().strip('"')
                    cands.append(p)
                except OSError:
                    pass
    except Exception:
        pass
    seen = set()
    for p in cands:
        if not p:
            continue
        low = p.lower()
        if low in seen:
            continue
        seen.add(low)
        if os.path.isfile(p):
            return p
    return None


def _screen_size():
    try:
        import ctypes
        u = ctypes.windll.user32
        return int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))
    except Exception:
        return 1920, 1080


def open_app_window(url):
    """用 Edge / Chrome 的「应用窗口」模式（--app）打开独立窗口：没有标签页、地址栏、工具栏，
    标题栏显示「查询角色面板工具」，窗口图标取自页面品牌标；沿用默认浏览器配置（UID / 历史快照共享）。
    成功返回 True。"""
    exe = find_app_browser()
    if not exe:
        note('未找到 Edge / Chrome，改用默认浏览器')
        return False
    sw, sh = _screen_size()
    w = max(960, min(1440, sw - 160))
    h = max(640, min(920, sh - 120))
    x = max(0, (sw - w) // 2)
    y = max(0, (sh - h) // 2)
    # 不指定 --user-data-dir：沿用系统默认的 Edge / Chrome 配置，和浏览器里打开是同一份本地数据
    # （保存的 UID、历史快照等直接可见，不会另起一份空白数据）。
    args = [
        exe,
        '--app=' + url,
        '--window-size=%d,%d' % (w, h),
        '--window-position=%d,%d' % (x, y),
        '--no-first-run',
        '--no-default-browser-check',
        '--disable-background-mode',
        '--disable-features=msEdgeOnRamp,msEdgeFRE',
    ]
    try:
        subprocess.Popen(args, close_fds=True)
        return True
    except Exception as e:  # noqa
        note('应用窗口启动失败：%r' % (e,))
        return False


def open_page(url):
    """用默认浏览器打开页面；返回是否成功。"""
    try:
        if webbrowser.open(url):
            return True
    except Exception:
        pass
    try:
        os.startfile(url)  # noqa  # 仅 Windows
        return True
    except Exception:
        return False


def wake_server(port):
    """叫醒正在等待自动退出的旧服务。"""
    try:
        req = urllib.request.Request('http://%s:%d/__wake' % (HOST, port), data=b'', method='POST')
        urllib.request.urlopen(req, timeout=1).read()
    except Exception:
        pass


_T0 = time.time()


def _timing(tag):
    """TOOL_TIMING=1 时记录启动耗时（排查慢启动用，不影响正常使用）。"""
    if os.environ.get('TOOL_TIMING') != '1':
        return
    note('[timing] %s: +%.0fms' % (tag, (time.time() - _T0) * 1000))


def main():
    for stream in (sys.stdout, sys.stderr):
        if stream is None:
            continue
        try:
            stream.reconfigure(errors='replace')
        except Exception:
            pass
    _timing('python-start')
    if _maybe_run_bag_helper():
        return 0

    html_path = os.path.join(resource_dir(), HTML_NAME)
    if not os.path.isfile(html_path):
        alert('找不到内嵌页面 %s，请重新生成 exe（python build_exe.py）。' % HTML_NAME)
        return 1

    no_ui = ('--no-browser' in sys.argv) or (os.environ.get('TOOL_NO_BROWSER') == '1')
    force_browser = ('--browser' in sys.argv) or (os.environ.get('TOOL_FORCE_BROWSER') == '1')

    # 已经开着一个本工具：直接再开一个应用窗口指向它，避免重复起服务、重复占端口
    running = probe_running()
    if running:
        url = 'http://%s:%d/' % (HOST, running)
        note('检测到「%s」已在运行：%s' % (APP_NAME, url))
        if not no_ui:
            wake_server(running)
            if force_browser or not open_app_window(url):
                open_page(url)
        return 0

    port = PORT
    httpd = None
    for _ in range(PORT_TRIES):
        try:
            httpd = ToolServer((HOST, port), Handler)
            break
        except OSError:
            port += 1
    if httpd is None:
        alert('端口 %d-%d 均被占用，请关闭占用程序后重试。' % (PORT, PORT + PORT_TRIES - 1))
        return 1

    url = 'http://%s:%d/' % (HOST, port)
    _timing('server-ready')
    note('%s v%s 本地服务已启动：%s' % (APP_NAME, APP_VERSION, url))
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()
    if AUTO_EXIT:
        threading.Thread(target=_reaper, args=(httpd,), daemon=True).start()

    if not no_ui:
        opened = False
        if not force_browser:
            opened = open_app_window(url)
        if not opened:
            opened = open_page(url)
        if not opened:
            alert('无法打开窗口或浏览器，请手动在浏览器访问：%s' % url)
            # 谁都没打开就没人会连接：60 秒内没有页面访问就自动退出，留足手动打开的时间
            with _SESSION_LOCK:
                if AUTO_EXIT:
                    _EXIT['armed'] = True
                    _EXIT['at'] = time.time() + 60.0

    try:
        srv_thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            httpd.shutdown()
        except Exception:
            pass
        try:
            httpd.server_close()
        except Exception:
            pass
    _timing('server-exit')
    return 0


if __name__ == '__main__':
    sys.exit(main())
