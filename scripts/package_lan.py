"""Build the signed LAN release from a clean PyInstaller dist on Windows."""
import argparse
import base64
import hashlib
import gzip
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import win32crypt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from montage import DISPLAY_VERSION, __version__ as version

OUT = ROOT/'release'/f'LAN-{version}'
APP = OUT/'MontageStudio'
KEY = ROOT/'.signing'/'publisher.dpapi'
PIN = ROOT/'src'/'Signing.cs'


def b64(data):
    return base64.b64encode(data).decode('ascii')


def public_source(key):
    n = key.public_key().public_numbers()
    modulus = b64(n.n.to_bytes(key.key_size//8, 'big'))
    xml = f'<RSAKeyValue><Modulus>{modulus}</Modulus><Exponent>AQAB</Exponent></RSAKeyValue>'
    return 'static class Signing { public const string Public = "' + xml + '"; }\n'


def publisher(init):
    if init:
        if PIN.exists() or KEY.exists():
            raise RuntimeError('Publisher already initialized')
        key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        der = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
        KEY.parent.mkdir(exist_ok=True)
        with KEY.open('xb') as f:
            f.write(win32crypt.CryptProtectData(der, 'MontageStudio', None, None, None, 1))
        PIN.write_text(public_source(key), encoding='ascii')
    raw = win32crypt.CryptUnprotectData(KEY.read_bytes(), None, None, None, 1)[1]
    key = serialization.load_der_private_key(raw, None)
    if PIN.read_text(encoding='ascii') != public_source(key):
        raise RuntimeError('Publisher mismatch')
    return key


def compile_launcher():
    APP.mkdir(parents=True, exist_ok=True)
    metadata = ROOT/'.tmp'/'LauncherVersion.cs'
    metadata.parent.mkdir(exist_ok=True)
    metadata.write_text('using System.Reflection;\n'
                        '[assembly: AssemblyProduct("混剪工坊")]\n'
                        '[assembly: AssemblyTitle("混剪工坊")]\n'
                        f'[assembly: AssemblyFileVersion("{version}.0")]\n'
                        f'[assembly: AssemblyInformationalVersion("{DISPLAY_VERSION}")]\n', encoding='utf8')
    csc = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([csc, '/nologo', '/target:winexe', '/codepage:65001', '/optimize+',
                    '/r:System.IO.Compression.FileSystem.dll', '/r:System.IO.Compression.dll',
                    '/win32icon:' + str(ROOT/'assets/ui/MontageStudio.ico'),
                    '/out:' + str(APP/'MontageStudio.exe'), ROOT/'src/Launcher.cs', PIN, metadata], check=True)


def sign(key, number, path, target):
    with path.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest().upper()
    payload = f'{number} {path.stat().st_size} {digest}'
    signature = key.sign(payload.encode('ascii'), padding.PKCS1v15(), hashes.SHA256())
    (OUT/target).write_text(payload + ' ' + b64(signature), encoding='ascii')
    return digest


def incremental(key, core):
    index = OUT/f'files-{version}.gz'
    with gzip.open(index, 'wt', encoding='utf8', newline='\n') as stream:
        print(version, file=stream)
        for path in sorted(core.rglob('*')):
            if path.is_file():
                with path.open('rb') as f:
                    digest = hashlib.file_digest(f, 'sha256').hexdigest().upper()
                print(digest, path.stat().st_size, path.relative_to(core).as_posix(),
                      sep='\t', file=stream)
    sign(key, version, index, 'delta.txt')
    if version == '1.0.13':
        bridge = OUT/'MontageStudio-1.0.12.1.zip'
        prefix = 'MontageStudio/StudioCore/'
        with zipfile.ZipFile(bridge, 'x', zipfile.ZIP_DEFLATED) as z:
            z.write(APP/'MontageStudio.exe', prefix+'MontageStudio.exe')
            z.writestr(prefix+'version.txt', '1.0.12.1')
            z.writestr(prefix+'bridge.txt', '1')
            z.writestr(prefix+'_internal/bridge.txt', '1')
        sign(key, '1.0.12.1', bridge, 'latest.txt')


def package(key):
    dist = ROOT/'.tmp'/('dist'+version.replace('.0.', ''))/'MontageStudio'
    core = APP/'StudioCore'
    if {p.name for p in dist.iterdir()} != {'_internal', 'MontageStudio.exe'}:
        raise RuntimeError('Expected clean dist without user data')
    if core.exists() or (APP/'data').exists():
        raise RuntimeError('Use a fresh release directory')
    shutil.copytree(dist, core)
    (core/'version.txt').write_text(version, encoding='ascii')
    archive = OUT/f'MontageStudio-{version}.zip'
    with zipfile.ZipFile(archive, 'x', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for path in [APP/'MontageStudio.exe', *core.rglob('*')]:
            if path.is_symlink() or path.is_junction():
                raise RuntimeError('Linked file in dist')
            if path.is_file():
                z.write(path, path.relative_to(OUT))
    with zipfile.ZipFile(archive) as z:
        if z.testzip() is not None:
            raise RuntimeError('ZIP CRC failed')
    digest = sign(key, version, archive, 'full.txt')
    incremental(key, core)
    (OUT/'index.html').write_text(f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>混剪工坊 · 局域网下载</title>
<style>body{{font:17px/1.8 'Microsoft YaHei',sans-serif;background:#f5f7fa;color:#182134;
max-width:650px;margin:10vh auto;padding:24px}}a{{display:inline-block;background:#1854ca;color:white;
border-radius:8px;text-decoration:none;padding:12px 24px}}small{{overflow-wrap:anywhere;color:#56617a}}</style>
<h1>混剪工坊 {DISPLAY_VERSION}</h1><p>Windows 64 位 · 本机批量制作视频</p>
<a href="/{archive.name}">下载完整便携版 · {archive.stat().st_size/1048576:.0f} MB</a>
<p>完整解压到可写目录，双击最外层 MontageStudio.exe。以后只下载新增或变更的程序文件。</p>
<p>已安装 1.0.12 或更新版本的同事请直接重新启动原来的外层程序，无需下载完整包。</p>
<p>电脑需有 Chrome 或 Edge。连接云端、选前贴和主视频，点击混剪即可。顶部「横幅工坊」可直接换横幅，也可以从「成片记录」选片。</p>
<p>升级旧版请先退出软件，备份原文件夹，将原 data 文件夹完整复制到新版最外层，与启动程序放在一起。保留旧版以便回退。</p>
<p>历史仅记录成功导出，允许再次组合。请勿把个人 data 文件夹发给同事。</p>
<small>SHA-256　{digest}</small></html>""", encoding='utf-8')
    print(version, archive.stat().st_size, digest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--init', action='store_true')
    parser.add_argument('--launcher-only', action='store_true')
    args = parser.parse_args()
    signing_key = publisher(args.init)
    compile_launcher()
    if not args.launcher_only:
        package(signing_key)
