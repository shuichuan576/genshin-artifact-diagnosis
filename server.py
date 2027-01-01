# -*- coding: utf-8 -*-
"""
查询角色面板工具 · 本地查询服务
- 静态托管 查询角色面板工具.html
- /api/enka?uid=xxxx  转发 Enka.Network 请求，规避浏览器跨域限制
- /__save  把导出的长图 PNG / 配装 JSON 直接写到 D 盘「查询角色面板工具\\面板图片」
仅使用 Python 标准库，无需安装任何依赖。
"""
import base64
import http.server
import json
import os
import re
import sys
import time
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

APP_NAME = '查询角色面板工具'
ROOT = os.path.dirname(os.path.abspath(__file__))
HTML_NAME = APP_NAME + '.html'
PAGE_INJECT = b'<script>window.__TOOL_LOCAL_BAG__=1;</script>'

try:  # 背包自动读取（查找 / 读取导出文件、启动扫描器）复用 launcher.py 里的实现
    import launcher as _bagmod
except Exception:  # noqa
    _bagmod = None
HOST = '127.0.0.1'
PORT = 8765
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) character-panel-tool/1.0'
ENKA = 'https://enka.network/api/uid/'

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


def export_dir():
    """导出目录：优先 D 盘，可用环境变量 TOOL_EXPORT_DIR 覆盖。"""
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
        fallback = os.path.join(ROOT, '面板图片')
        os.makedirs(fallback, exist_ok=True)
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

    def _serve_page(self):
        try:
            with open(os.path.join(ROOT, HTML_NAME), 'rb') as f:
                raw = f.read()
        except Exception as e:  # noqa
            return self._send_json(404, {'error': '找不到页面：%s' % e})
        i = raw.rfind(b'</body>')
        out = raw if i < 0 else raw[:i] + PAGE_INJECT + raw[i:]
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(out)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(out)
        except Exception:  # noqa
            pass

    def _bag_local(self):
        try:
            return bool(self.client_address) and self.client_address[0] in ('127.0.0.1', '::1')
        except Exception:  # noqa
            return False

    def _need_bagmod(self):
        self._send_json(503, {'ok': False, 'error': '自动读取模块不可用（缺少 launcher.py）'})

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == '/__ping':
            return self._send_json(200, {'ok': True, 'app': APP_NAME, 'bag': _bagmod is not None})
        if u.path == '/__bag_find':
            if not self._bag_local():
                return self._send_json(403, {'ok': False, 'error': '仅限本机访问'})
            if _bagmod is None:
                return self._need_bagmod()
            try:
                return self._send_json(200, _bagmod.bag_find())
            except Exception as e:  # noqa
                return self._send_json(200, {'ok': False, 'error': '查找失败：%s' % e})
        if u.path == '/__bag_file':
            if not self._bag_local():
                return self._send_json(403, {'ok': False, 'error': '仅限本机访问'})
            if _bagmod is None:
                return self._need_bagmod()
            qs = urllib.parse.parse_qs(u.query)
            path = (qs.get('path') or [''])[0]
            try:
                data = _bagmod.bag_read_file(path)
            except ValueError as e:
                return self._send_json(400, {'ok': False, 'error': str(e)})
            except Exception as e:  # noqa
                return self._send_json(500, {'ok': False, 'error': '读取失败：%s' % e})
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            try:
                self.wfile.write(data)
            except Exception:  # noqa
                pass
            return
        if u.path == '/__bag_scan':
            if not self._bag_local():
                return self._send_json(403, {'ok': False, 'error': '仅限本机访问'})
            if _bagmod is None:
                return self._need_bagmod()
            try:
                return self._send_json(200, _bagmod.bag_scan_status())
            except Exception as e:  # noqa
                return self._send_json(500, {'ok': False, 'error': '查询扫描状态失败：%s' % e})
        if u.path == '/api/enka':
            qs = urllib.parse.parse_qs(u.query)
            uid = (qs.get('uid') or [''])[0].strip()
            if not (uid.isdigit() and len(uid) == 9):
                return self._send_json(200, {'error': 'UID 需为 9 位数字'})
            code, data = fetch_enka(uid)
            return self._send_json(code, data)
        if u.path == '/' or urllib.parse.unquote(u.path) == '/' + HTML_NAME:
            return self._serve_page()
        return super().do_GET()

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path in ('/__bag_launch', '/__bag_scan'):
            if not self._bag_local():
                return self._send_json(403, {'ok': False, 'error': '仅限本机访问'})
            if _bagmod is None:
                return self._need_bagmod()
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = 0
            try:
                obj = json.loads((self.rfile.read(min(max(n, 0), 4096)) or b'{}').decode('utf-8', 'ignore'))
            except Exception:  # noqa
                obj = {}
            if u.path == '/__bag_launch':
                return self._send_json(200, _bagmod.bag_launch(obj.get('tool'), obj.get('number')))
            try:
                if obj.get('action') == 'stop':
                    return self._send_json(200, _bagmod.bag_scan_stop())
                return self._send_json(200, _bagmod.bag_scan_start(obj))
            except Exception as e:  # noqa
                return self._send_json(500, {'ok': False, 'error': '启动扫描失败：%s' % e})
        if u.path != '/__save':
            return self._send_json(404, {'ok': False, 'error': 'not found'})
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
        sys.stdout.write('[save] %s（%d 字节）\n' % (path, len(blob)))
        sys.stdout.flush()
        return self._send_json(200, {'ok': True, 'path': path})


class LocalServer(http.server.ThreadingHTTPServer):
    # Windows 上 SO_REUSEADDR 允许两个进程同时绑定同一端口（旧服务不会被顶掉，请求随机落到其中一个）；
    # 关闭它后端口被占用时会正确顺延到 8766-8770。
    allow_reuse_address = (os.name != 'nt')
    daemon_threads = True


def main():
    port = PORT
    httpd = None
    for i in range(6):
        try:
            httpd = LocalServer((HOST, port), Handler)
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
