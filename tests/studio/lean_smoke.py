"""Check the released ZIP and the optional feature prompt on a clean installation."""
import hashlib
from pathlib import Path
import sys
import zipfile
from playwright.sync_api import expect
from smoke import ROOT, exercise_host
from montage import __version__ as version


def exercise(page,data,folder,pid):
    page.goto(data['url'])
    page.locator('[data-view=batch]').click()
    b=page.frame_locator('#batch').locator
    expect(b('#aspect')).to_be_visible()
    b('#files').set_input_files(data['b'])
    expect(b('#list .row')).to_have_count(1)
    b('#quick').click()
    b('[data-tool=speech]').click()
    expect(b('#desc')).to_contain_text('需要离线扩展')
    expect(b('#run')).to_be_disabled()
    page.screenshot(path=folder/'missing.png')
    b('#edit').click()
    expect(b('#run')).to_be_enabled()


if __name__=='__main__':
    rel=ROOT/'release'/('LAN-'+version)
    archive=rel/f'MontageStudio-{version}.zip'
    installation=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else rel
    exe=installation/'MontageStudio/StudioCore/MontageStudio.exe'
    with zipfile.ZipFile(archive) as z:
        names=set(z.namelist())
        assert names=={p.relative_to(installation).as_posix() for p in (installation/'MontageStudio').rglob('*') if p.is_file()}
        # Dependency license notices remain in assets/licenses, including scipy.
        excluded=('/assets/models/','/_internal/PySide6/','/_internal/pyarrow/','/_internal/llvmlite/','/_internal/scipy/',
                  '/.signing/','/.env','.sqlite3','MontageStudio/data/')
        assert not any(item in n for n in names for item in excluded)
        assert z.read(exe.relative_to(installation).as_posix())==exe.read_bytes()
        for ui in ('montage/studio/ui','montage/banner/ui'):
            for p in (ROOT/ui).rglob('*'):
                if p.is_file():
                    assert z.read('MontageStudio/StudioCore/_internal/'+p.relative_to(ROOT).as_posix())==p.read_bytes()
        print(len(names),archive.stat().st_size,sum(p.file_size for p in z.infolist()))
    with archive.open('rb') as f:
        print(hashlib.file_digest(f,'sha256').hexdigest())
    exercise_host(ROOT/'test_results'/sys.argv[1],exe,exercise)
    print('PASS lean ZIP and optional speech controls')
