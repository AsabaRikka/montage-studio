"""Verify shared templates, output dimensions and queue against the desktop host."""
from pathlib import Path
import sys

from playwright.sync_api import expect
from smoke import ROOT, exercise_host
from montage.editing.process import Runner, probe

NAME = "守桥-C-福利解说-教你获得上百抽-原录屏-名字260618"


def reuse(q):
    q('#rename').click()
    q('#templateList').select_option('守桥计划')
    expect(q('#rulePreview')).to_have_text(NAME+'.mp4')
    q('#ruleApply').click()


def exercise(page, data, folder, pid):
    errors = []
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_default_timeout(15000)
    page.set_viewport_size(dict(width=1440,height=940))
    page.goto(data['url'])
    q = page.locator
    expect(q('#a .row')).to_have_count(1)
    q('#rename').click()
    expect(q('#nameFields input')).to_have_count(12)
    q('#stamp').fill('260618')
    expect(q('#rulePreview')).to_have_text(NAME+'.mp4')
    q('#templateName').fill('守桥计划')
    q('#saveTemplate').click()
    expect(q('#saved')).to_contain_text('已保存')
    page.screenshot(path=folder/'naming.png')
    page.reload()
    q('#a .row input').check()
    q('#b input[type=file]').first.set_input_files(data['b'])
    expect(q('#b .row')).to_have_count(1)
    q('#aspect').select_option('1:1')
    q('#pixels').select_option('540x540')
    reuse(q)
    q('#start').click()
    expect(q('#message')).to_contain_text('混剪完成',timeout=90000)
    expect(q('#mixJobs .jobLine')).to_contain_text('已完成')
    page.screenshot(path=folder/'mix.png')
    q('#decorate').click()
    f = page.frame_locator('#editor').locator
    expect(f('#count')).to_have_text('1',timeout=20000)
    expect(f('#bannerLines')).to_contain_text('待导出')
    reuse(f)
    f('#aspect').select_option('custom')
    f('#outW').fill('480')
    f('#outH').fill('640')
    f('#export').click()
    expect(f('#jobTitle')).to_have_text('导出完成',timeout=60000)
    expect(f('#result')).to_contain_text('成功 1 / 1')
    f('#close').click()
    expect(f('#bannerLines')).to_contain_text('已完成')
    page.screenshot(path=folder/'banner.png')
    q('[data-view=batch]').click()
    b = page.frame_locator('#batch').locator
    expect(b('#aspect')).to_be_visible()
    b('#files').set_input_files(data['b'])
    expect(b('#list .row')).to_have_count(1)
    for tab in b('#effectTabs button').all():
        tab.click()
        expect(b('.tabPage:visible')).to_have_count(1)
    b('#effectTabs button').first.click()
    b('#aspect').select_option('16:9')
    b('#pixels').select_option('960x540')
    b('#copies').fill('2')
    reuse(b)
    b('#run').click()
    expect(b('#tip')).to_contain_text('2 / 2',timeout=60000)
    expect(b('#jobList .row')).to_have_count(2)
    expect(b('#jobList')).to_be_visible()
    expect(b('#jobList')).to_contain_text(NAME+'_2.mp4')
    b('#jobList button').last.click()
    expect(b('video')).to_have_js_property('videoWidth',960)
    b('video').evaluate('v=>v.pause()')
    page.screenshot(path=folder/'batch.png')
    page.set_viewport_size(dict(width=900,height=660))
    page.screenshot(path=folder/'compact.png')
    b('#inputsView').click()
    b('#rename').click()
    b('#addField').click()
    b('#fieldValue6').fill('第{序号}条')
    b('#separator').fill('_')
    expect(b('#rulePreview')).to_contain_text('名字260618_第1条.mp4')
    b('#nameFields>div').last.get_by_role('button',name='上移').click()
    expect(b('#rulePreview')).to_contain_text('第1条_名字260618.mp4')
    b('#ruleClose').click()
    assert not errors,errors


if __name__=='__main__':
    folder=ROOT/'test_results'/sys.argv[1]
    exercise_host(folder,Path(sys.argv[2]).resolve() if len(sys.argv)>2 else None,exercise)
    results=[]
    for path in (folder/'outputs').rglob('*.mp4'):
        info=probe(path)
        results.append((path.stem,info['width'],info['height']))
        assert info['audio']
        Runner().ffmpeg(['-xerror','-i',path,'-f','null','-'])
    print(results)
    assert sorted(results)==[(NAME,480,640),(NAME,540,540),(NAME,960,540),(NAME+'_2',960,540)]
