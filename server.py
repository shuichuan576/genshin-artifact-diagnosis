# -*- coding: utf-8 -*-
"""
查询角色面板工具 · 本地查询服务
- 静态托管 查询角色面板工具.html
- /api/enka?uid=xxxx            转发 Enka.Network 请求，规避浏览器跨域限制
- /api/gacha/cache              扫描本机原神缓存 / 日志里的祈愿记录链接（authkey）
- /api/gacha/page               转发祈愿记录 API（分页），供页内抽卡分析读取全部记录
仅使用 Python 标准库，无需安装任何依赖；所有请求只从本机发往 Enka / 米哈游官方接口。
"""
import ctypes
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import time
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
HOST = '127.0.0.1'
PORT = 8765
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) character-panel-tool/1.0'
ENKA = 'https://enka.network/api/uid/'

# 祈愿记录接口（国服 / 国际服）
GACHA_API = {
    'cn': 'https://public-operation-hk4e.mihoyo.com/gacha_info/api/getGachaLog',
    'os': 'https://hk4e-api-os.hoyoverse.com/gacha_info/api/getGachaLog',
}
# 仅测试用：把祈愿分页请求指向本地 mock（正式运行不要设置）
GACHA_API_OVERRIDE = os.environ.get('GACHA_API_OVERRIDE', '').strip()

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


# ============================ 祈愿记录（抽卡分析） ============================

def _clean_url_text(s):
    s = s.replace('\\u0026', '&').replace('\\/', '/').replace('&amp;', '&')
    s = s.replace('\x01', '').replace('\x00', '')
    return s.strip().strip('"\'')


def _extract_query(url):
    """从祈愿页面链接 / 抽卡 API 链接中取出 authkey 等查询参数。"""
    u = _clean_url_text(url)
    m = re.search(r'https?://[^\s"\'<>]+', u)
    if m:
        u = m.group(0)
    p = urllib.parse.urlsplit(u)
    q = p.query
    # 有些版本把参数放在 #/log?... 里
    if 'authkey=' not in q and p.fragment and 'authkey=' in p.fragment:
        frag = p.fragment
        q = frag.split('?', 1)[1] if '?' in frag else frag
    if not q or 'authkey=' not in q:
        raise ValueError('链接里没有 authkey 参数（请复制完整的祈愿历史链接）')
    pairs = urllib.parse.parse_qsl(q, keep_blank_values=True)
    if not any(k == 'authkey' and v for k, v in pairs):
        raise ValueError('链接里的 authkey 为空')
    return pairs, (p.hostname or ''), u


def gacha_endpoint(url):
    """把缓存里的页面链接 / API 链接规范化为官方抽卡 API 地址（保留原查询参数）。"""
    pairs, host, full = _extract_query(url)
    if GACHA_API_OVERRIDE:
        return GACHA_API_OVERRIDE + '?' + urllib.parse.urlencode(pairs)
    gb = dict(pairs).get('game_biz', '')
    overseas = ('hoyoverse' in host or 'webstatic-sea' in full or 'hk4e-api-os' in full
                or gb.startswith('hk4e_global') or gb.startswith('hk4e_os'))
    base = GACHA_API['os' if overseas else 'cn']
    return base + '?' + urllib.parse.urlencode(pairs)


def _gacha_page(url, gacha_type, end_id, page=1, size=20):
    api = gacha_endpoint(url)
    p = urllib.parse.urlsplit(api)
    pairs = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
             if k not in ('gacha_type', 'page', 'size', 'lang', 'end_id')]
    pairs += [('gacha_type', str(gacha_type)), ('page', str(page)), ('size', str(size)),
              ('lang', 'zh-cn'), ('end_id', str(end_id))]
    full = p.scheme + '://' + p.netloc + p.path + '?' + urllib.parse.urlencode(pairs)
    req = urllib.request.Request(full, headers={
        'User-Agent': UA,
        'Accept': 'application/json, text/plain, */*',
        'Accept-Encoding': 'identity',
        'Referer': 'https://webstatic.mihoyo.com/',
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode('utf-8', 'ignore')
    except urllib.error.HTTPError as e:
        return {'ok': False, 'retcode': e.code, 'error': '祈愿接口返回 HTTP ' + str(e.code)}
    except Exception as e:  # noqa
        return {'ok': False, 'retcode': -1, 'error': '无法连接祈愿接口：' + str(e)}
    try:
        obj = json.loads(raw)
    except Exception:
        return {'ok': False, 'retcode': -2, 'error': '祈愿接口返回了无法解析的内容'}
    retcode = obj.get('retcode', 0)
    if retcode != 0:
        msg = str(obj.get('message') or '')
        low = msg.lower()
        if 'authkey' in low and ('timeout' in low or 'expire' in low or 'invalid' in low) or retcode in (-101, -100):
            err = '祈愿链接已过期（authkey timeout）：请在游戏内重新打开一次「祈愿 → 历史记录」后再更新'
        elif 'visit too frequently' in low or retcode == -110:
            err = '请求过于频繁，请稍等片刻再试'
        else:
            err = '祈愿接口返回错误：' + (msg or ('retcode ' + str(retcode)))
        return {'ok': False, 'retcode': retcode, 'message': msg, 'error': err}
    data = obj.get('data') or {}
    return {
        'ok': True,
        'list': data.get('list') or [],
        'page': data.get('page'),
        'size': data.get('size'),
        'total': data.get('total'),
        'region_time_zone': data.get('region_time_zone'),
    }


# ---- 本机游戏缓存扫描 ----

_URL_RE = re.compile(rb'https?://[^\x00\s"\'<>\\]+')


def _read_file_bytes(path):
    """读取文件；被游戏占用时用 Win32 CopyFileW 绕开共享锁。"""
    try:
        with open(path, 'rb') as f:
            return f.read()
    except PermissionError:
        tmp = os.path.join(tempfile.gettempdir(), 'gi_gacha_%s.bin' % uuid.uuid4().hex)
        try:
            ok = False
            if os.name == 'nt':
                try:
                    ok = bool(ctypes.windll.kernel32.CopyFileW(path, tmp, False))
                except Exception:
                    ok = False
            if not ok:
                shutil.copyfile(path, tmp)
            with open(tmp, 'rb') as f:
                return f.read()
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
    except OSError:
        return b''


def _extract_urls_from_bytes(data):
    out = []
    if not data:
        return out
    for m in _URL_RE.finditer(data):
        try:
            s = _clean_url_text(m.group(0).decode('utf-8', 'ignore'))
        except Exception:
            continue
        low = s.lower()
        if 'authkey=' not in low:
            continue
        if ('getgachalog' not in low) and ('e20190909gacha' not in low) and ('webview_gacha' not in low):
            continue
        out.append(s)
    return out


def _local_low_roots():
    home = os.path.expanduser('~')
    roots = []
    for vendor in ('miHoYo', 'HoYoverse'):
        for game in ('原神', 'Genshin Impact'):
            p = os.path.join(home, 'AppData', 'LocalLow', vendor, game)
            if os.path.isdir(p):
                roots.append(p)
    return roots


def _game_data_roots():
    """从 output_log.txt 里找到游戏安装目录（GenshinImpact_Data / YuanShen_Data 的父目录）。"""
    out = []
    for root in _local_low_roots():
        for logname in ('output_log.txt', 'output_log.txt.last'):
            lp = os.path.join(root, logname)
            if not os.path.isfile(lp):
                continue
            b = _read_file_bytes(lp)
            if not b:
                continue
            txt = b.decode('utf-8', 'ignore')
            if len(txt) < 50:
                txt = b.decode('mbcs', 'ignore')
            for m in re.finditer(r'([A-Za-z]:[\\/].+?(?:GenshinImpact_Data|YuanShen_Data))', txt):
                d = m.group(1).replace('\\', '/')
                if os.path.isdir(d) and d not in out:
                    out.append(d)
            # 日志本身有时直接写着祈愿链接
    return out


def scan_gacha_cache():
    """扫描本机原神缓存 / 日志中的祈愿记录链接，返回按新旧排序的候选列表。"""
    candidates = []  # (score, url, source, mtime)
    seen = set()

    def add_url(u, source, mtime):
        try:
            norm = gacha_endpoint(u)
            pairs = urllib.parse.parse_qsl(urllib.parse.urlsplit(norm).query, keep_blank_values=True)
            d = dict(pairs)
            key = (d.get('authkey') or '')[:64] + '|' + (d.get('game_biz') or '')
            if not d.get('authkey') or key in seen:
                return
            seen.add(key)
            # timestamp 越大越新；没有就用文件时间
            try:
                ts = int(d.get('timestamp') or 0)
            except ValueError:
                ts = 0
            candidates.append({
                'url': norm,
                'source': source,
                'mtime': mtime,
                'ts': ts,
                'region': d.get('region') or '',
                'game_biz': d.get('game_biz') or '',
                'time': time.strftime('%Y-%m-%d %H:%M', time.localtime(mtime)) if mtime else '',
            })
        except Exception:
            pass

    # 1) webCaches/*/Cache/Cache_Data/data_2（主要来源）
    data_files = []
    for gd in _game_data_roots():
        wc = os.path.join(gd, 'webCaches')
        if not os.path.isdir(wc):
            continue
        try:
            for ver in os.listdir(wc):
                p = os.path.join(wc, ver, 'Cache', 'Cache_Data', 'data_2')
                if os.path.isfile(p):
                    data_files.append(p)
        except OSError:
            pass
        p = os.path.join(wc, 'Cache', 'Cache_Data', 'data_2')
        if os.path.isfile(p):
            data_files.append(p)
    # 也扫 LocalLow 下的其他 data_2（旧版 / 云游戏）
    for lr in _local_low_roots():
        try:
            for sub in os.listdir(lr):
                if not sub.lower().startswith('webcache') and sub != 'webCaches':
                    continue
                base = os.path.join(lr, sub)
                for root, dirs, files in os.walk(base):
                    if root[len(base):].count(os.sep) > 5:
                        dirs[:] = []
                        continue
                    if 'data_2' in files:
                        data_files.append(os.path.join(root, 'data_2'))
        except OSError:
            pass
    # 去重 + 按修改时间倒序，最多取最近 12 个缓存文件
    uniq = []
    for p in data_files:
        try:
            uniq.append((os.path.getmtime(p), p))
        except OSError:
            pass
    uniq.sort(reverse=True)
    for mt, p in uniq[:12]:
        b = _read_file_bytes(p)
        urls = _extract_urls_from_bytes(b)
        # 每个缓存里可能有多条，取最后几条
        for u in urls[-6:]:
            add_url(u, '游戏缓存 · ' + os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(p)))), mt)

    # 2) 游戏日志 / 云游戏日志（直接包含祈愿链接的情况）
    for lr in _local_low_roots():
        for f in ('output_log.txt', 'output_log.txt.last', 'LocalLog.log'):
            p = os.path.join(lr, f)
            if os.path.isfile(p):
                mt = os.path.getmtime(p)
                for u in _extract_urls_from_bytes(_read_file_bytes(p))[-4:]:
                    add_url(u, '游戏日志 · ' + f, mt)
        logs = os.path.join(lr, 'logs')
        if os.path.isdir(logs):
            try:
                for f in os.listdir(logs)[:20]:
                    p = os.path.join(logs, f)
                    if os.path.isfile(p) and os.path.getsize(p) < 20 * 1024 * 1024:
                        for u in _extract_urls_from_bytes(_read_file_bytes(p))[-3:]:
                            add_url(u, '游戏日志 · ' + f, os.path.getmtime(p))
            except OSError:
                pass
    home = os.path.expanduser('~')
    for vendor in ('miHoYo', ''):
        cloud = os.path.join(home, 'AppData', 'Local', vendor, 'GenshinImpactCloudGame') if vendor else \
            os.path.join(home, 'AppData', 'Local', 'GenshinImpactCloudGame')
        for sub in ('logs', 'config/logs'):
            d = os.path.join(cloud, sub)
            if not os.path.isdir(d):
                continue
            try:
                for f in os.listdir(d)[:20]:
                    p = os.path.join(d, f)
                    if os.path.isfile(p) and os.path.getsize(p) < 30 * 1024 * 1024:
                        for u in _extract_urls_from_bytes(_read_file_bytes(p))[-3:]:
                            add_url(u, '云游戏日志 · ' + f, os.path.getmtime(p))
            except OSError:
                pass

    # 排序：时间戳最新优先，其次文件时间
    candidates.sort(key=lambda x: (x['ts'], x['mtime']), reverse=True)
    # 不把完整 authkey 返回给页面展示用字段；url 供本机服务拉取记录
    return candidates[:8]


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def log_message(self, fmt, *args):
        if '/api/' in (self.path or ''):
            sys.stdout.write('[api] %s\n' % (self.path,))
            sys.stdout.flush()

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 2 * 1024 * 1024:
            return {}
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode('utf-8'))
        except Exception:
            return {}

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == '/api/enka':
            qs = urllib.parse.parse_qs(u.query)
            uid = (qs.get('uid') or [''])[0].strip()
            if not (uid.isdigit() and len(uid) == 9):
                return self._send_json(200, {'error': 'UID 需为 9 位数字'})
            code, data = fetch_enka(uid)
            return self._send_json(code, data)
        if u.path == '/api/gacha/cache':
            try:
                items = scan_gacha_cache()
            except Exception as e:  # noqa
                return self._send_json(200, {'ok': False, 'items': [], 'error': '扫描本机缓存失败：' + str(e)})
            return self._send_json(200, {'ok': True, 'items': items})
        if u.path == '/':
            self.path = '/%E6%9F%A5%E8%AF%A2%E8%A7%92%E8%89%B2%E9%9D%A2%E6%9D%BF%E5%B7%A5%E5%85%B7.html'
        return super().do_GET()

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == '/api/gacha/page':
            body = self._read_json_body()
            url = (body.get('url') or '').strip()
            if not url:
                return self._send_json(200, {'ok': False, 'retcode': -3, 'error': '缺少祈愿链接'})
            if len(url) > 4000:
                return self._send_json(200, {'ok': False, 'retcode': -4, 'error': '链接过长'})
            gtype = str(body.get('gacha_type') or '301')
            end_id = str(body.get('end_id') or '0')
            page = int(body.get('page') or 1)
            size = int(body.get('size') or 20)
            res = _gacha_page(url, gtype, end_id, page, size)
            return self._send_json(200, res)
        if u.path == '/api/gacha/cache':
            # 可选：直接按缓存候选顺序拉一页（url 仍由前端传入，方便逐个尝试）
            body = self._read_json_body()
            url = (body.get('url') or '').strip()
            if not url:
                return self._send_json(200, {'ok': False, 'error': '缺少祈愿链接'})
            res = _gacha_page(url, str(body.get('gacha_type') or '301'), str(body.get('end_id') or '0'),
                              int(body.get('page') or 1), int(body.get('size') or 20))
            return self._send_json(200, res)
        return self._send_json(404, {'ok': False, 'error': 'not found'})


class GachaHTTPServer(http.server.ThreadingHTTPServer):
    # Windows 上 SO_REUSEADDR 允许两个进程绑定同一端口（旧服务不会被顶掉，
    # 请求会随机落到其中一个）；关闭它后端口被占用时会正确顺延到 8766-8770。
    allow_reuse_address = (os.name != 'nt')
    daemon_threads = True


def main():
    port = PORT
    httpd = None
    for i in range(6):
        try:
            httpd = GachaHTTPServer((HOST, port), Handler)
            break
        except OSError:
            port += 1
    if httpd is None:
        print('端口 8765-8770 均被占用，请关闭占用程序后重试。')
        input('按回车退出…')
        return
    url = 'http://%s:%d/' % (HOST, port)
    print('=' * 52)
    print('  查询角色面板工具 · 本地服务已启动')
    print('  页面地址：' + url)
    print('  查询接口：' + url + 'api/enka?uid=你的UID')
    print('  抽卡分析：' + url + 'api/gacha/cache')
    print('  关闭本窗口即停止服务')
    print('=' * 52)
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
