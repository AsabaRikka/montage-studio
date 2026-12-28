"""Only locally synthesized fixtures; exercise the actual bundled encoders."""
import io
from montage.runtime import binary
import pytest
from PIL import Image
from montage.batch.session import Batch
from montage.batch.options import parse
from montage.editing.process import Runner,probe


@pytest.fixture(scope='module')
def context(tmp_path_factory):
    root = tmp_path_factory.mktemp('media')
    b = Batch(root,root)
    source = root/'彩条.mp4'
    Runner().ffmpeg(['-f','lavfi','-i','testsrc2=s=320x180:r=25:d=2',
                     '-f','lavfi','-i','sine=f=440:d=2','-c:v','libx264','-c:a','aac',source])
    audio = root/'测试.wav'
    Runner().ffmpeg(['-i',source,'-vn',audio])
    img = root/'mark.png'
    Image.new('RGBA',(60,36),(0,255,0,100)).save(img)
    srt = root/'彩条.srt'
    srt.write_text('1\n00:00:00,000 --> 00:00:01,500\n测试字幕\n',encoding='utf8')
    files = {r:[b.register(r,p,p.name)['key']] for r,p in dict(main=source,photo=img,
             logo=img,extra=img,frame=img,cover=img,back=img,pip=source,bg=audio,intro=source,outro=source,srt=srt).items()}
    return b,files


def execute(context,mode='edit',roles='',**options):
    b,files = context
    keys = files['photo' if mode=='photo' else 'main']
    if mode in ('merge','montage','stack','folders'):
        keys = keys*2
    data = dict(mode=mode,keys=keys,options=options,assets={r:files[r] for r in roles.split()})
    b.action('start',data,None)
    b.worker.join(35)
    if b.worker.is_alive():
        b.shutdown()
        pytest.fail('合成视频处理超时')
    row = b.state['rows'][0]
    assert row['status']=='已完成',row.get('error',row)
    paths = [b.output/name for name in row['result'].split('、')]
    for p in paths:
        if p.suffix in ('.mp4','.mp3'):
            Runner().ffmpeg(['-xerror','-i',p,'-f','null','-'])
    return paths


@pytest.mark.parametrize('mode','merge folders montage stack split quiet silent cover dub photo freeze audio gif snapshot'.split())
def test_tools(context,mode):
    out = execute(context,mode,'frame bg',seconds=1,transition='fade')
    if mode=='split':
        assert len(out)==2
    if mode in ('merge','folders'):
        assert abs(probe(out[0])['duration']-3.7)<.12
    if mode=='silent':
        assert not probe(out[0])['audio']


def test_combined(context):
    out, = execute(context,roles='logo extra frame pip intro outro bg srt',head=.1,tail=.1,speed=1.2,
                   text='视频测试',captionPos='bottom',line2='第二行',line3='标题',logoMove='bounce',
                   delogo=True,second=True,contrast=[.9,1.1],noise=2,sharp=.5,fade=.2,delay=.1,fadeBoth=True,
                   panels=3,soft=True,resize=True,width=180,height=320,fit='blur',fps=24,zoom=.05,skip=15)
    m = probe(out)
    assert (m['width'],m['height'])==(180,320) and abs(m['duration']-5.5)<.15 and m['audio']


@pytest.mark.parametrize('settings',[dict(segment=.5,speed=[.8,1.3],shuffle=True,pitch=True),
    dict(delogo=True,removal='blur',resize=True,width=320,height=180,fit='reflect',dedup=True),
    dict(grid=True,panels=4,angle=2,turn='left',left=10,rate='ratio'),
    dict(rate='fixed',turn='v',effect='gray',cropMode='random',inset=3)])
def test_edit(context,settings):
    assert probe(execute(context,**settings)[0])['duration']>1


def test_validation(context):
    b,files = context
    for options in (dict(width=75,resize=True),dict(dx=97,dw=10),dict(speed=[2,1]),dict(turn='bad'),
                    dict(fps=121),dict(top=60,bottom=50)):
        with pytest.raises(ValueError):
            parse(options,1)
    with pytest.raises(ValueError):
        b.upload('main','bad.mp4',io.BytesIO(b''),2)
    b.action('start',dict(keys=files['main'],options={'head':30}),None)
    b.worker.join()
    assert b.state['rows'][0]['status']=='失败'


def test_composite_effects(context):
    out, = execute(context,roles='cover',delogo=True,anchor='微博',cartoon=True,emboss=True,glow=True,
                   mask=True,smart=True,mesh=True,border=4,mosaic=8,wait=.1,gap=.1,hold=.1,
                   opening='horizontal',fadeIn=.1,fadeOut=.1,strip='彩')
    assert out.stem.startswith('条_') and probe(out)['duration']>1.9


def test_parallel_and_cancel(context):
    b,files = context
    data = dict(keys=files['main'],copies=3,options=dict(workers=2))
    b.action('start',data,None)
    b.worker.join(20)
    rows = b.state['rows']
    assert all(r['status']=='已完成' for r in rows) and len({r['result'] for r in rows})==3
    b.action('start',data,None)
    b.action('stop',{},None)
    b.worker.join(10)
    assert all(r['status']=='已停止' for r in b.state['rows'])


def test_background(context):
    out, = execute(context,roles='back',backBlur=5,moveY=-55,foreground=75)
    assert abs(probe(out)['duration']-2)<.12


def test_embedded_text(context):
    b,files=context
    src=b.files[files['main'][0]][1]
    embedded=b.temp/'带字幕.mp4'
    Runner().ffmpeg(['-i',src,'-i',src.with_suffix('.srt'),'-c','copy','-c:s','mov_text',embedded])
    key=b.register('main',embedded,embedded.name)['key']
    result,=execute((b,{'main':[key]}),'subs')
    assert '测试字幕' in result.read_text('utf8')


def test_remove_gap(context):
    b,files=context
    src=b.files[files['main'][0]][1]
    gap=b.temp/'静音区间.mp4'
    Runner().ffmpeg(['-i',src,'-af',"volume=0:enable='between(t,0.5,1.5)'",'-c:v','copy',gap])
    k=b.register('main',gap,gap.name)['key']
    out,=execute((b,{'main':[k]}),'quiet')
    info=probe(out)
    assert .9<info['duration']<1.15
    assert abs(float(info['audio']['duration'])-info['duration'])<.1


def test_source_sidecars(context):
    b,files=context
    src=b.files[files['main'][0]][1]
    Image.new('RGB',(50,50),'white').save(src.with_suffix('.jpg'))
    key=b.pick('files',lambda *_:[src])['items'][0]['key']
    out,=execute((b,{'main':[key]}),match=True,matchCover=True,container='source')
    assert 'attached_pic=1' in Runner().run([binary('ffprobe'),
        '-v','error','-select_streams','v:1','-show_streams',out])


def test_preview_is_temporary(context):
    b,files=context
    before=set(b.output.iterdir())
    b.action('start',dict(keys=files['main'],preview=True,options=dict(speed=.25)),None)
    b.worker.join(10)
    row=b.state['rows'][0]
    assert row['status']=='已完成'
    preview=b.playable[row['play']]
    assert preview.parent==b.temp and set(b.output.iterdir())==before
    assert abs(probe(preview)['duration']-6)<.15
