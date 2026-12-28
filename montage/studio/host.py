"""One loopback origin for the mixer, approved media and the embedded editor."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import sleep
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from montage import DISPLAY_VERSION, __version__
from montage.batch.session import Batch
from montage.banner.app import Handler as EditorHandler, Server, STATIC, TYPES
from montage.banner.studio import Studio
from montage.export.service import scan
from montage.server.http import Handler as FileHandler
from montage.server.media import VIDEO_TYPES
from .catalog import Catalog
from .jobs import Jobs
from .picker import choose_paths

UI = Path(__file__).parent/'ui'
PAGES = {'/mix/'+p.name: p for p in UI.iterdir() if p.suffix in TYPES}
PAGES['/'] = UI/'index.html'
PAGES.update({'/mix/batch/'+p.name:p for p in (UI/'batch').iterdir() if p.suffix in TYPES})


class Workspace:
    def __init__(self, root, temp, web=False):
        self.catalog = Catalog(root, web)
        self.jobs = Jobs(self.catalog)
        self.batch = Batch(temp,self.catalog.output)
        self.editor = Studio(root, temp, self.catalog.output/'横幅成片')
        self.command = Lock()
        self.temp = temp
        self.web = web

    def ticket(self, keys):
        if not isinstance(keys, list) or not 1 <= len(keys) <= 500:
            raise ValueError('请选择 1 至 500 条成片')
        paths = [self.catalog.media(k, False) for k in keys]
        entries = []
        for p in paths:
            key = uuid4().hex
            self.editor.selected[key] = p
            entries.append(dict(key=key, name=p.name))
        ticket = uuid4().hex
        self.editor.inbox[ticket] = entries
        return ticket

    def choose(self, kind, role):
        if self.web or kind not in ('output', 'files', 'folder'):
            raise ValueError('此操作仅用于桌面版')
        paths = choose_paths(self.temp, kind, self.catalog.output)
        if not paths:
            return {}
        if kind == 'output':
            q = self.editor.queue
            with q.lock:
                if q.state['active']:
                    raise ValueError('请先等待横幅导出完成')
                self.catalog.output = Path(paths[0])
                self.catalog.save()
                q.root = q.folder = self.catalog.output/'横幅成片'
            return {}
        if kind == 'folder':
            paths = [p for p in Path(paths[0]).rglob('*') if p.is_file()
                     and p.suffix[1:].lower() in VIDEO_TYPES]
        if not paths:
            raise ValueError('文件夹中没有支持的视频')
        scanned = scan(paths, role)
        return dict(keys=self.catalog.add(role, scanned['assets']), errors=scanned['errors'][:4])

    def action(self, route, data):
        jobs = self.jobs
        if route.startswith('batch/'):
            pick = None if self.web else lambda k,p: choose_paths(self.temp,k,p)
            return self.batch.action(route[6:],data,pick)
        if route == 'covers':
            return self.catalog.covers.get(data['keys'])
        if route == 'queue':
            return jobs.queue(max(0,int(data.get('offset',0))))
        if route == 'state':
            with jobs.lock:
                return jobs.state.copy()
        if route == 'cancel':
            jobs.stop.set()
            return {}
        if route == 'history':
            return jobs.history()
        if route == 'catalog':
            return dict(self.catalog.view(), version=__version__, displayVersion=DISPLAY_VERSION, web=self.web)
        if route == 'banner':
            return self.ticket(data['keys'])
        if route == 'open':
            folder = self.catalog.output
            if data.get('key'):
                folder = self.catalog.media(data['key'], False).parent
            if not folder.is_dir():
                raise ValueError('尚无成片，请先完成混剪')
            os.startfile(folder)
            return {}
        if not self.command.acquire(False):
            raise ValueError('请先完成当前操作')
        try:
            if jobs.state['active']:
                raise ValueError('请等待当前操作完成')
            if route == 'start':
                return jobs.start(data)
            if route == 'remove':
                self.catalog.remove(data['role'], data['keys'])
            elif route == 'pick':
                return self.choose(data['kind'], data.get('role'))
            elif route == 'abandon':
                jobs.abandon(data['bid'])
            else:
                raise ValueError('未知操作')
            return {}
        finally:
            self.command.release()


class Handler(EditorHandler):
    respond = FileHandler.respond
    ancestors = "'self'"

    def valid(self):
        return (self.headers.get('Host') == self.server.address
                and self.headers.get('Sec-Fetch-Site', 'none') in ('none', 'same-origin'))

    def do_GET(self):
        if not self.valid():
            return self.reply({}, status=403)
        route = urlsplit(self.path).path
        if route in PAGES:
            p = PAGES[route]
            return self.reply(p.read_bytes(), TYPES[p.suffix]+'; charset=utf-8')
        if route == '/editor':
            return self.reply(STATIC['/'].read_bytes(), 'text/html; charset=utf-8')
        if route.startswith('/batch-media/'):
            path = self.server.app.batch.playable.get(route.split('/')[-1])
            if not path or not path.is_file():
                return self.reply({},status=404)
            try:
                return FileHandler.file(self,path,VIDEO_TYPES[path.suffix[1:].lower()])
            except ConnectionError:
                self.close_connection = True
                return
        if route.startswith(('/play/', '/thumb/')):
            try:
                image = route.startswith('/thumb/')
                path = self.server.app.catalog.media(route.split('/')[-1], image)
                mime = 'image/jpeg' if image else VIDEO_TYPES[path.suffix[1:].lower()]
                return FileHandler.file(self, path, mime)
            except ConnectionError:
                self.close_connection = True
                return
            except (ValueError, KeyError, OSError):
                return self.reply({}, status=404)
        super().do_GET()

    def do_POST(self):
        if (not self.valid() or self.headers.get('X-Studio') != 'local'
                or self.headers.get('Origin') != 'http://'+self.server.address):
            return self.reply({}, status=403)
        if not self.path.startswith('/mix/'):
            if self.path == '/api/quit':
                return self.reply({}, status=403)
            return super().do_POST()
        try:
            route = self.path[5:]
            size = int(self.headers.get('Content-Length', '-1'))
            app = self.server.app
            if route.startswith('batch/upload/'):
                result = app.batch.upload(route.split('/')[-1],unquote(self.headers['X-Name']),self.rfile,size)
            elif route in ('drop/a', 'drop/b'):
                with app.command:
                    if app.jobs.state['active']:
                        raise ValueError('请等待当前操作完成')
                    result = app.catalog.drop(route[-1], unquote(self.headers['X-Name']), self.rfile, size)
            elif 0 < size <= 2*1024**2:
                result = app.action(route, json.loads(self.rfile.read(size)))
            else:
                raise ValueError('数据量过大或为空')
        except Exception as exc:
            return self.reply({'error': str(exc) or type(exc).__name__}, status=400)
        self.reply(result)


@contextmanager
def serve(root, port=0, web=False):
    root.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=root, prefix='studio_') as temp:
        app = Workspace(root, Path(temp), web)
        with Server(('127.0.0.1', port), Handler) as srv:
            srv.app = app
            srv.studio = app.editor
            srv.address = '127.0.0.1:'+str(srv.server_port)
            thread = Thread(target=srv.serve_forever, args=(.2,), daemon=True)
            thread.start()
            try:
                yield 'http://'+srv.address+'/'
            finally:
                srv.shutdown()
                thread.join()
                srv.server_close()
                app.jobs.shutdown()
                app.batch.shutdown()
                while not srv.begin_close():
                    sleep(.25)
