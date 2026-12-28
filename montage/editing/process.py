from __future__ import annotations
import hashlib
import json
import math
import os
import queue
import re
import subprocess
import threading
from pathlib import Path
from montage.runtime import binary


class Cancelled(Exception):
    pass


class Runner:
    def __init__(self, stop=None, log=None):
        self.stop = stop or threading.Event()
        self.log = log or (lambda _: None)

    def run(self, args, cwd=None, progress=None, duration=0):
        if self.stop.is_set():
            raise Cancelled('已停止')
        flags = (subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS) if os.name == 'nt' else 0
        process = subprocess.Popen([str(x) for x in args], cwd=cwd, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, creationflags=flags, stdin=subprocess.DEVNULL)
        messages = queue.Queue()
        def reader():
            for line in iter(process.stdout.readline, b''):
                messages.put(line.decode('utf-8', errors='replace'))
            messages.put(None)
        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        result = []
        try:
            while True:
                if self.stop.is_set():
                    raise Cancelled('已停止，完成的文件会保留。')
                try:
                    line = messages.get(timeout=0.15)
                except queue.Empty:
                    continue
                if line is None:
                    break
                result.append(line)
                if progress and duration and line.startswith('out_time_us='):
                    try:
                        progress(min(99, int(float(line.split('=')[1]) / 1e6 / duration * 100)))
                    except ValueError:
                        pass
            process.wait()
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            thread.join(timeout=2)
            process.stdout.close()
        output = ''.join(result)
        if process.returncode:
            self.log(output[-6000:])
            raise RuntimeError(output[-2200:] or f'处理组件退出：{process.returncode}')
        return output

    def ffmpeg(self, args, **kwargs):
        return self.run([binary('ffmpeg'), '-hide_banner', '-loglevel', 'error', '-nostdin', '-y',
                         '-filter_complex_threads', '2', *args], **kwargs)


def probe(path: Path, runner=None):
    runner = runner or Runner()
    info = json.loads(runner.run([binary('ffprobe'), '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)]))
    video = next((s for s in info.get('streams', []) if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')), None)
    audio = next((s for s in info.get('streams', []) if s['codec_type'] == 'audio'), None)
    if not video and not audio:
        raise ValueError(f'无法读取媒体：{path.name}')
    raw_duration = (video or {}).get('duration') or info.get('format', {}).get('duration') or (audio or {}).get('duration')
    duration = float(raw_duration or 0)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f'无法读取媒体时长：{path.name}')
    width, height = (video or {}).get('width', 0), (video or {}).get('height', 0)
    if video:
        sar = video.get('sample_aspect_ratio', '1:1')
        if re.fullmatch(r'\d+:\d+', sar):
            a, b = map(int, sar.split(':'))
            if a and b:
                width = round(width * a / b)
        rotation = next((int(float(s.get('rotation', 0))) for s in video.get('side_data_list', []) if 'rotation' in s), 0)
        if abs(rotation) % 180 == 90:
            width, height = height, width
    return dict(duration=duration, video=video, audio=audio, width=width, height=height)


def signature(path):
    path = Path(path).resolve()
    stat = path.stat()
    return [str(path), stat.st_size, stat.st_mtime_ns]


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
