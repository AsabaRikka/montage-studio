"""Isolated click-through using locally synthesized material only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from playwright.sync_api import expect,sync_playwright
import win32gui
import win32con

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'tests/studio')]
from native_picker import wait_dialog,dialog_for
from montage.editing.process import Runner,probe


def exercise(page,data,folder,pid):
    errors = []
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_default_timeout(8000)
    page.goto(data['url'])
    page.locator('[data-view=batch]').click()
    frame = page.frame_locator('#batch')
    q = frame.locator
    expect(q('#browse')).to_be_visible()
    for w,h in [(900,660),(1320,870)]:
        page.set_viewport_size(dict(width=w,height=h))
        assert page.evaluate('document.body.scrollWidth <= innerWidth')
        assert q('body').evaluate('b=>b.scrollWidth<=b.clientWidth')
        page.screenshot(path=folder/f'empty-{w}.png')
    src=Path(data['a'])
    assert src.resolve().is_relative_to(folder)
    q('#browse').click()
    hwnd=wait_dialog(pid,'选择视频')
    edits=[]
    def visit(handle,_):
        if win32gui.GetClassName(handle)=='Edit' and win32gui.IsWindowVisible(handle):
            edits.append(handle)
        return True
    try:
        win32gui.EnumChildWindows(hwnd,visit,None)
        assert len(edits)==1
        win32gui.SendMessage(edits[0],win32con.WM_SETTEXT,0,str(src))
        win32gui.PostMessage(hwnd,win32con.WM_COMMAND,win32con.IDOK,0)
        expect(q('#list .row')).to_have_count(1)
    finally:
        if win32gui.IsWindow(hwnd) and hwnd==dialog_for(pid,'选择视频'):
            win32gui.PostMessage(hwnd,win32con.WM_CLOSE,0,0)
    q('#files').set_input_files(data['silent'])
    expect(q('#list .row')).to_have_count(2)
    expect(q('video')).to_have_js_property('videoHeight',640)
    q('#list .row').first.click(button='right')
    expect(q('#menu')).to_contain_text('画面拼接')
    q('#menu button').filter(has_text='横竖互转').click()
    expect(q('#width')).to_have_value('1920')
    q('#reset').click()
    q('#effectTabs button').filter(has_text='去水印').click()
    q('button').filter(has_text='框选区域').first.click()
    box=q('video').bounding_box()
    page.mouse.move(box['x']+20,box['y']+20)
    page.mouse.down()
    page.mouse.move(box['x']+60,box['y']+48,steps=5)
    page.mouse.up()
    expect(q('#delogo')).to_be_checked()
    q('#effectTabs button').filter(has_text='文本').click()
    q('summary').filter(has_text='文字 1').first.click()
    q('#text').fill('批量处理测试')
    q('#previewBtn').click()
    expect(q('#playing')).to_contain_text('效果预览',timeout=22000)
    expect(q('#list .row').first).to_contain_text('待处理')
    expect(q('video')).to_have_js_property('videoHeight',640)
    q('video').evaluate('v=>v.pause()')
    page.screenshot(path=folder/'preview.png')
    q('#copies').fill('2')
    q('summary').filter(has_text='批量选项').click()
    q('#workers').fill('2')
    q('#run').click()
    expect(q('#tip')).to_contain_text('4 / 4',timeout=30000)
    q('#log').click()
    expect(q('#recordsList p')).to_have_count(4)
    q('#close').click()
    q('#quick').click()
    expect(q('#choices button')).to_have_count(16)
    q('#transition').select_option('fade')
    page.screenshot(path=folder/'tools.png')
    q('#run').click()
    expect(q('#tip')).to_contain_text('2 / 2',timeout=30000)
    expect(q('#list .ok')).to_have_count(2)
    q('#edit').click()
    q('#reset').click()
    q('#effectTabs button').filter(has_text='去头尾').click()
    q('#head').fill('50')
    q('#run').click()
    expect(q('#tip')).to_contain_text('失败')
    q('#clear').click()
    expect(q('#run')).to_be_disabled()
    assert not errors,errors


def run(folder,exe):
    cmd=[exe] if exe else [sys.executable,'-B','main.py']
    assert not folder.exists()
    proc=subprocess.Popen([*cmd,'--studio-test',folder],cwd=ROOT)
    try:
        for _ in range(400):
            if (folder/'ready.json').is_file():
                break
            assert proc.poll() is None
            time.sleep(.1)
        data=json.loads((folder/'ready.json').read_text('utf8'))
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel=os.getenv('BATCH_BROWSER','chrome'),headless=True,
                                       args=['--disable-background-networking'])
            page=browser.new_page()
            try:
                exercise(page,data,folder,proc.pid)
            except Exception:
                page.screenshot(path=folder/'error.png')
                print(page.frame_locator('#batch').locator('#toast').text_content(timeout=1000))
                raise
            finally:
                browser.close()
    finally:
        if folder.is_dir():
            (folder/'finished').touch()
        assert proc.wait(30)==0
    outputs=list((folder/'outputs').rglob('*.mp4'))
    assert len(outputs)==6
    for p in outputs:
        Runner().ffmpeg(['-xerror','-i',p,'-f','null','-'])
    assert sorted(round(probe(p)['duration'],1) for p in outputs)==[2,2,2,2,3.7,3.7]
    print('PASS batch picker, context menu, region, preview, parallel repeat, merge, failure, 6 full decodes')


if __name__=='__main__':
    run(ROOT/'test_results'/sys.argv[1],Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None)
