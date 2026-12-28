"""Synthetic click-through on the same server used by the Windows launcher."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright
from native_picker import select_main

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from montage.runtime import binary
from montage import DISPLAY_VERSION


def exercise(page, data, output, pid):
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_default_timeout(15000)
    page.goto(data['url'])
    q=page.locator
    expect(q('#a .row')).to_have_count(1)
    expect(q('#start')).to_be_disabled()
    expect(q('#version')).to_have_text(DISPLAY_VERSION)
    expect(page).to_have_title('混剪工坊 '+DISPLAY_VERSION)
    expect(q('link[rel="icon"]')).to_have_attribute('href','/favicon.ico')
    expect(q('.brand img')).to_have_js_property('naturalWidth',512)
    for w,h in [(900,660),(1280,800)]:
        page.set_viewport_size(dict(width=w,height=h))
        assert page.evaluate('document.body.scrollWidth <= innerWidth')
        page.screenshot(path=output/f'first-{w}.png')
    q('#a .row input').check()
    q('#b input[type=file]').first.set_input_files({'name':'broken.mp4','mimeType':'video/mp4','buffer':b''})
    expect(q('#toast')).to_contain_text('有效的视频')
    select_main(page, pid, output, data['b'])
    q('#b input[type=file]').first.set_input_files([data['silent']])
    expect(q('#b .row')).to_have_count(2)
    expect(q('#count')).to_have_value('2')
    q('#b .row input').last.uncheck()
    expect(q('#count')).to_have_value('1')
    expect(q('#start')).to_be_enabled()
    q('#a .thumb').click()
    expect(q('#preview video')).to_have_js_property('videoHeight',640)
    q('#preview button').click()
    expect(q('footer #rename')).to_be_visible()
    q('#rename').click()
    q('#legacy').click()
    q('#game').fill('守桥测试')
    q('#content').fill('桥面战机')
    q('#author').fill('剪辑甲')
    q('#stamp').fill('260230')
    q('#ruleApply').click()
    expect(q('#ruleError')).to_contain_text('日期不存在')
    q('#stamp').fill('261228')
    expect(q('#rulePreview')).to_have_text('守桥测试-展示-桥面战机-混剪1-剪辑甲-261228.mp4')
    page.screenshot(path=output/'naming.png')
    q('#ruleApply').click()
    expect(q('#rename')).to_contain_text('已启用')
    page.screenshot(path=output/'selected.png')
    q('#start').click()
    expect(q('#message')).to_have_text('混剪完成，已保存 1 条成片',timeout=90000)
    page.screenshot(path=output/'completed.png')
    q('#decorate').click()
    f=page.frame_locator('#editor')
    expect(f.locator('#count')).to_have_text('1',timeout=20000)
    expect(f.locator('#gallery .card')).to_have_count(12)
    expect(f.locator('#quit')).to_be_hidden()
    expect(f.locator('#overlay')).to_be_visible()
    expect(f.locator('header #rename span')).to_have_text('自动重命名')
    f.locator('#rename').click()
    f.locator('#legacy').click()
    for field,value in [('game','守桥测试'),('content','横幅测试'),('author','剪辑乙'),('stamp','261228')]:
        f.locator('#'+field).fill(value)
    f.locator('#ruleApply').click()
    expect(f.locator('#ruleSummary')).to_have_text('守桥测试-展示-横幅测试-横幅1-剪辑乙-261228.mp4')
    f.locator('#play').click()
    expect(f.locator('#video')).to_have_js_property('paused',False)
    page.screenshot(path=output/'embedded.png')
    f.locator('#export').click()
    expect(f.locator('#jobTitle')).to_have_text('导出完成',timeout=60000)
    expect(f.locator('#result')).to_contain_text('成功 1 / 1')
    f.locator('#close').click()
    q('[data-view="records"]').click()
    expect(q('#entries .row')).to_have_count(1)
    q('#entries input').check()
    q('#send').click()
    expect(f.locator('#count')).to_have_text('2', timeout=20000)
    q('[data-view="mix"]').click()
    q('#dismiss').click()
    expect(q('#ruleSummary')).to_have_text('守桥测试-展示-桥面战机-混剪1-剪辑甲-261228.mp4')
    q('#rename').click()
    q('#ruleOff').click()
    expect(q('#ruleSummary')).to_be_hidden()
    q('#start').click()
    expect(q('#message')).to_have_text('混剪完成，已保存 1 条成片',timeout=90000)
    q('[data-view="records"]').click()
    expect(q('#entries .row')).to_have_count(2)
    assert len(page.context.pages)==1 and not errors,errors
    assert all(t not in q('body').inner_text() for t in ('前贴字幕','前贴声音','组合计划','导出队列','音乐库'))
    page.screenshot(path=output/'history.png')


def exercise_host(folder, exe, scenario):
    env=dict(os.environ, TEMP=str(ROOT/'.tmp'), TMP=str(ROOT/'.tmp'), HF_HUB_OFFLINE='1')
    os.environ.update(env)
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH',str(ROOT/'.tmp/browsers'))
    cmd=[str(exe)] if exe else [sys.executable, '-B', 'main.py']
    assert not folder.exists()
    proc=subprocess.Popen(cmd+['--studio-test',str(folder)],env=env,cwd=ROOT)
    try:
        for _ in range(450):
            if (folder/'ready.json').exists():
                break
            if proc.poll() is not None:
                raise RuntimeError('Host exited '+str(proc.returncode))
            time.sleep(.1)
        data=json.loads((folder/'ready.json').read_text('utf8'))
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
            page=browser.new_page()
            try:
                scenario(page,data,folder,proc.pid)
            except Exception:
                print(page.locator('body').inner_text()[:650],flush=True)
                page.screenshot(path=folder/'error.png')
                raise
            finally:
                browser.close()
    finally:
        if folder.exists():
            (folder/'finished').touch()
        assert proc.wait(timeout=30)==0


def run(folder, exe):
    exercise_host(folder, exe, exercise)
    db=sqlite3.connect(folder/'diagnostic_data/history.sqlite3')
    try:
        records=db.execute('SELECT a,b,output FROM history').fetchall()
        assert len(records)==2 and len({r[:2] for r in records})==1
        for (value,) in db.execute('SELECT settings FROM jobs'):
            s=json.loads(value)
            assert not s['subtitles'] and s['a_sound']==s['b_sound']=='original'
            assert not s['a_music'] and not s['b_music']
    finally:
        db.close()
    paths=list((folder/'outputs').rglob('*.mp4'))
    assert len(paths)==3
    assert {path.name for path in paths}=={'守桥测试-展示-桥面战机-混剪1-剪辑甲-261228.mp4',
        '守桥测试-展示-横幅测试-横幅1-剪辑乙-261228.mp4','主视频 B_前贴测试 · 蓝色场景.mp4'}
    for path in paths:
        subprocess.run([binary('ffmpeg'),'-v','error','-xerror','-i',path,'-f','null','-'],check=True)
    result=dict(passed=True,outputs=len(paths),repeated=2,embedded=True,synthetic_cache=True,native_picker=True,
                exe_sha256=hashlib.sha256(exe.read_bytes()).hexdigest() if exe else None)
    (folder/'verified.json').write_text(json.dumps(result),encoding='utf8')
    print(result)


if __name__=='__main__':
    run(ROOT/'test_results'/sys.argv[1],Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None)
