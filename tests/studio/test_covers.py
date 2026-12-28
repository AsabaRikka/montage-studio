"""Feishu preview tests use synthetic keys, JPEGs and a local fake transport."""
import base64
import io
import json
import time
from types import SimpleNamespace

import pytest
from PIL import Image
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from montage.cloud import covers


def image_bytes():
    data = io.BytesIO()
    Image.new('RGB', (202,360), 'orange').save(data,'JPEG')
    return data.getvalue()


def test_cover_response_is_checked_and_reencoded(monkeypatch):
    key = AESGCM.generate_key(bit_length=256)
    nonce = bytes(range(12))
    raw = AESGCM(key).encrypt(nonce, image_bytes(), None)
    entry = dict(cipher_type='1', secret=base64.b64encode(key), nonce=base64.b64encode(nonce),
                 permitted=True, is_cover=True, url='https://test.feishucdn.com/example')
    responses = []

    def read(req, timeout):
        responses.append(req)
        data = io.BytesIO(raw)
        data.status, data.headers = 200, {}
        return data

    monkeypatch.setattr(covers.urllib.request, 'build_opener', lambda *_:SimpleNamespace(open=read))
    for override in (dict(is_cover=False), dict(permitted=False), dict(url='http://127.0.0.1/'),
                     dict(url='https://feishu.cn.example.invalid/a')):
        assert covers.fetch_cover(entry | override) is None
    assert not responses
    result = covers.fetch_cover(entry)
    assert Image.open(io.BytesIO(base64.b64decode(result))).size == (202,360)
    assert not responses[0].has_header('Cookie') and not responses[0].has_header('Ccm-meta')
    raw = raw[:-1]
    assert covers.fetch_cover(entry) is None
    raw = bytes(covers.MAX_IMAGE + 1)
    assert covers.fetch_cover(entry) is None


def test_batch_uses_current_view_and_exact_mapping(monkeypatch):
    target = dict(table_id='t',base_token='b',view_id='v',rev=42,attachment_field='f')
    items = [dict(key=str(i), file_token='clip'+str(i),record_id='row') for i in range(3)]
    rows = [{'record_id':'row','成品文件':items[:2]}]
    def open_batch(req, timeout):
        body = json.loads(req.data)
        allowed = json.loads(body['extra'])['bitablePerm']['attachments']
        assert allowed == {'f':{'row':['clip0','clip1']}}
        result = [dict(index=1,file_token='clip1'), dict(index=0,file_token='wrong')]
        return io.BytesIO(json.dumps(dict(code=0,data=result)).encode())
    client = SimpleNamespace(target=target,table_id='t',rows=rows,ready_at=time.monotonic(),
                             headers={},origin='https://test.feishu.cn',opener=SimpleNamespace(open=open_batch),
                             read=lambda response,size:response.read(size))
    monkeypatch.setattr(covers,'fetch_cover',lambda entry:'image')
    assert covers.request_covers(client,items,target)=={'1':'image'}
    with pytest.raises(covers.PublicAccessError):
        covers.request_covers(client,items,dict(target, view_id='other'))


def test_restrict_keys_and_handle_failed_refresh(monkeypatch):
    catalog = dict(items=[dict(key='valid')],source_url='test',access_mode='public',target={})
    library = SimpleNamespace(config=dict(url='test'),library=catalog,cover_client=object())
    cache = covers.Covers(library)
    calls=[]
    def fail(*args):
        calls.append(1)
        raise TimeoutError()
    monkeypatch.setattr(covers,'request_covers',fail)
    with pytest.raises(ValueError):
        cache.get(['valid']*9)
    assert cache.get(['unknown'])=={} and not calls
    assert cache.get(['valid'])==cache.get(['valid'])=={} and len(calls)==1
    library.library = catalog.copy()
    monkeypatch.setattr(covers,'request_covers',lambda *_:{'valid':'sample'})
    assert cache.get(['valid'])=={'valid':'sample'}
    library.config['access_mode']='account'
    assert cache.get(['valid'])=={}
    library.config.update(url='other',access_mode='public')
    assert cache.get(['valid'])=={}
