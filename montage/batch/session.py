"""Only accept picked files and uploaded bytes. No client paths or commands."""
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from threading import Event, Lock, Thread
from uuid import uuid4

from PIL import Image
from montage.editing.process import Runner, Cancelled, probe
from montage.server.media import VIDEO_TYPES,AUDIO_TYPES,UploadProbe
from .options import parse
from .effects import ANCHORS
from .render import render
from montage.export.templates import Pattern
from montage.offline.services import INSTALL, available
from .tools import TOOLS, EXT, GROUP, TRANSITIONS, run_tool

IMAGES = {'png','jpg','jpeg','webp','bmp'}
ROLES = dict(main=VIDEO_TYPES,logo=IMAGES,extra=IMAGES,frame=IMAGES,photo=IMAGES,cover=IMAGES,back=IMAGES,
             intro=VIDEO_TYPES,outro=VIDEO_TYPES,pip=VIDEO_TYPES,bg=AUDIO_TYPES,srt={'srt'})


class Batch:
    def __init__(self,temp,output):
        self.temp = temp
        self.output = output/'批量处理'
        self.files = {}
        self.playable = {}
        self.lock = Lock()
        self.stop = Event()
        self.worker = None
        self.state = dict(active=False,rows=[])

    def register(self,role,path,name,group=''):
        ext = path.suffix[1:].lower()
        if ext not in ROLES[role]:
            raise ValueError('文件类型不支持')
        info = {}
        if ext in IMAGES:
            with Image.open(path) as im:
                if im.width*im.height>32000000:
                    raise ValueError('图片最大 3200 万像素')
                im.verify()
            clean = self.temp/(uuid4().hex+'.png')
            with Image.open(path) as im:
                im.convert('RGBA').save(clean)
                info = dict(width=im.width,height=im.height)
            path = clean
        elif role=='srt':
            if path.stat().st_size>8*1024**2:
                raise ValueError('字幕文件不能超过 8 MB')
        else:
            info = probe(path,UploadProbe())
            if not info['audio' if role=='bg' else 'video']:
                raise ValueError('未找到可用音轨或画面')
        key = uuid4().hex
        self.files[key] = (role,path,info,name,group)
        if role=='main':
            self.playable[key] = path
        return dict(key=key,name=name,group=group,**{k:info.get(k,0) for k in ('duration','width','height')})

    def upload(self,role,name,stream,size):
        name = Path(name).name
        ext = Path(name).suffix.lower()
        if ext[1:] not in ROLES[role] or not 0<size<=4*1024**3:
            raise ValueError('格式不支持、文件为空或超过 4 GB')
        path = self.temp/(uuid4().hex+ext)
        try:
            with path.open('xb') as f:
                while size:
                    buf = stream.read(min(1048576,size))
                    if not buf:
                        raise ValueError('文件传输中断')
                    size -= f.write(buf)
            return self.register(role,path,name)
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def pick(self,kind,choose):
        if kind not in ('output','files','folder'):
            raise ValueError('无效操作')
        paths = choose(kind,self.output)
        results,errors = [],[]
        if paths and kind=='output':
            self.output = Path(paths[0])
        elif paths:
            items = sorted(Path(paths[0]).rglob('*')) if kind=='folder' else map(Path,paths)
            for p in items:
                if p.suffix[1:].lower() not in VIDEO_TYPES or not p.is_file():
                    continue
                try:
                    results.append(self.register('main',p,p.name,str(p.parent)))
                except Exception as exc:
                    errors.append(p.name+' '+str(exc)[:140])
        return dict(items=results,errors=errors,folder=str(self.output))

    def action(self,route,data,choose):
        if route=='state':
            with self.lock:
                return dict(self.state,rows=[row.copy() for row in self.state['rows']],
                            folder=str(self.output),transitions=TRANSITIONS,anchors=list(ANCHORS),desktop=bool(choose),
                            offline=available())
        if route=='stop':
            self.stop.set()
            return {}
        if route=='open':
            if not self.output.is_dir():
                raise ValueError('请先导出文件')
            os.startfile(self.output)
            return {}
        with self.lock:
            if self.state['active']:
                raise ValueError('当前仍在处理')
            if route=='pick' and choose:
                return self.pick(data['kind'],choose)
            if route!='start':
                raise ValueError('无效操作')
            keys = data['keys']
            count,mode = data.get('copies',1),data.get('mode','edit')
            if mode not in ('edit',*TOOLS) or not 1<=len(keys)<=500 or not 1<=count<=100:
                raise ValueError('请选择 1–500 条素材，每组最多生成 100 份')
            groups = {}
            for i,key in enumerate(keys):
                role,_,_,_,folder = self.files[key]
                if role!=('photo' if mode=='photo' else 'main'):
                    raise ValueError('请移出类型不匹配的素材')
                group = folder if mode=='folders' else 0 if mode in GROUP else i
                groups.setdefault(group,[]).append(key)
            if len(groups)*count>1000:
                raise ValueError('单次最多处理 1000 组')
            if data.get('preview') and (mode!='edit' or len(keys)*count!=1):
                raise ValueError('请选择一条视频预览')
            workers = parse(data['options'],0)['workers']
            if isinstance(data['options'].get('workers'),list):
                raise ValueError('请指定并行数量')
            if mode=='speech':
                if not available():
                    raise ValueError(INSTALL)
                workers = 1
            if data['options'].get('transition','none') not in ['none',*TRANSITIONS]:
                raise ValueError('无效转场')
            data['pattern'] = Pattern.parse(data['naming']) if data.get('naming') else None
            tasks = [(group,i) for group in groups.values() for i in range(count)]
            rows = [dict(key=g[0],name=self.files[g[0]][3],status='等待中') for g,_ in tasks]
            for number,row in enumerate(rows,1):
                row['number'] = number
                if data['pattern']:
                    row['target'] = data['pattern'].filename(number)[:-4]
            self.state = dict(active=True,rows=rows)
            self.stop.clear()
            self.worker = Thread(target=self.work,args=(tasks,data,mode,workers))
            self.worker.start()
        return {}

    def work(self,tasks,data,mode,workers):
        def job(idx):
            row = self.state['rows'][idx]
            group,copy = tasks[idx]
            try:
                if self.stop.is_set():
                    raise Cancelled()
                row.update(status='处理中')
                self.process(row,group,copy,data,mode)
            except Cancelled:
                row.update(status='已停止')
            except Exception as exc:
                row.update(status='失败',error=str(exc)[-650:] or type(exc).__name__)
        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                list(pool.map(job,range(len(tasks))))
        finally:
            with self.lock:
                self.state['active'] = False

    def process(self,row,group,copy,data,mode):
        seed = str(data.get('seed',0))+group[0]+str(copy)
        rng = random.Random(seed)
        o = parse(data['options'],seed)
        o['transition'] = data['options'].get('transition','none')
        assets = {}
        for role,keys in data.get('assets',{}).items():
            if not keys:
                continue
            if role not in ROLES or role in ('main','photo') or any(self.files[k][0]!=role for k in keys):
                raise ValueError('辅助文件类型不匹配')
            key = rng.choice(keys) if role!='logo' or o['randomLogo'] else keys[copy%len(keys)]
            if (role=='srt' and o['match']) or (role=='cover' and o['matchCover']):
                stem = Path(row['name']).stem.lower()
                key = next((k for k in keys if Path(self.files[k][3]).stem.lower()==stem),None)
                if not key:
                    raise ValueError('缺少同名字幕或封面')
            assets[role] = self.files[key][1:3]
        sources = [self.files[key][1:3] for key in group]
        if mode=='edit' and self.files[group[0]][4]:
            for role,flag,extensions in [('srt','match',['.srt']),('cover','matchCover',['.jpg','.png','.jpeg','.webp'])]:
                if o[flag] and role not in assets:
                    for suffix in extensions:
                        sibling = sources[0][0].with_suffix(suffix)
                        if sibling.is_file() and not sibling.is_symlink():
                            entry = self.register(role,sibling,sibling.name)
                            assets[role] = self.files[entry['key']][1:3]
                            break
        if mode=='montage':
            rng.shuffle(sources)
        preview = data.get('preview',False)
        root = self.temp if preview else self.output
        root.mkdir(parents=True,exist_ok=True)
        runner = Runner(self.stop)
        with TemporaryDirectory(dir=root) as tmp:
            dest = Path(tmp)/('output'+EXT.get(mode,'.mp4'))
            if mode=='edit':
                if not preview and o['container']=='source':
                    ext = sources[0][0].suffix.lower()
                    if ext not in ('.mov','.mp4','.m4v','.mkv','.avi'):
                        raise ValueError('源容器不支持 H.264，请选择 MP4')
                    dest = dest.with_suffix(ext)
                render(runner,sources[0],assets,o,dest,preview,lambda n:row.update(status=f'{n}%'))
                if not preview and 'cover' in assets:
                    if dest.suffix!='.mp4':
                        raise ValueError('嵌入封面请使用 MP4')
                    covered = dest.with_name('covered.mp4')
                    runner.ffmpeg(['-i',dest,'-i',assets['cover'][0],'-map','0','-map','1:v','-c','copy',
                                   '-c:v:1','mjpeg','-disposition:v:1','attached_pic',covered])
                    dest = covered
            else:
                run_tool(runner,mode,sources,assets,o,dest)
            products = sorted(Path(tmp).glob('part-*.mp4')) if mode=='split' else [dest]
            if not products or any(not p.stat().st_size for p in products):
                raise ValueError('没有生成有效文件')
            if self.stop.is_set():
                raise Cancelled()
            names = []
            for i,p in enumerate(products):
                stem = Path(row['name']).stem.replace(o['strip'],'').strip(' .') or '视频'
                base = uuid4().hex if preview else row.get('target',stem[:100]+'_处理')
                if mode=='split':
                    base += f'_{i+1:03}'
                n = 1
                while True:
                    target = root/(base+('' if n==1 else '_'+str(n))+p.suffix)
                    try:
                        if target.exists():
                            raise FileExistsError()
                        p.rename(target)
                        break
                    except FileExistsError:
                        n += 1
                names.append(target.name)
                if i==0 and p.suffix=='.mp4':
                    key = uuid4().hex
                    self.playable[key] = target
                    row.update(play=key)
            row.update(status='已完成',result='、'.join(names))

    def shutdown(self):
        self.stop.set()
        if self.worker:
            self.worker.join()
