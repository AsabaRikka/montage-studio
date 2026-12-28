import copy
from pathlib import Path
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QDialog,
    QDialogButtonBox, QCheckBox
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from montage.ui.components.widgets import NoWheelDoubleSpinBox as QDoubleSpinBox
from montage.ui.components.frames import FramePreview


class SourcePlayer(QWidget):
    """Original clip playback for listening and locating subtitle timestamps."""
    def __init__(self, path, time_control):
        super().__init__()
        box = QVBoxLayout(self)
        self.video = QVideoWidget()
        self.video.setMinimumSize(260, 240)
        box.addWidget(self.video, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.positionChanged.connect(lambda ms: time_control.setValue(ms/1000))
        self.player.durationChanged.connect(lambda ms: time_control.setMaximum(max(0, ms/1000-.05)))
        row = QHBoxLayout()
        play = QPushButton('播放 / 暂停原片')
        play.clicked.connect(lambda: self.player.pause() if self.player.isPlaying() else self.player.play())
        seek = QPushButton('跳到预览时间')
        seek.clicked.connect(lambda: self.player.setPosition(round(time_control.value()*1000)))
        row.addWidget(play)
        row.addWidget(seek)
        box.addLayout(row)
        label = QLabel('原片用于听音和定位；修改后的字幕请在“烧录效果”页查看。')
        label.setWordWrap(True)
        box.addWidget(label)


class WatermarkDialog(QDialog):
    def __init__(self, path, settings, count=1, parent=None):
        super().__init__(parent)
        self.setWindowTitle('水印区域处理 · ' + Path(path).name)
        self.resize(800, 760)
        self.path = path
        self.settings = copy.deepcopy(settings)
        box = QVBoxLayout(self)
        tip = QLabel('在画面上拖拽框住水印（略大于水印边缘），或调整百分比。周边像素修补可能留下模糊痕迹，请预览不同时间点。')
        tip.setWordWrap(True)
        box.addWidget(tip)
        self.enabled = QCheckBox('对此素材启用水印修补')
        self.enabled.setChecked(True)
        box.addWidget(self.enabled)
        self.preview = FramePreview(path, settings, self, selectable=True)
        box.addWidget(self.preview, 1)
        form = QHBoxLayout()
        self.fields = {}
        for key, label in [('x','左边'), ('y','顶部'), ('w','宽度'), ('h','高度')]:
            form.addWidget(QLabel(label))
            control = QDoubleSpinBox()
            control.setRange(0 if key in ('x','y') else .1, 100)
            control.setDecimals(1)
            control.setSuffix('%')
            control.valueChanged.connect(self.update_region)
            self.fields[key] = control
            form.addWidget(control)
        box.addLayout(form)
        self.set_region(settings.get('watermarks', {}).get(path) or dict(x=.80, y=.93, w=.18, h=.055))
        self.preview.canvas.selected.connect(self.set_region)
        row = QHBoxLayout()
        original = QPushButton('查看原图')
        original.clicked.connect(self.original)
        row.addWidget(original)
        row.addStretch()
        box.addLayout(row)
        self.apply_all = QCheckBox(f'将此区域应用到选中的 {count} 个视频（按画面比例）')
        self.apply_all.setVisible(count > 1)
        box.addWidget(self.apply_all)
        self.error = QLabel('')
        box.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText('保存设置')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('取消')
        buttons.accepted.connect(self.validate)
        buttons.rejected.connect(self.reject)
        box.addWidget(buttons)
        self.preview.refresh.clicked.connect(self.render)
        self.preview.seekRequested.connect(self.render)
        self.original()

    def set_region(self, region):
        for key, control in self.fields.items():
            control.blockSignals(True)
            control.setValue(region[key]*100)
            control.blockSignals(False)
        self.update_region()

    def region(self):
        return {key: control.value()/100 for key, control in self.fields.items()}

    def update_region(self):
        if len(self.fields) == 4:
            self.preview.canvas.region = self.region()
            self.preview.canvas.update()

    def options(self):
        settings = copy.deepcopy(self.settings)
        settings.setdefault('watermarks', {}).pop(self.path, None)
        if self.enabled.isChecked():
            settings['watermarks'][self.path] = self.region()
        return settings

    def original(self):
        settings = copy.deepcopy(self.settings)
        settings['watermarks'] = {}
        self.preview.render(settings, source_size=True)

    def render(self):
        self.preview.render(self.options(), source_size=True)

    def validate(self):
        r = self.region()
        if self.enabled.isChecked() and (r['x']+r['w'] > 1.00001 or r['y']+r['h'] > 1.00001):
            self.error.setText('区域超出画面，请缩小宽度或高度。')
            return
        self.accept()

    def done(self, result):
        self.preview.stop()
        super().done(result)
