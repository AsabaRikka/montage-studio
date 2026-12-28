from __future__ import annotations
import threading
from PySide6.QtCore import QThread, Signal
from montage.editing.process import Cancelled


class Worker(QThread):
    event=Signal(object)
    completed=Signal(object)

    def __init__(self,func,parent=None):
        super().__init__(parent)
        self.func=func
        self.stop=threading.Event()

    def run(self):
        try:self.completed.emit(dict(value=self.func(self.stop,self.event.emit)))
        except Cancelled:self.completed.emit(dict(cancelled=True))
        except Exception as exc:self.completed.emit(dict(error=str(exc)[-2500:]))
