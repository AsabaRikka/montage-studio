import copy
import threading
import uuid
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal, QRectF
from PySide6.QtGui import QPainter, QPen, QColor, QPixmap
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from montage.editing.process import Runner, Cancelled
from montage.editing.filters import preview_frame
from montage.runtime import data_dir
from montage.ui.components.widgets import SeekSlider, NoWheelDoubleSpinBox as QDoubleSpinBox


class FrameWorker(QThread):
    ready = Signal(object)

    def __init__(self, path, settings, seconds, segments, source_size, parent):
        super().__init__(parent)
        self.args = (path, copy.deepcopy(settings), seconds)
        self.segments = copy.deepcopy(segments)
        self.source_size = source_size
        self.stop = threading.Event()
        self.output = data_dir() / 'frame_previews' / (uuid.uuid4().hex + '.png')

    def run(self):
        try:
            info = preview_frame(*self.args, self.output, self.segments, self.source_size, Runner(self.stop))
            self.ready.emit({'path': str(self.output), 'duration': info['duration']})
        except Cancelled:
            pass
        except Exception as exc:
            self.ready.emit({'error': str(exc)})


class FrameCanvas(QWidget):
    selected = Signal(object)

    def __init__(self, selectable=False):
        super().__init__()
        self.setMinimumSize(260, 240)
        self.pixmap = QPixmap()
        self.selectable = selectable
        self.region = None
        self.origin = None

    def image_rect(self):
        if self.pixmap.isNull():
            return QRectF()
        size = self.pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width()-size.width())/2, (self.height()-size.height())/2, size.width(), size.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#242424'))
        rect = self.image_rect()
        if not rect.isEmpty():
            painter.drawPixmap(rect, self.pixmap, QRectF(self.pixmap.rect()))
            if self.selectable and self.region:
                r = self.region
                painter.setPen(QPen(QColor('#ff673d'), 2))
                painter.drawRect(QRectF(rect.x()+r['x']*rect.width(), rect.y()+r['y']*rect.height(), r['w']*rect.width(), r['h']*rect.height()))

    def mousePressEvent(self, event):
        if self.selectable and event.button() == Qt.MouseButton.LeftButton and self.image_rect().contains(event.position()):
            self.origin = event.position()

    def mouseMoveEvent(self, event):
        if self.origin is None:
            return
        rect = self.image_rect()
        point = event.position()
        x1, x2 = sorted([self.origin.x(), min(rect.right(), max(rect.left(), point.x()))])
        y1, y2 = sorted([self.origin.y(), min(rect.bottom(), max(rect.top(), point.y()))])
        self.region = dict(x=(x1-rect.x())/rect.width(), y=(y1-rect.y())/rect.height(), w=(x2-x1)/rect.width(), h=(y2-y1)/rect.height())
        self.update()

    def mouseReleaseEvent(self, event):
        if self.origin is not None:
            self.mouseMoveEvent(event)
            self.origin = None
            if self.region and min(self.region['w'], self.region['h']) > .001:
                self.selected.emit(self.region.copy())


class FrameTimeSpinBox(QDoubleSpinBox):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.interpretText()
            self.editingFinished.emit()
            event.accept()
        else:
            super().keyPressEvent(event)


class FramePreview(QWidget):
    seekRequested = Signal()

    def __init__(self, path, settings, parent=None, selectable=False, duration=None):
        super().__init__(parent)
        self.path, self.settings = path, copy.deepcopy(settings)
        self.worker = None
        self.last_result = None
        self.request = None
        self.closed = False
        self.syncing = False
        self.duration = 0
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.canvas = FrameCanvas(selectable)
        box.addWidget(self.canvas, 1)
        self.timeline = SeekSlider(self)
        self.timeline.setAccessibleName('效果预览时间进度')
        self.timeline.setRange(0, 0)
        self.timeline.setEnabled(False)
        self.timeline.setSingleStep(100)
        self.timeline.setPageStep(1000)
        self.timeline.setToolTip('点击或拖动后松手查看对应帧；方向键微调，Home / End 跳到首尾。')
        box.addWidget(self.timeline)
        self.time_label = QLabel('0.00 / 0.00 秒')
        box.addWidget(self.time_label)
        row = QHBoxLayout()
        row.addWidget(QLabel('时间'))
        self.time = FrameTimeSpinBox()
        self.time.setRange(0, 86400)
        self.time.setDecimals(2)
        self.time.setSingleStep(.1)
        self.time.setSuffix(' 秒')
        row.addWidget(self.time)
        self.refresh = QPushButton('刷新效果预览')
        row.addWidget(self.refresh)
        box.addLayout(row)
        self.status = QLabel('修改后点击刷新，查看当前时间的实际处理效果。')
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        self.timeline.valueChanged.connect(self.seek_changed)
        self.timeline.sliderReleased.connect(self.seekRequested.emit)
        self.time.valueChanged.connect(self.time_changed)
        self.time.editingFinished.connect(self.seekRequested.emit)
        if duration is not None:
            self.set_duration(duration)

    def set_duration(self, duration):
        self.duration = max(0, float(duration))
        self.syncing = True
        self.time.setMaximum(max(0, self.duration-.05))
        self.timeline.setMaximum(round(self.time.maximum()*1000))
        self.timeline.setValue(round(self.time.value()*1000))
        self.timeline.setEnabled(self.duration > 0)
        self.syncing = False
        self.update_label()

    def update_label(self):
        self.time_label.setText(f'{self.time.value():.2f} / {self.duration:.2f} 秒')

    def time_changed(self, seconds):
        if self.syncing:
            return
        self.syncing = True
        self.timeline.setValue(round(seconds*1000))
        self.syncing = False
        self.update_label()

    def seek_changed(self, ms):
        if self.syncing:
            return
        self.syncing = True
        self.time.setValue(ms/1000)
        self.syncing = False
        self.update_label()
        if not self.timeline.isSliderDown():
            self.seekRequested.emit()

    def render(self, settings=None, segments=None, source_size=False):
        if self.closed:
            return
        # Keep the newest time and current edits even when FFmpeg is still busy.
        self.request = (copy.deepcopy(settings if settings is not None else self.settings),
                        self.time.value(), copy.deepcopy(segments), source_size)
        self.status.setText('正在生成预览…')
        if self.worker is not None:
            return
        self.start_request()

    def start_request(self):
        settings, seconds, segments, source_size = self.request
        self.request = None
        self.refresh.setEnabled(False)
        self.worker = FrameWorker(self.path, settings, seconds, segments, source_size, self)
        self.worker.ready.connect(self.ready)
        self.worker.start()

    def ready(self, result):
        self.worker.wait()
        seconds = self.worker.args[2]
        self.worker.deleteLater()
        self.worker = None
        if self.closed or self.request is not None:
            if 'path' in result:
                Path(result['path']).unlink(missing_ok=True)
            if not self.closed:
                self.start_request()
            return
        result['seconds'] = seconds
        self.last_result = result
        self.refresh.setEnabled(True)
        if 'error' in result:
            self.status.setText('预览失败：' + result['error'][-500:])
            return
        self.canvas.pixmap = QPixmap(result['path'])
        Path(result['path']).unlink(missing_ok=True)
        self.canvas.update()
        self.set_duration(result['duration'])
        self.status.setText(f'已显示 {seconds:.2f} 秒的效果帧。修改字幕或设置后可点击刷新。')

    def stop(self):
        self.closed = True
        self.request = None
        if self.worker:
            self.worker.stop.set()
            self.worker.wait()
            self.worker.output.unlink(missing_ok=True)
