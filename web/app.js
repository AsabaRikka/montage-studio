import {bindLibrary} from './library.js';

const $=id=>document.getElementById(id), form=$('settings'), val=name=>form.elements.namedItem(name);
const pages={
  materials:['素材','导入前贴、主视频与音乐，勾选后批量管理。'],
  sound:['画面与声音','设置整批画面、声音与字幕，前贴可单独覆盖。'],
  plan:['组合计划','先检查配对与使用次数，再固定任务导出。'],
  queue:['导出队列','已完成成片保留，暂停后可继续。'],
  history:['本机历史','每次成功导出都单独记录，历史不限制再次组合。']
};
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

const {preview, renderLibrary, markLibrary, setAssets} = bindLibrary({
  $, s, val, el, api, notice, info, action, inRole, picked, keys, controls, invalidate, capacity, refresh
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
