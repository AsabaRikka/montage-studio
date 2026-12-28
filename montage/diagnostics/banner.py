"""Exercise desktop integration using only synthetic history and a loopback browser."""
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

from montage.ui.window import MainWindow
from montage.runtime import write_json
from .selftest import fixtures


def verify(folder: Path):
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    folder.mkdir(parents=True, exist_ok=True)
    if (folder/'diagnostic_data/history.sqlite3').exists():
        raise ValueError('请选择全新的诊断目录')
    window = MainWindow()
    errors, urls = [], []
    window.notify_error = lambda e: errors.append(str(e))
    window.banner.open_url = lambda url: urls.append(url.toString()) or True
    window.output.setText(str(folder/'output'))
    window.resize(1040,720)
    window.show()
    try:
        window.banner.button.click()
        assert urls and not errors, errors
        window.banner_selected.click()
        assert errors and '选择' in errors.pop()
        a, b, silent, _ = fixtures(folder/'synthetic')
        bid = window.store.create('横幅测试', {'a':{},'b':{},'c':{}},
                                  [('a','b'),('a','c')], {}, [{},{}])
        window.store.update(bid,1,'complete',str(a))
        window.store.update(bid,2,'complete',str(silent))
        window.bid = bid
        window.tabs.setCurrentIndex(3)
        window.banner_batch.click()
        window.refresh_history()
        window.tabs.setCurrentIndex(4)
        window.history_table.selectAll()
        window.banner_selected.click()
        assert len(urls)==3 and not errors, errors
        QTest.qWait(250)
        window.grab().save(str(folder/'desktop.png'))
        write_json(folder/'ready.json',dict(home=urls[0],batch=urls[1],history=urls[2]))
        deadline = time.monotonic()+180
        while window.banner.thread.is_alive() and time.monotonic()<deadline:
            app.processEvents()
            time.sleep(.025)
        state = window.banner.server.studio.queue.snapshot()
        assert not window.banner.thread.is_alive() and not errors, errors
        assert state['count']==2 and not state['errors'],state
        assert len(window.store.history())==2
        write_json(folder/'result.json',dict(passed=True, state=state))
        return 0
    finally:
        window.close()
