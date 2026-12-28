"""Timed picture effects and editable detection-free watermark anchors."""

# Approximate offsets for the reference 720-line canvas, measured from the corner.
ANCHORS = {
    '爱奇艺':(234,56,163,59),'好看视频':(312,28,283,80),'梨视频右':(214,33,176,52),
    '梨视频左':(51,43,114,137),'秒拍':(215,25,183,75),'趣多拍':(195,20,175,55),
    '腾讯视频':(236,45,196,55),'微博':(189,35,144,45),'西瓜视频':(280,39,241,67),
    '小红书':(160,34,132,32),'优酷视频':(160,36,132,36),'知乎视频':(153,42,105,50),
    'Bilibili':(119,23,97,44)
}


def anchor(o,w,h):
    if o['anchor']=='manual':
        return
    a,b,c,d = ANCHORS[o['anchor']]
    unit = min(w,h)/720
    x = a*unit if o['anchor']=='梨视频左' else w-a*unit
    o.update(dx=x*100/w,dy=b*unit*100/h,dw=c*unit*100/w,dh=d*unit*100/h)


def effects(g,o,duration):
    if o['cartoon']:
        g.apply("smartblur=1.5:0.8:8,lutyuv=y='floor(val/24)*24',eq=saturation=1.35")
    if o['emboss']:
        g.apply("convolution='-2 -1 0 -1 1 1 0 1 2':0bias=64")
    if o['glow']:
        g.branch('gblur=sigma=8',"blend=all_mode=screen:all_opacity=0.35")
    if o['smart']:
        g.apply('smartblur=2:0.8:10')
    if o['mask']:
        g.apply('vignette=mode=backward')
    if o['mosaic']:
        when = f"gte(t,{o['wait']})"
        if o['hold']:
            clock = "t-{wait}".format(**o)
            if o['gap']:
                clock = f"mod({clock},{o['gap']+o['hold']})"
            when += f"*lt({clock},{o['hold']})"
        g.apply("pixelize=w={mosaic}:h={mosaic}:enable='{when}'".format(**o,when=when))
    if o['border']:
        g.apply("drawbox=x=0:y=0:w=iw:h=ih:color={edgeColor}@{opacity}:t={border}".format(**o))
    if o['mesh']:
        g.apply("drawgrid=w={cellW}:h={cellH}:t={line}:c={edgeColor}@{opacity}".format(**o))
    if o['opening']!='none':
        axis = 'X/W' if o['opening']=='horizontal' else 'Y/H'
        expr = f'if(lt(abs({axis}-0.5),T/{o["openTime"]}/2),B,A)'
        g.branch('null',f"blend=all_expr='{expr}':enable='lt(t,{o['openTime']})'",'drawbox=color=black:t=fill')
    if o['fadeIn']:
        g.apply(f"fade=in:d={o['fadeIn']}")
    if o['fadeOut']:
        d = min(duration,o['fadeOut'])
        g.apply(f'fade=out:st={duration-d}:d={d}')
