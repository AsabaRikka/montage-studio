"""Stage immutable, verified files on the update host before switching channels."""
import gzip
import hashlib
import os
from pathlib import Path
import shutil
import sys
import zipfile


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest().upper()


def materialize(root, archive, index, version):
    objects = root/'objects'
    objects.mkdir(exist_ok=True)
    with gzip.open(index, 'rt', encoding='utf8') as files, zipfile.ZipFile(archive) as z:
        if files.readline().strip() != version:
            raise RuntimeError('Wrong index')
        for line in files:
            sha, size, name = line.rstrip('\n').split('\t')
            if len(sha) != 64 or not all(c in '0123456789ABCDEF' for c in sha):
                raise RuntimeError('Bad object ID')
            dest = objects/sha
            if dest.exists() and digest(dest) == sha:
                continue
            temp = dest.with_suffix('.part')
            with z.open('MontageStudio/StudioCore/'+name) as src, temp.open('wb') as out:
                shutil.copyfileobj(src, out, 1024*1024)
            if temp.stat().st_size != int(size) or digest(temp) != sha:
                raise RuntimeError('Invalid object')
            os.replace(temp, dest)


def activate(root, version, checks):
    delta = root/'delta.txt'
    if delta.exists() and tuple(map(int, delta.read_text().split()[0].split('.'))) >= tuple(map(int, version.split('.'))):
        raise RuntimeError('Version must increase')
    for name, expected in checks.items():
        if digest(root/(name+'.part')) != expected:
            raise RuntimeError('Staged file mismatch: '+name)
    materialize(root, root/f'MontageStudio-{version}.zip.part', root/f'files-{version}.gz.part', version)
    for name in checks:  # Channels are uploaded last. Keep legacy bridge pinned.
        os.replace(root/(name+'.part'), root/name)
    print('Published', version, len(checks))


if __name__ == '__main__':
    activate(Path('D:/Web Server/MontageUpdates'), sys.argv[1],
             dict(entry.split('=') for entry in sys.argv[2:]))
