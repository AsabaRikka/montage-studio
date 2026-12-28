"""Exercise the local Web app using installed Chrome and synthetic clips."""
from functools import partial
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from montage.diagnostics.selftest import fixtures
from montage.server.http import HOST, Handler
from montage.server.workbench import Workbench


def exercise(url, scratch):
    from playwright.sync_api import expect, sync_playwright

    a, b, _, _ = fixtures(scratch / 'clips')
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True,
                                     args=['--disable-background-networking'])
        page = browser.new_page(viewport={'width': 1280, 'height': 800})
        page.set_default_timeout(12000)
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(url)
        el = page.locator
        try:
            expect(el('#import')).to_be_enabled()
            el('#files').set_input_files({'name': 'empty.mp4', 'mimeType': 'video/mp4', 'buffer': b''})
            expect(el('#notice')).to_contain_text('文件为空')
            for role, path in [('a', a), ('b', b)]:
                el(f'[data-role="{role}"]').click()
                el('#files').set_input_files(path)
                expect(el(f'[data-role="{role}"] span')).to_have_text('1')
            expect(el('#quick-export')).to_be_enabled()
            el('[data-page="plan"]').click()
            el('#make-plan').click()
            expect(el('#pairs tr')).to_have_count(1)
            for count in (1, 2):
                el('[data-page="materials"]').click()
                el('#quick-export').click()
                expect(el('#queue-page')).to_be_visible()
                expect(el('#batch-status')).to_have_text('导出完成', timeout=45000)
                el('[data-page="history"]').click()
                expect(el('#history-list tr')).to_have_count(count, timeout=30000)
            assert not errors, errors
            print('PASS Web import, invalid input, plan, export twice and history')
        finally:
            if errors:
                print(errors)
            print(el('#notice').text_content()[:200])
            browser.close()


def main():
    scratch = ROOT / '.tmp'
    scratch.mkdir(exist_ok=True)
    os.environ.update(TEMP=str(scratch), TMP=str(scratch))
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(scratch / 'browsers'))
    with tempfile.TemporaryDirectory(dir=scratch) as folder:
        root = Path(folder)
        os.environ['MONTAGE_DATA_DIR'] = str(root / 'desktop')
        app = Workbench(root)
        with ThreadingHTTPServer((HOST, 0), partial(Handler, app)) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                exercise(f'http://{HOST}:{server.server_port}/', root)
            finally:
                server.shutdown()
                thread.join()
                app.shutdown()


if __name__ == '__main__':
    main()
