from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QLabel, QDialog
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from montage.ui.components.widgets import SeekSlider
from montage.ui.components.controls import button


class Player(QDialog):

    def __init__(self,path,parent=None):
        super().__init__(parent)
        self.setWindowTitle('成片预览 · '+Path(path).name)
        self.resize(580,760)
        layout=QVBoxLayout(self)
        self.video=QVideoWidget()
        layout.addWidget(self.video,1)
        self.player=QMediaPlayer(self)
        self.audio=QAudioOutput(self)
        self.audio.setVolume(.8)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.resume_after_seek=False
        self.timeline=SeekSlider(self)
        self.timeline.setRange(0,0)
        self.timeline.setEnabled(False)
        layout.addWidget(self.timeline)
        row=QHBoxLayout()
        self.play_button=button('暂停',self.toggle)
        row.addWidget(self.play_button)
        row.addStretch()
        self.time_label=QLabel('00:00 / 00:00')
        row.addWidget(self.time_label)
        layout.addLayout(row)
        self.state=QLabel()
        self.state.hide()
        layout.addWidget(self.state)
        self.timeline.sliderPressed.connect(self.begin_seek)
        self.timeline.sliderReleased.connect(self.end_seek)
        self.timeline.valueChanged.connect(self.seek_changed)
        self.player.positionChanged.connect(self.update_position)
        self.player.durationChanged.connect(self.update_duration)
        self.player.seekableChanged.connect(lambda ready:self.timeline.setEnabled(ready and self.player.duration()>0))
        self.player.playbackStateChanged.connect(lambda state:self.play_button.setText('暂停' if state==QMediaPlayer.PlaybackState.PlayingState else '播放'))
        self.player.errorOccurred.connect(lambda e,t:(self.state.setText(t),self.state.show()))
        self.player.setSource(QUrl.fromLocalFile(str(Path(path).resolve())))
        self.player.play()

    def toggle(self):
        if not self.player.isPlaying() and self.player.mediaStatus()==QMediaPlayer.MediaStatus.EndOfMedia:self.player.setPosition(0)
        self.player.pause() if self.player.isPlaying() else self.player.play()

    @staticmethod
    def clock(milliseconds):
        seconds=max(0,milliseconds)//1000
        hours,seconds=divmod(seconds,3600)
        minutes,seconds=divmod(seconds,60)
        return f'{hours:02}:{minutes:02}:{seconds:02}' if hours else f'{minutes:02}:{seconds:02}'

    def show_time(self,position):
        self.time_label.setText(self.clock(position)+' / '+self.clock(self.player.duration()))

    def update_duration(self,duration):
        self.timeline.setRange(0,duration)
        self.timeline.setSingleStep(1000)
        self.timeline.setPageStep(5000)
        self.timeline.setEnabled(duration>0 and self.player.isSeekable())
        self.show_time(self.player.position())

    def update_position(self,position):
        if self.timeline.isSliderDown():return
        self.timeline.blockSignals(True)
        self.timeline.setValue(position)
        self.timeline.blockSignals(False)
        self.show_time(position)

    def begin_seek(self):
        self.resume_after_seek=self.player.isPlaying()
        self.player.pause()

    def seek_changed(self,position):
        self.show_time(position)
        if not self.timeline.isSliderDown():self.player.setPosition(position)

    def end_seek(self):
        self.player.setPosition(self.timeline.value())
        if self.resume_after_seek:self.player.play()
        self.resume_after_seek=False

    def done(self,result):
        self.player.stop()
        super().done(result)
