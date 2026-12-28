import {$,state,current,height,api,toast,showImage,update,icon} from './common.js';
import {illustrate} from './demo.js';

const video=$('video');
let demoTime=0, demoPlaying=false, lastTick, drawing=0, previewId=0, debounce;
export const time=()=>state.video?(video.hidden?0:video.currentTime):demoTime;
const clock=t=>[Math.floor(t/60),Math.floor(t%60)].map(n=>String(n).padStart(2,'0')).join(':');

function fit(){
  const {clientWidth:w,clientHeight:h}=$('stage'), v=current();
  const scale=Math.min((w-20)/v.w,(h-6)/v.h);
  $('screen').style.width=Math.round(v.w*scale)+'px';
  $('screen').style.height=Math.round(v.h*scale)+'px';
}

function progress(){
  $('current').textContent=clock(time());
  $('seek').value=time();
  $('play').firstChild.textContent=(state.video?!video.paused:demoPlaying)?'\ue769':'\ue768';
}

function animate(now){
  if(!demoPlaying)return;
  if(now-lastTick>65){
    demoTime=(demoTime+(now-lastTick)/1000)%12;
    lastTick=now;
    illustrate(demoTime);
    progress();
  }
  drawing=requestAnimationFrame(animate);
}

function select(v){
  state.video=v;
  demoPlaying=false;
  cancelAnimationFrame(drawing);
  $('compare').setAttribute('aria-pressed','false');
  $('compare').querySelector('span').textContent='查看原片';
  video.pause();
  video.removeAttribute('src');
  video.load();
  video.hidden=!v;
  $('still').hidden=true;
  $('demo').hidden=!!v;
  $('seek').max=current().duration;
  $('duration').textContent=clock(current().duration);
  $('mute').disabled=!v?.audio.length;
  $('seek').disabled=$('play').disabled=false;
  if(v)video.src=v.url;
  else illustrate(demoTime);
  fit();
  progress();
  clips();
  assignedCard();
}

export function assignedCard(){
  if(state.video && $('mode').value==='cycle' && state.cards.length){
    const assigned=state.cards[state.videos.indexOf(state.video)%state.cards.length];
    document.dispatchEvent(new CustomEvent('assigned-card',{detail:assigned}));
  }else update();
}

function clips(){
  $('count').textContent=state.videos.length;
  $('sourceState').textContent=state.video?.name||'当前为示例画面';
  $('clips').replaceChildren();
  if(!state.videos.length){
    const empty=document.createElement('button');
    empty.id='empty';
    const hint=document.createElement('small');
    hint.textContent='支持批量导入';
    empty.append(icon(0xe8b5),'拖入视频或点击选择',hint);
    empty.onclick=()=>$('videos').click();
    $('clips').append(empty);
  }
  for(const v of state.videos){
    const item=document.createElement('div');
    item.className='clip'+(v===state.video?' current':'');
    const open=document.createElement('button');
    open.className='quiet open';
    open.title=v.name;
    const name=document.createElement('span'),small=document.createElement('small');
    name.textContent=v.name;
    small.textContent=clock(v.duration)+' · '+v.w+' × '+v.h;
    name.append(small);
    const img=new Image();
    img.alt='';
    img.src=v.still;
    open.append(img,name);
    open.onclick=()=>{if(v!==state.video)select(v)};
    const remove=document.createElement('button');
    remove.className='quiet remove';
    remove.title='移出队列';
    remove.append(icon(0xe711));
    remove.onclick=()=>{
      state.videos.splice(state.videos.indexOf(v),1);
      if(state.video===v)select(state.videos[0]||null);
      else{clips();assignedCard()}
      URL.revokeObjectURL(v.url);
      URL.revokeObjectURL(v.still);
    };
    item.append(open,remove);
    $('clips').append(item);
  }
  $('clips').querySelector('.current')?.scrollIntoView({block:'nearest',inline:'nearest'});
}

export async function addVideos(files){
  if(state.loading)return toast('请等待本次导入完成');
  state.loading=true;
  $('add').disabled=true;
  const errors=[];
  let n=0;
  update();
  try{
    for(const file of files){
      $('add').textContent='分析 '+(++n)+' / '+files.length;
      try{
        const v=file.ticket ? await api('selected',{ticket:file.ticket,index:file.index}) : await api('video',file);
        v.still=await api('still',{id:v.id,time:0});
        v.url=file.ticket?'/clip/'+v.id:URL.createObjectURL(file);
        state.videos.push(v);
        if(!state.video)select(v);
        else {clips(); update()}
      }catch(err){errors.push(file.name+' · '+err.message)}
    }
  }finally{
    $('add').disabled=false;
    $('add').replaceChildren(icon(0xe710),'导入视频');
    state.loading=false;
    update();
  }
  if(errors.length)toast(errors.join('\n'),true);
  else{
    const missing=state.videos.filter(v=>!v.auto&&!v.custom).length;
    toast(missing?missing+' 条未识别到固定横幅，默认覆盖顶部 10.5%，请核对高度':'横幅高度已匹配，可查看原片核对');
  }
}

function overlay(){
  const id=++previewId,v=current(),item=state.card;
  const original=$('compare').getAttribute('aria-pressed')==='true';
  clearTimeout(debounce);
  $('overlay').hidden=true;
  if(original||!item||(item.kind==='text'&&!item.title.trim()))return;
  debounce=setTimeout(async()=>{
    const url=await api('render',{item,w:v.w,h:height(v)});
    if(id!==previewId)return URL.revokeObjectURL(url);
    showImage($('overlay'),url);
    $('overlay').hidden=false;
  },65);
}

function refresh(){
  const v=current(),h=height(v), ratio=(h/v.h*100).toFixed(1);
  $('px').max=$('height').max=Math.floor(v.h*.4);
  $('height').value=$('px').value=h;
  $('dim').textContent=v.w+' × '+v.h;
  if(state.video && $('mode').value==='cycle' && state.cards.length>1){
    const index=state.videos.indexOf(v)%state.cards.length;
    $('dim').textContent+=' · 导出第 '+(index+1)+' 款';
    if(state.cards[index]!==state.card)$('dim').textContent+='，试看第 '+(state.cards.indexOf(state.card)+1)+' 款';
  }
  $('heightInfo').textContent=(v.custom?'手动设置':v.auto?'检测结果':v.id?'未识别，使用默认':'示例比例')+' · '+ratio+'%';
  $('sync').disabled=state.videos.length<2;
  $('extract').disabled=!state.video;
  overlay();
}

const layoutObserver=new ResizeObserver(fit);
export function stopSources(){
  layoutObserver.disconnect();
  demoPlaying=false;
  cancelAnimationFrame(drawing);
  clearTimeout(debounce);
  previewId++;
  video.onplay=video.onpause=video.ontimeupdate=video.onerror=null;
  video.pause();
  video.removeAttribute('src');
  video.load();
  for(const v of state.videos){
    URL.revokeObjectURL(v.url);
    URL.revokeObjectURL(v.still);
  }
}

export function initSources(){
  document.addEventListener('studio-update',refresh);
  layoutObserver.observe($('stage'));
  video.onplay=video.onpause=video.ontimeupdate=progress;
  video.onerror=()=>{
    if(!state.video||!video.hasAttribute('src'))return;
    video.hidden=true;
    $('still').src=state.video.still;
    $('still').hidden=false;
    $('seek').disabled=$('play').disabled=$('mute').disabled=true;
    toast('浏览器无法播放此编码，已切到首帧预览。仍可导出。',true);
  };
  $('play').onclick=async()=>{
    if(state.video){
      if(video.paused)await video.play();
      else video.pause();
    }else{
      demoPlaying=!demoPlaying;
      lastTick=performance.now();
      cancelAnimationFrame(drawing);
      animate(lastTick);
      progress();
    }
  };
  $('mute').onclick=()=>{
    video.muted=!video.muted;
    $('mute').firstChild.textContent=video.muted?'\ue74f':'\ue767';
  };
  $('seek').oninput=e=>{
    if(state.video)video.currentTime=+e.target.value;
    else{demoTime=+e.target.value;illustrate(demoTime)}
    progress();
  };
  $('height').oninput=$('px').onchange=e=>{
    current().custom=Math.max(2,Math.min(+e.target.max,Math.round(+e.target.value)));
    refresh();
  };
  $('sync').onclick=()=>{
    const ratio=height(current())/current().h;
    for(const v of state.videos)v.custom=Math.max(2,Math.min(Math.floor(v.h*.4),Math.round(v.h*ratio)));
    refresh();
    toast('已统一 '+state.videos.length+' 条视频的顶部比例');
  };
  $('reset').onclick=()=>{delete current().custom;refresh()};
  $('compare').onclick=e=>{
    const btn=e.currentTarget, active=btn.getAttribute('aria-pressed')!=='true';
    btn.setAttribute('aria-pressed',String(active));
    btn.querySelector('span').textContent=active?'返回效果':'查看原片';
    overlay();
  };
  $('videos').onchange=e=>{
    const files=[...e.target.files];
    e.target.value='';
    if(files.length)addVideos(files);
  };
  $('add').onclick=()=>$('videos').click();
  select(null);
}
