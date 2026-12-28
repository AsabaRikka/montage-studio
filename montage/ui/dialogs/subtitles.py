from __future__ import annotations
import copy
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFileDialog, QMessageBox,
    QSplitter, QPlainTextEdit, QDialog, QDialogButtonBox, QAbstractItemView
)
from montage.editing.media import MediaEngine
from montage.subtitles.captions import read_srt, write_srt, align_script
from montage.ui.components.frames import FramePreview
from montage.ui.components.controls import button, table, cells
from montage.ui.worker import Worker


class SubtitleDialog(QDialog):

    def __init__(self,source,settings,rows,parent):
        super().__init__(parent)
        self.source=source
        self.settings=copy.deepcopy(settings)
        self.worker=None
        self.setWindowTitle('字幕校正 · '+source['name'])
        self.resize(1150,770)
        layout=QVBoxLayout(self)
        note=QLabel('识别后可直接改文字和起止时间。提供文稿可生成初步对齐，保存前请检查预览。')
        layout.addWidget(note)
        split=QSplitter()
        layout.addWidget(split,1)
        left=QWidget()
        l=QVBoxLayout(left)
        split.addWidget(left)
        self.rows_table=table(['开始（秒）','结束（秒）','字幕文字'])
        self.rows_table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked|QAbstractItemView.EditTrigger.EditKeyPressed)
        l.addWidget(self.rows_table,1)
        self.load_rows(rows or [])
        row=QHBoxLayout()
        row.addWidget(button('离线识别口播',self.recognize,True))
        row.addWidget(button('导入 SRT',self.import_srt))
        row.addWidget(button('导出 SRT',self.export_srt))
        l.addLayout(row)
        row=QHBoxLayout()
        row.addWidget(button('添加字幕',self.add_row))
        row.addWidget(button('删除选中',self.remove_rows))
        l.addLayout(row)
        self.script=QPlainTextEdit()
        self.script.setPlaceholderText('可粘贴完整口播文稿。建议先识别，再按文稿生成初步时间。')
        self.script.setMaximumHeight(100)
        l.addWidget(self.script)
        l.addWidget(button('按文稿初步对齐到当前时间',self.align))
        self.status=QLabel('尚未修改')
        self.status.setWordWrap(True)
        l.addWidget(self.status)
        self.frame=FramePreview(source['path'],settings,self,duration=source['duration'])
        split.addWidget(self.frame)
        self.frame.refresh.clicked.connect(self.preview)
        self.frame.seekRequested.connect(self.preview)
        split.setSizes([670,420])
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText('保存字幕')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('取消')
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        # Enter in the precise time field commits a preview rather than closing.
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
            b.setDefault(False)
        QTimer.singleShot(0,self.preview)

    def load_rows(self,rows):
        self.rows_table.setRowCount(len(rows))
        for n,row in enumerate(rows):cells(self.rows_table,n,[f'{row["start"]:.3f}',f'{row["end"]:.3f}',row['text']])

    def rows(self):
        result=[]
        last=0.
        for n in range(self.rows_table.rowCount()):
            try:start=float(self.rows_table.item(n,0).text());end=float(self.rows_table.item(n,1).text());text=self.rows_table.item(n,2).text().strip()
            except (ValueError,AttributeError):raise ValueError(f'第{n+1}条时间或文字为空/无效。')
            if not text or not 0<=start<end<=self.source['duration']+.05 or start<last-.01:
                raise ValueError(f'第{n+1}条时间超出素材、重叠或为空，请修正。')
            last=end
            result.append(dict(start=start,end=end,text=text))
        return result

    def add_row(self):
        n=self.rows_table.rowCount()
        self.rows_table.setRowCount(n+1)
        start=float(self.rows_table.item(n-1,1).text()) if n and self.rows_table.item(n-1,1) else 0
        cells(self.rows_table,n,[str(start),str(min(self.source['duration'],start+2)),'填写字幕'])

    def remove_rows(self):
        for row in sorted({i.row() for i in self.rows_table.selectedIndexes()},reverse=True):self.rows_table.removeRow(row)

    def recognize(self):
        if self.worker and self.worker.isRunning():return
        self.status.setText('正在本机离线识别，首次可能需要几十秒…')
        def work(stop,notify):
            e=MediaEngine(stop,lambda t:notify(dict(type='log',text=t)))
            try:return e.ensure_subtitles(self.source['path'],self.settings)
            finally:e.close()
        self.worker=Worker(work,self)
        self.worker.event.connect(lambda e:self.status.setText(e['text']))
        self.worker.completed.connect(self.recognized)
        self.worker.start()

    def recognized(self,result):
        self.worker.wait()
        if 'value' in result:self.load_rows(result['value']);self.status.setText('识别完成，请校正文字和时间。没有口播时可能没有字幕。')
        elif 'error' in result:self.status.setText(result['error'])

    def import_srt(self):
        p,_=QFileDialog.getOpenFileName(self,'导入字幕','','字幕 (*.srt)')
        if p:
            try:self.load_rows(read_srt(Path(p)));self.status.setText('已导入字幕，请检查时间。')
            except Exception as exc:QMessageBox.warning(self,'字幕错误',str(exc))

    def export_srt(self):
        try:
            rows=self.rows()
            p,_=QFileDialog.getSaveFileName(self,'保存字幕',self.source['name']+'.srt','字幕 (*.srt)')
            if p:write_srt(Path(p),rows)
        except Exception as exc:QMessageBox.warning(self,'字幕错误',str(exc))

    def align(self):
        try:self.load_rows(align_script(self.script.toPlainText(),self.rows(),self.source['duration']));self.status.setText('已生成可编辑的初步时间。文稿对齐不是精确音素对齐，务必检查。')
        except Exception as exc:QMessageBox.warning(self,'对齐问题',str(exc))

    def preview(self):
        try:self.frame.render(dict(self.settings,subtitles=True),self.rows())
        except Exception as exc:QMessageBox.warning(self,'字幕错误',str(exc))

    def save(self):
        try:self.result_rows=self.rows();self.accept()
        except Exception as exc:QMessageBox.warning(self,'字幕错误',str(exc))

    def done(self,result):
        if self.worker and self.worker.isRunning():self.worker.stop.set();self.worker.wait()
        self.frame.stop()
        super().done(result)
