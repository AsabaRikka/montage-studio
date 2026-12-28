from __future__ import annotations
import json
from pathlib import Path
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFileDialog, QLineEdit, QCheckBox,
    QFormLayout, QGroupBox, QScrollArea, QColorDialog
)
from montage.runtime import data_dir, write_json
from montage.export.service import SETTINGS
from montage.export.naming import RULES
from montage.ui.components.controls import button, combo, set_combo, spin
from montage.ui.dialogs.sound import SoundControls, IntroSoundDialog
from montage.ui.dialogs.subtitles import SubtitleDialog


class SettingsPage:

    def settings_tab(self):
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        page=QWidget()
        scroll.setWidget(page)
        l=QVBoxLayout(page)
        row=QHBoxLayout()
        box=QGroupBox('画面与导出')
        f=QFormLayout(box)
        self.resolution=combo([('竖屏 720 × 1280','720x1280'),('竖屏 1080 × 1920','1080x1920'),('横屏 1280 × 720','1280x720'),('测试 360 × 640','360x640')])
        self.fps=combo([(str(n)+' fps',n) for n in [30,25,24,60]])
        self.fit=combo([('完整显示，边缘留黑','pad'),('填满画面，裁切边缘','crop')])
        self.transition=combo([('硬切（推荐，最快）','cut'),('淡入淡出','fade'),('溶解','dissolve'),('向左擦除','wipeleft'),('向左滑动','slideleft')])
        self.transition_duration=spin(.1,3,.5,2)
        self.audio_transition=combo([('连接处直接切换','cut'),('声音交叉渐变','crossfade')])
        self.encoder=combo([('NVIDIA优先，失败自动CPU','nvidia'),('CPU兼容编码','cpu')])
        self.performance=combo([('后台模式 · 顺序导出','background'),('全速模式 · 增加CPU线程','full')])
        self.crf=spin(16,28,20)
        self.output=QLineEdit(str(Path.home()/'Videos'/'混剪成片'))
        self.naming_rule=combo(RULES)
        br=QHBoxLayout()
        br.addWidget(self.output)
        br.addWidget(button('选择',self.pick_output))
        for label,w in [('尺寸',self.resolution),('帧率',self.fps),('画面适配',self.fit),('转场',self.transition),('转场秒数',self.transition_duration),('声音连接',self.audio_transition),('编码',self.encoder),('性能',self.performance),('质量值（越低越清晰）',self.crf)]:f.addRow(label,w)
        f.addRow('输出文件夹',br)
        f.addRow('成片命名',self.naming_rule)
        note=QLabel('非硬切转场会重叠两段视频，成片会缩短相应时长；可能遮住连接处口播。')
        note.setWordWrap(True)
        note.setProperty('muted',True)
        f.addRow(note)
        row.addWidget(box,1)
        subs=QGroupBox('前贴字幕')
        sf=QFormLayout(subs)
        self.subtitles=QCheckBox('自动识别并烧录前贴字幕')
        self.language=combo([('中文','zh'),('自动语言','auto'),('英文','en'),('日文','ja'),('韩文','ko')])
        self.vocabulary=QLineEdit()
        self.vocabulary.setPlaceholderText('游戏名、人名、专有词，帮助识别')
        self.font_size=spin(18,100,52)
        self.margin=spin(0,500,110)
        self.outline=spin(0,8,3)
        self.subtitle_position=combo([('底部','bottom'),('中间','center'),('顶部','top')])
        self.font_color=QLineEdit('#FFFFFF')
        for label,w in [('',self.subtitles),('语言',self.language),('术语提示',self.vocabulary),('字号（按720p）',self.font_size),('距边缘（按720p）',self.margin),('描边',self.outline),('字幕位置',self.subtitle_position),('文字颜色',self.font_color)]:sf.addRow(label,w)
        sf.addRow(button('选择文字颜色',self.pick_color))
        note=QLabel('字幕可在“素材”中逐条校正。已有硬字幕不会自动消除，叠加前请检查。')
        note.setWordWrap(True)
        note.setProperty('muted',True)
        sf.addRow(note)
        row.addWidget(subs,1)
        l.addLayout(row)
        row=QHBoxLayout()
        self.a_sound=SoundControls('前贴声音', 'a',[])
        self.b_sound=SoundControls('主视频声音','b',[])
        row.addWidget(self.a_sound)
        row.addWidget(self.b_sound)
        l.addLayout(row)
        l.addWidget(button('下一步：生成组合计划',lambda:self.tabs.setCurrentIndex(2),True))
        self.tabs.addTab(scroll,'② 画面与声音')

    def settings(self):
        s=dict(SETTINGS)
        for key in ['resolution','fps','fit','transition','audio_transition','encoder','performance','subtitle_position','language','naming_rule']:s[key]=getattr(self,key).currentData()
        for key in ['transition_duration','crf','font_size','margin','outline']:s[key]=getattr(self,key).value()
        s.update(subtitles=self.subtitles.isChecked(),vocabulary=self.vocabulary.text(),font_color=self.font_color.text(),output=self.output.text().strip(),seed=self.seed.value())
        s.update(self.a_sound.value())
        s.update(self.b_sound.value())
        return s

    def apply_settings(self,s):
        set_combo(self.naming_rule,s.get('naming_rule','b_a'))
        for key in ['resolution','fps','fit','transition','audio_transition','encoder','performance','subtitle_position','language']:set_combo(getattr(self,key),s.get(key,SETTINGS[key]))
        for key in ['transition_duration','crf','font_size','margin','outline']:getattr(self,key).setValue(s.get(key,SETTINGS[key]))
        self.subtitles.setChecked(s.get('subtitles',False))
        self.vocabulary.setText(s.get('vocabulary',''))
        self.font_color.setText(s.get('font_color','#FFFFFF'))
        self.output.setText(s.get('output') or str(Path.home()/'Videos'/'混剪成片'))
        self.a_sound.load(s)
        self.b_sound.load(s)
        self.update_quick_summary()

    def save_session(self):
        write_json(data_dir()/'session.json',dict(assets=self.assets,overrides=self.overrides,settings=self.settings(),game=self.game.text(),quantity=self.quantity.value(),mode=self.mode.currentData(),seed=self.seed.value(),api=self.api_config,ui_theme='dark' if self.dark else 'light'))

    def load_session(self):
        try:
            s=json.loads((data_dir()/'session.json').read_text(encoding='utf-8'))
            self.assets=s.get('assets',self.assets)
            self.overrides=s.get('overrides',{})
            self.dark=s.get('ui_theme','light')=='dark'
            self.refresh_assets()
            self.apply_settings(s.get('settings',{}))
            self.game.setText(s.get('game','默认游戏'))
            self.quantity.setValue(s.get('quantity',1000))
            set_combo(self.mode,s.get('mode','balanced'))
            self.seed.setValue(s.get('seed',42))
            self.api_config=s.get('api',{})
        except (OSError,ValueError,KeyError):pass

    def edit_intro(self):
        if self.busy():return
        try:assets=self.selected_assets('a');a=assets[0]
        except Exception as exc:self.notify_error(exc);return
        dialog=IntroSoundDialog(assets,self.settings(),self.overrides,self.assets['music'],len(self.assets['b']),self)
        if dialog.exec():
            self.apply_intro_overrides(assets,dialog.controls.value() if dialog.apply_sound.isChecked() else None,dialog.fixed.value() if dialog.apply_fixed.isChecked() else None,dialog.inherit.isChecked())
            self.refresh_assets()
            self.save_session()

    def apply_intro_overrides(self,assets,sound=None,fixed=None,inherit=False):
        for a in assets:
            override=self.overrides.setdefault(a['id'],{})
            if fixed is not None:override['fixed']=fixed
            if inherit:
                for key in list(override):
                    if key.startswith('a_'):override.pop(key)
            elif sound is not None:override.update(sound)

    def edit_subtitles(self):
        if self.busy():return
        try:a=self.selected('a')
        except Exception as exc:self.notify_error(exc);return
        override=self.overrides.get(a['id'],{})
        dialog=SubtitleDialog(a,self.settings(),override.get('subtitle_rows'),self)
        if dialog.exec():
            self.overrides.setdefault(a['id'],{})['subtitle_rows']=dialog.result_rows
            self.subtitles.setChecked(True)
            self.refresh_assets()
            self.save_session()

    def pick_output(self):
        p=QFileDialog.getExistingDirectory(self,'选择成片保存位置',self.output.text())
        if p:self.output.setText(p);self.update_quick_summary();self.save_session()

    def pick_color(self):
        c=QColorDialog.getColor(QColor(self.font_color.text()),self)
        if c.isValid():self.font_color.setText(c.name().upper())
