"""Regression checks for local history playback and desktop lifetime."""
from http.client import HTTPConnection
from threading import Thread

import pytest

from montage.banner.app import Handler, Server
from montage.banner.studio import Studio


@pytest.fixture
def service(tmp_path):
    with Server(('127.0.0.1',0),Handler) as srv:
        srv.address = '127.0.0.1:'+str(srv.server_port)
        srv.studio = Studio(tmp_path,tmp_path)
        path = tmp_path/'synthetic.mp4'
        path.write_bytes(b'0123456789')
        srv.studio.videos['example'] = {'path':path}
        thread = Thread(target=srv.serve_forever,kwargs={'poll_interval':.02})
        thread.start()
        try:
            yield srv
        finally:
            srv.shutdown()
            thread.join()


def request(srv, path, headers=None, *, post=False):
    c = HTTPConnection(srv.address,timeout=3)
    try:
        c.request('POST' if post else 'GET',path,body=b'{}' if post else None,headers=headers or {})
        response = c.getresponse()
        return response.status,response.read(),response.getheader('Content-Range')
    finally:
        c.close()


def test_history_playback(service):
    url = '/clip/example'
    assert request(service,url)==(200,b'0123456789',None)
    assert request(service,url,{'Range':'bytes=3-5'})==(206,b'345','bytes 3-5/10')
    assert request(service,url,{'Range':'bytes=7-'})==(206,b'789','bytes 7-9/10')
    assert request(service,url,{'Range':'bytes=10-'})==(416,b'','bytes */10')
    assert request(service,url,{'Sec-Fetch-Site':'cross-site'})[0]==404
    assert request(service,url,{'Host':'example.invalid'})[0]==404
    assert request(service,'/clip/missing')[0]==404
    assert request(service,'/synthetic.mp4')[0]==404


def test_desktop_shutdown_guard(service):
    headers = {'X-Studio':'local'}
    assert request(service,'/api/status',post=True)[0]==403
    assert request(service,'/api/status',dict(headers,Origin='https://example.invalid'),post=True)[0]==403
    assert request(service,'/api/selected',headers,post=True)[0]==400
    service.studio.queue.change(active=True)
    assert not service.begin_close()
    assert request(service,'/api/quit',headers,post=True)[0]==400
    assert not service.closing.is_set()
    service.studio.queue.change(active=False)
    assert service.begin_close()
    assert request(service,'/api/export',headers,post=True)[0]==400
