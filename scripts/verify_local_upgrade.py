"""Install a signed local delta into a disposable copy, with no traffic to 57."""
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading

from activate_lan import digest
from package_lan import OUT, ROOT, APP, publisher, version
from publish_lan import verify
from verify_lan import compile_test_launcher
from montage.history.store import Store


class LocalFeed(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.server.files.get(self.path)
        if not path:
            self.send_error(404)
            return
        self.server.requests.append(self.path)
        self.send_response(200)
        self.send_header('Content-Length', str(path.stat().st_size))
        self.end_headers()
        with path.open('rb') as stream:
            shutil.copyfileobj(stream, self.wfile)


def check_upgrade(previous, base, report):
    if not re.fullmatch(r'\d+\.\d+\.\d+', previous):
        raise ValueError('Invalid previous version')
    key = publisher(False).public_key()
    archive = f'MontageStudio-{version}.zip'
    sha = verify(key, 'full.txt', archive, version)
    index = f'files-{version}.gz'
    verify(key, 'delta.txt', index, version)
    core = base / 'StudioCore'
    source = ROOT / 'release' / ('LAN-' + previous) / 'MontageStudio' / 'StudioCore'
    if (source / 'version.txt').read_text() != previous:
        raise ValueError('Incorrect base version')
    if {p.name for p in source.iterdir()} != {'_internal', 'MontageStudio.exe', 'version.txt'}:
        raise ValueError('Expected a clean previous core')
    shutil.copytree(source, core)
    store = Store(base / 'data')
    for i in range(2):
        bid = store.create('test', {'a': {}, 'b': {}}, [('a', 'b')], {}, [{}])
        store.update(bid, 1, 'complete', str(i) + '.mp4')
    before = store.history()
    store.close()
    files = {'/delta.txt': OUT/'delta.txt', '/'+index: OUT/index}
    expected = {}
    changes = []
    with gzip.open(OUT/index, 'rt', encoding='utf8') as f:
        assert f.readline().strip() == version
        for line in f:
            checksum, size, rel = line.rstrip('\n').split('\t')
            path = APP / 'StudioCore' / rel
            assert path.resolve().is_relative_to((APP/'StudioCore').resolve())
            assert path.stat().st_size == int(size)
            url = '/objects/' + checksum
            files[url] = path
            expected[rel] = checksum
            if not (core/rel).is_file() or digest(core/rel) != checksum:
                changes.append(url)
    with ThreadingHTTPServer(('127.0.0.1', 0), LocalFeed) as srv:
        srv.files = files
        srv.requests = []
        exe = compile_test_launcher(base, srv)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run([exe, '--update-only'], cwd=base, timeout=240, check=True)
            assert Counter(srv.requests) == Counter(['/delta.txt', '/'+index, *changes])
            assert 0 < len(changes) < len(expected)
            assert (base/'StudioCore.previous'/'version.txt').read_text() == previous
            actual = {p.relative_to(core).as_posix(): digest(p) for p in core.rglob('*') if p.is_file()}
            assert actual == expected
            srv.requests.clear()
            subprocess.run([exe, '--update-only'], cwd=base, timeout=30, check=True)
            assert srv.requests == ['/delta.txt']
        finally:
            srv.shutdown()
            thread.join()
    subprocess.run([core/'MontageStudio.exe', '--screenshot', report/'desktop.png'],
                   cwd=base, timeout=60, check=True,
                   env=dict(os.environ, MONTAGE_DATA_DIR=str(base/'data')))
    assert (report/'desktop.png').stat().st_size > 1000
    store = Store(base/'data')
    assert store.history() == before and len(before) == 2 and not store.excluded('test')
    store.close()
    return dict(previous=previous, version=version, passed=True, host='loopback',
                archive_sha256=sha, files=len(expected), reused=len(expected)-len(changes),
                changed=len(changes), bytes=sum(files[p].stat().st_size for p in changes),
                metadata_bytes=sum(files[p].stat().st_size for p in ['/delta.txt', '/'+index]),
                unchanged_launch='delta.txt only', preserved_history=len(before))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous')
    args = parser.parse_args()
    folder = ROOT/'test_results'
    folder.mkdir(exist_ok=True)
    report = Path(tempfile.mkdtemp(prefix=f'upgrade-{version}-', dir=folder))
    with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as scratch:
        result = check_upgrade(args.previous, Path(scratch), report)
    text = json.dumps(result, indent=2)
    (report/'upgrade.json').write_text(text, encoding='utf8')
    print(report, text)
