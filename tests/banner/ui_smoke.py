"""Run with installed Python Playwright and system Chrome. No browser download."""
import os
from pathlib import Path
import threading
import tempfile
from test_banner import ROOT, sample, Studio
from montage import __version__
from montage.banner.app import Handler, Server
from montage.banner.media.analyze import inspect_video

reports=ROOT/'test_results'
scratch=ROOT/'.tmp'
for directory in (scratch,reports):
    if directory.resolve()!=directory:
        raise RuntimeError('测试目录存在链接')
    directory.mkdir(exist_ok=True,parents=True)
output=Path(tempfile.mkdtemp(prefix=f'banner-{__version__}-',dir=reports))
print(output)
os.environ.update(TEMP=str(scratch), TMP=str(scratch))
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(scratch/'browsers'))
from playwright.sync_api import sync_playwright,expect


def exercise(pw,server,cases):
    errors=[]
    browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking','--disable-crash-reporter'])
    p=browser.new_page(viewport={'width':1440,'height':900})
    p.set_default_timeout(10000)
    p.on('pageerror',lambda err:errors.append(str(err)))
    p.on('console',lambda msg: print(msg.type,msg.text[:180]) if msg.type=='error' else None)
    p.goto('http://'+server.address+'/')
    p.wait_for_timeout(850)
    expect(p.locator("#gallery .card")).to_have_count(12)
    def shot(name):
        p.screenshot(path=output/(name+'.png'))
    shot('首页')
    expect(p.locator('#gallery .selected')).to_have_count(1)
    for size in [(1280,720),(390,844)]:
        p.set_viewport_size(dict(zip(('width','height'),size)))
        p.wait_for_timeout(200)
        shot('size'+str(size[0]))
        assert p.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
    p.set_viewport_size(dict(width=1366,height=768))
    p.locator('#videos').set_input_files([cases/'0.mp4',cases/'1.mp4'])
    expect(p.locator('#count')).to_have_text('2')
    expect(p.locator('#overlay')).to_be_visible()
    p.wait_for_timeout(500)
    shot('导入')
    p.click('#compare')
    expect(p.locator('#overlay')).not_to_be_visible()
    p.click('#compare')
    p.click('#play')
    p.wait_for_timeout(300)
    assert float(p.locator('#seek').input_value())>0
    p.click('#play')
    p.click('#extract')
    p.click('#naming .primary')
    expect(p.locator('#imageTip')).to_be_visible()
    p.locator('#images').set_input_files(cases/'1.mp4.png')
    expect(p.locator('#gallery .card')).to_have_count(2)
    p.click('#smart')
    p.fill('#topic','守桥')
    p.click('#make')
    expect(p.locator('#gallery .card')).to_have_count(6)
    p.fill('#title','桥头这波怎么守？')
    p.click('#save')
    p.click('#naming .primary')
    expect(p.locator('#gallery .card')).to_have_count(3)
    p.click('#multi')
    p.locator('#gallery .card').nth(1).click()
    expect(p.locator('#gallery .selected')).to_have_count(2)
    expect(p.locator('#exportLabel')).to_have_text('导出 4 条视频')
    p.select_option('#mode','cycle')
    expect(p.locator('#exportLabel')).to_have_text('导出 2 条视频')
    p.fill('#px','76')
    p.press('#px','Tab')
    p.click('#sync')
    p.locator('.clip .open').nth(1).click()
    expect(p.locator('#imageTip')).to_be_visible()
    expect(p.locator('#px')).to_have_value('76')
    p.click('#reset')
    assert 40<=int(p.locator('#px').input_value())<=44
    p.click('#rename')
    p.click('#legacy')
    p.fill('#game','守桥测试')
    p.fill('#content','桥面战机')
    p.fill('#author','测试员')
    p.fill('#stamp','260230')
    p.click('#ruleApply')
    expect(p.locator('#ruleError')).to_contain_text('日期不存在')
    p.fill('#stamp','261228')
    names=[f'守桥测试-展示-桥面战机-横幅{i}-测试员-261228.mp4' for i in (1,2)]
    expect(p.locator('#rulePreview')).to_have_text(names[0])
    shot('自动重命名')
    p.click('#ruleApply')
    expect(p.locator('#ruleSummary')).to_have_text(names[0])
    p.click('#export')
    expect(p.locator('#jobTitle')).to_have_text('导出完成',timeout=20000)
    print(p.locator('#result').inner_text())
    files=sorted(server.studio.queue.folder.glob('*.mp4'))
    assert len(files)==2
    assert [f.name for f in files]==names
    print('实际文件名', [f.name for f in files])
    assert [inspect_video(f)['audio'] for f in files]==[['aac'],[]]
    p.click('#close')
    p.click('#rename')
    p.click('#ruleOff')
    expect(p.locator('#ruleSummary')).not_to_be_visible()
    p.reload()
    p.get_by_role('button',name='我的',exact=True).click()
    expect(p.locator('#gallery .card')).to_have_count(3)
    print('UI errors',errors)
    assert not errors
    browser.close()


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=scratch) as session, Server(('127.0.0.1',0),Handler) as local:
        base=Path(session)
        sample(base,'0.mp4',0,70,True)
        sample(base,'1.mp4',1,40,False)
        local.studio=Studio(base,base)
        local.address='127.0.0.1:'+str(local.server_port)
        threading.Thread(target=local.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as client:
                exercise(client,local,base)
        finally:
            local.shutdown()
