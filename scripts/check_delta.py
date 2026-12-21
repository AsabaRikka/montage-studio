"""Optional, bounded LAN acceptance check against a published release."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import threading
import time
import zipfile

from package_lan import OUT, ROOT, publisher, version
from publish_lan import verify


def get(name, digest=None):
    c = HTTPConnection('192.168.110.57', 8798, timeout=30)
    try:
        c.request('GET', '/'+name)
        reply = c.getresponse()
        assert reply.status == 200, (name, reply.status)
        if digest is None:
            return reply.read()
        h = hashlib.sha256()
        size = 0
        while chunk := reply.read(256*1024):
            h.update(chunk)
            size += len(chunk)
        assert size == int(reply.getheader('Content-Length'))
        assert h.hexdigest().upper() == digest
        return size
    finally:
        c.close()


def compare(previous):
    archive = ROOT/'release'/f'LAN-{previous}'/f'MontageStudio-{previous}.zip'
    with zipfile.ZipFile(archive) as z:
        prefix = 'MontageStudio/StudioCore/'
        old = {}
        for path in z.namelist():
            if path.startswith(prefix):
                with z.open(path) as stream:
                    old[path[len(prefix):]] = hashlib.file_digest(stream, 'sha256').hexdigest().upper()
    index = f'files-{version}.gz'
    verify(publisher(False).public_key(), 'delta.txt', index, version)
    with gzip.open(OUT/index, 'rt', encoding='utf8') as f:
        assert f.readline().strip() == version
        files = [line.rstrip('\n').split('\t') for line in f]
    changed = [(digest, int(size), name) for digest, size, name in files if old.get(name) != digest]
    return index, changed, len(files)-len(changed)


def measure(previous='1.0.12', users=15):
    index, changed, reused = compare(previous)
    if not 1 <= users <= 15 or sum(size for _, size, _ in changed) > 64*1024*1024:
        raise ValueError('Check the release size before concurrency testing')
    barrier = threading.Barrier(users, timeout=15)
    manifest = (OUT/'delta.txt').read_bytes()
    listing = (OUT/index).read_bytes()
    legacy = {}
    if previous == '1.0.12':
        first = ROOT/'release/LAN-1.0.13'
        legacy = {name: (first/name).read_bytes() for name in
                  ('latest.txt', 'MontageStudio-1.0.12.1.zip')}

    def client(_):
        barrier.wait()
        start = time.perf_counter()
        for name, data in legacy.items():
            assert get(name) == data
        assert get('delta.txt') == manifest
        assert get(index) == listing
        for digest, size, _ in changed:
            assert get('objects/'+digest, digest) == size
        return time.perf_counter()-start

    with ThreadPoolExecutor(users) as pool:
        start = time.perf_counter()
        durations = sorted(pool.map(client, range(users)))
        elapsed = time.perf_counter()-start
    amount = sum(n for _, n, _ in changed) + len(manifest) + len(listing) + sum(map(len, legacy.values()))
    result = dict(version=version, baseline=previous, verified=users, reused=reused,
                  changed=[(path, size) for _, size, path in changed], bytes_per_client=amount,
                  total_seconds=round(elapsed, 3), median_seconds=round(durations[users//2], 3),
                  max_seconds=round(max(durations), 3), mbps=round(amount*users*8/elapsed/1e6, 1))
    print(result)
    (ROOT/'test_results'/f'delta-{version}.json').write_text(json.dumps(result, indent=2), encoding='utf8')


if __name__ == '__main__':
    measure()
