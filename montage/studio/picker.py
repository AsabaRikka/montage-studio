"""Keep shell dialogs in a standalone STA process outside the frozen Qt runtime."""
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4


def compile_picker(root: Path, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    compiler = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([compiler, '/nologo', '/target:winexe', '/codepage:65001', '/optimize+',
                    '/r:System.Windows.Forms.dll', '/out:'+str(dest), root/'src/MediaPicker.cs'],
                   check=True, creationflags=subprocess.CREATE_NO_WINDOW)


def choose_paths(temp: Path, kind: str, output: Path):
    if getattr(sys, 'frozen', False):
        picker = Path(sys._MEIPASS)/'MediaPicker.exe'
    else:
        picker = temp/'MediaPicker.exe'
        if not picker.is_file():
            compile_picker(Path(__file__).resolve().parents[2], picker)
    result = temp/(uuid4().hex+'.txt')
    try:
        subprocess.run([picker, kind, result, output], check=True)
        return result.read_text('utf8').splitlines()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError('无法打开选择窗口，请检查程序包是否完整。') from exc
    finally:
        result.unlink(missing_ok=True)
