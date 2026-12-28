"""Validate the browser's recipe before building any FFmpeg expressions."""
import random
from .effects import ANCHORS

# Default, minimum and maximum. A pair samples once per output.
FIELDS = {
    'head': (0,0,86400), 'tail': (0,0,86400), 'speed': (1,.25,4),
    'dx': (75,0,99), 'dy': (4,0,99), 'dw': (20,1,99), 'dh': (10,1,99),
    'brightness': (0,-1,1), 'contrast': (1,0,3), 'saturation': (1,0,3),
    'sharp': (0,0,2), 'noise': (0,0,20), 'angle': (0,-45,45),
    'width': (1080,64,4096), 'height': (1920,64,4096),
    'panels': (1,1,9), 'zoom': (0,0,1), 'period': (4,.5,120),
    'fps': (0,0,120), 'skip': (0,0,10000),
    'crf': (20,0,51), 'kbps': (3000,100,200000), 'ratio': (1,.2,8),
    'sound': (100,0,200), 'music': (25,0,200), 'font': (6,1,30),
    'mirror': (.5,0,1), 'backBlur':(0,0,60),'foreground':(85,10,100),
    'moveX':(0,-100,100),'moveY':(0,-100,100),
}
LAYERS = ('logo','extra','pip','caption','title2','title3','frame')
for key in ('left','right','top','bottom'):
    FIELDS[key] = (0,0,8192)
for key in ('d','s'):
    FIELDS[key+'Start'] = FIELDS[key+'End'] = (0,0,86400)
FIELDS.update(seconds=(5,.1,86400),point=(0,0,86400),threshold=(-35,-90,-1),minimum=(.5,.05,60),
              fadeTime=(.3,.01,10),fade=(0,0,60),delay=(0,0,3600),length=(0,0,86400),
              sx=(5,0,99),sy=(85,0,99),sw=(20,1,99),sh=(10,1,99),segment=(0,0,3600),
              subsize=(54,12,200),margin=(70,0,600),outline=(2,0,12),inset=(0,0,40))
for layer in LAYERS:
    FIELDS[layer+'Start'] = FIELDS[layer+'End'] = (0,0,86400)
    for field, bounds in {'X':(6,0,4096),'Y':(6,0,4096),'Alpha':(1,0,1),'Width':(24,1,100)}.items():
        FIELDS[layer+field] = bounds
FIELDS.update(mosaic=(0,0,256),wait=(0,0,86400),gap=(0,0,86400),hold=(0,0,86400),
              opacity=(.5,0,1),border=(0,0,500),cellW=(90,5,4096),cellH=(90,5,4096),line=(1,1,50),
              fadeIn=(0,0,300),fadeOut=(0,0,300),openTime=(1,.1,60),workers=(1,1,4))
INTEGER = {'width','height','panels','skip','crf','kbps','workers','border','line','mosaic','cellW','cellH'}
CHOICES = dict(turn='none left right h v', fit='pad fill stretch blur reflect',
               axis='auto horizontal vertical', rate='crf fixed ratio',
               effect='none gray negative warm cold', edges='cut full keep',
               color='white yellow black red lime', removal='repair blur block')
CHOICES.update(anchor='manual '+' '.join(ANCHORS),opening='none horizontal vertical',
               edgeColor='white black yellow red',container='mp4 source',encoder='cpu nvenc qsv amf',
               subpos='bottom top center',subcolor='FFFFFF FFFF00 00FF00',
               unit='percent pixel',cropMode='manual all tl tr bl br random')
for layer in LAYERS:
    CHOICES[layer+'Pos'] = 'tr tl br bl center top bottom random'
    CHOICES[layer+'Move'] = 'still scroll bounce'


def parse(raw, seed):
    rng = random.Random(seed)
    values = {}
    for key,(default,low,high) in FIELDS.items():
        item = raw.get(key,default)
        a,b = item if isinstance(item,list) else (item,item)
        if not (low <= a <= b <= high) or (key in INTEGER and (int(a)!=a or int(b)!=b)):
            raise ValueError(f'{key} 范围应在 {low} 至 {high} 之间，下限不能大于上限')
        values[key] = rng.randint(int(a),int(b)) if key in INTEGER else round(rng.uniform(a,b),5)
    for key,opts in CHOICES.items():
        values[key] = raw.get(key,opts.split()[0])
        if values[key] not in opts.split():
            raise ValueError('无效选项 '+key)
    for key in ('resize','delogo','soft','dedup','randomLogo','second','pitch','shuffle','fadeBoth','once','match','grid',
                'mesh','smart','glow','emboss','mask','cartoon','matchCover'):
        values[key] = raw.get(key) is True
    values['strip'] = str(raw.get('strip',''))[:100]
    for key in ('text','line2','line3'):
        values[key] = str(raw.get(key,'')).strip()
        if len(values[key]) > 200:
            raise ValueError('文字最多 200 字')
    for key in (*LAYERS,'d','s'):
        if values.get(key+'Pos')=='random':
            values[key+'Pos'] = rng.choice(['tr','tl','br','bl','center'])
        if values[key+'End'] and values[key+'End']<=values[key+'Start']:
            raise ValueError('图层结束时间需晚于开始时间')
    if values['unit']=='percent' and (values['left']+values['right']>=99 or values['top']+values['bottom']>=99):
        raise ValueError('裁剪后没有足够画面')
    if values['dx']+values['dw']>100 or values['dy']+values['dh']>100:
        raise ValueError('去水印区域超出画面')
    if values['sx']+values['sw']>100 or values['sy']+values['sh']>100:
        raise ValueError('第二处去水印区域超出画面')
    values['seed'] = seed
    v = raw.get('speed',1)
    values['speedRange'] = v if isinstance(v,list) else [v,v]
    if values['segment'] and values['segment']<.25:
        raise ValueError('分段至少 0.25 秒')
    if values['resize'] and (values['width']%2 or values['height']%2):
        raise ValueError('输出宽高应为偶数')
    if 0 < values['fps'] < 12 or values['skip']==1:
        raise ValueError('帧率至少 12，抽帧间隔至少 2')
    if values['shuffle'] and not values['segment']:
        raise ValueError('请先填写分段秒数再重排片段')
    return values
