"""Run the same Qt → Chrome → export flow on source or packaged builds."""
import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

from test_banner import ROOT, inspect_video, binary, frame, PRESETS, render
import numpy as np
from playwright.sync_api import sync_playwright, expect


def exercise(page, urls, folder):
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))

    def check_overlay():
        try:
            expect(page.locator('#overlay')).to_be_visible(timeout=15000)
        except AssertionError:
            print('overlay',errors,page.locator('#toast').text_content(),flush=True)
            page.screenshot(path=folder/'error.png')
            raise

    page.goto(urls['home'])
    expect(page.locator('#gallery .card')).to_have_count(12)
    check_overlay()
    page.goto('about:blank')
    page.goto(urls['batch'])
    try:
        expect(page.locator('#count')).to_have_text('2', timeout=15000)
    except AssertionError:
        print(errors,page.locator('#toast').text_content())
        raise
    expect(page.locator('#sourceState')).to_contain_text('前贴')
    check_overlay()
    page.goto('about:blank')
    page.goto(urls['history'])
    expect(page.locator('#count')).to_have_text('2', timeout=15000)
    expect(page.locator('#sourceState')).to_contain_text('无声')
    page.locator('.clip .open').nth(1).click()
    check_overlay()
    page.click('#play')
    page.wait_for_timeout(500)
    assert float(page.locator('#seek').input_value())>0
    page.click('#play')
    page.fill('#title','这座桥能守住吗？')
    page.fill('#px','80')
    page.press('#px','Tab')
    page.click('#sync')
    page.wait_for_timeout(450)
    page.screenshot(path=folder/'editor.png')
    page.click('#export')
    expect(page.locator('#jobTitle')).to_have_text('导出完成',timeout=30000)
    expect(page.locator('#result')).to_contain_text('成功 2 / 2')
    page.screenshot(path=folder/'finished.png')
    page.click('#close')
    page.once('dialog', lambda d:d.accept())
    page.click('#quit')
    expect(page.locator('body')).to_contain_text('横幅工坊已退出')
    assert not errors,errors


def check(args):
    folder = ROOT/'test_results'/args[0]
    folder.mkdir(exist_ok=False)
    cmd = [str(Path(args[1]).resolve())] if len(args)>1 else [sys.executable,'-X','faulthandler','-B',str(ROOT/'main.py')]
    digest = hashlib.sha256(Path(cmd[0]).read_bytes()).hexdigest() if len(args)>1 else None
    env = dict(os.environ, TEMP=str(ROOT/'.tmp'), TMP=str(ROOT/'.tmp'))
    proc = subprocess.Popen(cmd+['--banner-test',str(folder)], env=env)
    try:
        for _ in range(400):
            if proc.poll() is not None:
                raise RuntimeError('Desktop exit '+str(proc.returncode))
            if (folder/'ready.json').exists():
                break
            time.sleep(.1)
        urls=json.loads((folder/'ready.json').read_text(encoding='utf8'))
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='chrome',headless=True,
                                       args=['--disable-background-networking','--disable-crash-reporter'])
            try:
                exercise(browser.new_page(viewport={'width':1366,'height':768}), urls, folder)
            finally:
                browser.close()
        assert proc.wait(15)==0
        outputs = sorted((folder/'output'/'横幅成片').glob('*/*.mp4'))
        assert len(outputs)==2
        metadata=[inspect_video(p) for p in outputs]
        assert [v['audio'] for v in metadata]==[[],['aac']]
        for p in outputs:
            subprocess.run([binary('ffmpeg'),'-v','error','-xerror','-i',str(p),'-f','null','-'],check=True)
        decoded = frame(outputs[-1],metadata[-1],1)
        decoded.save(folder/'frame.png')
        card = dict(PRESETS[0], title='这座桥能守住吗？')
        expected = render(card,360,80,folder)
        diff = np.abs(np.array(decoded.crop((0,0,360,80)),float)-np.array(expected,float)).mean()
        assert diff < 14, diff
        def audio_hash(path):
            return subprocess.check_output([binary('ffmpeg'),'-v','error','-i',str(path),
                '-map','0:a','-c','copy','-f','hash','-hash','sha256','-'])
        source = folder/'synthetic'/'前贴 A 的测试.mp4'
        assert audio_hash(source) == audio_hash(outputs[-1])
        print('Overlay mean error',round(float(diff),2),'AAC payload identical')
        assert not list((folder/'diagnostic_data').glob('banner_session_*'))
        assert json.loads((folder/'result.json').read_text(encoding='utf8'))['passed']
        (folder/'verified.json').write_text(json.dumps(dict(passed=True,exe_sha256=digest,
            outputs=len(outputs),synthetic_only=True,full_decode=True)),encoding='utf8')
        print('PASS sidebar, queue, selected history, browser playback, export, audio, cleanup')
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(15)


if __name__=='__main__':
    check(sys.argv[1:])
