"""Real local HTTP, cloud caching and FFmpeg with a synthetic Feishu transport."""
from pathlib import Path
import base64
import io
import os
import shutil
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from montage.diagnostics.selftest import fixtures
from montage.studio.host import serve


def check(root):
    intro, main, unused, _ = fixtures(root/'clips')
    downloaded = []
    covers = []
    long_list = False

    def request_covers(client, items, target):
        result = {}
        for item in items:
            covers.append(item['name'])
            if item['name']!='不选的素材':
                image = io.BytesIO()
                Image.new('RGB',(202,360),'red').save(image,'JPEG')
                result[item['key']] = base64.b64encode(image.getvalue()).decode('ascii')
        return result

    class FakePublic:
        def __init__(self, *args):
            self.target = dict(base_token='synthetic', table_id='clips', title='合成库')

        def prepare(self):
            rows = []
            for name,path in [('红色测试',intro), ('不选的素材',unused)]:
                attachment = dict(file_token=name, name=path.name, size=path.stat().st_size)
                rows.append({'record_id': name, '描述': name, '成品文件':[attachment]})
            if long_list:
                for i in range(29):
                    rows.append({'record_id':str(i), '描述':f'测试前贴 {i}',
                                 '成品文件':[dict(file_token=f'item{i}',name=f'{i}.mp4',size=3000000)]})
            return rows, self.target

        def download(self, item, target, path):
            downloaded.append(item['name'])
            assert item['name'] == '红色测试'
            shutil.copyfile(intro, path)

    with patch('montage.cloud.public.PublicFeishu', FakePublic), \
            patch('montage.cloud.covers.request_covers',request_covers), serve(root/'workspace', web=True) as url:
        with sync_playwright() as client:
            browser=client.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
            page=browser.new_page(viewport={'width':1040,'height':710})
            q=page.locator
            errors=[]
            page.on('pageerror',lambda error: errors.append(str(error)))
            try:
                page.goto(url)
                q('#first').click()
                expect(q('#a .row')).to_have_count(2)
                expect(q('#a .row').first.locator('img')).to_have_js_property('naturalHeight',360)
                expect(q('#a .row').last.locator('img')).to_have_count(0)
                expect(q('#a .row').last.locator('.thumb')).to_have_attribute('title','暂无云端封面，点击下载并预览')
                assert sorted(covers)==sorted(['红色测试','不选的素材'])
                assert not list((root/'workspace'/'cloud').rglob('*.mp4'))
                assert not downloaded
                q('#a input[type=search]').fill('红色')
                q('#a .select').click()
                q('#a input[type=search]').clear()
                expect(q('#a .row').first.locator('img')).to_have_js_property('naturalHeight',360)
                assert len(covers)==2
                expect(q('#a .row input:checked')).to_have_count(1)
                with page.expect_file_chooser() as event:
                    q('#browse').click()
                event.value.set_files(str(main))
                expect(q('#start')).to_be_enabled()
                assert not downloaded
                for _ in range(2):
                    q('#start').click()
                    expect(q('#message')).to_have_text('混剪完成，已保存 1 条成片',timeout=60000)
                    q('#dismiss').click()
                    assert downloaded == ['红色测试']
                assert not errors, errors
                assert len(list((root/'workspace'/'exports').rglob('*.mp4'))) == 2
                long_list=True
                covers.clear()
                q('#connect').click()
                expect(q('#a .row')).to_have_count(31)
                thumbnails=q('#a .row .thumb img')
                expect(q('#a .row').nth(2).locator('img')).to_have_js_property('naturalHeight',360)
                assert 0 < len(covers) < 10 and '测试前贴 28' not in covers
                print('visible and nearby covers requested', len(covers), 'of 30 uncached')
                q('#a .list').evaluate('list=>{list.scrollTop=list.scrollHeight}')
                expect(thumbnails.last).to_have_js_property('naturalHeight',360)
                assert '测试前贴 28' in covers and '测试前贴 14' not in covers
                assert downloaded == ['红色测试'] and not errors
            finally:
                browser.close()
    print('PASS cloud connect, filter, selected-only download, direct export and cached reuse (mock transport)')


if __name__ == '__main__':
    tmp=ROOT/'.tmp'
    tmp.mkdir(exist_ok=True)
    os.environ.update(TEMP=str(tmp),TMP=str(tmp))
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(tmp/'browsers'))
    with TemporaryDirectory(dir=tmp) as folder:
        check(Path(folder))
