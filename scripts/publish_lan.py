"""Publish an already tested, signed Windows package via the configured 57 SSH host."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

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


def check_workbench():
    """Test the signed Web release in fresh, isolated directories before upload."""
    if sys.flags.optimize:
        raise RuntimeError('Release validation requires assertions')
    results = ROOT/'test_results'
    results.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(dir=results,prefix=f'publish-{version}-'))
    print('Testing', run, flush=True)
    # The local launcher may already have user data beside StudioCore.
    # Validate a fresh extraction of the verified archive, never that installation.
    clean = run/'package'
    with zipfile.ZipFile(OUT/f'MontageStudio-{version}.zip') as archive:
        for name in archive.namelist():
            if name!='MontageStudio/MontageStudio.exe' and not name.startswith('MontageStudio/StudioCore/'):
                raise RuntimeError('Unexpected archive entry')
        archive.extractall(clean)
    exe=clean/'MontageStudio/StudioCore/MontageStudio.exe'
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    import os
    env = dict(os.environ, TEMP=str(ROOT/'.tmp'), TMP=str(ROOT/'.tmp'),
               HF_HUB_OFFLINE='1', PYTHONOPTIMIZE='0',
               MONTAGE_DATA_DIR=str(run/'self/diagnostic_data'))
    subprocess.run([exe, '--self-test', run/'self'], cwd=ROOT, env=env, check=True, timeout=300)
    report = json.loads((run/'self/自检报告.json').read_text('utf8'))
    passed = {c['name'] for c in report['checks'] if c['passed']}
    if not report['passed'] or not {'暂停重启恢复和历史','硬切字幕音乐','无声主视频'} <= passed:
        raise RuntimeError('Missing render or history verification')
    for name, script in [('studio','studio/smoke'),('batch','batch/smoke'),
                         ('outputs','studio/v22_smoke'),('lean','studio/lean_smoke')]:
        folder = run/name
        args = [sys.executable,'-B',ROOT/'tests'/(script+'.py'),folder.relative_to(results)]
        if name != 'lean':
            args.append(exe)
        else:
            args.append(clean)
        subprocess.run(args, cwd=ROOT, env=env, check=True, timeout=360)
        if not (folder/'diagnostic_data').is_dir() or hashlib.sha256(exe.read_bytes()).hexdigest()!=digest:
            raise RuntimeError(f'Unverified {name} binary or data directory')
    studio = json.loads((run/'studio/verified.json').read_text('utf8'))
    if (studio['exe_sha256']!=digest or studio['repeated']!=2 or studio['outputs']!=3 or
            not all(studio[k] for k in ('passed','embedded','native_picker','synthetic_cache'))):
        raise RuntimeError('Incomplete workbench verification')
    (run/'checked.json').write_text(json.dumps(dict(version=version,studio=studio,
        self_tests=sorted(passed),suites=['studio','batch','outputs','lean']),ensure_ascii=False),encoding='utf8')


def check_reports():
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError(version)
    if tuple(map(int,version.split('.'))) >= (2,2,1):
        return check_workbench()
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
    key = publisher(False).public_key()
    archive = f'MontageStudio-{version}.zip'
    index = f'files-{version}.gz'
    checks = {archive: verify(key, 'full.txt', archive, version),
              index: verify(key, 'delta.txt', index, version)}
    check_reports()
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
