"""Run only a locally installed, authenticated offline bundle."""
import hashlib
import json
from pathlib import Path
import sys
from threading import Lock

from montage.runtime import APP_DIR, ROOT, asset, self_command

INSTALL = '需要离线扩展。请把扩展包中的 OfflineTools 文件夹解压到最外层 MontageStudio.exe 旁，重新打开软件。'
BUNDLE = APP_DIR.parent/'OfflineTools'
LOCK = Lock()


def available():
    if not getattr(sys,'frozen',False):
        return (asset('models/small/model.bin')).is_file()
    return (BUNDLE/'OfflineTools.exe').is_file() and (BUNDLE/'manifest.sig').is_file()


def inventory(folder):
    result = {}
    for p in folder.rglob('*'):
        if p.is_symlink() or p.is_junction():
            raise ValueError('离线扩展不能包含目录链接')
        name = p.relative_to(folder).as_posix()
        if p.is_file() and name not in ('manifest.json','manifest.sig'):
            with p.open('rb') as f:
                result[name] = hashlib.file_digest(f,'sha256').hexdigest()
    return result


def verify(folder, public):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.serialization import load_pem_public_key

    raw = (folder/'manifest.json').read_bytes()
    signature = (folder/'manifest.sig').read_bytes()
    load_pem_public_key(public).verify(signature,raw,padding.PKCS1v15(),hashes.SHA256())
    manifest = json.loads(raw)
    if (manifest['format']!='MontageOffline/1' or 'OfflineTools.exe' not in manifest['files']
            or manifest['files']!=inventory(folder)):
        raise ValueError('离线扩展文件不匹配')


def command(action, source, output, *args):
    if action not in ('--transcribe','--separate'):
        raise ValueError('未知离线操作')
    if not getattr(sys,'frozen',False):
        model = asset('models/small' if action=='--transcribe' else 'models/separation/UVR-MDX-NET-Inst_HQ_3.onnx')
        return self_command(action,str(source),str(output),str(model),*args)
    if not available():
        raise RuntimeError(INSTALL)
    with LOCK:
        try:
            verify(BUNDLE,(ROOT/'offline-public.pem').read_bytes())
        except Exception as exc:
            raise RuntimeError('离线扩展校验失败，请重新解压原始离线扩展包。') from exc
    return [str(BUNDLE/'OfflineTools.exe'),action,str(source),str(output),*args]
