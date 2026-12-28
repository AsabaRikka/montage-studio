from __future__ import annotations
import math
import shutil
import uuid
from pathlib import Path
from montage.runtime import asset
from montage.subtitles.captions import write_ass
from montage.editing.process import Runner, probe


def dimensions(settings, info):
    if settings['resolution'] == 'source':
        return max(2, round(info['width'] / 2) * 2), max(2, round(info['height'] / 2) * 2)
    w, h = map(int, settings['resolution'].split('x'))
    return w, h


def video_filter(w, h, fps, fit, duration):
    if fit == 'crop':
        scale = f'scale={w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2:reset_sar=1,crop={w}:{h}'
    else:
        scale = f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black'
    return f'{scale},setsar=1,fps={fps},format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=duration={duration:.6f},settb=AVTB,setpts=PTS-STARTPTS'


def audio_filter(volume, duration):
    return f'aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS,volume={volume},apad,atrim=duration={duration:.6f},asetpts=PTS-STARTPTS'


def watermark_filter(path, settings, info):
    """Repair a normalized source rectangle before any output crop/padding."""
    region = settings.get('watermarks', {}).get(str(Path(path).resolve()))
    if not region:
        return ''
    values = [float(region[k]) for k in ('x', 'y', 'w', 'h')]
    x, y, rw, rh = values
    if not all(math.isfinite(v) for v in values) or min(x, y) < 0 or min(rw, rh) <= 0 or x+rw > 1.00001 or y+rh > 1.00001:
        raise ValueError('水印区域必须位于视频画面内。')
    w, h = info['width'], info['height']
    left, top = max(1, round(x*w)), max(1, round(y*h))
    right, bottom = min(w-1, round((x+rw)*w)), min(h-1, round((y+rh)*h))
    if right-left < 4 or bottom-top < 4:
        raise ValueError('水印区域太小，请重新框选。')
    return f'scale={w}:{h},setsar=1,delogo=x={left}:y={top}:w={right-left}:h={bottom-top},'


def preview_frame(path, settings, seconds, output, segments=None, source_size=False, runner=None):
    """Render the same source repair and ASS styling used by the export pipeline."""
    runner = runner or Runner()
    info = probe(Path(path), runner)
    if not info['video']:
        raise ValueError('素材不包含视频画面。')
    w, h = (info['width'], info['height']) if source_size else dimensions(settings, info)
    at = max(0, min(float(seconds), info['duration']-1/settings['fps']))
    # Seek at the input for speed; restore the timeline for ASS before rendering.
    chain = watermark_filter(path, settings, info)
    chain += video_filter(w, h, settings['fps'], settings['fit'], info['duration'])
    chain += f',setpts=PTS+{at:.6f}/TB'
    folder = Path(output).parent
    folder.mkdir(parents=True, exist_ok=True)
    ass = folder / (uuid.uuid4().hex + '.ass')
    try:
        if segments is not None:
            fonts = folder / 'fonts'
            fonts.mkdir(exist_ok=True)
            for font in asset('fonts').glob('*tf'):
                if not (fonts / font.name).exists():
                    shutil.copy2(font, fonts / font.name)
            write_ass(ass, segments, w, h, settings, info['duration'])
            chain += f',subtitles={ass.name}:fontsdir=fonts'
        runner.ffmpeg(['-ss', str(at), '-i', path, '-vf', chain, '-frames:v', '1', '-threads', '2', output], cwd=folder)
    finally:
        ass.unlink(missing_ok=True)
    return info
