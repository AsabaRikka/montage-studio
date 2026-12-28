"""One renderer for gallery, live preview and lossless overlay inputs."""
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import os
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps

FONTS = {'bold': 'msyhbd.ttc', 'hei': 'simhei.ttf', 'kai': 'simkai.ttf', 'deng': 'Dengb.ttf'}
FONT_DIR = Path(os.environ['WINDIR']) / 'Fonts'
RESAMPLE = Image.Resampling.LANCZOS


def validate(item):
    if item.get('kind') == 'image':
        if not re.fullmatch('[a-f0-9]{32}', item.get('asset','')):
            raise ValueError('图片编号无效')
        return dict(kind='image', asset=item['asset'], name=str(item['name'])[:48])
    if item.get('font') not in FONTS or item.get('effect') not in ['斜体','描边','粗体']:
        raise ValueError('请选择有效字体与字效')
    result = dict(kind='text', font=item['font'], effect=item['effect'], name=str(item['name'])[:48])
    for key in ('bg','ink','band','small'):
        color = item[key]
        if not re.fullmatch('#[0-9a-fA-F]{6}', color):
            raise ValueError('色值无效')
        result[key] = color
    for key in ('title','sub'):
        value = item[key].strip()
        if len(value) > 40 or any(ord(c) < 32 for c in value):
            raise ValueError('每行限 40 字，不能换行')
        result[key] = value
    if not result['title']:
        raise ValueError('请填写主标题')
    return result


@lru_cache(maxsize=8)
def font_for(name):
    return ImageFont.truetype(str(FONT_DIR/FONTS[name]), 128)


def lettering(canvas, text, y, h, font_name, color, effect):
    font = font_for(font_name)
    outline = effect == '描边'
    stroke = 6 if outline else (2 if font_name=='bold' else 4)
    x0, y0, x1, y1 = font.getbbox(text, stroke_width=stroke)
    layer = Image.new('RGBA', (max(1, x1-x0)+6, max(1, y1-y0)+6))
    ImageDraw.Draw(layer).text((3-x0,3-y0),text,fill=color,font=font,stroke_width=stroke,
                               stroke_fill='#191624' if outline else color)
    if effect == '斜体':
        layer = layer.transform((layer.width+32,layer.height), Image.Transform.AFFINE,
                                (1,.17,-29,0,1,0),Image.Resampling.BICUBIC)
    width = canvas.width
    th = max(1, min(round(h*.77), round(width*.145), round(width*1.64*layer.height/layer.width)))
    tw = max(1,min(round(width*.946), round(th*layer.width/layer.height*1.18)))
    layer = layer.resize((tw,th), RESAMPLE)
    canvas.paste(layer,((width-tw)//2,y+(h-th)//2), layer)


def render(item, width, height, library):
    data = validate(item)
    if data['kind'] == 'image':
        with Image.open(library/(data['asset']+'.png')) as pic:
            return pic.convert('RGB').resize((width,height), RESAMPLE)
    img = Image.new('RGB',(width,height),data['bg'])
    top = int(height*.68) if data['sub'] else height
    lettering(img,data['title'],0,top,data['font'],data['ink'],data['effect'])
    if data['sub']:
        img.paste(data['band'],(0,top,width,height))
        lettering(img,data['sub'],top,height-top,'bold',data['small'],'粗体')
    return img


def png(image):
    stream = BytesIO()
    image.save(stream,'PNG')
    return stream.getvalue()


def normalize_picture(stream):
    with Image.open(stream,formats=('PNG','JPEG','WEBP')) as source:
        if source.width*source.height > 24000000:
            raise ValueError('图片不能超过 2400 万像素')
        rgba = ImageOps.exif_transpose(source).convert('RGBA')
        base = Image.new('RGB',rgba.size,'black')
        base.paste(rgba,mask=rgba.getchannel('A'))
        base.thumbnail((4096,2048), RESAMPLE)
        return base
