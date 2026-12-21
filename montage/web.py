"""Loopback-only Web workbench for Montage Studio."""
from __future__ import annotations

import argparse
from collections import Counter, OrderedDict
from contextlib import contextmanager
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import parse_qs, quote, urlsplit
from uuid import uuid4

from .core import Runner, probe
from .naming import RULES
from .planner import make_plan, parse_instruction
from .runtime import ROOT, asset, binary
from .service import SETTINGS, run_batch
from .store import Store, identity
from .workflow import available_count

HOST = '127.0.0.1'
MAX_UPLOAD = 2 * 1024**3
MAX_PAIRS = 250_000
MAX_BATCH = 500
VIDEO_TYPES = dict(mp4='video/mp4', mov='video/quicktime', m4v='video/mp4',
                   mkv='video/x-matroska', webm='video/webm', avi='video/x-msvideo')
AUDIO_TYPES = dict(mp3='audio/mpeg', wav='audio/wav', m4a='audio/mp4',
                   aac='audio/aac', flac='audio/flac', ogg='audio/ogg')
FORMATS = 'mov,matroska,webm,avi,mp3,wav,aac,flac,ogg'
STATIC = {'/': ROOT/'web'/'index.html', '/app.js': ROOT/'web'/'app.js',
          '/style.css': ROOT/'web'/'style.css', '/logo.png': asset('ui/logo.png')}
STATIC.update({f'/icons/{name}.svg': asset(f'ui/tabler/{name}.svg') for name in
               ('video', 'music', 'plus', 'folder', 'player-play', 'history', 'arrows-shuffle',
                'layout-grid', 'adjustments-horizontal', 'moon', 'sun')})


class UploadProbe(Runner):
    def run(self, args, **kwargs):
        return super().run([args[0], '-protocol_whitelist', 'file',
                            '-format_whitelist', FORMATS, *args[1:]], **kwargs)


class RequestError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@contextmanager
def data_lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder/'server.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('这个 Web 数据目录已被另一个实例使用。') from exc
        yield


class Workbench:
    def __init__(self, folder):
        self.folder = folder.resolve()
        self.media = self.folder/'media'
        self.media.mkdir(exist_ok=True)
        self.exports = self.folder/'exports'
        self.gate = threading.RLock()
        self.upload_slot = threading.BoundedSemaphore(2)
        self.thumbnail_gate = threading.Lock()
        self.active = None
        self.activity = {}
        self.plans = OrderedDict()
        with self.store() as store, store.db:
            store.db.execute('CREATE TABLE IF NOT EXISTS web_media (role TEXT, id TEXT, info TEXT, '
                             'PRIMARY KEY(role,id))')
            store.db.execute("UPDATE jobs SET status='pending' WHERE status='running'")

    @contextmanager
    def store(self):
        store = Store(self.folder)
        try:
            yield store
        finally:
            store.close()

    def catalog(self, store):
        return {(role, key): json.loads(info) for role, key, info in store.db.execute(
            'SELECT role,id,info FROM web_media ORDER BY rowid')}

    @staticmethod
    def public(item):
        return {k: v for k, v in item.items() if k != 'path'} | {
            'url': f"/media/{item['role']}/{item['id']}",
            'thumb': f"/thumbnail/{item['role']}/{item['id']}" if item['role'] != 'music' else ''}

    def thumbnail(self, item):
        folder = self.folder/'thumbnails'
        folder.mkdir(exist_ok=True)
        target = folder/(item['id']+'.jpg')
        if not target.is_file():
            with self.thumbnail_gate:
                if not target.is_file():
                    tmp = target.with_suffix('.partial.jpg')
                    try:
                        Runner().ffmpeg(['-protocol_whitelist','file','-ss',str(min(.8,item['duration']*.1)),
                                         '-i',item['path'],'-map','0:V:0','-vf',
                                         'scale=352:232:force_original_aspect_ratio=decrease',
                                         '-frames:v','1','-threads','1',tmp])
                        tmp.replace(target)
                    except (RuntimeError, OSError) as exc:
                        raise RequestError('缩略图不可用。', 404) from exc
                    finally:
                        tmp.unlink(missing_ok=True)
        return target

    def upload(self, role, name, stream, length):
        name = Path(name.replace(chr(92), '/')).name
        ext = Path(name).suffix[1:].lower()
        if role not in ('a', 'b', 'music') or ext not in (AUDIO_TYPES if role == 'music' else VIDEO_TYPES):
            raise RequestError('文件类型不受支持。视频请选择 MP4、MOV、MKV、WebM 或 AVI；音乐请选择 MP3、WAV、M4A 等音频文件。')
        if not 0 < length <= MAX_UPLOAD:
            raise RequestError('单个文件必须大于 0 字节且不超过 2 GB。', 413)
        temp = self.media/f'{uuid4().hex}.upload.{ext}'
        if not self.upload_slot.acquire(blocking=False):
            raise RequestError('已有文件正在导入，请稍后再试。', 409)
        try:
            with temp.open('xb') as dest:
                while length:
                    chunk = stream.read(min(length, 1024**2))
                    if not chunk:
                        raise RequestError('上传中断，请重新选择文件。')
                    dest.write(chunk)
                    length -= len(chunk)
            try:
                meta = probe(temp, UploadProbe())
            except (ValueError, RuntimeError) as exc:
                raise RequestError('无法读取这个媒体文件，请检查格式或文件是否损坏。') from exc
            if not meta['audio' if role == 'music' else 'video']:
                raise RequestError('文件没有所需的音轨或视频轨。')
            key = identity(temp)
            with self.gate, self.store() as store:
                old = store.db.execute('SELECT info FROM web_media WHERE role=? AND id=?', (role, key)).fetchone()
                if old and Path(json.loads(old[0])['path']).is_file():
                    return {'asset': self.public(json.loads(old[0])), 'duplicate': True}
                path = self.media/f'{key}.{ext}'
                if not path.exists():
                    temp.replace(path)
                item = dict(id=key, name=name, role=role, path=str(path),
                            duration=meta['duration'], width=meta['width'], height=meta['height'])
                with store.db:
                    store.db.execute('INSERT OR REPLACE INTO web_media VALUES (?,?,?)',
                                     (role, key, json.dumps(item, ensure_ascii=False)))
                return {'asset': self.public(item), 'duplicate': False}
        finally:
            temp.unlink(missing_ok=True)
            self.upload_slot.release()

    def remove(self, role, key):
        with self.gate, self.store() as store, store.db:
            store.db.execute('DELETE FROM web_media WHERE role=? AND id=?', (role, key))
            self.plans.clear()
        return {'ok': True}

    def plan(self, data, capacity_only=False):
        def option(name, choices, default):
            value = data.get(name, default)
            if value not in choices:
                raise RequestError('设置项无效：'+name)
            return value

        game = data.get('game')
        if not isinstance(game, str) or not 1 <= len(game.strip()) <= 80:
            raise RequestError('请填写项目名称（1～80 字），用于分组查看历史。')
        game = game.strip()
        count = data.get('count')
        if not capacity_only and count != 'max' and (type(count) is not int or not 1 <= count <= MAX_BATCH):
            raise RequestError(f'成片数量须为 1～{MAX_BATCH} 的整数。')
        a, b = data.get('a'), data.get('b')
        if not all(isinstance(seq, list) and seq and len(seq) <= 1000 and
                   all(isinstance(x, str) and re.fullmatch('[0-9a-f]{64}', x) for x in seq)
                   and len(set(seq)) == len(seq) for seq in (a, b)):
            raise RequestError('请勾选前贴和主视频，每组最多 1000 条。')
        if len(a)*len(b) > MAX_PAIRS:
            raise RequestError('候选配对超过 25 万组，请减少勾选的素材。')
        music = data.get('music', '')
        b_music = data.get('b_music', music)
        if not isinstance(music, str) or not isinstance(b_music, str):
            raise RequestError('音乐选择无效。')
        volume = data.get('volume', 30)
        b_volume = data.get('b_volume', volume)
        if any(type(v) is not int or not 0 <= v <= 100 for v in (volume,b_volume)):
            raise RequestError('音乐音量须为 0～100。')
        def number(key, default, lo, hi, kinds):
            value = data.get(key, default)
            if type(value) not in kinds or not lo <= value <= hi:
                raise RequestError('数值设置无效：'+key)
            return value

        fixed = data.get('fixed', {})
        if not isinstance(fixed, dict) or any(k not in a or type(v) is not int or not 0 <= v <= MAX_BATCH
                                             for k,v in fixed.items()):
            raise RequestError('指定次数包含无效素材或数量。')
        seed = number('seed', 42, 0, 2147483647, (int,))
        settings = SETTINGS | dict(
            output=str(self.exports), resolution=option('resolution', ('720x1280','1280x720','1080x1920','360x640'), '720x1280'),
            fps=option('fps', (24,25,30,60), 30), fit=option('fit', ('pad','crop'), 'pad'),
            transition=option('transition', ('cut','fade','dissolve','wipeleft','slideleft'), 'cut'),
            transition_duration=number('transition_duration', .5, .1, 3, (int,float)),
            audio_transition=option('audio_transition', ('cut','crossfade'), 'cut'),
            encoder=option('encoder', ('cpu','nvidia'), 'cpu'), performance=option('performance', ('background','full'), 'background'),
            crf=number('crf', 20, 16, 28, (int,)), naming_rule=option('naming', tuple(x[1] for x in RULES), 'b_a'),
            a_sound=option('a_sound', ('original','mute'), 'original'),
            b_sound=option('b_sound', ('original','mute'), 'original'),
            a_music_volume=volume/100, b_music_volume=b_volume/100)
        if type(settings['fps']) is not int:
            raise RequestError('帧率设置无效。')
        mode = option('mode', ('random','balanced'), 'random')
        with self.gate, self.store() as store:
            catalog = self.catalog(store)
            try:
                picks_a = {x: catalog['a', x] for x in a}
                picks_b = {x: catalog['b', x] for x in b}
                tracks = {key:catalog['music',key] for key in (music,b_music) if key}
            except KeyError as exc:
                raise RequestError('选中的素材已移出素材库，请刷新后重选。', 409) from exc
            excluded = store.excluded(game)
            capacity = available_count(a, b, excluded)
            if capacity_only:
                return dict(capacity=capacity)
            if count == 'max':
                count = min(capacity, MAX_BATCH)
            if not count:
                raise RequestError('扣除未完成任务占用后，没有可用配对。')
            pairs = make_plan(a, b, count, mode, fixed=fixed, excluded=excluded, seed=seed)
            items = picks_a | picks_b
            per_job = {}
            if tracks:
                if items.keys() & tracks.keys():
                    raise RequestError('背景音乐和某条视频是同一个文件，请选择独立音频。')
                items.update(tracks)
                per_job = dict(dependency_ids=list(tracks), media_ids={
                    f'{side}_music':key for side,key in (('a',music),('b',b_music)) if key})
            token = uuid4().hex
            self.plans[token] = (time.monotonic(), game, items, pairs, settings, per_job)
            if len(self.plans) > 12:
                self.plans.popitem(last=False)
        return dict(token=token, capacity=capacity, excluded=len(a)*len(b)-capacity,
                    pairs=[dict(a=picks_a[x]['name'], b=picks_b[y]['name'],
                                a_music=tracks[music]['name'] if music else '',
                                b_music=tracks[b_music]['name'] if b_music else '', transition=settings['transition'])
                           for x, y in pairs])

    def start(self, token, immediate=True):
        with self.gate, self.store() as store:
            if immediate:
                self.require_idle()
            plan = self.plans.get(token) if isinstance(token, str) else None
            if plan is None or time.monotonic()-plan[0] > 3600:
                raise RequestError('计划已失效，请重新生成。', 409)
            _, game, assets, pairs, settings, extra = plan
            bid = store.create(game, assets, pairs, settings, [settings | extra for _ in pairs], 'Web 批量混剪')
            del self.plans[token]
            if immediate:
                self.launch(bid, False)
            return dict(id=bid)

    def require_idle(self):
        if self.active:
            raise RequestError('当前已有导出任务，请等待结束或先暂停。', 409)

    def launch(self, bid, retry):
        stop = threading.Event()
        def notify(event):
            with self.gate:
                kind = event['type']
                if kind == 'log':
                    raw = event['text']
                    self.activity['message'] = raw.split('：', 1)[0] if raw.startswith(
                        ('核对原素材：', '准备前贴：', '准备主视频：')) else '正在处理素材'
                elif kind in ('progress', 'job'):
                    self.activity.update(number=event['number'], percent=event.get('value', 0))
        def worker():
            try:
                run_batch(bid, stop=stop, notify=notify, folder=self.folder, retry=retry)
            except Exception:
                logging.exception('Batch failed: %s', bid)
                with self.gate:
                    self.activity['error'] = '任务运行中断。可以尝试继续或重试。'
            finally:
                with self.gate:
                    self.active = None
        thread = threading.Thread(target=worker, name='montage-render')
        self.activity = dict(id=bid)
        self.active = (bid, stop, thread)
        thread.start()

    def action(self, bid, action):
        with self.gate, self.store() as store:
            store.batch(bid)
            if action == 'pause':
                if not self.active or self.active[0] != bid:
                    raise RequestError('这批任务当前没有在导出。', 409)
                self.active[1].set()
            else:
                self.require_idle()
                eligible = ('pending','running') if action == 'continue' else ('pending','running','failed')
                if not any(j['status'] in eligible for j in store.jobs(bid)):
                    raise RequestError('没有可继续的任务。', 409)
                if action == 'abandon':
                    store.abandon(bid)
                else:
                    self.launch(bid, action == 'resume')
        return dict(ok=True)

    def batches(self, store):
        return [dict(id=bid, game=game, created=created, total=size, complete=complete,
                     active=bool(self.active and self.active[0] == bid))
                for bid, game, created, _, size, complete in store.batches()[:100]]

    def detail(self, store, bid):
        batch = store.batch(bid)
        jobs = store.jobs(bid)
        active = self.active if self.active and self.active[0] == bid else None
        activity = self.activity.copy() if self.activity.get('id') == bid else {}
        return dict(id=bid, game=batch['game'], counts=Counter(j['status'] for j in jobs),
                    active=bool(active), stopping=bool(active and active[1].is_set()), activity=activity,
                    jobs=[dict(number=j['number'], a=batch['assets'][j['a']]['name'], b=batch['assets'][j['b']]['name'],
                               status='pending' if j['status']=='running' and not active else j['status'],
                               error=j['error'].splitlines()[-1][:350] if j['error'] else '',
                               name=Path(j['output']).name, url=f"/output/{bid}/{j['number']}" if j['status']=='complete' else '')
                          for j in jobs])

    def shutdown(self):
        with self.gate:
            active = self.active
            if active:
                active[1].set()
        if active:
            active[2].join()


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


def main():
    parser = argparse.ArgumentParser(description='启动混剪工坊 Web 工作台')
    parser.add_argument('--port', type=int, default=17865)
    parser.add_argument('--data-dir', type=Path, default=ROOT/'data-web'/'workbench')
    args = parser.parse_args()
    folder = args.data_dir.resolve()
    try:
        for name in ('ffmpeg', 'ffprobe'):
            binary(name)
        # Keep Web state separate even when a desktop data override is configured.
        desktop = Path(os.environ.get('MONTAGE_DATA_DIR', ROOT/'data')).resolve()
        if any(folder.is_relative_to(p) or p.is_relative_to(folder) for p in (desktop, ROOT/'data')):
            raise RuntimeError('Web 数据目录须与桌面版数据目录分开。')
        with data_lock(folder):
            app = Workbench(folder)
            with ThreadingHTTPServer((HOST, args.port), partial(Handler, app)) as server:
                print(f'混剪工坊 Web：http://{HOST}:{server.server_port}/', flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
                finally:
                    app.shutdown()
    except (RuntimeError, OSError, OverflowError) as exc:
        parser.exit(1, f'Web 工作台未能启动：{exc}\n')


if __name__ == '__main__':
    main()
