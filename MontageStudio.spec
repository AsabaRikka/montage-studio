# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
import base64
import re
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from PyInstaller.utils.win32 import versioninfo as vi

root=Path(SPECPATH)
import sys
sys.path.insert(0, str(root))
from montage import DISPLAY_VERSION, __version__
from montage.studio.picker import compile_picker
picker = root/'.tmp'/'picker'/'MediaPicker.exe'
compile_picker(root, picker)
# Keep the offline worker and the Qt diagnostic suite out of the Web workbench.
# Pin the same public identity as the LAN updater. No private key is needed here.
pin=(root/'src/Signing.cs').read_text('ascii')
def number(name):
    encoded=re.search(f'<{name}>([^<]+)</{name}>',pin).group(1)
    return int.from_bytes(base64.b64decode(encoded,validate=True),'big')
public=RSAPublicNumbers(number('Exponent'),number('Modulus')).public_key()
pem=root/'.tmp'/'offline-public.pem'
pem.write_bytes(public.public_bytes(Encoding.PEM,PublicFormat.SubjectPublicKeyInfo))
datas=[(str(root/'assets'/name),'assets/'+name) for name in ('bin','fonts','ui','licenses')]
datas.extend([(str(picker),'.'),(str(pem),'.'),(str(root/'assets/dependency_versions.json'),'assets'),
              (str(root/'montage/banner/ui'),'montage/banner/ui'),(str(root/'montage/studio/ui'),'montage/studio/ui')])
exclude=['torch','tensorflow','matplotlib','pandas','IPython','PyQt5','PyQt6','pytest','PySide6','shiboken6',
         'scipy','numba','llvmlite','pyarrow','faster_whisper','ctranslate2','onnxruntime','av','tokenizers',
         'huggingface_hub','transformers','sympy','cv2','montage.ui','montage.audio.separation','montage.banner.desktop']
exclude.extend('montage.diagnostics.'+p.stem for p in (root/'montage/diagnostics').glob('*.py')
               if p.stem not in ('__init__','studio','selftest'))
a=Analysis([str(root/'main.py')],pathex=[str(root)],datas=datas,excludes=exclude,noarchive=False,optimize=0)
pyz=PYZ(a.pure)
numbers = tuple(map(int, __version__.split('.'))) + (0,)
info = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[vi.StringFileInfo([vi.StringTable('080404B0', [
        vi.StringStruct('ProductName', '混剪工坊'), vi.StringStruct('FileDescription', '混剪工坊'),
        vi.StringStruct('FileVersion', __version__), vi.StringStruct('ProductVersion', DISPLAY_VERSION)
    ])]), vi.VarFileInfo([vi.VarStruct('Translation', [2052, 1200])])])
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='MontageStudio',icon=str(root/'assets/ui/MontageStudio.ico'),version=info,debug=False,strip=False,upx=False,console=False)
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='MontageStudio')
