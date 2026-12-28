"""Run sync and export as a single action. Keep reservations and resumable jobs."""
from contextlib import closing
from pathlib import Path
from random import Random
from threading import Event, Lock, Thread

from montage.banner.media.naming import ExportRule
from montage.export.canvas import canvas
from montage.export.service import job_output
from montage.editing.process import Cancelled
from montage.export.service import SETTINGS, run_batch
from montage.history.store import Store
from montage.planning.capacity import MAX_BATCH, available_count
from montage.planning.rules import make_plan


def create_mix(store, catalog, data, stop, notify):
    size_options = canvas(data.get('canvas'))
    naming = ExportRule.parse(data['naming']) if data.get('naming') is not None else None
    intros = catalog.resolve('a', data['a'], stop, notify)
    mains = catalog.resolve('b', data['b'], stop, notify)
    if stop.is_set():
        raise InterruptedError
    excluded = store.excluded(catalog.game)
    capacity = available_count(intros, mains, excluded)
    if not capacity:
        raise ValueError('这些组合仍在未完成的混剪中。请到成片记录继续或放弃上次混剪。')
    count = data.get('count') if data.get('count') is not None else capacity
    if type(count) is not int or count < 1 or count > min(capacity, MAX_BATCH):
        raise ValueError(f'去掉相同素材和未完成的组合后，本次最多可导出 {min(capacity, MAX_BATCH)} 条。')
    catalog.output.mkdir(parents=True, exist_ok=True)
    size = len(intros)*len(mains)
    if size > 1_000_000:
        # At most size-capacity sampled positions can be occupied.
        a, b = list(intros), list(mains)
        pairs = []
        for position in Random(42).sample(range(size), count+size-capacity):
            pair = a[position//len(b)], b[position%len(b)]
            if pair not in excluded:
                pairs.append(pair)
            if len(pairs) == count:
                break
    else:
        pairs = make_plan(list(intros), list(mains), count, 'random', excluded=excluded)
    recipe = dict(SETTINGS, **size_options, output=str(catalog.output),
                  subtitles=False, a_sound='original', b_sound='original', a_music='', b_music='')
    if stop.is_set():
        raise InterruptedError
    if naming:
        per_job = [dict(recipe, output_name=naming.filename(i, mix=True)) for i in range(1,len(pairs)+1)]
    else:
        recipe['naming_rule'] = 'b_a'
        per_job = [recipe]*len(pairs)
    return store.create(catalog.game, intros | mains, pairs, recipe, per_job,
                        name=f'一键混剪 {len(pairs)} 条')


class Jobs:
    def __init__(self, catalog):
        self.catalog = catalog
        self.stop = Event()
        self.lock = Lock()
        self.thread = None
        self.state = dict(active=False, phase='idle')

    def update(self, **values):
        with self.lock:
            self.state.update(values)

    def notify(self, event):
        if event['type'] == 'log' and self.state.get('phase') == 'prepare':
            self.update(message=event['text'])
        elif event['type'] == 'job':
            if event['status'] == 'running':
                self.update(message=f"正在混剪第 {event['number']} 条", percent=0)
            elif event['status'] == 'complete':
                self.update(done=self.state['done']+1, percent=0)
            elif event['status'] == 'failed':
                self.update(error=event['error'][-450:])
        elif event['type'] == 'progress':
            self.update(percent=event['value'])

    def start(self, data):
        with self.lock:
            if self.state['active']:
                raise ValueError('请等待当前操作完成')
            self.stop.clear()
            self.state = dict(active=True, phase='prepare', done=0, percent=0, total=0, message='准备素材…')
            self.thread = Thread(target=self.work, args=(data,), daemon=False)
            self.thread.start()
            return self.state.copy()

    def work(self, data):
        try:
            if data.get('action') == 'refresh':
                library = self.catalog.cloud
                if not library:
                    raise ValueError(self.catalog.cloud_error)
                link = data.get('link', '').strip()
                if link or data.get('mode'):
                    library.save_config(link or library.config['url'], library.config.get('profile',''),
                                        data.get('mode') or library.config.get('access_mode', 'public'))
                result = library.refresh(self.stop, self.notify)
                self.update(phase='connected', message=f"已连接云端，找到 {len(result['items'])} 条前贴")
                return
            if data.get('action') == 'preview':
                assets = self.catalog.resolve('a', [data['key']], self.stop, self.notify)
                item = next(iter(assets.values()))
                self.update(phase='preview', file=self.catalog.handle(item['path'], item))
                return
            with closing(Store(self.catalog.folder)) as store:
                bid = data.get('resume') or create_mix(store, self.catalog, data, self.stop, self.notify)
                rows = store.jobs(bid)
                if not rows or not any(j['status'] in ('pending', 'running', 'failed') for j in rows):
                    raise ValueError('这次混剪已结束')
                self.update(phase='mix', bid=bid, total=len(rows), done=sum(j['status']=='complete' for j in rows),
                            message='核对素材…')
            result = run_batch(bid, self.stop, self.notify, self.catalog.folder, retry=True)
            counts = result['counts']
            done = counts.get('complete', 0)
            if done == len(rows):
                self.update(phase='complete', message=f'混剪完成，已保存 {done} 条成片', done=done)
            elif result['paused']:
                self.update(phase='paused', message=f'已暂停，保存了 {done} 条成片')
            else:
                self.update(phase='failed', message=f"已保存 {done} 条，{counts.get('failed',0)} 条失败")
        except (InterruptedError, Cancelled):
            self.update(phase='cancelled', message='已停止，已下载的前贴会保留')
        except Exception as exc:
            self.update(phase='failed', message=str(exc)[:550] or type(exc).__name__)
        finally:
            self.update(active=False)

    def queue(self,offset):
        bid = self.state.get('bid')
        if not bid:
            return []
        with closing(Store(self.catalog.folder)) as store:
            batch = store.batch(bid)
            return [dict(number=j['number'],status=j['status'],error=j['error'][-300:] if j['error'] else '',
                         name=job_output(batch,j).name) for j in store.jobs(bid,limit=50,offset=offset)]

    def history(self):
        with closing(Store(self.catalog.folder)) as store:
            entries = [dict(key=self.catalog.handle(path), name=Path(path).name, time=completed, bid=bid,
                            number=n, game=game) for game, _, _, completed, path, bid, n in store.history_entries()]
            pending = [dict(bid=bid, time=created, total=total, done=done, game=game)
                       for bid, game, created, _, total, done in store.batches()
                       if done < total and any(j['status'] in ('pending', 'failed', 'running')
                                               for j in store.jobs(bid))]
        return dict(entries=entries, pending=pending)

    def abandon(self, bid):
        with closing(Store(self.catalog.folder)) as store:
            store.abandon(bid)

    def shutdown(self):
        self.stop.set()
        if self.thread:
            self.thread.join()
