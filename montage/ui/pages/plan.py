from __future__ import annotations
import copy
import json
import random
import uuid
from collections import Counter
from pathlib import Path
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFileDialog, QLineEdit, QCheckBox,
    QFormLayout, QDialog, QDialogButtonBox, QInputDialog
)
from montage.runtime import asset, data_dir
from montage.export.service import SETTINGS, scan, api_rules
from montage.history.store import identity
from montage.planning.rules import make_plan, parse_instruction
from montage.planning.capacity import available_count, MAX_BATCH
from montage.editing.media import MediaEngine
from montage.ui.components.controls import button, combo, set_combo, spin, table, cells
from montage.ui.player import Player


class PlanPage:

    def plan_tab(self):
        page=QWidget()
        l=QVBoxLayout(page)
        l.setContentsMargins(16,16,16,16)
        self.instruction=QLineEdit()
        self.instruction.setPlaceholderText('例如：生成1000条，均匀分配，前贴01用200次，不重复')
        row=QHBoxLayout()
        row.addWidget(self.instruction,1)
        row.addWidget(button('理解规则',self.parse_text,True))
        row.addWidget(button('AI接口设置',self.api_dialog))
        l.addLayout(row)
        self.rule_hint=QLabel('默认使用离线规则解析。也可自行配置兼容接口；在线仅发送此处的指令文字。')
        self.rule_hint.setProperty('muted',True)
        l.addWidget(self.rule_hint)
        row=QHBoxLayout()
        row.addWidget(QLabel('输出数量'))
        self.quantity=spin(1,100000,1000)
        row.addWidget(self.quantity)
        self.mode=combo([('严格均匀（指定次数之外均匀）','balanced'),('随机分配','random')])
        row.addWidget(self.mode)
        row.addWidget(QLabel('随机种子'))
        self.seed=spin(0,2147483647,42)
        row.addWidget(self.seed)
        row.addWidget(button('生成 / 重新生成计划',self.generate_plan,True))
        l.addLayout(row)
        self.plan_summary=QLabel('计划尚未生成。生成后可双击前贴或主视频列更换配对，再检查无重复和使用次数。')
        self.plan_summary.setWordWrap(True)
        l.addWidget(self.plan_summary)
        self.plan_table=table(['序号','前贴','主视频','前贴音乐','主视频音乐','转场'])
        self.plan_table.cellDoubleClicked.connect(self.edit_pair)
        l.addWidget(self.plan_table,1)
        row=QHBoxLayout()
        row.addWidget(button('预览选中成片',self.preview))
        row.addWidget(button('播放上次预览',self.play_last))
        row.addWidget(button('保存计划 CSV',self.export_plan))
        row.addStretch()
        l.addLayout(row)
        row=QHBoxLayout()
        row.addStretch()
        row.addWidget(button('固定计划并创建导出任务',self.create_batch,True))
        l.addLayout(row)
        self.tabs.addTab(page,'③ 组合计划')

    def quick_export(self):
        if self.busy():self.notify_error('正在处理，请先暂停或等待完成。');return
        try:
            a,b=self.quick_ids('a'),self.quick_ids('b')
            game=self.game.text().strip()
            if not a or not b:raise ValueError('请先分别勾选 A 前贴和 B 主视频。')
            if not game:raise ValueError('请填写游戏 / 历史分组。')
            if not self.output.text().strip():raise ValueError('请选择保存位置。')
            n=available_count(a,b,self.store.excluded(game))
            if not n:raise ValueError('选中的配对已被未完成任务使用，没有剩余配对。')
            count=n if self.quick_mode.currentData()=='max' else self.quick_quantity.value()
            if count>MAX_BATCH:raise ValueError('单任务最多100000条，请选择指定数量分批导出。')
            pairs=make_plan(a,b,count,'random',excluded=self.store.excluded(game))
            s=copy.deepcopy(SETTINGS)
            s['output']=self.output.text().strip()
            s['naming_rule']=self.naming_rule.currentData()
            am={x['id']:copy.deepcopy(x) for role in ('a','b') for x in self.assets[role] if x['id'] in set(a+b)}
            bid=self.store.create(game,am,pairs,s,[copy.deepcopy(s) for _ in pairs],name=f'一键拼接 {count}条')
            self.bid=bid
            self.refresh_batches()
            set_combo(self.batch_combo,bid)
            self.load_batch()
            self.tabs.setCurrentIndex(3)
            self.save_session()
            self.update_quick_summary()
            self.start_batch(False)
        except Exception as exc:self.notify_error(exc)

    def api_dialog(self):
        d=QDialog(self)
        d.setWindowTitle('可选语言模型接口')
        l=QVBoxLayout(d)
        f=QFormLayout()
        l.addLayout(f)
        endpoint=QLineEdit(self.api_config.get('endpoint','https://api.openai.com/v1'))
        model=QLineEdit(self.api_config.get('model',''))
        key=QLineEdit(self.api_key)
        key.setEchoMode(QLineEdit.EchoMode.Password)
        enabled=QCheckBox('点击“理解规则”时使用在线模型')
        enabled.setChecked(self.api_config.get('enabled',False))
        f.addRow('接口根地址（含 /v1）',endpoint)
        f.addRow('模型名称',model)
        f.addRow('API Key（仅本次会话）',key)
        f.addRow(enabled)
        note=QLabel('仅发送组合指令文字，不发送视频、音频或文件路径。调用费用由所选服务产生；不配置接口也可用离线规则和表单。密钥不保存到磁盘。')
        note.setWordWrap(True)
        l.addWidget(note)
        bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        l.addWidget(bb)
        if d.exec():self.api_config=dict(endpoint=endpoint.text().strip(),model=model.text().strip(),enabled=enabled.isChecked());self.api_key=key.text().strip();self.save_session()

    def apply_rules(self,rules):
        if not 1<=rules['count']<=100000:raise ValueError('数量须在1～100000之间。')
        self.quantity.setValue(rules['count'])
        set_combo(self.mode,rules['mode'])
        for a in self.assets['a']:self.overrides.setdefault(a['id'],{})['fixed']=-1
        for index,n in rules['fixed'].items():self.overrides[self.assets['a'][int(index)]['id']]['fixed']=n
        self.refresh_assets()
        self.rule_hint.setText('规则已填入表单与前贴次数；请生成计划检查实际分配。')
        self.save_session()

    def parse_text(self):
        if self.busy():return
        text=self.instruction.text()
        n=len(self.assets['a'])
        if self.api_config.get('enabled'):
            if not self.api_config.get('model') or not self.api_key:self.notify_error('请先填写模型和本次会话密钥。');return
            config=self.api_config.copy()
            key=self.api_key
            def done(r):
                if 'value' in r:
                    try:self.apply_rules(r['value'])
                    except Exception as exc:self.notify_error(exc)
            self.start_work(lambda stop,notify:api_rules(text,n,config['endpoint'],config['model'],key),done)
        else:
            try:self.apply_rules(parse_instruction(text,n))
            except Exception as exc:self.notify_error(exc)

    def fixed(self):return {a['id']:self.overrides[a['id']]['fixed'] for a in self.assets['a'] if self.overrides.get(a['id'],{}).get('fixed',-1)>=0}

    def materialize(self,pairs,s):
        rng=random.Random(s['seed'])
        musics=self.assets['music']
        am={a['id']:copy.deepcopy(a) for role in self.assets.values() for a in role}
        settings=[]
        by_a={}
        for a,b in pairs:
            job=copy.deepcopy(s)
            override=self.overrides.get(a,{})
            job.update({k:v for k,v in override.items() if k!='fixed'})
            media_ids={}
            for side in ['a','b']:
                mode=job.get(side+'_music_mode','none')
                if mode=='none':job[side+'_music']=''
                elif mode in ('random_a','random_job'):
                    if not musics:raise ValueError('随机音乐需要先添加音乐库。')
                    if mode=='random_a':
                        if a not in by_a:by_a[a]=rng.choice(musics)['path']
                        job[side+'_music']=by_a[a]
                    else:job[side+'_music']=rng.choice(musics)['path']
                elif mode=='one' and not job[side+'_music']:raise ValueError('指定音乐模式需要选择一首音乐。')
                for field in [side+'_music',side+'_voice']:
                    p=job.get(field,'')
                    if not p or field.endswith('_voice') and job[side+'_sound']!='external':continue
                    existing=next((key for key,asset in am.items() if asset['path']==p),None)
                    if not existing:
                        asset=scan([p],'music')['assets']
                        if not asset:raise ValueError('无法读取独立声音文件：'+p)
                        item=asset[0]
                        existing=item['id']
                        am[existing]=item
                    media_ids[field]=existing
                if job[side+'_sound']=='external' and not job.get(side+'_voice'):raise ValueError('独立声音模式需要指定口播/音效文件。')
            job.update(media_ids=media_ids,dependency_ids=list(set(media_ids.values())))
            settings.append(job)
        used=set(x for p in pairs for x in p)|{x for j in settings for x in j['dependency_ids']}
        return {k:v for k,v in am.items() if k in used},settings

    def generate_plan(self):
        if self.busy():return
        try:
            s=self.settings()
            if not self.game.text().strip():raise ValueError('请填写游戏名称。')
            if not s['output']:raise ValueError('请选择成片保存位置。')
            if not __import__('re').fullmatch('#[0-9a-fA-F]{6}',s['font_color']):raise ValueError('字幕颜色请使用 #FFFFFF 这样的格式。')
            pairs=make_plan([a['id'] for a in self.assets['a']],[a['id'] for a in self.assets['b']],self.quantity.value(),self.mode.currentData(),self.fixed(),self.store.excluded(self.game.text().strip()),self.seed.value())
            am,settings=self.materialize(pairs,s)
            self.plan,self.plan_assets,self.plan_settings=pairs,am,settings
            self.plan_base=s
            self.plan_game=self.game.text().strip()
            self.plan_fixed=self.fixed()
            self.plan_mode=self.mode.currentData()
            self.plan_fingerprint=self.current_fingerprint()
            self.render_plan()
            self.save_session()
        except Exception as exc:self.notify_error(exc)

    def render_plan(self):
        self.plan_table.setRowCount(len(self.plan))
        for n,((a,b),s) in enumerate(zip(self.plan,self.plan_settings)):cells(self.plan_table,n,[n+1,self.plan_assets[a]['name'],self.plan_assets[b]['name'],Path(s['a_music']).name if s['a_music'] else '无',Path(s['b_music']).name if s['b_music'] else '无',s['transition']])
        ac,bc=Counter(a for a,b in self.plan),Counter(b for a,b in self.plan)
        self.plan_summary.setText(f'{len(self.plan)}条 · {len(set(self.plan))}个独立配对 · 前贴分配：'+ '，'.join(f'{n:02}用{ac[a["id"]]}次' for n,a in enumerate(self.assets['a'],1))+f' · 主视频使用{min([bc[x["id"]] for x in self.assets["b"]],default=0)}～{max(bc.values(),default=0)}次。计划已固定，改动整批设置后请重新生成。')

    def edit_pair(self,row,col):
        if self.busy() or col not in (1,2) or not self.plan:return
        try:self.check_current_plan()
        except Exception as exc:self.notify_error(exc);return
        role='a' if col==1 else 'b'
        options=self.assets[role]
        labels=[f'{n+1:03} · {a["name"]}' for n,a in enumerate(options)]
        text,ok=QInputDialog.getItem(self,'修改配对','选择素材',labels,0,False)
        if not ok:return
        key=options[labels.index(text)]['id']
        old=self.plan[row]
        pair=(key,old[1]) if role=='a' else (old[0],key)
        proposed=self.plan.copy()
        proposed[row]=pair
        try:
            self.validate_plan(proposed)
            am,settings=self.materialize(proposed,self.plan_base)
            self.plan,self.plan_assets,self.plan_settings=proposed,am,settings
            self.render_plan()
        except Exception as exc:self.notify_error(exc)

    def validate_plan(self,pairs=None):
        self.check_current_plan()
        pairs=self.plan if pairs is None else pairs
        if not pairs:raise ValueError('请先生成组合计划。')
        if len(set(pairs))!=len(pairs):raise ValueError('修改后出现重复配对。')
        if set(pairs)&self.store.excluded(self.plan_game):raise ValueError('配对已被未完成任务使用，请重新生成。')
        ac,bc=Counter(a for a,b in pairs),Counter(b for a,b in pairs)
        if any(ac[a]!=n for a,n in self.plan_fixed.items()):raise ValueError('修改后不满足已指定的前贴使用次数。')
        if self.plan_mode=='balanced':
            av=[ac[a['id']] for a in self.assets['a'] if a['id'] not in self.plan_fixed]
            bv=[bc[b['id']] for b in self.assets['b']]
            if av and max(av)-min(av)>1 or bv and max(bv)-min(bv)>1:raise ValueError('修改后不再严格均匀，请重新生成或使用随机计划。')

    def current_fingerprint(self):
        return json.dumps(dict(assets=self.assets,overrides=self.overrides,settings=self.settings(),game=self.game.text().strip(),quantity=self.quantity.value(),mode=self.mode.currentData()),sort_keys=True,ensure_ascii=False)

    def check_current_plan(self):
        if not self.plan:raise ValueError('请先生成组合计划。')
        if self.current_fingerprint()!=self.plan_fingerprint:raise ValueError('素材、声音、字幕或规则已修改，请重新生成计划后再预览或创建任务。已创建的任务仍保留原设置。')

    def preview(self):
        if self.busy():return
        try:
            self.check_current_plan()
            row=max(0,self.plan_table.currentRow())
            a,b=self.plan[row]
            s=copy.deepcopy(self.plan_settings[row])
            am=copy.deepcopy(self.plan_assets)
            out=data_dir()/'previews'/(uuid.uuid4().hex+'.mp4')
            def work(stop,notify):
                for key in [a,b,*s['dependency_ids']]:
                    if identity(am[key]['path'])!=key:raise ValueError('素材内容改变，请重新导入并生成计划。')
                e=MediaEngine(stop,lambda t:notify(dict(type='log',text=t)))
                try:return str(e.render_pair(am[a]['path'],am[b]['path'],s,out))
                finally:e.close()
            def done(r):
                if 'value' in r:self.last_preview=r['value'];Player(self.last_preview,self).exec()
            self.start_work(work,done)
        except Exception as exc:self.notify_error(exc)

    def play_last(self):
        if self.last_preview and Path(self.last_preview).exists():Player(self.last_preview,self).exec()
        else:self.notify_error('请先生成一条成片预览。')

    def export_plan(self):
        try:
            if not self.plan:raise ValueError('请先生成计划。')
            p,_=QFileDialog.getSaveFileName(self,'导出计划','组合计划.csv','CSV (*.csv)')
            if p:self.table_csv(self.plan_table,p)
        except Exception as exc:self.notify_error(exc)
