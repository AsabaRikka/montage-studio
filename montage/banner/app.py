"""Loopback-only app with a fresh port and scratch directory each launch."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import unquote, urlsplit
from montage.runtime import asset

from .stream import serve_video

BASE = Path(__file__).resolve().parent
TYPES = {'.js':'text/javascript','.css':'text/css','.html':'text/html'}
STATIC = {('/' if p.name=='index.html' else '/'+p.name):p
          for p in (BASE/'ui').iterdir() if p.is_file() and p.suffix in TYPES}
BRAND = {'/favicon.ico': (asset('ui/MontageStudio.ico'), 'image/x-icon'),
         '/logo.png': (asset('ui/logo.png'), 'image/png')}


class Handler(BaseHTTPRequestHandler):
    timeout = 60
    ancestors = "'none'"

    def log_message(self, fmt, *args):
        if args and str(args[0]).startswith('code'):
            super().log_message(fmt,*args)

    def reply(self, data, mime='application/json', status=200):
        if not isinstance(data,bytes):
            data = json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',f"default-src 'self'; media-src 'self' blob:; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors {self.ancestors}; base-uri 'none'; object-src 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionAbortedError,ConnectionResetError,BrokenPipeError):
            self.close_connection = True

    def do_GET(self):
        if self.path.startswith('/clip/') and self.headers.get('Host')==self.server.address:
            return serve_video(self)
        route = urlsplit(self.path).path
        if route in BRAND and self.headers.get('Host') == self.server.address:
            source, mime = BRAND[route]
            return self.reply(source.read_bytes(), mime)
        path = STATIC.get(route)
        if not path or self.headers.get('Host')!=self.server.address:
            return self.reply({},status=404)
        self.reply(path.read_bytes(),TYPES[path.suffix]+'; charset=utf-8')

    def do_POST(self):
        if (self.headers.get('Host')!=self.server.address or self.headers.get('X-Studio')!='local'
                or self.headers.get('Origin','http://'+self.server.address)!='http://'+self.server.address):
            return self.reply({'error':'仅支持本机工作台'},status=403)
        try:
            route = self.path.removeprefix('/api/')
            size = int(self.headers.get('Content-Length',-1))
            if route in ('video','picture') and 0<size<=16*1024**3:
                result = self.server.studio.upload(route,self.rfile,size,unquote(self.headers['X-Name']))
            elif 0<size<=2*1024**2:
                data = json.loads(self.rfile.read(size))
                if route=='quit':
                    if not self.server.begin_close():
                        raise ValueError('导出尚未结束')
                    threading.Thread(target=self.server.shutdown).start()
                    result = True
                elif route=='export':
                    with self.server.guard:
                        if self.server.closing.is_set():
                            raise ValueError('横幅工坊正在退出')
                        result = self.server.studio.api(route,data)
                else:
                    result = self.server.studio.api(route,data)
            else:
                raise ValueError('文件为空或超出限制，视频上限 16 GB')
        except Exception as exc:
            return self.reply({'error':str(exc) or type(exc).__name__},status=400)
        self.reply(result,'image/png' if isinstance(result,bytes) else 'application/json')


class Server(ThreadingHTTPServer):
    daemon_threads = False
    def server_bind(self):
        self.closing = threading.Event()
        self.guard = threading.Lock()
        super().server_bind()

    def begin_close(self):
        with self.guard:
            if self.studio.queue.snapshot()['active']:
                return False
            self.closing.set()
            return True
