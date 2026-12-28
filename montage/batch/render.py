"""One render pass per output, with normalized audio for optional bookends."""
from fractions import Fraction
from tempfile import TemporaryDirectory
from pathlib import Path
from montage.server.media import FORMATS
from .timing import timeline,subtitles,fade
from .effects import effects
from .picture import even, transform, overlay, fill


class Graph:
    def __init__(self):
        self.args = []
        self.parts = []
        self.count = 0

    def input(self,path,loop=False):
        idx = self.count
        self.count += 1
        if loop:
            self.args += ['-stream_loop','-1','-t',self.limit]
        self.args += ['-protocol_whitelist','file','-format_whitelist',FORMATS+',image2,png_pipe,jpeg_pipe,webp_pipe,bmp_pipe',
                      '-i',path]
        return idx

    def node(self,inputs,expr):
        out = f'[q{len(self.parts)}]'
        self.parts.append(inputs+expr+out)
        return out

    def apply(self,expr):
        self.video = self.node(self.video,expr)

    def branch(self,second,join,first='null'):
        k = len(self.parts)
        a,b = f'[a{k}]',f'[b{k}]'
        self.parts.append(self.video+'split'+a+b)
        self.video = self.node(self.node(a,first)+self.node(b,second),join)

    def panels(self,n,across,soft,w,h,grid):
        cols = 2 if grid and n==4 else 3 if grid and n==9 else 1
        labels = [f'[tile{i}]' for i in range(n)]
        self.parts.append(self.video+f'split={n}'+''.join(labels))
        inputs = ''
        for i,label in enumerate(labels):
            scale = fill(even(w/n),h) if across else fill(w,even(h/n))
            if cols>1:
                scale = fill(even(w/cols),even(h/cols))
            if soft and i in (0,n-1):
                scale += ',gblur=sigma=12'
            inputs += self.node(label,scale)
        join = f'xstack=grid={cols}x{cols}' if cols>1 else ('h' if across else 'v')+f'stack={n}'
        self.video = self.node(inputs,join+f',scale={w}:{h},setsar=1')

    def audio(self,idx,meta,duration,head=0,speed=1,volume=100,pitch=False):
        if not meta['audio']:
            return self.node('',f'anullsrc=r=48000:cl=stereo,atrim=duration={duration}')
        fx = f'atrim=start={head},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo'
        if speed!=1 and pitch:
            fx += f',asetrate={round(48000*speed)},aresample=48000'
        elif speed!=1:
            fx += f',atempo={speed**.5},atempo={speed**.5}'
        return self.node(f'[{idx}:a:0]',fx+f',volume={volume/100},apad,atrim=duration={duration}')


def bitrate(o,meta):
    if o['rate']=='crf':
        return [dict(cpu='-crf',nvenc='-cq',qsv='-global_quality',amf='-qp_p')[o['encoder']],o['crf']]
    kbps = o['kbps']
    if o['rate']=='ratio':
        base = meta['video'].get('bit_rate')
        if not base:
            raise ValueError('无法获取原码率，请改用固定码率或质量模式')
        kbps = max(1,round(int(base)*o['ratio']/1000))
    return ['-b:v',str(kbps)+'k']


def render(runner,source,assets,o,target,preview=False,progress=None):
    path,meta = source
    g = Graph()
    g.input(path)
    head,speed = o['head'],o['speed']
    span = min(meta['duration']-head-o['tail'],o['length'] or meta['duration'])
    duration = span/speed
    if duration<.1:
        raise ValueError('去头尾或变速后不足 0.1 秒')
    w,h = even(meta['width']),even(meta['height'])
    rate = meta['video']['avg_frame_rate']
    fps = o['fps'] or (float(Fraction(rate)) if rate not in ('0/0','0/1') else 30)
    fps = round(min(120,max(1,fps)),5)
    duration,audio = timeline(g,o,meta,span)
    g.limit = min(6,duration) if preview else duration
    g.apply(f'scale={w}:{h},setsar=1,format=yuv420p')
    w,h = transform(g,o,w,h)
    g.apply(f'fps={fps}')
    if 'back' in assets:
        idx = g.input(assets['back'][0])
        blur = f",gblur=sigma={o['backBlur']}" if o['backBlur'] else ''
        bg = g.node(f'[{idx}:v]',fill(w,h)+blur+f',fps={fps},tpad=stop_mode=clone:stop_duration={duration}')
        g.apply(f"scale={even(w*o['foreground']/100)}:{even(h*o['foreground']/100)}")
        g.video = g.node(bg+g.video,"overlay=x=(W-w)*(1+{moveX}/100)/2:y=(H-h)*(1+{moveY}/100)/2:shortest=1".format(**o))
    effects(g,o,duration)
    if o['dedup']:
        g.apply('mpdecimate')
    if o['skip']:
        g.apply("select='mod(n+1,{skip})'".format(**o))
    with TemporaryDirectory(dir=target.parent) as scratch:
        lines = dict(caption='text',title2='line2',title3='line3')
        for layer in ('pip','frame','logo','extra',*lines):
            if layer in assets or (layer in lines and o[lines[layer]]):
                overlay(g,o,layer,assets.get(layer),w,h,Path(scratch))
        if 'srt' in assets:
            subtitles(g,o,assets['srt'][0],Path(scratch),w,h,duration)
        if o['fadeBoth']:
            audio = fade(g,audio,o,duration)
        if 'bg' in assets:
            track,info = assets['bg']
            music = g.audio(g.input(track,not o['once']),info,duration,volume=o['music'])
            music = fade(g,music,o,max(.01,duration-o['delay']))
            music = g.node(music,f"adelay={round(o['delay']*1000)}:all=1")
            audio = g.node(audio+music,'amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.97:level=0')
        pieces = [g.video+audio]
        for key in ('intro','outro'):
            if key in assets:
                clip,info = assets[key]
                i = g.input(clip)
                length = info['duration']
                v = g.node(f'[{i}:V:0]',f'setpts=PTS-STARTPTS,{fill(w,h)},fps={fps},format=yuv420p')
                pieces.insert(0 if key=='intro' else len(pieces),v+g.audio(i,info,length))
                duration += length
        if len(pieces)>1:
            g.parts.append(''.join(pieces)+f'concat=n={len(pieces)}:v=1:a=1[vout][aout]')
            g.video,audio = '[vout]','[aout]'
        limit = min(duration,6) if preview else duration
        codec = ['libx264','-preset','veryfast'] if o['encoder']=='cpu' else ['h264_'+o['encoder']]
        runner.ffmpeg([*g.args,'-filter_complex',';'.join(g.parts),'-map',g.video,'-map',audio,
                       '-t',limit,'-c:v',*codec,'-threads',4,'-pix_fmt','yuv420p',
                       '-fps_mode','vfr',*bitrate(o,meta),'-c:a','aac','-b:a','192k',
                       '-movflags','+faststart','-progress','pipe:1',target],duration=limit,progress=progress,cwd=scratch)
