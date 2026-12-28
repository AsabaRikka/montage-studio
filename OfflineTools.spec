# Build separately from the Windows workbench. Models stay outside StudioCore.
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

root=Path(SPECPATH)
datas=[(str(root/'assets/models'),'models'),(str(root/'assets/licenses'),'licenses')]
datas+=collect_data_files('faster_whisper')
binaries=[]
for package in ('ctranslate2','onnxruntime'):
    binaries+=collect_dynamic_libs(package)
a=Analysis([str(root/'scripts/offline_worker.py')],pathex=[str(root)],datas=datas,binaries=binaries,
    hiddenimports=['scipy._external.array_api_compat.numpy.fft','scipy._external.array_api_compat.numpy.linalg'],
    excludes=['torch','tensorflow','matplotlib','pandas','IPython','PyQt5','PyQt6','pytest','PySide6',
              'numba','llvmlite','pyarrow','hf_xet','onnx','sklearn','sympy','cv2','transformers'])
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='OfflineTools',icon=str(root/'assets/ui/MontageStudio.ico'),
        debug=False,strip=False,upx=False,console=True)
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='OfflineTools')
