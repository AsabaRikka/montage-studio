"""Sign the independent OfflineTools folder without changing LAN update metadata."""
import argparse
import json
from pathlib import Path
import zipfile

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from package_lan import ROOT, publisher, version
from montage.offline.services import inventory, verify


def package(dist):
    folder = (dist/'OfflineTools').resolve()
    if not folder.is_relative_to((ROOT/'.tmp').resolve()) or not (folder/'OfflineTools.exe').is_file():
        raise ValueError('Expected a fresh OfflineTools build under .tmp')
    out = ROOT/'release'/('Offline-'+version)
    out.mkdir(exist_ok=False)
    key = publisher(False)
    raw = json.dumps(dict(format='MontageOffline/1',files=inventory(folder)),sort_keys=True).encode()
    with (folder/'manifest.json').open('xb') as f:
        f.write(raw)
    with (folder/'manifest.sig').open('xb') as f:
        f.write(key.sign(raw,padding.PKCS1v15(),hashes.SHA256()))
    verify(folder,key.public_key().public_bytes(Encoding.PEM,PublicFormat.SubjectPublicKeyInfo))
    archive = out/f'OfflineTools-{version}.zip'
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in folder.rglob('*'):
            if p.is_file():
                z.write(p,p.relative_to(folder.parent))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise RuntimeError('Offline ZIP CRC failed')
    print(archive,archive.stat().st_size)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dist',type=Path)
    package(parser.parse_args().dist)
