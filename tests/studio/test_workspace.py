from contextlib import closing
from http.client import HTTPConnection
import json
from io import BytesIO
from pathlib import Path
from threading import Event

import pytest
from PIL import Image

from montage import DISPLAY_VERSION, __version__
from montage.runtime import asset
from montage.history.store import Store
from montage.studio.catalog import Catalog
from montage.studio.host import Workspace, serve
from montage.studio.jobs import create_mix


def local_item(root, role):
    path = root/(role+'.mp4')
    path.write_bytes(b'placeholder')
    return dict(role=role, path=str(path), id=role, name=path.name)


def test_selected_cloud_only_and_resume(tmp_path, monkeypatch):
    state = Workspace(tmp_path, tmp_path)
    catalog = state.catalog
    calls = []
    cloud = catalog.cloud
    entries = [dict(key=k, name=k) for k in ['wanted', 'ignore']]

    def refresh(stop, notify):
        cloud.library.update(items=entries)
        return cloud.library

    def sync(request, stop, notify):
        calls.append([x['key'] for x in request])
        return dict(assets=[local_item(tmp_path, 'a')], errors=[], cancelled=False)

    monkeypatch.setattr(cloud, 'refresh', refresh)
    monkeypatch.setattr(cloud, 'sync', sync)
    state.action('start', dict(action='refresh'))
    state.jobs.thread.join(5)
    assert state.jobs.state['phase'] == 'connected'
    catalog.add('b', [local_item(tmp_path, 'b')])
    data = dict(a=['wanted'], b=['b'])
    with closing(Store(tmp_path)) as store:
        bid = create_mix(store, catalog, data, Event(), lambda _: None)
        assert calls == [['wanted']]
        assert store.excluded(catalog.game) == {('a','b')}
        with pytest.raises(ValueError, match='未完成'):
            create_mix(store, catalog, data, Event(), lambda _: None)
        assert state.jobs.history()['pending'][0]['bid'] == bid
        state.action('abandon', {'bid':bid})
        assert not store.excluded(catalog.game)
        assert not state.jobs.history()['pending']


def test_cloud_download_failure_does_not_export_subset(tmp_path, monkeypatch):
    state = Workspace(tmp_path, tmp_path)
    state.catalog.cloud.library.update(items=[dict(key='broken')])
    monkeypatch.setattr(state.catalog.cloud, 'sync', lambda *args: dict(
        assets=[local_item(tmp_path,'a')], errors=['offline'], cancelled=False))
    state.jobs.start(dict(a=['broken'], b=['b']))
    state.jobs.thread.join(5)
    assert state.jobs.state['phase']=='failed'
    assert 'offline' in state.jobs.state['message']
    with closing(Store(tmp_path)) as store:
        assert not store.batches()


def test_existing_session_retained_new_tasks_use_simple_defaults(tmp_path):
    original = dict(settings=dict(subtitles=True, b_music='old.wav', output=str(tmp_path)),
                    assets=dict(a=[], b=[], music=[dict(id='music')]), overrides={'kept':1})
    session = tmp_path/'session.json'
    session.write_text(json.dumps(original), encoding='utf8')
    cat = Catalog(tmp_path)
    for role in 'ab':
        cat.add(role,[local_item(tmp_path,role)])
    saved = json.loads(session.read_text('utf8'))
    assert saved['assets']['music']==original['assets']['music']
    assert saved['settings']==original['settings'] and saved['overrides']==original['overrides']
    with closing(Store(tmp_path)) as store:
        bid = create_mix(store, cat, dict(a=['a'],b=['b']), Event(), lambda _: None)
        recipe = store.batch(bid)['settings']
        assert not recipe['subtitles'] and not recipe['b_music']
        assert recipe['a_sound']==recipe['b_sound']=='original'
        cat.remove('b',['b'])
        assert Path(store.batch(bid)['assets']['b']['path']).exists()


def test_large_selection_excludes_only_reservations(tmp_path, monkeypatch):
    catalog=Catalog(tmp_path)
    assets={role:{role+str(n):dict(name=str(n)) for n in range(1001)} for role in 'ab'}
    monkeypatch.setattr(catalog, 'resolve', lambda role,*args:assets[role])
    with closing(Store(tmp_path)) as store:
        reserved=('a0','b0')
        store.create(catalog.game,{'a0':{},'b0':{}},[reserved],{},[{}])
        bid=create_mix(store,catalog,dict(a=[], b=[], count=20),Event(),lambda _:None)
        pairs={(j['a'],j['b']) for j in store.jobs(bid)}
        assert len(pairs)==20 and reserved not in pairs


def test_numbered_names_survive_reopen_and_validate_before_fetch(tmp_path):
    catalog = Catalog(tmp_path)
    data = dict(a=['a'], b=['b','c'])
    catalog.add('a',[local_item(tmp_path,'a')])
    catalog.add('b',[local_item(tmp_path,'b'),local_item(tmp_path,'c')])
    rule = dict(game='守桥',content='测试',stamp='261228',author='甲')
    with closing(Store(tmp_path)) as store:
        for bad in (dict(game='../路径'),dict(stamp='260230'),dict(author=' ')):
            with pytest.raises(ValueError):
                create_mix(store,catalog,dict(a=['unknown'],naming=rule | bad),Event(),lambda _:None)
        assert not store.batches()
        bid = create_mix(store,catalog,dict(data,naming=rule),Event(),lambda _:None)
    with closing(Store(tmp_path)) as reopened:
        names = [job['settings']['output_name'] for job in reopened.jobs(bid)]
        assert names == [f'守桥-展示-测试-混剪{i}-甲-261228.mp4' for i in (1,2)]


def test_loopback_boundaries_and_embedded_editor(tmp_path):
    with serve(tmp_path) as url:
        address = url.split('/')[2]
        def call(path, method='GET', headers=None):
            c=HTTPConnection(address, timeout=4)
            try:
                c.request(method, path, b'{}' if method=='POST' else None, headers or {})
                response=c.getresponse()
                return response.status, response.headers, response.read()
            finally:
                c.close()
        status,_,data=call('/')
        assert status==200 and '选主视频' in data.decode()
        status,headers,_=call('/editor')
        assert status==200 and "frame-ancestors 'self'" in headers['Content-Security-Policy']
        assert call('/mix/catalog','POST')[0]==403
        h={'Origin':url.rstrip('/'),'X-Studio':'local'}
        assert call('/mix/catalog','POST',h)[0]==200
        assert call('/mix/catalog','POST',dict(h,Origin='https://example.invalid'))[0]==403
        assert call('/mix/catalog','POST',dict(h,Host='example.invalid'))[0]==403
        assert call('/api/quit','POST',h)[0]==403
        assert call('/play/unknown')[0]==404
        assert call('/session.json')[0]==404
        assert call('/mix/../session.json')[0]==404


def test_windows_brand_and_display_version(tmp_path):
    with serve(tmp_path) as url:
        address = url.split('/')[2]
        with closing(HTTPConnection(address, timeout=4)) as client:
            for route in ('/', '/editor'):
                client.request('GET', route)
                html = client.getresponse().read()
                assert b'rel="icon" type="image/x-icon" href="/favicon.ico"' in html
            for route, name, mime in [('/favicon.ico','MontageStudio.ico','image/x-icon'),
                                      ('/logo.png','logo.png','image/png')]:
                client.request('GET', route)
                response = client.getresponse()
                data = response.read()
                assert response.status == 200 and response.headers['Content-Type'] == mime
                assert data == asset('ui/'+name).read_bytes()
                with Image.open(BytesIO(data)) as image:
                    if name.endswith('.ico'):
                        assert {(16,16),(32,32),(48,48),(256,256)} <= image.ico.sizes()
                    assert image.convert('RGB').getpixel((image.width//2, image.height//8)) == (193,243,106)
            client.request('GET','/favicon.ico',headers={'Host':'example.invalid'})
            assert client.getresponse().status == 403
            client.request('POST','/mix/catalog',b'{}',{'Origin':url.rstrip('/'),'X-Studio':'local'})
            view=json.loads(client.getresponse().read())
            assert view['version'] == __version__
            assert view['displayVersion'] == DISPLAY_VERSION == 'V'+__version__.removesuffix('.0')
