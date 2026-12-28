from __future__ import annotations
import json
from pathlib import Path
from uuid import uuid4
from montage.editing.process import Runner, probe
from montage.history.store import identity
from montage.server.errors import RequestError


MAX_UPLOAD = 2 * 1024**3
VIDEO_TYPES = dict(mp4='video/mp4', mov='video/quicktime', m4v='video/mp4',
                   mkv='video/x-matroska', webm='video/webm', avi='video/x-msvideo')
AUDIO_TYPES = dict(mp3='audio/mpeg', wav='audio/wav', m4a='audio/mp4',
                   aac='audio/aac', flac='audio/flac', ogg='audio/ogg')
FORMATS = 'mov,matroska,webm,avi,mp3,wav,aac,flac,ogg'


class UploadProbe(Runner):
    def run(self, args, **kwargs):
        return super().run([args[0], '-protocol_whitelist', 'file',
                            '-format_whitelist', FORMATS, *args[1:]], **kwargs)


class MediaLibrary:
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
