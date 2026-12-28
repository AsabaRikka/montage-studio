# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.win32 import versioninfo as vi

root=Path(SPECPATH)
import sys
sys.path.insert(0, str(root))
from montage import DISPLAY_VERSION, __version__
from montage.studio.picker import compile_picker
picker = root/'.tmp'/'picker'/'MediaPicker.exe'
compile_picker(root, picker)
datas=[(str(root/'assets'),'assets'),(str(root/'montage/banner/ui'),'montage/banner/ui')]
datas.append((str(picker), '.'))
datas.append((str(root/'montage/studio/ui'),'montage/studio/ui'))
binaries=[]
hiddenimports=['scipy._external.array_api_compat.numpy.fft',
               'scipy._external.array_api_compat.numpy.linalg']
for package in ['faster_whisper','ctranslate2','onnxruntime','tokenizers','av','huggingface_hub']:
    d,b,h=collect_all(package)
    datas+=d;binaries+=b;hiddenimports+=h
a=Analysis([str(root/'main.py')],pathex=[str(root)],binaries=binaries,datas=datas,hiddenimports=hiddenimports,
    excludes=['torch','tensorflow','matplotlib','pandas','IPython','PyQt5','PyQt6','pytest'],noarchive=False,optimize=0)
# Qt on Windows uses the OS ICU ABI (unversioned symbols). An unrelated
# Poppler directory on the build PATH has ICU 78 with suffixed exports;
# collecting that same-named DLL prevents Qt from starting. Use Windows ICU.
a.binaries=[entry for entry in a.binaries if Path(entry[0]).name.lower()
            not in {'icuuc.dll','icudt78.dll'}]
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
