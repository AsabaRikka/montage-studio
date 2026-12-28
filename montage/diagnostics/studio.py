"""Isolated desktop UI test host with a synthetic cached cloud item."""
import os
from pathlib import Path
import time

from montage.runtime import write_json


def verify(folder: Path):
    folder.mkdir(parents=True, exist_ok=False)
    root = folder/'diagnostic_data'
    os.environ['MONTAGE_DATA_DIR'] = str(root)
    from montage.studio.host import serve
    from montage.export.service import scan
    from .selftest import fixtures

    a, b, silent, _ = fixtures(root/'cloud'/'synthetic')
    item = scan([a], 'a')['assets'][0]
    entry = dict(name='前贴测试 · 蓝色场景', key='synthetic', filename=a.name,
                 creator='测试组', size=a.stat().st_size, date='2026-01-01')
    cache = {entry['key']: dict(asset=item, relative_path='synthetic/'+a.name)}
    write_json(root/'cloud'/'library.json', dict(items=[entry], cache=cache, target={}, refreshed='测试目录'))
    write_json(root/'session.json', dict(settings=dict(output=str(folder/'outputs'),
               subtitles=True, a_sound='mute', b_sound='mute', music_mode='one')))
    with serve(root) as url:
        write_json(folder/'ready.json', dict(url=url, a=str(a), b=str(b), silent=str(silent)))
        for _ in range(2400):
            if (folder/'finished').exists():
                return 0
            time.sleep(.1)
        raise TimeoutError('未收到界面验收结果')
