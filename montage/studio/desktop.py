"""Launch one browser app window. Native file dialogs preserve original file paths."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from montage.runtime import data_dir
from .host import serve


def browser():
    for app in ('Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'):
        for env in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
            if os.environ.get(env):
                exe = Path(os.environ[env])/app
                if exe.is_file():
                    return exe
    raise RuntimeError('未找到 Chrome 或 Edge，请检查本机浏览器。')


def launch(screenshot=None):
    from PySide6.QtCore import QLockFile
    from PySide6.QtWidgets import QApplication, QMessageBox

    root = data_dir()
    lock = QLockFile(str(root/'app.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        app = QApplication([])
        QMessageBox.information(None, '混剪工坊', '软件已经运行，请回到已打开的窗口。')
        return 0
    try:
        with serve(root) as url, TemporaryDirectory(dir=root, prefix='browser_') as profile:
            args = [str(browser()), '--user-data-dir='+profile, '--no-first-run',
                    '--disable-background-mode', '--disable-background-networking',
                    '--no-default-browser-check', '--disable-sync', '--disable-crash-reporter',
                    '--window-size=1320,870']
            if screenshot:
                screenshot.parent.mkdir(parents=True, exist_ok=True)
                if not (root/'session.json').exists():
                    from .catalog import Catalog
                    Catalog(root).save()
                args.extend(['--headless', '--hide-scrollbars', '--virtual-time-budget=2500',
                             '--screenshot='+str(screenshot), url])
            else:
                args.append('--app='+url)
            env = dict(os.environ, TEMP=profile, TMP=profile)
            if getattr(sys, 'frozen', False):
                import ctypes
                ctypes.windll.kernel32.SetDllDirectoryW(None)
            try:
                process = subprocess.Popen(args, env=env, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            finally:
                if getattr(sys, 'frozen', False):
                    ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)
            if process.wait() or (screenshot and not screenshot.is_file()):
                raise RuntimeError('浏览器应用窗口启动或运行失败。')
        return 0
    finally:
        lock.unlock()
