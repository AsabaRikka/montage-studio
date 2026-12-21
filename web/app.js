'use strict';

const $=id=>document.getElementById(id), form=$('settings'), val=name=>form.elements.namedItem(name);
const pages={
  materials:['素材','导入前贴、主视频与音乐，勾选后批量管理。'],
  sound:['画面与声音','设置整批画面、声音与字幕，前贴可单独覆盖。'],
  plan:['组合计划','先检查配对与使用次数，再固定任务导出。'],
  queue:['导出队列','已完成成片保留，暂停后可继续。'],
  history:['本机历史','每次成功导出都单独记录，历史不限制再次组合。']
};
const titles={a:'添加你的 AI 前贴',b:'添加你的主视频',music:'添加你的背景音乐'};
const extensions={a:'.mp4,.mov,.m4v,.mkv,.webm,.avi',music:'.mp3,.wav,.m4a,.aac,.flac,.ogg'};
extensions.b=extensions.a;
const transitions={cut:'硬切',fade:'淡入淡出',dissolve:'溶解',wipeleft:'向左擦除',slideleft:'向左滑动'};
const statuses={pending:'待处理',running:'处理中',complete:'完成',failed:'失败',cancelled:'已放弃'};
const s={page:'materials',role:'a',assets:[],selected:{a:new Set(),b:new Set(),music:new Set()},
  fixed:new Map(),anchor:null,plan:null,revision:0,capacity:0,online:false,busy:false,uploading:false,
  batches:[],batch:'',detail:null,history:[]};

function el(tag,text,cls) {
  const node=document.createElement(tag);
  if(text!=null) node.textContent=text;
  if(cls) node.className=cls;
  return node;
}
function notice(text='',error=false) {
  const n=$('notice');n.textContent=text;n.hidden=!text;n.dataset.error=String(error);
}
async function api(path,data) {
  const res=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  const payload=await res.json();
  if(!res.ok) throw Error(payload.error||'本机服务请求失败。');
  return payload;
}
function go(page) {
  s.page=page;
  for(const k of Object.keys(pages)) {
    $(k+'-page').hidden=k!==page;
    const button=document.querySelector('[data-page="'+k+'"]');
    if(k===page) button.setAttribute('aria-current','page');else button.removeAttribute('aria-current');
  }
  $('title').textContent=pages[page][0];$('description').textContent=pages[page][1];
  window.scrollTo(0,0);
  if(page==='history') refreshHistory().catch(e=>notice(e.message,true));
  if(page==='materials') capacity();
}
for(const n of document.querySelectorAll('[data-page],[data-go]'))
  n.onclick=()=>{notice();go(n.dataset.page||n.dataset.go);};
function theme(dark) {
  document.documentElement.dataset.theme=dark?'dark':'light';
  $('theme').lastElementChild.textContent=dark?'切换浅色':'切换深色';
  try {localStorage.setItem('montage-theme',dark?'dark':'light');} catch {}
}
try {theme(localStorage.getItem('montage-theme')==='dark');} catch {theme(false);}
$('theme').onclick=()=>theme(document.documentElement.dataset.theme!=='dark');
function info(title,text,fixed=false) {
  $('info-title').textContent=title;$('info-text').textContent=text;$('fixed-controls').hidden=!fixed;
  $('info-dialog').showModal();
}
$('help').onclick=()=>info('快速使用','① 导入前贴、主视频和音乐，填写游戏名称。\n② 设置画面、声音和转场。\n③ 检查组合计划，再固定计划创建任务。\n④ 在导出队列开始、暂停或继续，成片可播放、下载。\n⑤ 本机历史只记录导出，不限制再次组合。');
$('defaults').onclick=()=>info('一键拼接 · 保存位置与默认设置','成片保存到 data-web/workbench/exports。\n默认：竖屏 720p · 硬切 · 保留 A/B 原声 · 同批次随机不重复。\n更换音乐、转场或指定次数请使用高级组合计划。');
for(const n of document.querySelectorAll('[data-desktop]')) n.onclick=()=>info(n.textContent,n.dataset.desktop);
for(const n of document.querySelectorAll('[data-close]')) n.onclick=()=>$(n.dataset.close).close();

const inRole=role=>s.assets.filter(x=>x.role===role);
const picked=role=>inRole(role).filter(x=>s.selected[role]?.has(x.id));
const keys=role=>picked(role).map(x=>x.id);
function controls() {
  const lock=s.busy||s.uploading||!s.online, active=s.batches.some(x=>x.active), a=keys('a').length,b=keys('b').length;
  const counts=s.detail?.counts||{}, pending=(counts.pending||0)+(counts.running||0);
  $('make-plan').disabled=lock||!a||!b;
  $('quick-export').disabled=lock||active||!a||!b||s.capacity===0;
  $('quick-count').disabled=$('quick-mode').value==='max';
  $('export').disabled=lock||!s.plan;
  $('save-plan').disabled=!s.plan;
  $('import').disabled=$('import-folder').disabled=lock;
  $('remove-selected').disabled=lock||!picked(s.role).length;
  $('play-selected').disabled=picked(s.role).length!==1;
  $('intro-count').disabled=!a;
  $('resume').disabled=lock||active||!pending;
  $('retry').disabled=lock||active||!counts.failed;
  $('pause').disabled=lock||!s.detail?.active||s.detail.stopping;
  $('abandon').disabled=lock||active||!(pending||counts.failed);
  $('quick-summary').textContent='已选 A '+a+' 条 × B '+b+' 条'+
    (s.capacity===null?'':' · 扣除未完成任务占用后最多 '+s.capacity+' 条'+(s.capacity>500?'（单批最多 500 条）':''));
}
function invalidate() {
  s.revision++;s.plan=null;$('pairs').replaceChildren();$('plan-summary').textContent='计划尚未生成。';controls();
}
let capVersion=0;
async function capacity() {
  const version=++capVersion,a=keys('a'),b=keys('b');
  s.capacity=a.length&&b.length?null:0;controls();
  if(!a.length||!b.length||!s.online) return;
  try {
    const result=await api('/api/capacity',{a,b,game:val('game').value});
    if(version===capVersion) {s.capacity=result.capacity;controls();}
  } catch {}
}
function preview(item,output=false) {
  if(!item.url) return;
  const player=$(item.role==='music'?'audio':'video');
  for(const n of [$('video'),$('audio')]) {n.pause();n.hidden=n!==player;n.removeAttribute('src');n.load();}
  $('media-name').textContent=item.name;
  $('media-download').hidden=!output;
  if(output) $('media-download').href=item.url+'?download=1';
  $('player-error').hidden=true;
  $('player-dialog').showModal();player.src=item.url;player.play().catch(()=>{});
}
for(const p of [$('video'),$('audio')]) p.onerror=()=>{
  if(!p.hidden&&p.getAttribute('src')) $('player-error').hidden=false;
};
$('player-dialog').addEventListener('close',()=>{
  for(const p of [$('video'),$('audio')]) {p.pause();p.removeAttribute('src');p.load();}
});
function markLibrary() {
  if(s.role!=='cloud') {
    const items=new Map(inRole(s.role).map(x=>[x.id,x]));
    for(const card of $('assets').children) {
      const item=items.get(card.dataset.id), on=s.selected[s.role].has(card.dataset.id);
      card.querySelector('input').checked=on;
      card.querySelector('.selection-label').textContent=on?'已选择':'选择素材';
      const seconds=Math.floor(item.duration);
      card.querySelector('small').textContent=Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')+
        (item.width?' · '+item.width+' × '+item.height:'')+
        (item.role==='a'&&s.fixed.has(item.id)?' · 指定 '+s.fixed.get(item.id)+' 次':'');
    }
    $('selection-summary').textContent=items.size+' 条素材 · 已选 '+picked(s.role).length+' 条';
  }
  controls();
}
function renderLibrary() {
  const role=s.role;
  $('local-materials').hidden=role==='cloud';$('cloud-materials').hidden=role!=='cloud';
  for(const tab of document.querySelectorAll('[data-role]')) {
    tab.setAttribute('aria-pressed',String(tab.dataset.role===role));
    if(tab.firstElementChild) tab.firstElementChild.textContent=inRole(tab.dataset.role).length;
  }
  if(role==='cloud') {controls();return;}
  const list=inRole(role);
  $('intro-actions').hidden=role!=='a';$('files').accept=extensions[role];
  $('asset-empty').querySelector('strong').textContent=titles[role];
  $('asset-empty').querySelector('.icon').className='icon '+(role==='music'?'music':'video');
  $('asset-empty').hidden=!!list.length;
  $('assets').replaceChildren(...list.map((item,index)=>{
    const card=el('div',null,'asset'), label=el('label',null,'check'), check=el('input'), thumb=el('div',null,'thumb');
    card.dataset.id=item.id;card.title=item.name;check.type='checkbox';check.setAttribute('aria-label','选择 '+item.name);
    label.append(check,el('span',null,'selection-label'));
    thumb.append(el('span',null,'icon '+(role==='music'?'music':'video')));
    if(item.thumb) {
      const image=el('img');image.alt='';image.loading='lazy';image.src=item.thumb;image.onerror=()=>image.remove();thumb.append(image);
    }
    const select=event=>{
      const ids=s.selected[role];
      if(event.shiftKey&&s.anchor!==null)
        list.slice(Math.min(index,s.anchor),Math.max(index,s.anchor)+1).forEach(x=>ids.add(x.id));
      else if(ids.has(item.id)) ids.delete(item.id);else ids.add(item.id);
      s.anchor=index;invalidate();markLibrary();capacity();
    };
    check.onclick=select;
    card.onclick=e=>{if(!e.target.closest('label')&&e.detail<2){check.focus();select(e);}};
    card.ondblclick=()=>preview(item);
    card.append(label,thumb,el('strong',item.name),el('small'));
    return card;
  }));
  markLibrary();
}
function setAssets(assets) {
  if(JSON.stringify(assets)===JSON.stringify(s.assets)) return;
  s.assets=assets;let changed=false;
  for(const role of ['a','b','music']) {
    const ids=new Set(inRole(role).map(x=>x.id));
    for(const id of s.selected[role]) if(!ids.has(id)) {s.selected[role].delete(id);changed=true;}
  }
  for(const [key] of s.fixed) if(!inRole('a').some(x=>x.id===key)) s.fixed.delete(key);
  for(const name of ['music','b_music']) {
    const select=val(name),last=select.value;
    select.replaceChildren(new Option('不添加音乐',''),...inRole('music').map(x=>new Option(x.name,x.id)));
    if(inRole('music').some(x=>x.id===last)) select.value=last;else if(last) changed=true;
  }
  if(changed) invalidate();
  s.anchor=null;renderLibrary();capacity();
}
for(const btn of document.querySelectorAll('[data-role]')) btn.onclick=()=>{s.role=btn.dataset.role;s.anchor=null;renderLibrary();};
for(const [id,all] of [['select-all',true],['clear-selection',false]]) $(id).onclick=()=>{
  s.selected[s.role]=new Set(all?inRole(s.role).map(x=>x.id):[]);invalidate();markLibrary();capacity();
};
$('play-selected').onclick=()=>{const items=picked(s.role);if(items.length===1) preview(items[0]);};
$('remove-selected').onclick=()=>action(async()=>{
  const role=s.role,items=picked(role);
  for(const item of items) await api('/api/remove/'+role+'/'+item.id,{});
  invalidate();await refresh(true);notice('已移除 '+items.length+' 条素材。');
});
$('intro-count').onclick=()=>info('设置选中前贴 / 指定使用次数','将同一个次数应用到选中的前贴，用于高级组合计划。',true);
for(const id of ['apply-fixed','clear-fixed']) $(id).onclick=()=>{
  if(id==='apply-fixed'&&!$('fixed-count').reportValidity()) return;
  for(const key of keys('a')) {
    if(id==='apply-fixed') s.fixed.set(key,Number($('fixed-count').value));else s.fixed.delete(key);
  }
  $('info-dialog').close();invalidate();markLibrary();
};
function upload(file,role) {
  return new Promise((resolve,reject)=>{
    const xhr=new XMLHttpRequest();xhr.open('POST','/api/upload/'+role+'?name='+encodeURIComponent(file.name));
    xhr.responseType='json';xhr.setRequestHeader('Content-Type','application/octet-stream');
    xhr.upload.onprogress=e=>{
      if(e.lengthComputable&&e.loaded<e.total) $('upload-progress').value=e.loaded/e.total*100;
      else $('upload-progress').removeAttribute('value');
    };
    xhr.onload=()=>xhr.status===201?resolve(xhr.response):reject(Error(xhr.response?.error||'导入失败。'));
    xhr.onerror=xhr.onabort=()=>reject(Error('本机导入中断。'));xhr.send(file);
  });
}
async function importFiles(files,folder=false) {
  const role=s.role;
  if(role==='cloud'||s.uploading||!s.online) return;
  if(folder) files=files.filter(f=>extensions[role].split(',').some(ext=>f.name.toLowerCase().endsWith(ext))&&
    ($('recursive').checked||f.webkitRelativePath.split('/').length<=2));
  if(!files.length){if(folder) notice('所选文件夹中没有可导入的素材。',true);return;}
  s.uploading=true;$('upload-state').hidden=false;notice();controls();
  let added=0,duplicates=0;const errors=[];
  try {
    for(const [index,file] of files.entries()) {
      $('upload-label').textContent='正在导入 '+(index+1)+' / '+files.length+' · '+file.name;$('upload-progress').value=0;
      try {
        if(!file.size||file.size>2*1024**3) throw Error('文件为空或超过 2 GB。');
        const data=await upload(file,role);s.selected[role].add(data.asset.id);
        if(data.duplicate) duplicates++;else added++;
      } catch(error) {errors.push(file.name+'：'+error.message);}
    }
    if(added||duplicates) invalidate();
    await refresh(true);markLibrary();capacity();
    notice('导入 '+added+' 条'+(duplicates?'，跳过重复 '+duplicates+' 条':'')+
      (errors.length?'；失败 '+errors.length+' 条\n'+errors.slice(0,5).join('\n'):'。'),!!errors.length);
  } catch(error) {notice(error.message,true);}
  finally {s.uploading=false;$('files').value='';$('folder-files').value='';$('upload-state').hidden=true;controls();}
}
for(const [btn,id] of [['import','files'],['import-folder','folder-files']]) {
  $(btn).onclick=()=>$(id).click();
  $(id).onchange=e=>importFiles([...e.target.files],id==='folder-files');
}
window.addEventListener('dragover',e=>{
  if(e.dataTransfer.types.includes('Files')) {
    e.preventDefault();if(s.page==='materials'&&s.role!=='cloud') $('drop-zone').classList.add('dragging');
  }
});
window.addEventListener('dragleave',e=>{if(!e.relatedTarget) $('drop-zone').classList.remove('dragging');});
window.addEventListener('drop',e=>{
  if(!e.dataTransfer.types.includes('Files')) return;
  e.preventDefault();$('drop-zone').classList.remove('dragging');if(s.page==='materials') importFiles([...e.dataTransfer.files]);
});

function row(values) {
  const tr=el('tr');
  for(const value of values) {
    const cell=el('td',value instanceof Node?null:value??'');
    if(value instanceof Node) cell.append(value);
    tr.append(cell);
  }
  return tr;
}
async function action(fn) {
  if(s.busy||!s.online) return;
  s.busy=true;controls();notice();
  try{await fn();}catch(e){notice(e.message,true);}finally{s.busy=false;controls();}
}
document.addEventListener('input',e=>{
  if(e.target.form===form){invalidate();if(e.target===val('game')) capacity();}
});
$('quick-mode').onchange=controls;
const planRows=plan=>plan.pairs.map((x,i)=>[i+1,x.a,x.b,x.a_music||'无',x.b_music||'无',transitions[x.transition]||'硬切']);
form.onsubmit=e=>{
  e.preventDefault();action(async()=>{
    const data=Object.fromEntries(new FormData(form)), old=s.revision;
    for(const name of ['count','seed','fps','volume','b_volume','transition_duration','crf']) data[name]=Number(data[name]);
    data.a=keys('a');data.b=keys('b');data.fixed=Object.fromEntries(data.a.filter(x=>s.fixed.has(x)).map(x=>[x,s.fixed.get(x)]));
    const plan=await api('/api/plan',data);
    if(old!==s.revision) return;
    s.plan=plan;$('pairs').replaceChildren(...planRows(plan).map(row));
    $('plan-summary').textContent='共 '+plan.pairs.length+' 条 · 可用 '+plan.capacity+' 组 · 已排除 '+plan.excluded+' 组';
  });
};
$('parse').onclick=()=>action(async()=>{
  const a=keys('a'),result=await api('/api/parse',{text:$('instruction').value,size:a.length});
  if(result.count>500||Object.values(result.fixed).some(n=>n>500)) throw Error('Web 版单批最多 500 条。');
  if(a.join(',')!==keys('a').join(',')) throw Error('选中的前贴已变更，请重新解析规则。');
  val('count').value=result.count;val('mode').value=result.mode;
  for(const id of a) s.fixed.delete(id);
  for(const [index,n] of Object.entries(result.fixed)) s.fixed.set(a[Number(index)],n);
  invalidate();markLibrary();notice('规则已填入，请点击生成计划。');
});
async function makeBatch(token,immediate) {
  const batch=await api('/api/export',{token,immediate});
  invalidate();s.batch=batch.id;go('queue');await refresh(true);
  notice(immediate?'已开始导出。':'任务已创建，点击「开始 / 继续待处理」即可导出。');
}
$('export').onclick=()=>action(async()=>{if(s.plan) await makeBatch(s.plan.token,false);});
$('quick-export').onclick=()=>action(async()=>{
  if(!$('game').reportValidity()||!$('quick-count').reportValidity()) return;
  const plan=await api('/api/plan',{a:keys('a'),b:keys('b'),game:val('game').value,naming:val('naming').value,
    mode:'random',count:$('quick-mode').value==='max'?'max':Number($('quick-count').value)});
  await makeBatch(plan.token,true);
});
function downloadCsv(filename,rows) {
  const field=v=>{const t=String(v??'');return '"'+(/^[=+@\-\t\r]/.test(t)?"'":'')+t.replaceAll('"','""')+'"';};
  const url=URL.createObjectURL(new Blob(['\ufeff'+rows.map(r=>r.map(field).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'}));
  const a=el('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
$('save-plan').onclick=()=>{if(s.plan) downloadCsv('组合计划.csv',[['序号','前贴','主视频','前贴音乐','主视频音乐','转场'],...planRows(s.plan)]);};
function outputCell(item) {
  const span=el('span');
  if(item.url) {
    const play=el('button','播放'),file=el('a',item.name);
    play.type='button';play.onclick=()=>preview(item,true);
    file.href=item.url+'?download=1';file.download=item.name;span.append(play,file);
  }
  return span;
}
function playRow(tr,item) {
  if(item.url) tr.ondblclick=e=>{if(!e.target.closest('a,button')) preview(item,true);};
  return tr;
}
let jobsKey='';
function renderQueue(batch) {
  s.detail=batch;
  const c=batch?.counts||{}, jobs=batch?.jobs||[], activity=batch?.activity||{};
  $('batch-status').textContent=!batch?'尚未选择导出任务':batch.active?(batch.stopping?'正在暂停':'正在导出'):
    c.failed?'有任务待重试':(c.pending||c.running)?'待处理':c.cancelled?'已结束 · 含放弃项':'导出完成';
  $('batch-count').textContent=batch?'完成 '+(c.complete||0)+' / '+jobs.length:'';
  $('batch-bar').max=Math.max(1,jobs.length);$('batch-bar').value=c.complete||0;
  $('current-bar').value=batch?.active?activity.percent||0:0;
  $('batch-message').textContent=activity.error||(batch?.active?activity.message||'正在准备素材…':'');
  const key=(batch?.id||'')+JSON.stringify(jobs);
  if(key!==jobsKey) {
    jobsKey=key;$('job-list').replaceChildren(...jobs.map(x=>playRow(row([x.number,x.a,x.b,statuses[x.status],outputCell(x),x.error]),x)));
  }
  controls();
}
const format=t=>new Date(t*1000).toLocaleString('zh-CN');
let historyVersion=0;
async function refreshHistory() {
  const version=++historyVersion,history=await api('/api/history');
  if(version!==historyVersion) return;
  s.history=history;$('history-summary').textContent='本机配对历史 · '+history.length+' 条';
  $('history-list').replaceChildren(...history.map(x=>{
    const tr=row([x.game,x.a.slice(0,16),x.b.slice(0,16),format(x.completed),outputCell(x)]);
    tr.children[1].title=x.a;tr.children[2].title=x.b;return playRow(tr,x);
  }));
  $('save-history').disabled=!history.length;
}
$('refresh-history').onclick=()=>refreshHistory().catch(e=>notice(e.message,true));
$('save-history').onclick=()=>downloadCsv('配对历史.csv',[['游戏','前贴身份','主视频身份','完成时间','输出文件'],
  ...s.history.map(x=>[x.game,x.a,x.b,format(x.completed),x.name])]);

let refreshVersion=0,lastBatches='';
async function refresh(raise=false) {
  const version=++refreshVersion;
  try {
    const data=await api('/api/state');
    if(version!==refreshVersion) return;
    s.online=true;setAssets(data.assets);s.batches=data.batches;
    if(!s.batches.some(x=>x.id===s.batch)) s.batch=s.batches.find(x=>x.active)?.id||s.batches[0]?.id||'';
    const key=JSON.stringify(s.batches);
    if(key!==lastBatches){
      $('batches').replaceChildren(...(s.batches.length?s.batches.map(x=>new Option(x.game+' · '+format(x.created)+' · '+x.complete+'/'+x.total,x.id)):
        [new Option('尚未选择导出任务','')]));
      lastBatches=key;
    }
    $('batches').value=s.batch;
    if(!s.batch){renderQueue(null);return;}
    const batch=await api('/api/batches/'+s.batch);
    if(version===refreshVersion&&batch.id===s.batch) renderQueue(batch);
  } catch(e) {
    if(version===refreshVersion){if(s.online||raise) notice('无法连接本机服务：'+e.message,true);s.online=false;controls();}
    if(raise) throw e;
  }
}
$('batches').onchange=e=>{s.batch=e.target.value;renderQueue(null);refresh();};
$('refresh').onclick=()=>refresh(true).catch(()=>{});
for(const [id,op] of [['resume','continue'],['retry','resume'],['pause','pause'],['abandon','abandon']]) $(id).onclick=()=>{
  if(!s.detail||s.detail.id!==s.batch) return;
  if(op==='abandon'&&!confirm('放弃未完成项并释放配对？已导出的文件会保留。')) return;
  action(async()=>{await api('/api/batches/'+s.batch+'/'+op,{});await refresh(true);});
};
renderLibrary();controls();refresh(true).catch(()=>{});
async function poll() {
  if(!s.busy&&!s.uploading) await refresh();
  setTimeout(poll,1800);
}
setTimeout(poll,1800);
