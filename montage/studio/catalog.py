"""Retain the desktop session and only expose display fields to the browser."""
from contextlib import closing
import json
from pathlib import Path
from threading import Lock, RLock
from uuid import uuid4

from montage.cloud.covers import Covers
from montage.cloud.library import CloudLibrary, VIDEO_EXTENSIONS
from montage.editing.process import probe
from montage.history.store import Store, identity
from montage.runtime import write_json
from montage.server.media import MediaLibrary, UploadProbe


class Catalog:
    def __init__(self, root, web=False):
        self.folder = root
        self.lock = RLock()
        self.thumbnail_gate = Lock()
        self.cloud_error = ''
        try:
            self.cloud = CloudLibrary(root/'cloud')
        except (ValueError, OSError) as exc:
            self.cloud_error = str(exc)
            self.cloud = None
        self.covers = Covers(self.cloud)
        self.session_file = root/'session.json'
        self.session = json.loads(self.session_file.read_text('utf8')) if self.session_file.exists() else {}
        self.game = self.session.get('game', '').strip() or '默认游戏'
        default = root/'exports' if web else Path.home()/'Videos'/'混剪成片'
        self.output = Path(self.session.get('settings', {}).get('output') or default).resolve()
        original = self.session.get('assets', {})
        self.local = {role: {x['id']: x for x in original.get(role, [])} for role in 'ab'}
        self.files = {}
        self.handles = {}
        with closing(Store(root)) as store:
            if web and not self.session_file.exists() and store.db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='web_media'").fetchone():
                for role, key, info in store.db.execute("SELECT role,id,info FROM web_media WHERE role IN ('a','b')"):
                    self.local[role][key] = json.loads(info)

    def save(self):
        with self.lock:
            assets = self.session.setdefault('assets', {'music': []})
            assets.update({k: list(v.values()) for k, v in self.local.items()})
            self.session.setdefault('settings', {})['output'] = str(self.output)
            self.session['game'] = self.game
            write_json(self.session_file, self.session)

    def handle(self, path, item=None):
        with self.lock:
            path = Path(path)
            key = self.handles.setdefault(path, uuid4().hex)
            if key not in self.files or item:
                self.files[key] = (path, item)
            return key

    def media(self, key, thumb):
        path, item = self.files[key]
        if not path.is_file() or path.suffix.lower() not in VIDEO_EXTENSIONS:
            raise ValueError('视频已移动，请重新选择。')
        if thumb:
            if not item or len(item['id']) != 64 or not all(c in '0123456789abcdef' for c in item['id']):
                raise ValueError('无预览')
            return MediaLibrary.thumbnail(self, item)
        return path

    def view(self):
        with self.lock:
            items = []
            cached_keys = set()
            for entry in (self.cloud.library['items'] if self.cloud else []):
                asset = self.cloud.cached(entry)
                if asset:
                    cached_keys.add(asset['id'])
                items.append(dict(key=entry['key'], role='a', name=entry['name'], cloud=True,
                                  cover=not asset and self.covers.available(),
                                  file=self.handle(asset['path'], asset) if asset else '',
                                  duration=asset.get('duration') if asset else None,
                                  size=entry.get('size', 0), creator=entry.get('creator', ''),
                                  date=entry.get('date', ''), note=entry.get('note', '')))
            for role, records in self.local.items():
                for key, asset in records.items():
                    if role == 'a' and key in cached_keys and asset.get('cloud'):
                        continue
                    items.append(dict(key=key, name=asset['name'], role=role,
                                      file=self.handle(asset['path'], asset), duration=asset.get('duration'),
                                      missing=not Path(asset['path']).is_file()))
            return dict(items=items, output=str(self.output), cloudError=self.cloud_error,
                        refreshed=self.cloud.library.get('refreshed') if self.cloud else None,
                        mode=self.cloud.config.get('access_mode', 'public') if self.cloud else 'public')

    def add(self, role, items):
        if role not in ('a', 'b'):
            raise ValueError('请选择前贴或主视频')
        with self.lock:
            self.local[role].update({x['id']: x for x in items})
            self.save()
        return [x['id'] for x in items]

    def drop(self, role, name, stream, size):
        suffix = Path(name).suffix.lower()
        if role not in ('a', 'b') or suffix not in VIDEO_EXTENSIONS or not 0 < size <= 16*1024**3:
            raise ValueError('请选择有效的视频文件，单个文件上限 16 GB。')
        folder = self.folder/'media'
        folder.mkdir(exist_ok=True)
        tmp = folder/(uuid4().hex+suffix)
        try:
            with tmp.open('xb') as dest:
                while size:
                    buf = stream.read(min(size, 1024**2))
                    if not buf:
                        raise ValueError('读取文件中断，请重试')
                    size -= len(buf)
                    dest.write(buf)
            try:
                info = probe(tmp, UploadProbe())
            except (RuntimeError, ValueError) as exc:
                raise ValueError('无法读取该视频，请检查文件格式。') from exc
            if not info['video']:
                raise ValueError('无法读取该视频，请检查文件格式。')
            asset = dict(id=identity(tmp), role=role, duration=info['duration'], width=info['width'],
                         height=info['height'], audio=bool(info['audio']))
            target = folder/(asset['id']+suffix)
            with self.lock:
                if not target.exists():
                    tmp.replace(target)
                asset.update(name=Path(name).name, path=str(target))
                return self.add(role, [asset])
        finally:
            tmp.unlink(missing_ok=True)

    def remove(self, role, keys):
        with self.lock:
            for key in keys:
                self.local[role].pop(key, None)
            self.save()

    def resolve(self, role, keys, stop, notify):
        if not isinstance(keys, list) or not keys:
            raise ValueError('请分别选择前贴和主视频')
        cloud = {x['key']: x for x in self.cloud.library['items']} if role == 'a' and self.cloud else {}
        if any(k not in cloud and k not in self.local[role] for k in keys):
            raise ValueError('选择的素材已变更，请重新选择')
        wanted = [cloud[k] for k in keys if k in cloud]
        records = [self.local[role][k] for k in keys if k not in cloud]
        if wanted:
            result = self.cloud.sync(wanted, stop, notify)
            if result['cancelled']:
                raise InterruptedError
            if result['errors']:
                raise ValueError('部分前贴未下载成功，请重试或取消勾选。\n' + '\n'.join(result['errors'][:3]))
            records.extend(result['assets'])
        for item in records:
            if not Path(item['path']).is_file():
                raise ValueError('找不到素材，请重新导入 '+item['name'])
        return {item['id']: item for item in records}
