"""Map source time to edited time for video, sound and captions."""
import random
import shutil
from montage.runtime import asset
from montage.subtitles.captions import read_srt,write_ass


def timeline(g,o,meta,span):
    head,speed = o['head'],o['speed']
    if not o['segment']:
        g.video = g.node('[0:V:0]',f'trim=start={head}:duration={span},settb=AVTB,setpts=(PTS-STARTPTS)/{speed}')
        return span/speed,g.audio(0,meta,span/speed,head,speed,o['sound'],o['pitch'])
    rng = random.Random(o['seed'])
    parts = []
    duration = 0
    while span>.001:
        if len(parts)>=80:
            raise ValueError('分段变速最多 80 段，请增大段长')
        size = min(span,o['segment'])
        if span-size<.15:
            size = span
        rate = rng.uniform(*o['speedRange'])
        video = g.node('[0:V:0]',f'trim=start={head}:duration={size},settb=AVTB,setpts=(PTS-STARTPTS)/{rate}')
        parts.append(video+g.audio(0,meta,size/rate,head,rate,o['sound'],o['pitch']))
        head += size
        span -= size
        duration += size/rate
    if o['shuffle']:
        rng.shuffle(parts)
    g.parts.append(''.join(parts)+f'concat=n={len(parts)}:v=1:a=1[main][audio]')
    g.video = '[main]'
    return duration,'[audio]'


def subtitles(g,o,path,folder,w,h,duration):
    if o['segment']:
        raise ValueError('分段变速后请单独添加字幕')
    rows = read_srt(path)
    for row in rows:
        for key in ('start','end'):
            row[key] = (row[key]-o['head'])/o['speed']
    write_ass(folder/'track.ass',rows,w,h,dict(font_size=o['subsize'],margin=o['margin'],
              font_color=o['subcolor'],subtitle_position=o['subpos'],outline=o['outline']),duration)
    shutil.copytree(asset('fonts'),folder/'fonts')
    g.apply('subtitles=track.ass:fontsdir=fonts')


def fade(g,label,o,duration):
    d = min(o['fade'],duration/2)
    if not d:
        return label
    return g.node(label,f'afade=in:d={d},afade=out:st={duration-d}:d={d}')
