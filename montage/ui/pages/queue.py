from __future__ import annotations
import time
from collections import Counter
from pathlib import Path
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFileDialog, QMessageBox, QTableWidgetItem,
    QPlainTextEdit, QProgressBar, QInputDialog
)
from montage.export.service import run_batch
from montage.ui.components.widgets import NoWheelComboBox as QComboBox
from montage.ui.components.controls import button, set_combo, table, cells
from montage.ui.player import Player


class QueuePage:

    def on_worker_event(self,e):
        if e['type']=='log':self.log.appendPlainText(e['text']);self.footer.setText(e['text'][:160])
        elif e['type']=='job':
            if self.bid:
                row=e['number']-1
                self.jobs_table.setItem(row,3,QTableWidgetItem(self.status_name(e['status'])))
                if 'output' in e:self.jobs_table.setItem(row,4,QTableWidgetItem(e['output']))
                if 'error' in e:self.jobs_table.setItem(row,5,QTableWidgetItem(e['error']))
                complete=sum(1 for n in range(self.jobs_table.rowCount()) if self.jobs_table.item(n,3) and self.jobs_table.item(n,3).text()=='完成')
                self.total_progress.setMaximum(max(1,self.jobs_table.rowCount()))
                self.total_progress.setValue(complete)
                self.queue_status.setText(f'完成 {complete} / {self.jobs_table.rowCount()} · 当前第{e["number"]}条')
        elif e['type']=='progress':self.current_progress.setValue(e['value'])

    def queue_tab(self):
        page=QWidget()
        l=QVBoxLayout(page)
        l.setContentsMargins(16,16,16,16)
        row=QHBoxLayout()
        self.batch_combo=QComboBox()
        row.addWidget(self.batch_combo,1)
        row.addWidget(button('载入任务',self.load_batch))
        row.addWidget(button('刷新',self.refresh_batches))
        l.addLayout(row)
        self.queue_status=QLabel('尚未选择导出任务')
        l.addWidget(self.queue_status)
        self.total_progress=QProgressBar()
        self.current_progress=QProgressBar()
        l.addWidget(self.total_progress)
        l.addWidget(self.current_progress)
        self.jobs_table=table(['序号','前贴','主视频','状态','输出文件','错误'])
        self.jobs_table.cellDoubleClicked.connect(self.play_job)
        l.addWidget(self.jobs_table,1)
        row=QHBoxLayout()
        row.addWidget(button('开始 / 继续待处理',lambda:self.start_batch(False),True))
        row.addWidget(button('重试失败 + 继续',lambda:self.start_batch(True)))
        self.cancel_work=button('暂停当前处理',self.pause)
        self.cancel_work.setEnabled(False)
        row.addWidget(self.cancel_work)
        row.addStretch()
        l.addLayout(row)
        row=QHBoxLayout()
        row.addWidget(button('打开输出目录',self.open_output))
        row.addWidget(button('重定位遗失素材',self.relocate))
        row.addWidget(button('放弃未完成任务',self.abandon))
        row.addStretch()
        l.addLayout(row)
        self.banner_batch=button('本批成片换横幅',self.banner.open_batch)
        row.insertWidget(1,self.banner_batch)
        self.log=QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(800)
        self.log.setMaximumHeight(130)
        l.addWidget(self.log)
        self.tabs.addTab(page,'④ 导出队列')

    def create_batch(self):
        if self.busy():return
        try:
            self.validate_plan()
            bid=self.store.create(self.plan_game,self.plan_assets,self.plan,self.plan_base,self.plan_settings,name=f'{len(self.plan)}条组合')
            self.bid=bid
            self.refresh_batches()
            set_combo(self.batch_combo,bid)
            self.load_batch()
            self.tabs.setCurrentIndex(3)
            self.save_session()
        except Exception as exc:self.notify_error(exc)

    def refresh_batches(self):
        old=self.batch_combo.currentData()
        self.batch_combo.clear()
        for bid,game,created,name,total,complete in self.store.batches():self.batch_combo.addItem(time.strftime('%m-%d %H:%M',time.localtime(created))+f' · {game} · {complete}/{total} · {bid[:8]}',bid)
        if old:set_combo(self.batch_combo,old)
        self.refresh_history()

    @staticmethod
    def status_name(s):return dict(pending='待处理',running='处理中/上次中断',complete='完成',failed='失败',cancelled='已放弃')[s]

    def load_batch(self):
        if self.busy():return
        bid=self.batch_combo.currentData()
        if not bid:return
        self.bid=bid
        batch=self.store.batch(bid)
        jobs=self.store.jobs(bid)
        self.jobs_table.setRowCount(len(jobs))
        for row,j in enumerate(jobs):cells(self.jobs_table,row,[j['number'],batch['assets'][j['a']]['name'],batch['assets'][j['b']]['name'],self.status_name(j['status']),j['output'],j['error']])
        counts=Counter(j['status'] for j in jobs)
        self.queue_status.setText(f'任务 {bid[:8]} · 完成{counts["complete"]}/{len(jobs)} · 失败{counts["failed"]} · 待处理{counts["pending"]+counts["running"]}')
        self.total_progress.setMaximum(max(1,len(jobs)))
        self.total_progress.setValue(counts['complete'])
        self.current_progress.setValue(0)

    def start_batch(self,retry=False):
        if self.busy():return
        if not self.bid:self.notify_error('请创建或载入一个导出任务。');return
        bid=self.bid
        def done(r):
            self.load_batch()
            self.refresh_batches()
            if 'value' in r:
                value=r['value']
                self.log.appendPlainText(('已暂停' if value['paused'] else '本轮结束')+f' · {value["seconds"]}秒 · {value["counts"]}')
        self.start_work(lambda stop,notify:run_batch(bid,stop,notify,retry=retry),done)

    def pause(self):
        if self.busy():self.worker.stop.set();self.footer.setText('正在暂停：终止当前处理，已完成文件保留，当前条回到待处理。')

    def play_job(self,row,col):
        p=self.jobs_table.item(row,4).text()
        if p and Path(p).exists():Player(p,self).exec()

    def open_output(self):
        p=Path(self.output.text())
        if self.bid:p=Path(self.store.batch(self.bid)['settings']['output'])/('任务_'+self.bid[:8])
        p.mkdir(parents=True,exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p.resolve())))

    def relocate(self):
        if self.busy() or not self.bid:return
        batch=self.store.batch(self.bid)
        options=list(batch['assets'])
        labels=[batch['assets'][k]['name']+' · '+batch['assets'][k]['path'] for k in options]
        text,ok=QInputDialog.getItem(self,'重定位任务素材','只允许选择内容相同的原文件',labels,0,False)
        if not ok:return
        p,_=QFileDialog.getOpenFileName(self,'定位原文件')
        if p:
            try:self.store.relocate(self.bid,options[labels.index(text)],p);self.footer.setText('原文件路径已更新，可重试失败条目。')
            except Exception as exc:self.notify_error(exc)

    def abandon(self):
        if self.busy() or not self.bid:return
        if QMessageBox.question(self,'放弃未完成任务','完成文件与历史保留，未完成配对释放。放弃后此任务不能继续。')==QMessageBox.StandardButton.Yes:
            self.store.abandon(self.bid)
            self.load_batch()
            self.refresh_batches()
