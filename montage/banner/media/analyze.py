"""Read only local video containers. Work in display orientation, including rotated phones."""
from io import BytesIO
import json
import math
import subprocess
from ...runtime import binary

import numpy as np
from PIL import Image

QUIET = ['-hide_banner','-loglevel','error']
LIMITS = ['-protocol_whitelist','file','-format_whitelist','mov,matroska,webm,avi,flv,mpegts']
FLAGS = subprocess.CREATE_NO_WINDOW


def run(args, timeout=45):
    result = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=FLAGS)
    if result.returncode:
        reason = result.stderr.decode('utf8','replace').strip()[-320:]
        raise ValueError('视频处理失败 '+reason)
    return result.stdout


def inspect_video(path):
    info = json.loads(run([binary('ffprobe'), *QUIET, *LIMITS, '-show_streams', '-show_format',
                           '-of','json',str(path)]))
    streams = info['streams']
    video = next((s for s in streams if s['codec_type']=='video'
                  and not s['disposition'].get('attached_pic')), None)
    if not video:
        raise ValueError('找不到视频画面')
    w,h = video['width'], video['height']
    rotation = next((s['rotation'] for s in video.get('side_data_list',[]) if 'rotation' in s), 0)
    if round(rotation/90) % 2:
        w,h = h,w
    seconds = float(video.get('duration') or info['format'].get('duration',0))
    if not math.isfinite(seconds) or seconds<=0 or min(w,h)<64 or max(w,h)>8192:
        raise ValueError('视频时长异常或分辨率不在 64 至 8192 像素内')
    audios = [s['codec_name'] for s in streams if s['codec_type']=='audio']
    return dict(w=w,h=h,duration=seconds,audio=audios,stream=video['index'])


def frame(path, info, time=0, small=False):
    w,h = info['w'], info['h']
    # Keep vertical pixel positions so detection can locate even a 1-pixel change.
    filt = f'scale=192:{h}:flags=area,crop=192:{math.ceil(h*.33/2)*2}:0:0' if small else 'null'
    raw = run([binary('ffmpeg'), *QUIET, '-nostdin', *LIMITS, '-ss',str(time),'-i',str(path),
               '-map',f"0:{info['stream']}",'-vf',filt,'-frames:v','1','-f','image2pipe',
               '-vcodec','png','pipe:1'])
    if not raw:
        raise ValueError('该时刻无可解码的画面')
    return Image.open(BytesIO(raw)).convert('RGB')


def border(samples, height):
    """Look for a stable, full-width step below a predominantly flat graphics strip."""
    data = np.stack(samples).astype(np.int16)
    delta = np.abs(np.diff(data, axis=1)).max(axis=3)
    steps = (delta>13).mean(axis=2).min(axis=0)
    flat = (np.abs(np.diff(data,axis=2)).max(axis=3)<9).mean(axis=(0,2))
    stable = (np.ptp(data,axis=0).max(axis=2)<18).mean(axis=1)
    edges = np.abs(data[:,:,:4].mean(axis=2)-data[:,:,-4:].mean(axis=2)).max(axis=(0,2))
    first = max(3, int(height*.025))
    last = min(len(steps)-2, int(height*.28))
    candidates = []
    for y in range(first, last+1):
        if steps[y-1] < .63 or stable[:y].mean() < .84 or flat[:y].mean()<.42:
            continue
        if flat[max(0,y-3):y].mean() < .72:
            continue
        # Both bands usually span the frame in one color. Prefer the outermost edge
        # of the graphic, even when a subtitle is busier than the scene underneath.
        if (edges[:y]<35).mean() >= .8:
            candidates.append(y)
    if not candidates:
        return 0
    # Chroma subsampling can leave several adjacent rows at a single boundary.
    boundaries = []
    for y in candidates:
        if boundaries and y-boundaries[-1] <= 4:
            boundaries[-1] = y
        else:
            boundaries.append(y)
    end = boundaries[0]
    for y in boundaries[1:]:
        # A horizontal sky or HUD edge is not a subtitle. Require a second
        # lettered band with uniform edges directly after the main title.
        if y-end > end*.95:
            break
        region = slice(end+1,y-1)
        if (edges[region]<35).mean()>.82 and (flat[region]<.87).mean()>.18:
            end = y
            break
    return min(height, (end+3)//2*2)


def detect(path, info):
    times = [0]
    if info['duration'] >= 1:
        times.extend(info['duration']*x for x in (.32,.67))
    samples = [np.asarray(frame(path,info,t,True)) for t in times]
    return border(samples,info['h'])
