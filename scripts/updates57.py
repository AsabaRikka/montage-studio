"""Serve only signed release files, never project or user directories."""
import re
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class Release(BaseHTTPRequestHandler):
    timeout = 30

    def do_HEAD(self):
        self.serve(False)

    def do_GET(self):
        self.serve(True)

    def serve(self, body):
        name = self.path[1:]
        if self.path == '/':
            name = 'index.html'
        if not re.fullmatch(r'index\.html|latest\.txt|MontageStudio-[0-9]+\.[0-9]+\.[0-9]+\.zip', name):
            self.send_error(404)
            return
        path = ROOT / name
        if not path.is_file() or path.resolve().parent != ROOT:
            self.send_error(404)
            return
        with path.open('rb') as data:
            self.send_response(200)
            self.send_header('Content-Type', {'.html':'text/html; charset=utf-8', '.txt':'text/plain'}.get(path.suffix, 'application/zip'))
            self.send_header('Content-Length', str(path.stat().st_size))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if body:
                shutil.copyfileobj(data, self.wfile, 512 * 1024)


if __name__ == '__main__':
    ThreadingHTTPServer(('192.168.110.57', 8798), Release).serve_forever()
