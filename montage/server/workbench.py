from __future__ import annotations
from collections import Counter, OrderedDict
from contextlib import contextmanager
import logging
from pathlib import Path
import re
import threading
import time
from uuid import uuid4
from montage.export.naming import RULES
from montage.planning.rules import make_plan
from montage.export.service import SETTINGS, run_batch
from montage.history.store import Store
from montage.planning.capacity import available_count
from montage.server.media import MediaLibrary
from montage.server.errors import RequestError


MAX_PAIRS = 250_000
WEB_MAX_BATCH = 500


class Workbench(MediaLibrary):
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
        if not capacity_only and count != 'max' and (type(count) is not int or not 1 <= count <= WEB_MAX_BATCH):
            raise RequestError(f'成片数量须为 1～{WEB_MAX_BATCH} 的整数。')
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
        if not isinstance(fixed, dict) or any(k not in a or type(v) is not int or not 0 <= v <= WEB_MAX_BATCH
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
                count = min(capacity, WEB_MAX_BATCH)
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
