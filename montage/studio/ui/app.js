import {$,api,el,btn,meta,note,preview,state} from './common.js';
import {load,controls,setup} from './sources.js';
import {showQueue} from './queue.js';

const editor=$('editor');
let ready=false, pendingTicket='', screen='mix';
const send=data=>editor.contentWindow.postMessage(data,location.origin);
function deliver(){
  if(ready&&pendingTicket){
    send({ticket:pendingTicket});
    pendingTicket='';
  }
}
window.addEventListener('message',event=>{
  if(event.source===editor.contentWindow&&event.origin===location.origin&&event.data?.editorReady){
    ready=true;
    deliver();
  }
});
function go(view){
  screen=view;
  for(const button of document.querySelectorAll('nav button')){
    const active=button.dataset.view===view;
    button.classList.toggle('active',active);
    button.setAttribute('aria-pressed',active);
    $(button.dataset.view).hidden=!active;
  }
  if(view==='editor'&&!editor.hasAttribute('src'))editor.src='/editor';
  if(view==='batch'&&!$('batch').hasAttribute('src'))$('batch').src='/mix/batch/index.html';
  if(view!=='batch')$('batch').contentDocument?.querySelector('video')?.pause();
  if(view!=='editor'&&ready)send({pause:true});
  if(view==='records')historyList();
  $('running').hidden=view!=='mix'||!state.showProgress;
  window.scrollTo(0,0);
}
async function banner(keys){
  if(!keys.length)return note('没有可用成片',true);
  pendingTicket=await api('banner',{keys});
  go('editor');
  deliver();
}

const date=t=>new Date(t*1000).toLocaleString('zh-CN',{hour12:false});
async function historyList(){
  const {entries,pending}=await api('history');
  const chosen=new Set();
  $('pending').replaceChildren();
  $('entries').replaceChildren();
  $('total').textContent=entries.length+' 条';
  $('send').disabled=true;
  $('send').textContent='选片换横幅';
  $('send').onclick=()=>banner([...chosen]);
  for(const job of pending){
    const row=el('div','','row');
    row.append(meta('上次混剪未完成 · '+job.done+' / '+job.total,date(job.time)+' · '+job.game),
      btn('继续混剪',()=>start({resume:job.bid}),'tinted'),
      btn('放弃',async()=>{
        if(!confirm('放弃未完成的混剪？已导出的成片会保留。'))return;
        await api('abandon',{bid:job.bid});
        await historyList();
      },'quiet'));
    $('pending').append(row);
  }
  if(!entries.length)$('entries').append(el('p','暂无成片。混剪完成后，可以在这里预览和换横幅。'));
  for(const item of entries){
    const row=el('label','','row'), check=el('input');
    check.type='checkbox';
    check.setAttribute('aria-label',item.name);
    check.onchange=()=>{
      if(check.checked)chosen.add(item.key);
      else chosen.delete(item.key);
      $('send').disabled=!chosen.size;
      $('send').textContent=chosen.size?'换横幅 · '+chosen.size+' 条':'选片换横幅';
    };
    row.append(check,meta(item.name,date(item.time)+' · '+item.game),
      btn('预览',()=>preview(item.key,item.name)),btn('打开位置',()=>api('open',{key:item.key}),'quiet'));
    $('entries').append(row);
  }
}
function display(job){
  showQueue(job);
  const active=job.active;
  state.showProgress=true;
  $('running').hidden=screen!=='mix';
  $('message').classList.toggle('warn',job.phase==='failed');
  $('message').textContent=job.message+(job.error?'\n'+job.error:'');
  const progress=document.querySelector('progress');
  progress.hidden=!active;
  if(job.total){
    progress.value=(job.done+job.percent/100)*100/job.total;
    if(active)$('message').textContent+='  ·  已完成 '+job.done+' / '+job.total;
  }else progress.removeAttribute('value');
  $('pause').hidden=!active;
  $('pause').textContent=job.bid?'暂停':'取消';
  $('pause').onclick=async()=>{
    await api('cancel');
    $('message').textContent='正在停止…';
  };
  $('dismiss').hidden=active;
  $('dismiss').textContent=job.phase==='complete'?'完成':'关闭';
  $('open').hidden=$('decorate').hidden=active||!job.done;
}
async function track(job, title){
  try{
    state.busy=true;
    controls();
    while(job.active){
      display(job);
      await new Promise(done=>setTimeout(done,400));
      job=await api('state');
    }
    await load();
    if(job.phase==='preview'||job.phase==='connected'||job.phase==='cancelled'){
      dismiss();
      if(job.phase==='preview')preview(job.file,title||'前贴预览');
      else note(job.message);
      return;
    }
    if(job.done){
      const files=(await api('history')).entries.filter(x=>x.bid===job.bid).map(x=>x.key);
      $('open').onclick=()=>api('open',{key:files[0]});
      $('decorate').onclick=()=>files.length>500?go('records'):banner(files.reverse());
    }
    display(job);
    if(screen==='records')await historyList();
    if(screen!=='mix')note(job.message,job.phase==='failed');
  }catch(e){
    dismiss();
    throw e;
  }finally{
    state.busy=false;
    controls();
  }
}
async function start(data,title){
  if(state.busy)return note('请等待当前操作完成');
  go('mix');
  state.busy=true;
  controls();
  try{
    const job=await api('start',data);
    await track(job,title);
  }finally{
    state.busy=false;
    controls();
  }
}
function dismiss(){
  state.showProgress=false;
  $('running').hidden=true;
}
for(const button of document.querySelectorAll('nav button'))button.onclick=()=>go(button.dataset.view);
for(const button of document.querySelectorAll('[data-close]'))button.onclick=()=>button.closest('dialog').close();
$('dismiss').onclick=dismiss;
$('refresh').onclick=historyList;
window.ondragover=window.ondrop=e=>e.preventDefault();
window.addEventListener('beforeunload',e=>{
  if(state.busy||$('batch').contentDocument?.body?.classList.contains('busy')||
    editor.contentWindow?.document.querySelector('#exportLabel')?.textContent==='查看导出进度'){
    e.preventDefault();
    e.returnValue=true;
  }
});
state.start=start;
setup();
await load();
const job=await api('state');
if(job.active||['complete','failed','paused'].includes(job.phase))await track(job);
