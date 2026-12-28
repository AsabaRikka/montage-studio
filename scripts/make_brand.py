"""Compile the workspace's 32-unit double-chevron mark as PNG and Windows ICO."""
from pathlib import Path
from PIL import Image, ImageDraw

folder = Path(__file__).resolve().parent.parent / 'assets/ui'
folder.mkdir(parents=True, exist_ok=True)
image = Image.new('RGBA', (1024, 1024))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((0, 0, 1023, 1023), radius=256, fill='#202124')
for x in (5, 15):
    points = [(0,8), (6,8), (11,16), (6,24), (0,24), (5,16)]
    draw.polygon([((x+dx)*32, y*32) for dx,y in points], fill='#ffffff')
image.resize((512, 512), Image.Resampling.LANCZOS).save(folder / 'logo.png')
image.save(folder / 'MontageStudio.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
print(folder)
