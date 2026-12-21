"""Publish an already tested, signed Windows package via the configured 57 SSH host."""
import hashlib
import json
import re
import subprocess

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from base64 import b64decode
from package_lan import OUT, ROOT, APP, publisher, version

HOST = 'win10-57'
OPTIONS = ['-o', 'StrictHostKeyChecking=yes', '-o', 'BatchMode=yes']
REMOTE = 'D:/Web Server/MontageUpdates'
ACTIVATE = r"""
import hashlib, os, sys
from pathlib import Path
root = Path('D:/Web Server/MontageUpdates')
ver, digest = sys.argv[1:]
package = root/f'MontageStudio-{ver}.zip'
latest = root/'latest.txt'
if latest.exists() and tuple(map(int, latest.read_text().split()[0].split('.'))) >= tuple(map(int, ver.split('.'))):
    raise RuntimeError('Version must increase')
for file in (package, root/'index.html', latest):
    stage = file.with_name(file.name+'.part')
    if file == package:
        with stage.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest().upper() != digest:
                raise RuntimeError('Remote hash mismatch')
    os.replace(stage, file)
print('Published', ver, digest)
"""


def publish():
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError(version)
    exe = APP/'StudioCore/MontageStudio.exe'
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    for mode, report in [('quick', 'quick_verification.json'), ('history', '历史记录验证.json')]:
        path = ROOT/'test_results'/f"lan{version.replace('.0.', '')}_{mode}"/report
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not data['passed'] or data['exe_sha256'] != digest:
            raise RuntimeError(f'Unverified {mode} binary')
    manifest = OUT/'latest.txt'
    payload, signature = manifest.read_bytes().rsplit(b' ', 1)
    publisher(False).public_key().verify(b64decode(signature), payload, padding.PKCS1v15(), hashes.SHA256())
    archive = OUT/f'MontageStudio-{version}.zip'
    with archive.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest().upper()
    if payload.decode() != f'{version} {archive.stat().st_size} {sha}':
        raise RuntimeError('Manifest mismatch')
    for file in (archive, OUT/'index.html', manifest):
        subprocess.run(['scp.exe', *OPTIONS, file, f'{HOST}:{REMOTE}/{file.name}.part'], check=True)
    command = f'"{REMOTE}/runtime/python.exe" -I -B -S - {version} {sha}'
    subprocess.run(['ssh.exe', *OPTIONS, HOST, command], input=ACTIVATE.encode(), check=True)


if __name__ == '__main__':
    publish()
