"""Standalone queue operations using local media only."""
import json
import re
from montage.offline.services import command
from montage.server.media import FORMATS
from montage.subtitles.captions import write_srt
from .render import Graph
from .picture import even, fill

TRANSITIONS = 'circleclose circlecrop circleopen diagbl diagbr diagtl diagtr dissolve distance fade fadeblack fadegrays fadewhite hblur hlslice horzclose horzopen hrslice pixelize radial rectcrop slidedown slideleft slideright slideup smoothdown smoothleft smoothright smoothup squeezeh squeezev vdslice vertclose vertopen vuslice wipebl wipebr wipedown wipeleft wiperight wipetl wipetr wipeup'.split()
GROUP = ('merge','montage','stack','folders')
EXT = dict(audio='.mp3',subs='.srt',speech='.srt',snapshot='.jpg',gif='.gif')
TOOLS = (*GROUP,'split','quiet','silent','cover','dub','photo','freeze',*EXT)


def speech(runner,path,dest):
    wav = dest.with_suffix('.wav')
    temp = dest.with_suffix('.json')
    runner.ffmpeg(['-protocol_whitelist','file','-format_whitelist',FORMATS,'-i',path,
                   '-vn','-ar',16000,'-ac',1,wav])
    runner.run(command('--transcribe',wav,temp,'zh',''))
    rows = json.loads(temp.read_text('utf8'))
    if not rows:
        raise ValueError('未识别到语音')
    write_srt(dest,rows)


def join(runner,sources,o,target,stack):
    if len(sources)<2 or len(sources)>(9 if stack else 40):
        raise ValueError('画面拼接需 2–9 条，合并需 2–40 条')
    w,h = [even(sources[0][1][k]) for k in ('width','height')]
    fx,seconds = o['transition'],o['fadeTime']
    g = Graph()
    vs,aus,lengths = [],[],[]
    cols = 2 if len(sources)<=4 else 3
    rows = (len(sources)+cols-1)//cols
    cw,ch = (even(w/cols),even(h/rows)) if stack else (w,h)
    for path,m in sources:
        idx = g.input(path)
        vs.append(g.node(f'[{idx}:V:0]',fill(cw,ch)+',fps=30,format=yuv420p,settb=AVTB,setpts=PTS-STARTPTS'))
        lengths.append(m['duration'])
        if not stack or idx==0:
            aus.append(g.audio(idx,m,m['duration']))
    if stack:
        layout = '|'.join(f'{i%cols*cw}_{i//cols*ch}' for i in range(len(vs)))
        v = g.node(''.join(vs),f'xstack=inputs={len(vs)}:layout={layout}:shortest=1:fill=black')
        a = aus[0]
    elif fx=='none':
        g.parts.append(''.join(v+a for v,a in zip(vs,aus))+f'concat=n={len(vs)}:v=1:a=1[v][a]')
        v,a = '[v]','[a]'
    else:
        if 2*seconds>=min(lengths):
            raise ValueError('转场过长，请设为最短视频的一半以下')
        v,a,total = vs[0],aus[0],lengths[0]
        for vi,ai,d in zip(vs[1:],aus[1:],lengths[1:]):
            v = g.node(v+vi,f'xfade=transition={fx}:duration={seconds}:offset={total-seconds},settb=AVTB')
            a = g.node(a+ai,f'acrossfade=d={seconds}')
            total += d-seconds
    runner.ffmpeg([*g.args,'-filter_complex',';'.join(g.parts),'-map',v,'-map',a,
                   '-shortest','-c:v','libx264','-pix_fmt','yuv420p','-preset','veryfast','-c:a','aac',target])


def remove_silence(runner,args,meta,o,target):
    log = runner.ffmpeg(['-loglevel','info',*args,'-vn','-af',
        'silencedetect=noise={threshold}dB:d={minimum}'.format(**o),'-f','null','-'])
    last = 0
    keep = []
    for kind,time in re.findall(r'silence_(start|end): ([0-9.]+)',log):
        if kind=='start' and float(time)-last>.05:
            keep.append((last,float(time)))
        if kind=='end':
            last = float(time)
    if meta['duration']-last>.05:
        keep.append((last,meta['duration']))
    if not keep or len(keep)>200:
        raise ValueError('没有可保留的声音，或有声片段超过 200 段')
    expr = '+'.join(f'between(t,{a},{b})' for a,b in keep)
    runner.ffmpeg([*args,'-vf',f"select='{expr}',setpts=N/FRAME_RATE/TB",
                   '-af',f"aselect='{expr}',asetpts=N/SR/TB",target])


def run_tool(runner,mode,sources,assets,o,dest):
    if mode in GROUP:
        return join(runner,sources,o,dest,mode=='stack')
    path,m = sources[0]
    if mode=='photo':
        return runner.ffmpeg(['-loop',1,'-i',path,'-t',o['seconds'],'-vf',
                              'scale=ceil(iw/2)*2:ceil(ih/2)*2','-pix_fmt','yuv420p',dest])
    args = ['-protocol_whitelist','file','-format_whitelist',FORMATS,'-i',path]
    if mode in ('speech','quiet','audio') and not m['audio']:
        raise ValueError('视频没有音轨')
    if mode=='speech':
        return speech(runner,path,dest)
    if mode=='quiet':
        return remove_silence(runner,args,m,o,dest)
    if mode=='split':
        d = o['seconds']
        if m['duration']/d>500:
            raise ValueError('分段过多，请调大每段时长')
        return runner.ffmpeg([*args,'-force_key_frames',f'expr:gte(t,n_forced*{d})','-f','segment',
                              '-segment_time',d,'-reset_timestamps',1,dest.parent/'part-%04d.mp4'])
    if mode in ('dub','cover'):
        role = 'bg' if mode=='dub' else 'frame'
        if role not in assets:
            raise ValueError('请先选择配音或封面文件')
        args += (['-stream_loop',-1] if mode=='dub' else [])+['-i',assets[role][0]]
        args += ['-map','0:V:0','-c:v:0','copy']
        if mode=='dub':
            args += ['-map','1:a:0','-c:a','aac','-t',m['duration']]
        else:
            args += ['-map','0:a?','-map','1:v','-c:v:1','mjpeg','-disposition:v:1','attached_pic']
    elif mode in ('snapshot','gif','freeze'):
        if o['point']>=m['duration']:
            raise ValueError('起始位置超出片长')
        args += ['-ss',o['point'],'-an']
        if mode=='gif':
            args += ['-t',o['seconds'],'-vf','fps=12,scale=480:-2']
        elif mode=='freeze':
            args = ['-ss',o['point'],*args[:-3],'-vf',
                    'select=eq(n\\,0),tpad=stop_mode=clone:stop_duration='+str(o['seconds']),
                    '-t',o['seconds'],'-an']
        else:
            args += ['-frames:v',1]
    else:
        args += dict(audio=['-vn','-c:a','libmp3lame'],silent=['-map','0:V:0','-c:v','copy'],
                     subs=['-map','0:s:0','-c:s','srt'])[mode]
    runner.ffmpeg([*args,dest])
