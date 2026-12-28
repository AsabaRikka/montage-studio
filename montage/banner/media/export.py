"""Serial export queue. Publish only after FFmpeg and metadata checks succeed."""
from datetime import datetime
import re
import subprocess
from ...runtime import binary
import threading
from uuid import uuid4

from ..banners.render import render
from .analyze import inspect_video, QUIET, LIMITS, FLAGS
from .naming import ExportRule


def safe_name(value):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f%]', '_',value).strip(' .')[:38] or '视频'


def encode(video, layer, target, progress, stop,canvas=None):
    w,h = (video[k]+video[k]%2 for k in ('w','h'))
    resize = 'pad=ceil(iw/2)*2:ceil(ih/2)*2'
    if canvas:
        w,h = map(int,canvas['resolution'].split('x'))
        crop = canvas['fit']=='crop'
        resize = f"scale={w}:{h}:force_original_aspect_ratio={'increase' if crop else 'decrease'}:force_divisible_by=2,"
        resize += (f'crop={w}:{h}' if crop else f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2')+',setsar=1'
    audio = ['-c:a','copy'] if all(a=='aac' for a in video['audio']) else ['-c:a','aac','-b:a','192k']
    cmd = [binary('ffmpeg'), *QUIET, '-nostdin','-xerror','-n', *LIMITS, '-i',str(video['path']),
           '-i',str(layer), '-filter_complex',
           f"[0:{video['stream']}][1:v]overlay=0:0:eof_action=repeat,{resize}[v]",
           '-map','[v]','-map','0:a?', '-c:v','libx264','-preset','veryfast','-crf','17',
           '-threads','6','-pix_fmt','yuv420p','-fps_mode','passthrough', *audio,
           '-movflags','+faststart','-progress','pipe:1','-nostats',str(target)]
    errfile = layer.with_suffix('.log')
    with errfile.open('wb') as err:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE,stderr=err,creationflags=FLAGS) as proc:
            for line in proc.stdout:
                if stop.is_set():
                    proc.terminate()
                    break
                if line.startswith(b'out_time_us='):
                    value = line.strip().split(b'=')[1]
                    if value.isdigit():
                        progress(min(.99, int(value)/1e6/video['duration']))
            code = proc.wait()
    if stop.is_set():
        raise InterruptedError('任务已停止')
    if code:
        raise ValueError(errfile.read_text('utf8','replace')[-350:] or f'编码器返回 {code}')
    check = inspect_video(target)
    if (check['w'],check['h'])!=(w,h) or len(check['audio'])!=len(video['audio']):
        raise ValueError('导出尺寸或音轨数量不一致')
    if abs(check['duration']-video['duration'])>max(.5,video['duration']*.02):
        raise ValueError('导出时长与原片不符')


class Queue:
    def __init__(self, root, temp, library):
        self.root, self.temp, self.library = root, temp, library
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.state = dict(active=False, total=0)
        self.folder = root

    def snapshot(self):
        with self.lock:
            return dict(self.state)

    def start(self, tasks, naming=None,canvas=None):
        with self.lock:
            if self.state['active']:
                raise ValueError('已有导出任务在运行')
            if not 1 <= len(tasks) <= 500:
                raise ValueError('每批可导出 1 至 500 条视频')
            rule = ExportRule.parse(naming) if naming is not None else None
            self.folder = self.root/(datetime.now().strftime('%Y%m%d_%H%M%S_')+uuid4().hex[:5])
            self.folder.mkdir(parents=True)
            self.stop.clear()
            self.state = dict(active=True,total=len(tasks),count=0,progress=0,errors=[],current='准备中',
                              folder=self.folder.name,cancelled=False)
            threading.Thread(target=self.worker,args=(tasks,rule,canvas),daemon=False).start()

    def change(self, **fields):
        with self.lock:
            self.state.update(fields)

    def worker(self,tasks,rule,canvas):
        done, errors = 0, []
        try:
            for i,(video,banner,h) in enumerate(tasks):
                if self.stop.is_set():
                    break
                if rule:
                    name = rule.filename(i+1)
                else:
                    title = banner.get('title',banner['name'])
                    name = f"{i+1:03}_{safe_name(video['name'].rsplit('.',1)[0])}_{safe_name(title)}.mp4"
                part = self.folder/('.'+uuid4().hex+'.part.mp4')
                layer = part.with_suffix('.png')
                self.change(current=name,progress=i)
                try:
                    render(banner,video['w'],h,self.library).save(layer)
                    encode(video,layer,part,lambda p:self.change(progress=i+p),self.stop,canvas)
                    part.rename(self.folder/name)
                    done += 1
                except InterruptedError:
                    break
                except Exception as exc:
                    errors.append(f'{name} · {exc}')
                finally:
                    self.change(count=done,errors=errors.copy())
                    for file in (part,layer,part.with_suffix('.log')):
                        file.unlink(missing_ok=True)
        except Exception as exc:
            self.change(errors=errors+[str(exc)])
        finally:
            self.change(active=False,current='',cancelled=self.stop.is_set(),progress=done+len(errors))
