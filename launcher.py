# -*- coding: utf-8 -*-
"""
查询角色面板工具 · 单文件 exe 启动器
=====================================
由 build_exe.py 用 PyInstaller 打包为 查询角色面板工具.exe：
- 内嵌成品 查询角色面板工具.html 与 Python 运行环境，目标机器无需安装 Python；
- 启动后在 127.0.0.1:8765 起一个本地服务（端口被占用则顺延 8766-8770），
  自动用默认浏览器打开页面；/api/enka?uid= 转发 Enka.Network 请求，规避跨域限制；
- 若本工具已在运行（检测到同一套本地服务），直接把浏览器切到已运行的页面，不重复起服务；
- 关闭控制台窗口（或按 Ctrl+C）即停止服务；本脚本只用标准库。

参数：--no-browser（或环境变量 TOOL_NO_BROWSER=1）不自动开浏览器（自动化测试用）。
"""
import http.server
import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

APP_NAME = '查询角色面板工具'
APP_VERSION = '1.0.0'
HTML_NAME = '查询角色面板工具.html'
HOST = '127.0.0.1'
PORT = 8765
PORT_TRIES = 6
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


def resource_dir():
    """打包后为 PyInstaller 的解包目录（含内嵌 HTML）；源码直跑时为脚本所在目录。"""
    return getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))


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
        super().__init__(*args, directory=resource_dir(), **kwargs)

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
        if u.path == '/__ping':
            return self._send_json(200, {'ok': True, 'app': APP_NAME, 'version': APP_VERSION})
        if u.path == '/':
            self.path = '/' + urllib.parse.quote(HTML_NAME)
        return super().do_GET()


class ToolServer(http.server.ThreadingHTTPServer):
    # Windows 上 SO_REUSEADDR 允许两个进程绑定同一端口（旧服务不被顶掉、请求随机落到其中一个）；
    # 关闭后端口被占用会正确顺延到 8766-8770。
    allow_reuse_address = (os.name != 'nt')
    daemon_threads = True

    def handle_error(self, request, client_address):
        # 浏览器提前断开连接等情况不刷堆栈
        pass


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


def note(msg):
    sys.stdout.write(msg + '\n')
    sys.stdout.flush()


_T0 = time.time()


def _timing(tag):
    """TOOL_TIMING=1 时打印启动耗时（排查慢启动用，不影响正常使用）。"""
    if os.environ.get('TOOL_TIMING') != '1':
        return
    note('[timing] %s: +%.0fms' % (tag, (time.time() - _T0) * 1000))


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors='replace')
        except Exception:
            pass
    _timing('python-start')

    html_path = os.path.join(resource_dir(), HTML_NAME)
    if not os.path.isfile(html_path):
        note('找不到内嵌页面 %s，请重新生成 exe（python build_exe.py）。' % HTML_NAME)
        try:
            input('按回车退出…')
        except Exception:
            pass
        return 1

    no_browser = ('--no-browser' in sys.argv) or (os.environ.get('TOOL_NO_BROWSER') == '1')

    # 已经开着一个本工具：直接打开它的页面，避免重复起服务、重复占端口
    running = probe_running()
    if running:
        url = 'http://%s:%d/' % (HOST, running)
        note('检测到「%s」已在运行：%s' % (APP_NAME, url))
        if not no_browser:
            try:
                webbrowser.open(url)
            except Exception:
                pass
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
        note('端口 %d-%d 均被占用，请关闭占用程序后重试。' % (PORT, PORT + PORT_TRIES - 1))
        try:
            input('按回车退出…')
        except Exception:
            pass
        return 1

    url = 'http://%s:%d/' % (HOST, port)
    _timing('server-ready')
    note('=' * 52)
    note('  %s v%s · 本地服务已启动' % (APP_NAME, APP_VERSION))
    note('  页面地址：' + url)
    note('  查询接口：' + url + 'api/enka?uid=你的UID')
    note('  关闭本窗口即停止服务')
    note('=' * 52)
    if not no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            httpd.server_close()
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
