import gzip
import hashlib
import zipfile

import pytest

from scripts.activate_lan import activate, digest


def stage(root, version, payload):
    name = f'MontageStudio-{version}.zip'
    index = f'files-{version}.gz'
    sha = hashlib.sha256(payload).hexdigest().upper()
    with zipfile.ZipFile(root/(name+'.part'), 'w') as z:
        z.writestr('MontageStudio/StudioCore/main.exe', payload)
    with gzip.open(root/(index+'.part'), 'wt') as f:
        f.write(f'{version}\n{sha}\t{len(payload)}\tmain.exe\n')
    (root/'delta.txt.part').write_text(version)
    return {file: digest(root/(file+'.part')) for file in (name, index, 'delta.txt')}


def test_publish_reuses_identical_objects(tmp_path):
    for version in ('1.0.13', '1.0.14'):
        activate(tmp_path, version, stage(tmp_path, version, b'example'))
        assert (tmp_path/'delta.txt').read_text() == version
        obj, = (tmp_path/'objects').iterdir()
        assert obj.read_bytes() == b'example'
    with pytest.raises(RuntimeError, match='increase'):
        activate(tmp_path, '1.0.13', stage(tmp_path, '1.0.13', b'old'))
    assert (tmp_path/'delta.txt').read_text() == '1.0.14'


def test_invalid_object_does_not_activate(tmp_path):
    (tmp_path/'delta.txt').write_text('1.0.12')
    checks = stage(tmp_path, '1.0.13', b'example')
    file = tmp_path/'MontageStudio-1.0.13.zip.part'
    with zipfile.ZipFile(file, 'w') as z:
        z.writestr('MontageStudio/StudioCore/main.exe', b'changed')
    with pytest.raises(RuntimeError, match='Staged file mismatch'):
        activate(tmp_path, '1.0.13', checks)
    checks['MontageStudio-1.0.13.zip'] = digest(file)
    with pytest.raises(RuntimeError, match='Invalid object'):
        activate(tmp_path, '1.0.13', checks)
    assert (tmp_path/'delta.txt').read_text() == '1.0.12'
