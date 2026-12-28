from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QItemSelectionModel
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget, QListWidgetItem, QFileDialog,
    QLineEdit, QCheckBox, QScrollArea, QInputDialog, QMenu
)
from montage.export.service import scan
from montage.planning.capacity import available_count, MAX_BATCH
from montage.ui.components.gallery import MaterialGrid, NAME, DETAIL, EXTRA, KIND, ERROR
from montage.export.naming import description, display_name
from montage.ui.components.controls import button, combo, spin
from montage.ui.dialogs.defaults import show_defaults
from montage.ui.player import Player


class MaterialsPage:

    def material_tab(self):
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        page=QWidget()
        scroll.setWidget(page)
        l=QVBoxLayout(page)
        l.setContentsMargins(0,0,0,0)
        l.setSpacing(6)
        row=QHBoxLayout()
        row.addWidget(QLabel('游戏 / 历史分组'))
        self.game=QLineEdit('默认游戏')
        self.game.setMaximumWidth(420)
        row.addWidget(self.game,1)
        row.addStretch()
        self.recursive=QCheckBox('包含子文件夹')
        self.recursive.setChecked(True)
        row.addWidget(self.recursive)
        l.addLayout(row)
        self.material_tabs=QTabWidget()
        self.material_tabs.setDocumentMode(True)
        self.lists={}
        self.counts={}
        l.addWidget(self.material_tabs,1)
        for role,title in [('a','A 前贴'),('b','B 主视频'),('music','音乐库')]:
            panel=QWidget()
            bl=QVBoxLayout(panel)
            bl.setContentsMargins(0,16,0,0)
            bl.setSpacing(10)
            br=QHBoxLayout()
            self.counts[role]=QLabel('0 条素材 · 已选 0 条')
            self.counts[role].setProperty('muted',True)
            br.addWidget(self.counts[role])
            br.addStretch()
            for text,callback,glyph,primary in [('添加文件',lambda checked=False,r=role:self.import_files(r),'plus',True),('添加文件夹',lambda checked=False,r=role:self.import_folder(r),'folder',False)]:
                b=button(text,callback,primary)
                b.setIconSize(QSize(16,16))
                br.addWidget(b)
                self.icon_buttons.append((b,glyph))
            bl.addLayout(br)
            w=MaterialGrid(role)
            self.lists[role]=w
            bl.addWidget(w,1)
            w.itemSelectionChanged.connect(lambda r=role:self.update_selection_count(r))
            w.itemDoubleClicked.connect(lambda item,r=role:self.play_source(r))
            if role=='a':
                w.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                w.customContextMenuRequested.connect(self.intro_name_menu)
            br=QHBoxLayout()
            all_button=button('全选',w.selectAll)
            clear_button=button('取消选择',w.clearSelection)
            for b in [all_button,clear_button]:b.setProperty('quiet',True);br.addWidget(b)
            br.addStretch()
            br.addWidget(button('移除选中',lambda checked=False,r=role:self.remove_assets(r)))
            br.addWidget(button('播放原片',lambda checked=False,r=role:self.play_source(r)))
            bl.addLayout(br)
            if role=='a':
                br=QHBoxLayout()
                br.addWidget(button('设置选中前贴 / 指定使用次数',self.edit_intro))
                br.addWidget(button('编辑 / 识别字幕（单条）',self.edit_subtitles))
                br.addStretch()
                bl.addLayout(br)
            self.material_tabs.addTab(panel,title+' (0)')
        from montage.ui.pages.cloud import CloudPanel
        self.cloud_panel=CloudPanel(self)
        self.material_tabs.addTab(self.cloud_panel,'云端前贴')
        quick=QWidget()
        ql=QVBoxLayout(quick)
        ql.setContentsMargins(0,4,0,0)
        ql.setSpacing(4)
        row=QHBoxLayout()
        self.quick_mode=combo([('最大可用数量','max'),('指定数量','count')])
        row.addWidget(self.quick_mode)
        self.quick_quantity=spin(1,MAX_BATCH,1000)
        self.quick_quantity.setEnabled(False)
        row.addWidget(self.quick_quantity)
        self.quick_button=button('一键拼接并导出',self.quick_export,True)
        row.addWidget(self.quick_button)
        row.addStretch()
        row.addWidget(button('保存位置 / 默认设置',self.quick_details))
        ql.addLayout(row)
        self.quick_summary=QLabel('请勾选 A 前贴和 B 主视频。')
        self.quick_summary.setWordWrap(True)
        row=QHBoxLayout()
        row.addWidget(self.quick_summary,1)
        row.addWidget(button('画面与声音 →',lambda:self.tabs.setCurrentIndex(1)))
        ql.addLayout(row)
        self.quick_output=QLabel()
        self.quick_output.setWordWrap(True)
        self.quick_mode.currentIndexChanged.connect(self.update_quick_summary)
        self.game.textChanged.connect(self.update_quick_summary)
        l.addWidget(quick)
        self.tabs.addTab(scroll,'① 素材')

    def quick_details(self):
        show_defaults(self)

    def intro_name_menu(self,pos):
        grid=self.lists['a']
        item=grid.itemAt(pos)
        if not item:return
        key=item.data(Qt.ItemDataRole.UserRole)
        menu=QMenu(self)
        edit=menu.addAction('修改前贴自定义名称')
        reset=menu.addAction('恢复默认描述')
        action=menu.exec(grid.viewport().mapToGlobal(pos))
        if action==edit:self.edit_intro_name(key)
        elif action==reset:self.edit_intro_name(key,True)

    def edit_intro_name(self,key,reset=False):
        if self.busy():self.notify_error('正在处理，请先暂停或等待完成。');return
        intro=next((a for a in self.assets['a'] if a['id']==key),None)
        if not intro:return
        if reset:intro.pop('custom_name',None)
        else:
            value,ok=QInputDialog.getText(self,'修改前贴名称','本机自定义名称（第三种成片命名规则使用，不修改飞书或源文件）',text=display_name(intro))
            if not ok:return
            value=value.strip()
            if not value:self.notify_error('名称不能为空；可用右键“恢复默认描述”。');return
            intro['custom_name']=value
        self.refresh_assets()
        self.save_session()

    def refresh_assets(self):
        for role,w in self.lists.items():
            selected={i.data(Qt.ItemDataRole.UserRole) for i in w.selectedItems()}
            current=w.currentItem().data(Qt.ItemDataRole.UserRole) if w.currentItem() else None
            w.blockSignals(True)
            w.clear()
            for n,a in enumerate(self.assets[role],1):
                prefix=''
                if role=='a' and a.get('cloud'):a['name']=description(a)
                label=display_name(a) if role=='a' else a['name']
                extra=''
                if role=='a' and a['id'] in self.overrides:
                    override=self.overrides[a['id']]
                    extra=' · 单独设置'
                    if override.get('fixed',-1)>=0:extra+=f' · {override["fixed"]}次'
                    if override.get('subtitle_rows') is not None:extra+=' · 已校正字幕'
                detail=f'{a["duration"]:.1f}s' if role=='music' else f'{a["duration"]:.1f}s · {a["width"]}×{a["height"]}'
                item=QListWidgetItem(label)
                item.setToolTip(label+'\n'+a['path']+extra)
                item.setData(Qt.ItemDataRole.UserRole,a['id'])
                item.setData(NAME,label)
                item.setData(DETAIL,detail)
                item.setData(EXTRA,extra.lstrip(' ·'))
                item.setData(KIND,role)
                if a.get('cloud'):
                    item.setToolTip(item.toolTip()+'\n云端备注：'+(a['cloud'].get('note') or '无')+'\n来源：'+a['cloud'].get('source_url',''))
                item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
                w.addItem(item)
                if role!='music':
                    item.setIcon(self.thumbnail_icons.get(a['id'],self.thumbnail_placeholder))
                    cached=self.thumbnail_loader.path(a['id'])
                    if a['id'] not in self.thumbnail_icons:
                        pixmap=QPixmap(str(cached)) if cached.exists() else QPixmap()
                        if not pixmap.isNull():
                            self.thumbnail_icons[a['id']]=QIcon(pixmap)
                            item.setIcon(self.thumbnail_icons[a['id']])
                        else:
                            cached.unlink(missing_ok=True)
                            self.thumbnail_loader.submit(a)
                if a['id']==current:w.setCurrentItem(item,QItemSelectionModel.SelectionFlag.NoUpdate)
                item.setSelected(a['id'] in selected)
            w.blockSignals(False)
            w.sync_checks()
            self.update_selection_count(role)
        self.a_sound.refresh_music(self.assets['music'])
        self.b_sound.refresh_music(self.assets['music'])

    def update_selection_count(self,role):
        self.counts[role].setText(f'{len(self.assets[role])} 条素材 · 已选 {len(self.lists[role].selectedItems())} 条')
        i={'a':0,'b':1,'music':2}[role]
        if i<self.material_tabs.count():self.material_tabs.setTabText(i,{'a':'A 前贴','b':'B 主视频','music':'音乐库'}[role]+f' ({len(self.assets[role])})')
        self.update_quick_summary()

    def quick_ids(self,role):
        return [i.data(Qt.ItemDataRole.UserRole) for i in self.lists[role].selectedItems()]

    def update_quick_summary(self,*args):
        if not hasattr(self,'quick_summary') or not hasattr(self,'output'):return
        a,b=self.quick_ids('a'),self.quick_ids('b')
        n=available_count(a,b,self.store.excluded(self.game.text().strip()))
        self.quick_quantity.setEnabled(self.quick_mode.currentData()=='count')
        self.quick_summary.setText(f'已选 A {len(a)} 条 × B {len(b)} 条 · 扣除未完成任务占用后最多 {n} 条'+('（单任务上限100000，请使用指定数量分批）' if n>MAX_BATCH else ''))
        self.quick_output.setText('保存到：'+self.output.text())

    def thumbnail_ready(self,key,path,error):
        if path:
            pixmap=QPixmap(path)
            if pixmap.isNull():error='无法读取缩略图'
            else:self.thumbnail_icons[key]=QIcon(pixmap)
        for role in ('a','b'):
            w=self.lists[role]
            for n in range(w.count()):
                item=w.item(n)
                if item.data(Qt.ItemDataRole.UserRole)==key:
                    if key in self.thumbnail_icons:item.setIcon(self.thumbnail_icons[key]);item.setData(ERROR,'')
                    elif error:
                        item.setToolTip(item.toolTip()+'\n缩略图不可用：'+error)
                        item.setData(ERROR,error)
                        item.setIcon(QIcon())

    def import_files(self,role):
        paths,_=QFileDialog.getOpenFileNames(self,'选择素材','','媒体 (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.wav *.mp3 *.m4a *.flac *.aac);;所有文件 (*)')
        if paths:self.import_paths(role,paths)

    def import_folder(self,role):
        p=QFileDialog.getExistingDirectory(self,'选择素材文件夹（支持网络路径）')
        if p:self.import_paths(role,[p])

    def import_paths(self,role,paths):
        if self.busy():self.notify_error('正在处理，请先暂停或等处理结束再导入。');return
        expanded=[]
        extensions={'.mp4','.mov','.mkv','.avi','.webm','.m4v'}
        if role=='music':extensions|={'.wav','.mp3','.m4a','.flac','.aac','.ogg'}
        for p in paths:
            p=Path(p)
            if p.is_dir():expanded.extend(str(x) for x in (p.rglob('*') if self.recursive.isChecked() else p.glob('*')) if x.is_file() and x.suffix.lower() in extensions)
            elif p.suffix.lower() in extensions:expanded.append(str(p))
        expanded=sorted(set(expanded))
        if not expanded:self.notify_error('没有找到支持的媒体文件。');return
        def done(result):
            if 'value' not in result:return
            value=result['value']
            existing={a['id'] for a in self.assets[role]}
            self.assets[role].extend(a for a in value['assets'] if a['id'] not in existing)
            self.refresh_assets()
            self.save_session()
            if value['errors']:self.notify_error('以下素材未导入：\n'+'\n'.join(value['errors'][:12]))
            self.footer.setText(f'导入完成：{len(value["assets"])}条有效素材，相同内容自动去重。')
        self.start_work(lambda stop,notify:scan(expanded,role,stop,notify),done)

    def selected_assets(self,role):
        items=self.lists[role].selectedItems()
        if not items:raise ValueError('请先选中一条'+('前贴' if role=='a' else '素材')+'。')
        keys={i.data(Qt.ItemDataRole.UserRole) for i in items}
        return [a for a in self.assets[role] if a['id'] in keys]

    def selected(self,role):
        assets=self.selected_assets(role)
        if len(assets)>1:raise ValueError('此操作一次处理一条素材，请只选中一条。')
        return assets[0]

    def remove_assets(self,role):
        if self.busy():return
        selected={i.data(Qt.ItemDataRole.UserRole) for i in self.lists[role].selectedItems()}
        self.assets[role]=[a for a in self.assets[role] if a['id'] not in selected]
        self.refresh_assets()
        self.save_session()

    def play_source(self,role):
        try:
            current=self.lists[role].currentItem()
            if not current:raise ValueError('请先选中要播放的素材。')
            key=current.data(Qt.ItemDataRole.UserRole)
            a=next(a for a in self.assets[role] if a['id']==key)
            Player(a['path'],self).exec()
        except Exception as exc:self.notify_error(exc)

    def dragEnterEvent(self,event):
        if event.mimeData().hasUrls():event.acceptProposedAction()

    def dropEvent(self,event):
        if self.busy():return
        role,ok=QInputDialog.getItem(self,'导入拖入的素材','添加到哪个列表？',['A 前贴','B 主视频','音乐库'],0,False)
        if ok:self.import_paths({'A 前贴':'a','B 主视频':'b','音乐库':'music'}[role],[u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()])
