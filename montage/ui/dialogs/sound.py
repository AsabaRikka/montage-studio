from __future__ import annotations
import copy
import random
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QFileDialog, QLineEdit, QCheckBox, QFormLayout,
    QGroupBox, QDialog, QDialogButtonBox
)
from montage.history.store import identity
from montage.editing.media import MediaEngine
from montage.editing.process import Cancelled
from montage.ui.components.widgets import NoWheelComboBox as QComboBox
from montage.ui.components.controls import button, combo, set_combo, spin
from montage.ui.worker import Worker
from montage.ui.player import Player


SOUND=[('保留原声音（包含原音乐）','original'),('静音原片','mute'),('尝试去旧音乐，需试听','separate'),('使用独立口播/音效文件','external')]
MUSIC=[('不添加新音乐','none'),('整批指定同一首','one'),('按前贴随机固定一首','random_a'),('每条成片随机一首','random_job')]


class SoundControls(QGroupBox):

    def __init__(self,title,side,musics):
        super().__init__(title)
        self.side=side
        self.musics=musics
        f=QFormLayout(self)
        self.sound=combo(SOUND)
        self.volume=spin(0,3,1.,2)
        self.voice=QLineEdit()
        row=QHBoxLayout()
        row.addWidget(self.voice)
        row.addWidget(button('选择',self.pick_voice))
        self.mode=combo(MUSIC if side=='a' else [('不添加新音乐','none'),('整批指定同一首','one'),('每条成片随机一首','random_job')])
        self.music=QComboBox()
        self.refresh_music(musics)
        self.music_volume=spin(0,2,.3,2)
        self.offset=spin(0,86400,0.,2)
        self.offset.setSuffix(' 秒')
        f.addRow('原片声音',self.sound)
        f.addRow('口播/原声音量',self.volume)
        f.addRow('独立声音文件',row)
        f.addRow('新音乐分配',self.mode)
        f.addRow('指定音乐',self.music)
        f.addRow('新音乐音量',self.music_volume)
        f.addRow('音乐起点',self.offset)
        note=QLabel('混合音轨无法保证无损去音乐。分离也可能削弱游戏音效；请先试听样片。')
        note.setWordWrap(True)
        note.setProperty('muted',True)
        f.addRow(note)

    def refresh_music(self,musics):
        previous=self.music.currentData()
        self.music.clear()
        self.music.addItem('请选择音乐','')
        for a in musics:self.music.addItem(a['name'],a['path'])
        set_combo(self.music,previous)

    def pick_voice(self):
        p,_=QFileDialog.getOpenFileName(self,'选择独立口播/音效','', '声音 (*.wav *.mp3 *.m4a *.flac *.aac *.mp4);;所有文件 (*)')
        if p:self.voice.setText(p)

    def value(self):
        side=self.side
        return {side+'_sound':self.sound.currentData(),side+'_volume':self.volume.value(),side+'_voice':self.voice.text().strip(),
            side+'_music':self.music.currentData() or '',side+'_music_mode':self.mode.currentData(),side+'_music_volume':self.music_volume.value(),side+'_music_start':self.offset.value()}

    def load(self,s):
        x=self.side
        set_combo(self.sound,s.get(x+'_sound','original'))
        self.volume.setValue(s.get(x+'_volume',1.))
        self.voice.setText(s.get(x+'_voice',''))
        set_combo(self.mode,s.get(x+'_music_mode','none'))
        set_combo(self.music,s.get(x+'_music',''))
        self.music_volume.setValue(s.get(x+'_music_volume',.3))
        self.offset.setValue(s.get(x+'_music_start',0.))


class IntroSoundDialog(QDialog):
    """Audition unsaved intro settings without creating jobs or history."""

    def __init__(self,assets,settings,overrides,musics,main_count,parent=None):
        super().__init__(parent)
        self.assets=copy.deepcopy(assets)
        self.settings=copy.deepcopy(settings)
        self.overrides=copy.deepcopy(overrides)
        self.musics=copy.deepcopy(musics)
        self.worker=None
        self.preview_player=None
        self.closing=False
        multiple=len(assets)>1
        a=assets[0]
        self.setWindowTitle(f'批量设置 · {len(assets)} 条前贴' if multiple else '单独设置 · '+a['name'])
        self.resize(650,620)
        l=QVBoxLayout(self)
        self.apply_sound=QCheckBox('将下方声音设置应用到所有选中前贴')
        self.apply_sound.setChecked(True)
        self.apply_sound.setVisible(multiple)
        l.addWidget(self.apply_sound)
        self.controls=SoundControls('选中前贴的声音设置','a',musics)
        self.controls.load(dict(settings,**overrides.get(a['id'],{})))
        l.addWidget(self.controls)
        self.apply_fixed=QCheckBox('修改每条选中前贴的指定次数（未勾选时保留原次数）')
        self.apply_fixed.setChecked(not multiple)
        self.apply_fixed.setVisible(multiple)
        l.addWidget(self.apply_fixed)
        self.fixed=spin(-1,main_count,overrides.get(a['id'],{}).get('fixed',-1))
        self.fixed.setSpecialValueText('自动分配')
        f=QFormLayout()
        f.addRow('指定使用次数（0=不用）',self.fixed)
        l.addLayout(f)
        self.fixed.setEnabled(not multiple)
        self.apply_fixed.toggled.connect(self.fixed.setEnabled)
        self.inherit=QCheckBox('移除选中前贴的声音覆盖，使用整批声音设置')
        l.addWidget(self.inherit)
        self.apply_sound.toggled.connect(self.update_controls)
        self.inherit.toggled.connect(self.update_controls)
        self.source=QComboBox()
        for item in assets:self.source.addItem(item['name'],item['id'])
        f=QFormLayout()
        f.addRow('试听前贴',self.source)
        l.addLayout(f)
        note=QLabel('试听当前未保存的声音设置，仅播放所选前贴，不加字幕、不占用配对。随机模式试听一首示例，最终曲目以生成计划为准。')
        note.setWordWrap(True)
        l.addWidget(note)
        row=QHBoxLayout()
        self.preview_button=button('试听当前设置',self.preview,True)
        self.preview_button.setAutoDefault(False)
        row.addWidget(self.preview_button)
        self.cancel_preview=button('停止生成',self.stop_preview)
        self.cancel_preview.setEnabled(False)
        self.cancel_preview.setAutoDefault(False)
        row.addWidget(self.cancel_preview)
        l.addLayout(row)
        self.status=QLabel('修改音量或音乐起点后，点击试听重新生成。')
        self.status.setWordWrap(True)
        l.addWidget(self.status)
        self.bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        self.bb.button(QDialogButtonBox.StandardButton.Save).setText('保存')
        self.bb.button(QDialogButtonBox.StandardButton.Cancel).setText('取消')
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        l.addWidget(self.bb)
        self.last_result=None
        self.last_settings=None

    def update_controls(self):
        self.controls.setEnabled(self.apply_sound.isChecked() and not self.inherit.isChecked())

    def audition_settings(self):
        a=self.assets[self.source.currentIndex()]
        s=copy.deepcopy(self.settings)
        if not self.inherit.isChecked():
            s.update(self.overrides.get(a['id'],{}))
            if self.apply_sound.isChecked():s.update(self.controls.value())
        mode=s.get('a_music_mode','none')
        if mode=='none':s['a_music']=''
        elif mode in ('random_a','random_job'):
            if not self.musics:raise ValueError('随机音乐需要先添加音乐库。')
            s['a_music']=random.Random(s['seed']).choice(self.musics)['path']
        elif mode=='one' and not s.get('a_music'):raise ValueError('指定音乐模式需要选择一首音乐。')
        if s['a_sound']=='external' and not s.get('a_voice'):raise ValueError('独立声音模式需要指定口播/音效文件。')
        s['subtitles']=False
        return a,s

    def preview(self):
        if self.worker is not None:return
        try:a,s=self.audition_settings()
        except Exception as exc:self.status.setText('无法试听：'+str(exc));return
        self.last_settings=copy.deepcopy(s)
        self.last_result=None
        music=Path(s['a_music']).name if s['a_music'] else '无新音乐'
        self.status.setText('正在生成试听 · '+a['name']+' · '+music+'（可停止）')
        self.preview_button.setEnabled(False)
        self.cancel_preview.setEnabled(True)
        def work(stop,notify):
            if identity(a['path'])!=a['id']:raise ValueError('前贴内容已改变，请重新导入。')
            engine=MediaEngine(stop)
            try:
                path,duration=engine.prepare(a['path'],s,'a')
                if stop.is_set():raise Cancelled()
                return dict(path=str(path),duration=duration,name=a['name'],music=music)
            finally:engine.close()
        self.worker=Worker(work,self)
        self.worker.completed.connect(self.preview_done)
        self.worker.start()

    def preview_done(self,result):
        worker=self.worker
        if worker is not None:
            worker.wait()
            if worker.stop.is_set():result=dict(cancelled=True)
            worker.deleteLater()
        self.worker=None
        if self.closing:return
        self.preview_button.setEnabled(True)
        self.cancel_preview.setEnabled(False)
        self.last_result=result
        if 'value' in result:
            value=result['value']
            self.status.setText('试听已生成 · '+value['name']+' · '+value['music'])
            self.preview_player=Player(value['path'],self)
            self.preview_player.setWindowTitle('前贴声音试听 · '+value['name']+' · '+value['music'])
            self.preview_player.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            self.preview_player.setWindowModality(Qt.WindowModality.WindowModal)
            self.preview_player.show()
        elif result.get('cancelled'):self.status.setText('已停止生成，可修改设置后重新试听。')
        else:self.status.setText('试听失败：'+result.get('error','未知错误'))

    def stop_preview(self):
        if self.worker is not None:self.worker.stop.set();self.cancel_preview.setEnabled(False);self.status.setText('正在停止生成…')

    def done(self,result):
        self.closing=True
        if self.worker is not None:self.worker.stop.set();self.worker.wait()
        # A parent can close while the child player is still open.
        for player in self.findChildren(Player):player.done(0)
        super().done(result)
