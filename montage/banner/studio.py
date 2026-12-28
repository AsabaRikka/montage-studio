"""Session-scoped videos and persistent personal banner collection."""
from io import BytesIO
import json
import os
from pathlib import Path
from uuid import uuid4

from .banners.catalog import PRESETS, generate
from .banners.render import normalize_picture, png, render, validate
from .media.analyze import inspect_video, detect, frame
from .media.export import Queue
from .media.naming import ExportRule
from montage.export.templates import templates
from montage.export.canvas import canvas


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'数值必须在 {low} 至 {high} 之间')
    return value


def height(info, value):
    return integer(value, 2, int(info['h']*.4))


def write_once(directory, spec):
    key = uuid4().hex
    path = directory/(key+'.json')
    temporary = path.with_suffix('.part')
    temporary.write_text(json.dumps(dict(spec,id=key),ensure_ascii=False),encoding='utf8')
    temporary.rename(path)
    return key


class Studio:
    def __init__(self,root,temp,output=None):
        self.library = root/'banners'
        self.inbox = {}
        self.selected = {}
        self.library.mkdir(parents=True,exist_ok=True)
        self.temp = temp
        self.videos = {}
        self.queue = Queue(output or root/'outputs',temp,self.library)

    def ingest(self,stream,size,name):
        key = uuid4().hex
        path = self.temp/(key+'.video')
        try:
            with path.open('xb') as out:
                while size:
                    chunk = stream.read(min(size,1024*1024))
                    if not chunk:
                        raise ValueError('文件传输中断')
                    size -= len(chunk)
                    out.write(chunk)
            info = inspect_video(path)
            auto = detect(path,info)
            meta = dict(info,id=key,name=name[:180],auto=auto)
            self.videos[key] = dict(meta,path=path)
            return meta
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def image(self, image, name):
        asset = uuid4().hex
        image.save(self.library/(asset+'.png'))
        return write_once(self.library,dict(name=name[:48],asset=asset,kind='image'))

    def video(self,key):
        if key not in self.videos:
            raise ValueError('视频已失效，请重新导入')
        return self.videos[key]

    def api(self,route,data):
        if route=='incoming':
            return self.inbox.get(data.get('ticket'), [])
        if route=='selected':
            group = self.inbox.get(data.get('ticket'), [])
            entry = group[integer(data['index'],0,len(group)-1)]
            path = self.selected[entry['key']]
            info = inspect_video(path)
            key = uuid4().hex
            meta = dict(info,id=key,name=path.name,auto=detect(path,info))
            self.videos[key] = dict(meta,path=path)
            return meta
        if route=='list':
            files = sorted(self.library.glob('*.json'),key=lambda f:f.stat().st_mtime_ns,reverse=True)
            return [json.loads(p.read_text('utf8')) for p in files] + PRESETS
        if route=='generate':
            brightness = None
            if data.get('id'):
                info = self.video(data['id'])
                h = height(info,data['height'])
                pic = frame(info['path'],info)
                region = pic.crop((0,h,info['w'],h+max(2,info['h']//8)))
                brightness = region.convert('L').resize((1,1)).getpixel((0,0))
            return generate(data['topic'],data['tone'],data['lines'],int(data['round']),brightness)
        if route=='save':
            item = validate(data)
            if item['kind']!='text':
                raise ValueError('图片已在库中')
            return write_once(self.library,item)
        if route=='render':
            w,h = integer(data['w'],32,8192),integer(data['h'],2,3276)
            return png(render(data['item'],w,h,self.library))
        if route in ('still','extract'):
            info = self.video(data['id'])
            pic = frame(info['path'],info,max(0,min(float(data['time']),info['duration']-.1)))
            if route=='still':
                pic.thumbnail((960,1280))
                return png(pic)
            h = height(info,data['height'])
            return self.image(pic.crop((0,0,info['w'],h)),data['name'])
        if route=='templates':
            return templates(self.library.parent,data)
        if route=='filename':
            return ExportRule.parse(data).filename(1)
        if route=='export':
            cards = [validate(x) for x in data['items']]
            tasks = []
            for i,entry in enumerate(data['videos']):
                info = self.video(entry['id'])
                if data['mode']=='all':
                    group = cards
                else:
                    group = [cards[i%len(cards)]] if cards else []
                for card in group:
                    h = height(info,entry['height'])
                    tasks.append((info,card,h))
                    if len(tasks)>500:
                        raise ValueError('一次最多 500 条，请拆分导出')
            self.queue.start(tasks, data.get('naming'),canvas(data.get('canvas')))
            return self.queue.snapshot()
        if route=='status':
            return self.queue.snapshot()
        if route=='cancel':
            self.queue.stop.set()
            return True
        if route=='folder':
            folder = self.queue.folder
            folder.mkdir(parents=True,exist_ok=True)
            os.startfile(folder)
            return True
        raise ValueError('未知操作')

    def upload(self,route,stream,size,name):
        if route=='video':
            return self.ingest(stream,size,name)
        if route=='picture' and size<=25*1024*1024:
            return self.image(normalize_picture(BytesIO(stream.read(size))), Path(name).stem)
        raise ValueError('请选择 25 MB 以内的 PNG、JPG 或 WebP 图片')
