"""Protect the boundary between production and optional packages."""
import ctypes
import json
import os
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding,rsa

from montage.offline import services
from montage.studio.desktop import acquire


@pytest.mark.skipif(os.name!='nt',reason='Windows desktop')
def test_single_instance(tmp_path):
    path=tmp_path/'app.lock'
    handle=acquire(path)
    assert handle
    try:
        assert acquire(path) is None
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)
    assert not path.exists()


def test_missing_extension(tmp_path,monkeypatch):
    monkeypatch.setattr(services.sys,'frozen',True,raising=False)
    monkeypatch.setattr(services,'BUNDLE',tmp_path)
    assert not services.available()
    with pytest.raises(RuntimeError,match='需要离线扩展'):
        services.command('--transcribe','in','out')


def test_optional_files(tmp_path):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    public=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
    exe=tmp_path/'OfflineTools.exe'
    exe.write_bytes(b'fixture')
    raw=json.dumps(dict(format='MontageOffline/1',files=services.inventory(tmp_path))).encode()
    (tmp_path/'manifest.json').write_bytes(raw)
    (tmp_path/'manifest.sig').write_bytes(key.sign(raw,padding.PKCS1v15(),hashes.SHA256()))
    services.verify(tmp_path,public)
    exe.write_bytes(b'changed')
    with pytest.raises(ValueError):
        services.verify(tmp_path,public)
    (tmp_path/'manifest.json').write_bytes(raw+b' ')
    with pytest.raises(InvalidSignature):
        services.verify(tmp_path,public)
