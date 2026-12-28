"""Spatial filters. Dimensions follow the displayed orientation of the source."""
import math
import random
from PIL import Image, ImageDraw, ImageFont
from montage.runtime import asset
from .effects import anchor


def even(x):
    return max(2, int(x)//2*2)


def fill(w,h):
    return f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1'


def caption(text, size, color, path):
    font = ImageFont.truetype(str(asset('fonts/NotoSansSC-VF.ttf')),size)
    stroke = max(1,size//22)
    style = dict(font=font,stroke_width=stroke,align='center')
    x,y,r,b = ImageDraw.Draw(Image.new('L',(1,1))).multiline_textbbox((0,0),text,**style)
    if (r-x)*(b-y)>24000000 or r-x>16384:
        raise ValueError('文字过长，请缩小字号或分行')
    im = Image.new('RGBA',(r-x+4,b-y+4))
    ImageDraw.Draw(im).multiline_text((2-x,2-y),text,fill=color,
        stroke_fill='white' if color=='black' else 'black',**style)
    im.save(path)
    return im.size


def transform(g,o,w,h):
    anchor(o,w,h)
    for prefix in (['d','s'] if o['second'] else ['d']) if o['delogo'] else []:
        x,y = max(2,even(w*o[prefix+'x']/100)), max(2,even(h*o[prefix+'y']/100))
        a,b = min(w-x-2,even(w*o[prefix+'w']/100)),min(h-y-2,even(h*o[prefix+'h']/100))
        start,end = o[prefix+'Start'],o[prefix+'End'] or 9999999
        when = f":enable='between(t,{start},{end})'"
        if min(a,b)<4:
            raise ValueError('去水印区域太小或太靠边')
        region = f'x={x}:y={y}:w={a}:h={b}'
        if o['removal']=='repair':
            g.apply('delogo='+region+when)
        elif o['removal']=='block':
            g.apply('drawbox='+region+':color=black:t=fill'+when)
        else:
            g.branch(f'crop={a}:{b}:{x}:{y},gblur=sigma=14',f'overlay={x}:{y}'+when)
    mode = o['cropMode']
    if mode=='random':
        mode = random.Random(o['seed']).choice(['tl','tr','bl','br'])
    if mode!='manual':
        for key,letter in zip(('left','right','top','bottom'),'lrtb'):
            o[key] = o['inset'] if mode=='all' or letter in mode else 0
    elif o['unit']=='pixel':
        for key,size in zip(('left','right','top','bottom'),(w,w,h,h)):
            o[key] *= 100/size
    x,y = int(w*o['left']/100), int(h*o['top']/100)
    w,h = even(w*(100-o['left']-o['right'])/100), even(h*(100-o['top']-o['bottom'])/100)
    if min(w,h)<16:
        raise ValueError('裁剪后画面过小')
    g.apply(f'crop={w}:{h}:{x}:{y}')
    turn = o['turn']
    if turn!='none':
        g.apply(dict(left='transpose=cclock',right='transpose=clock',h='hflip',v='vflip')[turn])
        if turn in ('left','right'):
            w,h = h,w
    if o['angle']:
        rad = math.radians(o['angle'])
        c,s = math.cos(rad),abs(math.sin(rad))
        if o['edges']=='full':
            w,h = even(w*c+h*s+2),even(h*c+w*s+2)
        elif o['edges']=='cut':
            factor = c+max(w/h,h/w)*s
            w,h = even(w/factor),even(h/factor)
        g.apply(f'rotate={rad}:ow={w}:oh={h}')
    if o['noise']:
        g.apply("hqdn3d="+str(o['noise']))
    if o['sharp']:
        g.apply("unsharp=5:5:"+str(o['sharp']))
    g.apply('eq=brightness={brightness}:contrast={contrast}:saturation={saturation}'.format(**o))
    if o['effect']!='none':
        g.apply(dict(gray='hue=s=0',negative='negate',warm='colorbalance=rs=.12:bs=-.1',
                     cold='colorbalance=bs=.12:rs=-.1')[o['effect']])
    if o['resize']:
        w,h = o['width'],o['height']
        pad = f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2'
        if o['fit']=='blur':
            g.branch(pad,'overlay=(W-w)/2:(H-h)/2',fill(w,h)+',gblur=sigma=25')
        elif o['fit']=='reflect':
            top = even(h*.78)
            g.apply(fill(w,top))
            g.branch(f'vflip,crop={w}:{h-top}:0:0,lut=y=val*'+str(o['mirror']), 'vstack',
                     'null')
        else:
            g.apply(dict(pad=pad+f',pad={w}:{h}:(ow-iw)/2:(oh-ih)/2',fill=fill(w,h),
                         stretch=f'scale={w}:{h}')[o['fit']])
    g.apply('setsar=1')
    n = o['panels']
    if n>1:
        across = o['axis']=='horizontal' or (o['axis']=='auto' and w>=h)
        g.panels(n,across,o['soft'],w,h,o['grid'])
    if o['zoom']:
        g.apply("scale=w='ceil(iw*(1+{zoom}*(1-cos(2*PI*t/{period}))/2)/2)*2':"
                "h='ceil(ih*(1+{zoom}*(1-cos(2*PI*t/{period}))/2)/2)*2':eval=frame,"
                "crop={w}:{h},setsar=1".format(**o,w=w,h=h))
    return w,h


def overlay(g,o,layer,source,w,h,folder):
    pct = o[layer+'Width']
    width = even(w*pct/100)
    when = ":enable='between(t,{},{})'".format(o[layer+'Start'],o[layer+'End'] or 9999999)
    lines = dict(caption='text',title2='line2',title3='line3')
    if layer in lines:
        path = folder/(layer+'.png')
        a,b = caption(o[lines[layer]],max(10,int(min(w,h)*o['font']/100)),o['color'],path)
        width = even(min(a,w*.96,h*.96*a/b))
    else:
        path,meta = source
        a,b = meta['width'],meta['height']
        width = even(min(width,h*a/b))
    height = even(width*b/a)
    if layer=='frame':
        width,height = even(w-2*o['frameX']),even(h-2*o['frameY'])
        if min(width,height)<8:
            raise ValueError('边框边距过大')
    idx = g.input(path,loop=layer=='pip')
    alpha = o[layer+'Alpha']
    label = g.node(f'[{idx}:v:0]',f'setpts=PTS-STARTPTS,scale={width}:{height},setsar=1,format=rgba,colorchannelmixer=aa={alpha}')
    pos = o[layer+'Pos']
    x,y = o[layer+'X'],o[layer+'Y']
    px = f'W-w-{x}' if pos in ('tr','br') else str(x) if pos in ('tl','bl') else f'(W-w)/2+{x}'
    py = f'H-h-{y}' if pos in ('bl','br','bottom') else f'(H-h)/2+{y}' if pos=='center' else str(y)
    if o[layer+'Move']=='scroll':
        px = 'W-mod(t*(W+w)/7,W+w)'
    elif o[layer+'Move']=='bounce':
        px,py = '(W-w)*abs(sin(t*.52))','(H-h)*abs(sin(t*.71))'
    if layer=='frame':
        px,py = x,y
    g.video = g.node(g.video+label,f"overlay=x='{px}':y='{py}':eof_action=repeat{when}")
