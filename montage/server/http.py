from __future__ import annotations
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
import json
import logging
import mimetypes
from pathlib import Path
import re
from urllib.parse import parse_qs, quote, urlsplit
from montage.planning.rules import parse_instruction
from montage.runtime import ROOT, asset
from montage.server.media import VIDEO_TYPES, AUDIO_TYPES
from montage.server.errors import RequestError


HOST = '127.0.0.1'
STATIC = {'/': ROOT/'web'/'index.html', '/library.js': ROOT/'web'/'library.js',
          '/app.js': ROOT/'web'/'app.js',
          '/style.css': ROOT/'web'/'style.css', '/logo.png': asset('ui/logo.png')}
STATIC.update({f'/icons/{name}.svg': asset(f'ui/tabler/{name}.svg') for name in
               ('video', 'music', 'plus', 'folder', 'player-play', 'history', 'arrows-shuffle',
                'layout-grid', 'adjustments-horizontal', 'moon', 'sun')})


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def __init__(self, app, *args, **kwargs):
        self.app = app
        super().__init__(*args, **kwargs)

    def setup(self):
        super().setup()
        self.connection.settimeout(60)

    def log_message(self, *_):
        pass

    def respond(self, status, mime, length, **headers):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(length))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'")
        for name, value in headers.items():
            self.send_header(name.replace('_', '-'), str(value))
        self.end_headers()

    def json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.respond(status, 'application/json; charset=utf-8', len(body))
        if self.command != 'HEAD':
            self.wfile.write(body)

    def payload(self):
        length = self.length()
        if self.headers.get_content_type() != 'application/json' or length > 180_000:
            raise RequestError('请求格式无效。')
        try:
            data = json.loads(self.rfile.read(length))
        except (ValueError, UnicodeError) as exc:
            raise RequestError('请求内容无法解析。') from exc
        if not isinstance(data, dict):
            raise RequestError('请求内容须为对象。')
        return data

    def length(self):
        raw = self.headers.get('Content-Length', '')
        if self.headers.get('Transfer-Encoding') or not re.fullmatch(r'[0-9]{1,12}', raw):
            raise RequestError('缺少有效的文件长度。', 411)
        return int(raw)

    def file(self, path, mime=None, download=False):
        if not path.is_file():
            raise RequestError('文件不存在。', 404)
        with path.open('rb') as source:
            size = path.stat().st_size
            start, end = 0, size-1
            headers = {'Accept_Ranges':'bytes'}
            if download:
                headers['Content_Disposition'] = "attachment; filename*=UTF-8''"+quote(path.name)
            value = self.headers.get('Range')
            if value:
                match = re.fullmatch(r'bytes=([0-9]{0,20})-([0-9]{0,20})', value)
                if match and match[1]:
                    start = int(match[1])
                    if match[2]:
                        end = min(end, int(match[2]))
                elif match and match[2]:
                    start = max(0, size-int(match[2]))
                else:
                    start = size
                if start >= size or end < start:
                    self.respond(416, 'text/plain', 0, Content_Range=f'bytes */{size}')
                    return
                headers['Content_Range'] = f'bytes {start}-{end}/{size}'
            length = end-start+1
            self.respond(206 if value else 200, mime or mimetypes.guess_type(path.name)[0] or 'application/octet-stream',
                         length, **headers)
            if self.command == 'HEAD':
                return
            source.seek(start)
            while length:
                block = source.read(min(length, 1024**2))
                if not block:
                    break
                self.wfile.write(block)
                length -= len(block)

    def dispatch(self):
        host = f'{HOST}:{self.server.server_port}'
        if self.headers.get('Host') != host or (self.headers.get('Origin') and self.headers['Origin'] != f'http://{host}') or self.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise RequestError('只允许从本机工作台访问。', 403)
        uri = urlsplit(self.path)
        path = uri.path
        if self.command in ('GET', 'HEAD'):
            if path in STATIC:
                return self.file(STATIC[path])
            with self.app.store() as store:
                if path == '/api/state':
                    return self.json(dict(assets=[self.app.public(x) for x in self.app.catalog(store).values()],
                                          batches=self.app.batches(store)))
                if path == '/api/history':
                    rows = store.db.execute('SELECT game,a,b,completed,output,batch,number FROM history '
                                            'ORDER BY completed DESC LIMIT 1000')
                    return self.json([dict(game=g,a=a,b=b,completed=t,name=Path(o).name,url=f'/output/{bid}/{n}')
                                      for g,a,b,t,o,bid,n in rows])
                match = re.fullmatch(r'/api/batches/([0-9a-f]{32})', path)
                if match:
                    return self.json(self.app.detail(store, match[1]))
                match = re.fullmatch(r'/media/(a|b|music)/([0-9a-f]{64})', path)
                if match:
                    item = self.app.catalog(store).get(match.groups())
                    if item:
                        media = Path(item['path']).resolve()
                        if media.is_relative_to(self.app.media):
                            return self.file(media, (AUDIO_TYPES | VIDEO_TYPES)[media.suffix[1:]])
                match = re.fullmatch(r'/thumbnail/(a|b)/([0-9a-f]{64})', path)
                if match:
                    row = store.db.execute('SELECT info FROM web_media WHERE role=? AND id=?',match.groups()).fetchone()
                    if row:
                        return self.file(self.app.thumbnail(json.loads(row[0])), 'image/jpeg')
                match = re.fullmatch(r'/output/([0-9a-f]{32})/([0-9]{1,3})', path)
                if match:
                    row = store.db.execute("SELECT output FROM jobs WHERE batch=? AND number=? AND status='complete'",
                                           (match[1], int(match[2]))).fetchone()
                    output = Path(row[0]).resolve() if row else None
                    if output and output.is_relative_to(self.app.exports):
                        return self.file(output, 'video/mp4', download=uri.query=='download=1')
        elif self.command == 'POST':
            if self.headers.get('Origin') != f'http://{host}':
                raise RequestError('请从本机工作台提交操作。', 403)
            match = re.fullmatch(r'/api/upload/(a|b|music)', path)
            if match:
                if self.headers.get_content_type() != 'application/octet-stream':
                    raise RequestError('上传格式不正确。')
                name = parse_qs(uri.query).get('name', [''])[0]
                return self.json(self.app.upload(match[1], name, self.rfile, self.length()), 201)
            data = self.payload()
            if path == '/api/plan':
                return self.json(self.app.plan(data))
            if path == '/api/capacity':
                return self.json(self.app.plan(data, capacity_only=True))
            if path == '/api/parse':
                instruction, size = data.get('text'), data.get('size')
                if not isinstance(instruction,str) or len(instruction) > 2000 or type(size) is not int or not 0 <= size <= 1000:
                    raise RequestError('规则文字或素材数量不合法。')
                return self.json(parse_instruction(instruction,size))
            if path == '/api/export':
                return self.json(self.app.start(data.get('token'),data.get('immediate') is not False), 201)
            match = re.fullmatch(r'/api/remove/(a|b|music)/([0-9a-f]{64})', path)
            if match:
                return self.json(self.app.remove(*match.groups()))
            match = re.fullmatch(r'/api/batches/([0-9a-f]{32})/(pause|resume|continue|abandon)', path)
            if match:
                return self.json(self.app.action(*match.groups()))
        raise RequestError('找不到这个地址。', 404)

    def handle_request(self):
        try:
            self.dispatch()
        except (ConnectionError, TimeoutError):
            pass
        except ValueError as exc:
            self.json(dict(error=str(exc)), getattr(exc, 'status', 400))
        except Exception:
            logging.exception('Web request failed')
            self.json(dict(error='本机服务处理失败，请查看启动窗口日志。'), HTTPStatus.INTERNAL_SERVER_ERROR)

    do_GET = do_HEAD = do_POST = handle_request
