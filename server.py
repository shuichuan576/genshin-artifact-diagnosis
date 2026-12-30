# -*- coding: utf-8 -*-
"""
查询角色面板工具 · 本地查询服务
- 静态托管 查询角色面板工具.html
- /api/enka?uid=xxxx  转发 Enka.Network 请求，规避浏览器跨域限制
仅使用 Python 标准库，无需安装任何依赖。
"""
import http.server
import json
import os
import sys
import time
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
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

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == '/api/enka':
            qs = urllib.parse.parse_qs(u.query)
            uid = (qs.get('uid') or [''])[0].strip()
            if not (uid.isdigit() and len(uid) == 9):
                return self._send_json(200, {'error': 'UID 需为 9 位数字'})
            code, data = fetch_enka(uid)
            return self._send_json(code, data)
        if u.path == '/':
            self.path = '/%E6%9F%A5%E8%AF%A2%E8%A7%92%E8%89%B2%E9%9D%A2%E6%9D%BF%E5%B7%A5%E5%85%B7.html'
        return super().do_GET()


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
