"""Desktop history, backups and cache controls."""
import time
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QAbstractItemView,
                               QMessageBox,QFileDialog)
from montage.runtime import data_dir
from montage.history.cache import cache_sizes, clear_processing_cache, human_size


class HistoryView:
    def history_tab(self):
        from montage.ui.components.controls import button, table
        page=QWidget();l=QVBoxLayout(page);l.setContentsMargins(16,16,16,16)
        self.history_summary=QLabel();l.addWidget(self.history_summary);self.history_table=table(['游戏','前贴身份','主视频身份','完成时间','输出位置']);l.addWidget(self.history_table,1)
        row=QHBoxLayout();row.addWidget(button('刷新历史',self.refresh_history));self.delete_history_button=button('删除选中记录',self.delete_selected_history);row.addWidget(self.delete_history_button);row.addWidget(button('备份任务与历史',self.backup));row.addWidget(button('恢复备份',self.restore));row.addStretch();l.addLayout(row)
        self.banner_selected=button('选中成片换横幅',self.banner.open_selected,True)
        row.insertWidget(1,self.banner_selected)
        self.cache_size_label=QLabel('点击刷新查看缓存大小');self.cache_size_label.setWordWrap(True);l.addWidget(self.cache_size_label)
        row=QHBoxLayout();row.addWidget(button('导出历史 CSV',self.export_history));row.addWidget(button('刷新缓存大小',self.refresh_cache_size));self.cache_button=button('清理处理缓存',self.clear_cache);row.addWidget(self.cache_button);row.addStretch();l.addLayout(row)
        note=QLabel('历史仅在本机保存，成功成片才记入历史。双击记录可预览成片；删除只影响所选记录，输出文件和源视频保留。完整备份包含任务与配方，不包含源视频。');note.setWordWrap(True);note.setProperty('muted',True);l.addWidget(note)
        self.history_table.cellDoubleClicked.connect(self.preview_history)
        self.history_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.history_table.setToolTip('双击任意列预览成片；Ctrl / Shift 可选择多条记录。')
        self.tabs.addTab(page,'⑤ 本机历史');self.refresh_history()
    def refresh_history(self):
        from montage.ui.components.controls import cells
        rows=self.store.history_entries();self.history_summary.setText(f'本机成功导出 {len(rows)} 条 · 数据目录：{data_dir()}');self.history_table.setRowCount(len(rows))
        for n,(game,a,b,completed,output,batch,number) in enumerate(rows):
            cells(self.history_table,n,[game,a[:12],b[:12],time.strftime('%Y-%m-%d %H:%M',time.localtime(completed)),output])
            self.history_table.item(n,0).setData(Qt.ItemDataRole.UserRole,(game,a,b,output,batch,number))
    def preview_history(self,row,column=0):
        item=self.history_table.item(row,0)
        record=item.data(Qt.ItemDataRole.UserRole) if item else None
        output=record[3] if record else ''
        if not output or not Path(output).is_file():
            self.notify_error('历史记录对应的成片文件不存在，无法预览：'+str(output or '（空路径）'))
            return
        from montage.ui.player import Player
        Player(output,self).exec()
    def delete_selected_history(self):
        if self.busy():
            self.notify_error('当前正在处理，请先暂停或等待结束。')
            return
        rows=sorted({index.row() for index in self.history_table.selectionModel().selectedRows()})
        if not rows:
            self.notify_error('请先选中要删除的历史记录。')
            return
        records=[]
        for row in rows:
            item=self.history_table.item(row,0)
            record=item.data(Qt.ItemDataRole.UserRole) if item else None
            if record:records.append(tuple(record[4:]))
        if not records:return
        if QMessageBox.question(self,'删除历史记录',f'确定删除选中的 {len(records)} 条历史记录吗？\n只删除本机历史索引，不删除输出文件和源素材，不影响再次组合。')!=QMessageBox.StandardButton.Yes:
            return
        try:
            deleted=self.store.delete_entries(records)
            self.refresh_history()
            self.footer.setText(f'已删除 {deleted} 条历史记录；输出文件和源素材保留。')
        except Exception as exc:self.notify_error(exc)
    def backup(self):
        if self.busy():return
        p,_=QFileDialog.getSaveFileName(self,'备份任务与历史','混剪历史.sqlite3','数据库 (*.sqlite3)')
        if p:
            try:self.store.backup(p);self.footer.setText('备份已保存：'+p)
            except Exception as exc:self.notify_error(exc)
    def restore(self):
        if self.busy():return
        p,_=QFileDialog.getOpenFileName(self,'恢复任务与历史','','数据库 (*.sqlite3)')
        if p and QMessageBox.question(self,'恢复备份','恢复会替换本机任务和历史；当前数据库会先自动备份。继续吗？')==QMessageBox.StandardButton.Yes:
            try:self.store.restore(p);self.bid=None;self.jobs_table.setRowCount(0);self.refresh_batches();self.footer.setText('已恢复备份。')
            except Exception as exc:self.notify_error(exc)
    @staticmethod
    def table_csv(widget,path):
        import csv
        with open(path,'w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow([widget.horizontalHeaderItem(c).text() for c in range(widget.columnCount())])
            for r in range(widget.rowCount()):w.writerow([widget.item(r,c).text() if widget.item(r,c) else '' for c in range(widget.columnCount())])
    def export_history(self):
        p,_=QFileDialog.getSaveFileName(self,'导出历史','配对历史.csv','CSV (*.csv)')
        if p:self.table_csv(self.history_table,p)
    def clear_cache(self):
        if self.busy():self.notify_error('请先暂停当前处理。');return
        if QMessageBox.question(self,'清理处理缓存','删除处理片段、自动识别缓存和预览。保留云端下载素材、缩略图、历史、任务、手动校正字幕和源视频。下次导出会重新处理。继续吗？')==QMessageBox.StandardButton.Yes:
            try:
                before=cache_sizes(data_dir())['processing'];clear_processing_cache(data_dir());self.last_preview='';self.refresh_cache_size()
                self.footer.setText('已释放处理缓存 '+human_size(max(0,before-cache_sizes(data_dir())['processing'])))
            except Exception as exc:self.refresh_cache_size();self.notify_error(exc)
    def refresh_cache_size(self):
        sizes=cache_sizes(data_dir())
        self.cache_size_label.setText('可清理处理缓存：'+human_size(sizes['processing'])+' · 云端素材（保留）：'+human_size(sizes['cloud'])+' · 缩略图（保留）：'+human_size(sizes['thumbnails']))
