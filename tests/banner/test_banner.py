from pathlib import Path
from datetime import date
import subprocess
import sys
import tempfile
import time
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from montage.runtime import binary
from montage.banner.studio import Studio
from montage.banner.banners.catalog import PRESETS,generate
from montage.banner.banners.render import render,validate
from montage.banner.media.analyze import inspect_video,frame,detect,border
from montage.banner.media.naming import ExportRule


def sample(folder, name='守桥.mp4', preset=0, height=70, audio=True, size=(360,640)):
    width,h = size
    path = folder/name
    cmd = [binary('ffmpeg'),'-v','error','-nostdin','-n','-f','lavfi','-i',
           f'testsrc2=size={width}x{h}:duration=1.6:rate=20']
    if preset is not None:
        layer = folder/(name+'.png')
        render(PRESETS[preset],width,height,folder).save(layer)
        cmd += ['-i',str(layer)]
    if audio:
        cmd += ['-f','lavfi','-i','sine=frequency=500:duration=1.6','-c:a','aac']
    if preset is not None:
        cmd += ['-filter_complex','[0:v][1:v]overlay=0:0']
    subprocess.run(cmd+['-c:v','libx264','-crf','17','-pix_fmt','yuv420p',str(path)],check=True)
    return path


class Tests(unittest.TestCase):
    def setUp(self):
        (ROOT/'.tmp').mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=ROOT/'.tmp')
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.app = Studio(self.folder,self.folder)

    def add(self, path):
        with path.open('rb') as stream:
            return self.app.ingest(stream,path.stat().st_size,path.name)

    def test_library(self):
        items = generate('守桥','互动','双行')
        self.assertEqual(len({x['title'] for x in items}),4)
        self.assertTrue(any('桥' in x['title'] for x in items))
        for card in PRESETS+items:
            image = render(card,1080,204,self.app.library)
            self.assertGreater(np.std(image),15)
        key = self.app.api('save',items[0])
        self.assertEqual(self.app.api('list',{})[0]['id'],key)
        self.assertRaises(ValueError,validate,dict(items[0],title=' '))
        self.assertRaises(ValueError,validate,dict(kind='image',asset='../xx'))
        fake = self.folder/'bad.mp4'
        fake.write_bytes(b'bad file')
        self.assertRaises(ValueError,self.add,fake)
        self.assertRaises(ValueError,self.app.api,'export',dict(videos=[],items=[],mode='all'))

    def test_detection(self):
        sky = np.full((208,192,3),125,dtype=np.uint8)
        sky[:68] = np.asarray(render(PRESETS[0],192,68,self.app.library))
        sky[96:] = 230
        self.assertTrue(68<=border([sky,sky],640)<=72)
        for i,height in [(1,40),(0,70),(2,68),(4,62),(5,66),(3,68)]:
            path = sample(self.folder,f'{i}.mp4',i,height,False)
            found = detect(path,inspect_video(path))
            print(f'p{i} source={height} detected={found}')
            self.assertTrue(height<=found<=height+4)
        path = sample(self.folder,'plain.mp4',None)
        self.assertEqual(detect(path,inspect_video(path)),0)

    def test_filenames(self):
        data = dict(game=' 僵尸新娘 ',content='桥面战机',author='谢涵韫',stamp='261228')
        self.assertEqual(self.app.api('filename',data),'僵尸新娘-展示-桥面战机-横幅1-谢涵韫-261228.mp4')
        self.assertEqual(ExportRule.parse(data).filename(500),'僵尸新娘-展示-桥面战机-横幅500-谢涵韫-261228.mp4')
        self.assertEqual(ExportRule.parse(dict(data,stamp='')).stamp,date.today().strftime('%y%m%d'))
        for bad in [dict(author='  '),dict(content='../目录'),dict(game='超过'*21),
                    dict(stamp='260229'),dict(stamp='12345'),dict(game='竖线|')]:
            with self.assertRaises(ValueError):
                self.app.queue.start([None],dict(data,**bad))
        self.assertFalse(self.app.queue.snapshot()['active'])
        self.assertFalse((self.folder/'outputs').exists())

    def test_export(self):
        path = sample(self.folder)
        first = self.add(path)
        second = self.add(sample(self.folder,'silent.mp4',None,audio=False,size=(480,270)))
        key = self.app.api('extract',dict(id=first['id'],height=70,time=0,name='截取'))
        picture = self.app.api('list',{})[0]
        self.assertEqual(picture['id'],key)
        inputs = [dict(id=v['id'],height=height) for v,height in [(first,72),(second,42)]]
        self.app.api('export',dict(videos=inputs,items=[PRESETS[4],picture],mode='all'))
        for _ in range(300):
            status = self.app.queue.snapshot()
            if not status['active']:
                break
            time.sleep(.1)
        self.assertEqual(status['errors'],[])
        self.assertEqual(status['count'],4)
        files = sorted(self.app.queue.folder.glob('*.mp4'))
        self.assertTrue(files[0].name.startswith('001_守桥_'))
        for i,out in enumerate(files):
            meta = inspect_video(out)
            src = [first,second][i//2]
            self.assertEqual(meta['audio'],src['audio'])
            self.assertEqual((meta['w'],meta['h']),(src['w'],src['h']))
            subprocess.run([binary('ffmpeg'),'-v','error','-xerror','-i',str(out),'-f','null','-'],check=True)
        original = np.array(frame(path,first,1.4),float)
        end = np.array(frame(files[0],inspect_video(files[0]),1.4),float)
        self.assertLess(np.abs(original[80:]-end[80:]).mean(),6)
        self.assertGreater(np.abs(original[:68]-end[:68]).mean(),50)
        print('batch=4, body MAE',np.abs(original[80:]-end[80:]).mean())


if __name__=='__main__':
    unittest.main(verbosity=2)
