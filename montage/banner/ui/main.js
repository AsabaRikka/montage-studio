import {$,state,api,toast,height} from './common.js';
import {initSources,stopSources,addVideos,assignedCard} from './sources.js';
import {initShelf,addPictures} from './shelf.js';
import {initNaming,exportRule} from './naming.js';
import {initCanvas,canvas} from './canvas.js';

let running=false,poll;
let batch=[],lastPlan='';
function plan(){
  const cards=$('mode').value==='all'?state.cards.length:1;
  return state.videos.flatMap(v=>Array.from({length:cards},(_,i)=>
    v.name+(cards>1?' · 横幅 '+(i+1):'')));
}
function lines(names,status){
  const list=$('bannerLines'),scroll=list.scrollTop;
  list.replaceChildren();
  const ended=status?status.count+status.errors.length:0;
  for(const [i,name] of names.slice(0,500).entries()){
    const row=document.createElement('div'),text=document.createElement('span'),tag=document.createElement('small');
    text.title=text.textContent=(i+1)+' · '+name;
    tag.textContent=!status?'待导出':i<ended?(status.errors.length?'已处理':'已完成'):
      !status.active?'已停止':i===ended?'导出中':'等待中';
    row.append(text,tag);list.append(row);
  }
  list.scrollTop=scroll;
}
const count=()=>state.videos.length*($('mode').value==='all'?state.cards.length:1);
function summary(){
  const n=count();
  $('equation').textContent=state.videos.length+' 条视频 · '+state.cards.length+' 款横幅 · 预计 '+n+' 条';
  $('exportLabel').textContent=running?'查看导出进度':n?'导出 '+n+' 条视频':'导出视频';
  $('export').disabled=!running&&state.loading;
  $('rename').disabled=running;
  $('canvasOptions').inert=running;
  if(!running){
    const key=JSON.stringify([state.videos.map(v=>v.id),n,$('mode').value]);
    if(key===lastPlan)return;
    lastPlan=key;
    $('bannerCount').textContent='预计 '+n+' 条';
    $('bannerJobs').textContent=n>500?'单批最多 500 条，请拆分导出':'';
    lines(plan());
  }
}

function progress(status){
  running=status.active;
  summary();
  $('jobTitle').textContent=running?'正在导出':status.cancelled?'已停止':status.errors.length?'导出结束，有失败项':'导出完成';
  $('progress').max=status.total;
  $('progress').value=status.progress;
  $('bannerCount').textContent=status.count+' / '+status.total;
  lines(batch,status);
  $('bannerJobs').textContent=running?status.current:'已完成 '+status.count+' 条 · 失败 '+status.errors.length+' 条';
  $('now').textContent=running?status.current:'横幅成片 / '+status.folder;
  $('result').textContent='成功 '+status.count+' / '+status.total+' 条，失败 '+status.errors.length+' 条';
  $('errors').textContent=status.errors.join('\n');
  $('cancel').hidden=!running;
  if(!running&&!$('job').open)toast($('jobTitle').textContent+'，成功 '+status.count+' 条',status.errors.length>0);
  clearTimeout(poll);
  if(running)poll=setTimeout(async()=>progress(await api('status')),600);
}

async function exportVideos(){
  if(running){
    $('job').showModal();
    return progress(await api('status'));
  }
  if(!count())return $('videos').click();
  if(count()>500)return toast('一次最多导出 500 条，请减少视频或横幅数量',true);
  if(state.cards.some(c=>c.kind==='text'&&!c.title.trim()))return toast('所选横幅含空标题，请补充',true);
  const videos=state.videos.map(v=>({id:v.id,height:height(v)}));
  batch=plan();
  $('export').disabled=true;
  try{
    const status=await api('export',{items:state.cards,videos,mode:$('mode').value,naming:exportRule(),canvas:canvas()});
    $('job').showModal();
    progress(status);
  }finally{summary()}
}

function setup(){
  window.addEventListener('unhandledrejection',e=>{
    const msg=e.reason?.message||String(e.reason);
    if($('job').open)$('errors').textContent=msg;
    else toast(msg==='Failed to fetch'?'连接中断，请检查启动窗口':msg,true);
  });
  document.addEventListener('studio-update',summary);
  $('mode').onchange=assignedCard;
  $('export').onclick=exportVideos;
  $('close').onclick=()=>$('job').close();
  $('cancel').onclick=async()=>{await api('cancel');progress(await api('status'))};
  $('folder').onclick=$('show').onclick=()=>api('folder');
  $('quit').onclick=async()=>{
    if(running||state.loading)return toast('请等待导入或导出结束');
    if(confirm('退出横幅工坊并清除临时视频？已入库的横幅和导出文件会保留。')){
      await api('quit');
      stopSources();
      document.body.textContent='横幅工坊已退出，可以关闭此页。';
    }
  };
  window.ondragover=e=>{e.preventDefault();$('drop').hidden=false};
  window.ondragleave=e=>{if(!e.relatedTarget)$('drop').hidden=true};
  window.ondrop=async e=>{
    e.preventDefault();
    $('drop').hidden=true;
    const files=[...e.dataTransfer.files];
    const picture=f=>f.type.startsWith('image/');
    const images=files.filter(picture), videos=files.filter(f=>!picture(f));
    if(images.length)await addPictures(images);
    if(videos.length)await addVideos(videos);
  };
}
setup();
initCanvas('banner');
initNaming();
initSources();
await initShelf();
const status=await api('status');
if(status.active)progress(status);

async function receive(ticket){
  if(!ticket)return;
  if(state.loading||running)return toast('请等当前导入或导出完成再添加成片',true);
  const batch=await api('incoming',{ticket});
  if(batch.length)await addVideos(batch.map(({name},index)=>({ticket,index,name})));
  else toast('历史选片已失效，请从混剪工坊重新选择。',true);
}
if(window.parent!==window){
  document.body.classList.add('embedded');
  window.addEventListener('message',event=>{
    if(event.source!==parent||event.origin!==location.origin)return;
    if(event.data?.pause)$('video').pause();
    if(event.data?.ticket)receive(event.data.ticket);
  });
  parent.postMessage({editorReady:true},location.origin);
}
await receive(location.hash.slice(1));
