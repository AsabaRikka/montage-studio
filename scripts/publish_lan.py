"""Publish an already tested, signed Windows package via the configured 57 SSH host."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from base64 import b64decode
from package_lan import OUT, ROOT, APP, publisher, version

HOST = 'win10-57'
OPTIONS = ['-o', 'StrictHostKeyChecking=yes', '-o', 'BatchMode=yes']
REMOTE = 'D:/Web Server/MontageUpdates'

def verify(key, manifest, name, number):
    payload, signature = (OUT/manifest).read_bytes().rsplit(b' ', 1)
    key.verify(b64decode(signature), payload, padding.PKCS1v15(), hashes.SHA256())
    path = OUT/name
    with path.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest().upper()
    if payload.decode() != f'{number} {path.stat().st_size} {sha}':
        raise RuntimeError('Manifest mismatch')
    return sha


def check_reports():
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError(version)
    exe = APP/'StudioCore/MontageStudio.exe'
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    for mode, report in [('quick', 'quick_verification.json'), ('history', '历史记录验证.json'),
                         ('banner', 'verified.json'), ('studio', 'verified.json')]:
        path = ROOT/'test_results'/f"lan{version.replace('.0.', '')}_{mode}"/report
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not data['passed'] or data['exe_sha256'] != digest:
            raise RuntimeError(f'Unverified {mode} binary')
        if mode == 'studio' and not (data.get('native_picker') and data.get('embedded')):
            raise RuntimeError('Missing desktop picker or embedded editor verification')
        if mode in ('quick', 'history') and Path(data['data_directory']) != path.parent/'diagnostic_data':
            raise RuntimeError(f'Expected isolated {mode} verification')


def publish():
    check_reports()
    key = publisher(False).public_key()
    archive = f'MontageStudio-{version}.zip'
    index = f'files-{version}.gz'
    checks = {archive: verify(key, 'full.txt', archive, version),
              index: verify(key, 'delta.txt', index, version)}
    channels = ['index.html', 'delta.txt']
    if version == '1.0.13':
        bridge = 'MontageStudio-1.0.12.1.zip'
        checks[bridge] = verify(key, 'latest.txt', bridge, '1.0.12.1')
        channels.append('latest.txt')
    for name in channels:
        checks[name] = hashlib.sha256((OUT/name).read_bytes()).hexdigest().upper()
    for name in checks:
        subprocess.run(['scp.exe', *OPTIONS, OUT/name, f'{HOST}:{REMOTE}/{name}.part'], check=True)
    args = ' '.join(f'{k}={v}' for k, v in checks.items())
    command = f'"{REMOTE}/runtime/python.exe" -I -B -S - {version} {args}'
    subprocess.run(['ssh.exe', *OPTIONS, HOST, command],
                   input=(ROOT/'scripts/activate_lan.py').read_bytes(), check=True)


if __name__ == '__main__':
    publish()
