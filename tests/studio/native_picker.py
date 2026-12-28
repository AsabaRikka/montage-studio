"""Exercise the Windows dialog owned by this test's desktop host only."""
import json
from pathlib import Path
import subprocess
import time

import win32con
import win32gui
import win32process
from playwright.sync_api import expect


def dialog_for(pid, title):
    command = (f"Get-CimInstance Win32_Process -Filter 'ParentProcessId={pid}' | "
               "Where-Object Name -eq 'MediaPicker.exe' | "
               "ForEach-Object { (Get-Process -Id $_.ProcessId).Id }")
    ids = subprocess.check_output(['powershell.exe', '-NoProfile', '-Command', command],
                                  creationflags=subprocess.CREATE_NO_WINDOW, timeout=8)
    children = {int(n) for n in ids.split()}
    matches = []

    def visit(hwnd, _):
        if (win32process.GetWindowThreadProcessId(hwnd)[1] in children
                and win32gui.GetClassName(hwnd) == '#32770'
                and (title is None or win32gui.GetWindowText(hwnd) == title)
                and win32gui.IsWindowVisible(hwnd)):
            matches.append(hwnd)
        return True

    win32gui.EnumWindows(visit, None)
    if len(matches) == 1:
        return matches[0]


def wait_dialog(pid, title=None):
    for _ in range(12):
        time.sleep(.3)
        hwnd = dialog_for(pid, title)
        if hwnd:
            return hwnd
    raise AssertionError('Windows file dialog missing')


def select_main(page, pid, folder, source):
    path = Path(source).resolve()
    assert path.is_relative_to(folder.resolve()) and path.is_file()
    destination = page.locator('#destination span')
    before = destination.text_content()
    for button in ('#firstFolder', '#destination'):
        with page.expect_response(lambda r: r.url.endswith('/mix/pick')) as reply:
            page.locator(button).click()
            hwnd = wait_dialog(pid)
            win32gui.PostMessage(hwnd, win32con.WM_COMMAND, win32con.IDCANCEL, 0)
        assert reply.value.ok and reply.value.json() == {}
        expect(destination).to_have_text(before)
        expect(page.locator('#b .row')).to_have_count(0)
    page.locator('#browse').click()
    hwnd = wait_dialog(pid, '选择视频')
    edits = []

    def visit(handle, _):
        if win32gui.GetClassName(handle) == 'Edit' and win32gui.IsWindowVisible(handle):
            edits.append(handle)
        return True

    try:
        win32gui.EnumChildWindows(hwnd, visit, None)
        assert len(edits) == 1
        win32gui.SendMessage(edits[0], win32con.WM_SETTEXT, 0, str(path))
        win32gui.PostMessage(hwnd, win32con.WM_COMMAND, win32con.IDOK, 0)
        expect(page.locator('#b .row input')).to_be_checked(timeout=15000)
        session = json.loads((folder/'diagnostic_data/session.json').read_text('utf8'))
        assert Path(session['assets']['b'][0]['path']) == path
    finally:
        if win32gui.IsWindow(hwnd) and hwnd == dialog_for(pid, '选择视频'):
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
