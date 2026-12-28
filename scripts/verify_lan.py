"""Offline failure checks using an isolated server and a tiny test core."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import tempfile
import threading

from package_lan import ROOT, OUT, PIN


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/delta.txt':
            data = (OUT/'delta.txt').read_bytes()
            if self.server.bad_manifest:
                data = b'9' + data[1:]
            size = len(data)
        else:
            self.server.requested = True
            size = int((OUT/'delta.txt').read_text().split()[1])
            data = b'incomplete'
        self.send_response(200)
        self.send_header('Content-Length', str(size))
        self.end_headers()
        self.wfile.write(data)


def compile_test_launcher(base, srv):
    src = (ROOT/'src/Launcher.cs').read_text(encoding='utf-8')
    if src.count('192.168.110.57:8798') != 1:
        raise ValueError('Check launcher server configuration before running offline tests')
    test = src.replace('192.168.110.57:8798', '127.0.0.1:' + str(srv.server_port))
    (base/'Test.cs').write_text(test, encoding='utf-8')
    csc = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    exe = base/'Test.exe'
    subprocess.run([csc, '/nologo', '/target:winexe', '/codepage:65001',
                    '/r:System.IO.Compression.FileSystem.dll', '/r:System.IO.Compression.dll',
                    '/out:' + str(exe), base/'Test.cs', PIN], check=True)
    return exe


def verify(base):
    srv = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    exe = compile_test_launcher(base, srv)
    csc = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    core = base/'StudioCore'
    core.mkdir()
    (core/'version.txt').write_text('1.0.11')
    (base/'Dummy.cs').write_text('class Dummy { static int Main(){return 37;} }')
    subprocess.run([csc, '/nologo', '/target:winexe', '/out:' + str(core/'MontageStudio.exe'),
                    base/'Dummy.cs'], check=True)
    srv.requested = False
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for invalid in (True, False):
            srv.bad_manifest = invalid
            assert subprocess.run([exe, '--update-only'], timeout=15).returncode == 1
            assert srv.requested != invalid
            assert (core/'version.txt').read_text() == '1.0.11'
            assert not any(p.is_dir() and p != core for p in base.iterdir())
    finally:
        srv.shutdown()
        srv.server_close()
    assert subprocess.run([exe], timeout=12).returncode == 37
    print('PASS invalid signature, incomplete download, offline fallback')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT/'.tmp') as folder:
        verify(Path(folder))
