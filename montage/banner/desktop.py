"""Desktop entry points and lifecycle for the local banner editor."""
from pathlib import Path
import tempfile
import threading
from uuid import uuid4

from PySide6.QtCore import Qt, QUrl, QSize
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QPushButton

from ..runtime import data_dir


class BannerPanel:
    def __init__(self, window, sidebar):
        self.window = window
        self.server = None
        self.thread = None
        self.open_url = QDesktopServices.openUrl
        self.button = QPushButton('横幅工坊')
        self.button.setProperty('nav', True)
        self.button.setIconSize(QSize(18,18))
        self.button.setToolTip('在本机浏览器批量更换横幅，也可从本机历史直接选片')
        self.button.clicked.connect(self.open_editor)
        sidebar.addWidget(self.button)
        window.icon_buttons.append((self.button,'video'))

    def open_batch(self):
        if not self.window.bid:
            self.window.notify_error('请先载入已导出的任务。')
            return
        paths = [Path(job['output']) for job in self.window.store.jobs(self.window.bid)
                 if job['status']=='complete']
        if not paths or len(paths)>500:
            self.window.notify_error('本批需要有 1 至 500 条已完成成片。超过 500 条请在本机历史分批选择。')
            return
        self.open_paths(paths)

    def open_selected(self):
        table = self.window.history_table
        rows = sorted(index.row() for index in table.selectionModel().selectedRows())
        if not rows or len(rows)>500:
            self.window.notify_error('请在本机历史中选择 1 至 500 条成片。')
            return
        paths = []
        for row in rows:
            record = table.item(row,0).data(Qt.ItemDataRole.UserRole)
            paths.append(Path(record[3]))
        self.open_paths(paths)

    def open_paths(self, paths):
        for path in paths:
            if not path.is_file() or path.suffix.lower() != '.mp4':
                self.window.notify_error('找不到可用的 MP4 成片，请核对输出位置。\n'+str(path))
                return
        self.open_editor(paths)

    def start(self, output):
        from .app import Handler, Server
        from .studio import Studio
        root = data_dir()
        temp = tempfile.TemporaryDirectory(dir=root, prefix='banner_session_')
        try:
            studio = Studio(root, Path(temp.name), output)
            server = Server(('127.0.0.1',0), Handler)
        except Exception:
            temp.cleanup()
            raise
        server.studio = studio
        server.address = '127.0.0.1:'+str(server.server_port)
        self.server = server
        self.thread = threading.Thread(target=self.run, args=(server,temp), daemon=False)
        self.thread.start()

    @staticmethod
    def run(server, temp):
        with temp, server:
            server.serve_forever(poll_interval=.1)

    def open_editor(self, paths=None):
        try:
            target = self.window.output.text().strip()
            if not target:
                raise ValueError('请先设置成片保存位置。')
            output = Path(target).resolve()/'横幅成片'
            if not self.thread or not self.thread.is_alive() or self.server.closing.is_set():
                self.start(output)
            studio = self.server.studio
            if studio.queue.root != output:
                raise ValueError('保存位置已更改，请先点击横幅工坊右上角退出，再打开。')
            url = 'http://'+self.server.address+'/'
            if paths:
                ticket = uuid4().hex
                entries = []
                for path in paths:
                    key = uuid4().hex
                    studio.selected[key] = path
                    entries.append(dict(name=path.name,key=key))
                studio.inbox[ticket] = entries
                url += '#'+ticket
            if not self.open_url(QUrl(url)):
                raise RuntimeError('请用本机浏览器打开 '+url)
            self.window.footer.setText('横幅工坊已在本机浏览器打开 · 保存到 '+str(output))
        except Exception as exc:
            self.window.notify_error(exc)

    def close(self):
        if self.thread and self.thread.is_alive():
            if not self.server.begin_close():
                self.window.notify_error('横幅正在导出，请先完成或在横幅工坊取消导出。')
                return False
            self.server.shutdown()
        return True
