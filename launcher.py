# -*- coding: utf-8 -*-
"""
查询角色面板工具 · 单文件 exe 启动器（无控制台窗口版）
======================================================
由 build_exe.py 用 PyInstaller 打包为 查询角色面板工具.exe（--windowed，不弹黑框）：
- 内嵌成品 查询角色面板工具.html 与 Python 运行环境，目标机器无需安装 Python；
- 启动后在 127.0.0.1:8765 起一个本地服务（端口被占用则顺延 8766-8770），
  自动用默认浏览器打开页面；/api/enka?uid= 转发 Enka.Network 请求，规避跨域限制；
- 若本工具已在运行（检测到同一套本地服务），直接把浏览器切到已运行的页面，不重复起服务；
- 页面由本服务托管时会在末尾注入一段极小的“在场心跳”脚本：浏览器里关闭页面 / 关闭浏览器后，
  本地服务约 5 秒后自动退出（刷新、开多个标签页、切到别的页面都不会误退）；
  所有页面关闭后进程自己结束，不需要手动去任务管理器结束。

参数：--no-browser（或环境变量 TOOL_NO_BROWSER=1）不自动开浏览器（自动化测试用）。
环境变量：TOOL_NO_AUTOEXIT=1 禁用“页面全关自动退出”；TOOL_TIMING=1 记录启动耗时；
          TOOL_NO_MSGBOX=1 不弹错误提示框。日志写在 %LOCALAPPDATA%\\GenshinArtifactTool\\launcher.log。
本脚本只用标准库。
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
APP_VERSION = '1.1.0'
HTML_NAME = '查询角色面板工具.html'
HOST = '127.0.0.1'
PORT = 8765
PORT_TRIES = 6
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) character-panel-tool/1.1'
ENKA = 'https://enka.network/api/uid/'

# 页面关闭后的自动退出：最后一个页面发来 /__bye 后等 BYE_GRACE 秒（刷新 / 重开页面会取消），
# 页面异常消失（浏览器崩溃、强杀）时靠心跳超过 HEARTBEAT_STALE 秒兜底。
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
# 页面心跳：托管 HTML 时在 </body> 前注入一小段脚本（不改磁盘上的 HTML 文件）
# ---------------------------------------------------------------------------
INJECT_SCRIPT = (
    '<script>(function(){try{'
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
# 日志（无控制台时写文件；有控制台时同时打印）
# ---------------------------------------------------------------------------
_LOG_DIR = None


def _log_path():
    global _LOG_DIR
    if _LOG_DIR is None:
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
        _LOG_DIR = os.path.join(base, 'GenshinArtifactTool')
    return os.path.join(_LOG_DIR, 'launcher.log')


def note(msg):
    st = sys.stdout
    if st is not None:
        try:
            st.write(msg + '\n')
            st.flush()
        except Exception:
            pass
    try:
        d = os.path.dirname(_log_path())
        os.makedirs(d, exist_ok=True)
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
    """打包后为 PyInstaller 的解包目录（含内嵌 HTML）；源码直跑时为脚本所在目录。"""
    return getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))


def load_html():
    """读取内嵌页面并在 </body> 前注入心跳脚本（结果缓存在内存，只算一次）。"""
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
    """第二个实例发现服务在跑、准备打开浏览器时调用：把待执行的自动退出推迟 30 秒，
    给浏览器启动 + 加载页面留时间（新页面一加载就会取消退出）；若浏览器始终没打开，30 秒后仍会退出。"""
    with _SESSION_LOCK:
        if AUTO_EXIT and _EXIT['armed'] and not _ALIVE and _EXIT['at']:
            _EXIT['at'] = time.time() + 30.0


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=resource_dir(), **kwargs)

    def log_message(self, fmt, *args):
        # 无控制台环境 sys.stdout 为 None；只在调试时记录 /api/ 请求
        if os.environ.get('TOOL_DEBUG') == '1' and '/api/' in (self.path or ''):
            note('[api] %s' % (self.path,))

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self):
        try:
            body = load_html()
        except Exception as e:  # noqa
            return self._send_json(404, {'error': '找不到内嵌页面：%s' % e})
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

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
        if u.path == '/' or urllib.parse.unquote(u.path) == '/' + HTML_NAME:
            page_touch()
            return self._send_html()
        return super().do_GET()

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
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

    html_path = os.path.join(resource_dir(), HTML_NAME)
    if not os.path.isfile(html_path):
        alert('找不到内嵌页面 %s，请重新生成 exe（python build_exe.py）。' % HTML_NAME)
        return 1

    no_browser = ('--no-browser' in sys.argv) or (os.environ.get('TOOL_NO_BROWSER') == '1')

    # 已经开着一个本工具：直接打开它的页面，避免重复起服务、重复占端口
    running = probe_running()
    if running:
        url = 'http://%s:%d/' % (HOST, running)
        note('检测到「%s」已在运行：%s' % (APP_NAME, url))
        if not no_browser:
            # 旧页面可能刚关闭、服务正在等自动退出：先叫醒它，避免浏览器还没打开服务就退了
            try:
                req = urllib.request.Request('http://%s:%d/__wake' % (HOST, running), data=b'', method='POST')
                urllib.request.urlopen(req, timeout=1).read()
            except Exception:
                pass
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
    note('%s v%s 本地服务已启动：%s（关闭页面后自动退出）' % (APP_NAME, APP_VERSION, url))
    if AUTO_EXIT:
        threading.Thread(target=_reaper, args=(httpd,), daemon=True).start()
    if not no_browser:
        if not open_page(url):
            alert('无法自动打开浏览器，请手动在浏览器访问：%s' % url)
            # 浏览器没打开就没人会连接：60 秒内没有页面访问就自动退出，留足手动打开的时间
            with _SESSION_LOCK:
                if AUTO_EXIT:
                    _EXIT['armed'] = True
                    _EXIT['at'] = time.time() + 60.0
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            httpd.server_close()
        except Exception:
            pass
    _timing('server-exit')
    return 0


if __name__ == '__main__':
    sys.exit(main())
