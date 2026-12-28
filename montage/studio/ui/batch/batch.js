import {$,api,el,btn,note,meta} from '../common.js';
import {setup} from './editor.js';
import {tools} from './quick.js';
import {recipe} from './forms.js';
import {initNaming,exportRule} from '/naming.js';
import {initCanvas,canvas} from '/canvas.js';
import {initQueue,refreshQueue,showJobs} from './queue.js';

const call=(action,data)=>api('batch/'+action,data);
const video=document.querySelector('video'),screen=$('screen');
let queue=[],selected,mode='edit',busy=false,reading=false,seed=Date.now(),desktop=false,area='';
const reports=[];
function controls(){
  $('run').disabled=reading||busy||!queue.length||(mode==='speech'&&!state.offline);
  $('run').hidden=busy;$('cancel').hidden=!busy;
  $('previewBtn').disabled=busy||reading;
  $('previewBtn').hidden=mode!=='edit';
  for(const id of ['folder','add','clear','browse','path','copies'])$(id).disabled=busy||reading;
  $('settingsPanel').inert=busy||reading;
  document.body.classList.toggle('busy',busy);
  refreshQueue(queue.length);
  $('outputBlock').inert=busy||reading;
  $('rename').disabled=busy||reading;
  $('original').hidden=!selected||mode==='photo';
  $('empty').hidden=!!queue.length;
  $('stage').hidden=$('player').hidden=!queue.length||mode==='photo';
}
function resize(){
  const stage=$('stage');
  const ratio=(video.videoWidth||16)/(video.videoHeight||9);
  const w=Math.min(stage.clientWidth,stage.clientHeight*ratio);
  screen.style.width=w+'px';screen.style.height=w/ratio+'px';
}
new ResizeObserver(resize).observe($('stage'));
video.onloadedmetadata=resize;
video.onerror=()=>note('浏览器无法播放该编码，可以尝试生成预览。',true);
function play(key,label,auto=false){
  area='';screen.classList.remove('draw');$('box').hidden=true;
  video.src='/batch-media/'+key;$('playing').textContent=label;
  if(auto)video.play().catch(()=>note('点击播放查看结果'));
}
function original(){
  if(selected&&mode!=='photo')play(selected.key,selected.name);
  else{video.pause();video.removeAttribute('src');video.load()}
}
function remove(i){
  if(busy||reading)return;
  if(queue.splice(i,1)[0]===selected){selected=queue[0];original()}
  paint();
}
function menu(e,item,i){
  e.preventDefault();if(busy)return;
  const m=$('menu');m.hidden=false;
  const move=j=>{if(!busy&&queue[i]===item){queue.splice(i,1);queue.splice(j,0,item);paint()}};
  m.replaceChildren(btn('移到最前',()=>move(0)),btn('上移',()=>move(Math.max(0,i-1))),
    btn('下移',()=>move(i+1)),btn('移出队列',()=>remove(i)));
  if(mode!=='photo'){
    for(const key of ['folders','dub','montage','stack']){
      const tool=document.querySelector('[data-tool="'+key+'"]');
      m.append(btn(tool.textContent,()=>tool.click()));
    }
    m.append(btn('横竖互转',()=>{
      switchTo('edit');
      $('aspect').value=item.width>item.height?'9:16':'16:9';
      $('aspect').onchange();$('fit').value='blur';
    }));
  }
  m.style.left=Math.min(e.clientX,innerWidth-m.offsetWidth-5)+'px';
  m.style.top=Math.max(0,Math.min(e.clientY,innerHeight-m.offsetHeight-5))+'px';
}
document.addEventListener('click',()=>$('menu').hidden=true);
function paint(){
  controls();
  const list=$('list');list.replaceChildren();
  for(const [i,item] of queue.entries()){
    const row=el('div','','row'+(item===selected?' selected':''));
    const detail=item.width+' × '+item.height+(item.duration?'   ·   '+item.duration.toFixed(1)+' 秒':'');
    const status=el('small',item.status||'待处理',item.error?'error':item.play?'ok':'');
    status.title=item.error||item.result||'';
    row.append(el('small',String(i+1).padStart(2,'0')),meta(item.name,detail),status);
    if(item.play)row.append(btn('查看',e=>{e.stopPropagation();play(item.play,'处理结果',true)},'tinted'));
    if(!busy)row.append(btn('移出',e=>{e.stopPropagation();remove(i)},'quiet'));
    row.onclick=()=>{
      selected=item;original();
      for(const r of list.children)r.classList.toggle('selected',r===row);
    };
    row.ondblclick=()=>{if(mode==='edit')run(true)};
    row.oncontextmenu=e=>menu(e,item,i);list.append(row);
  }
}
function path(folder){$('path').textContent=folder;$('path').title=folder}
async function add(files,kind){
  if(busy||reading)return;
  if(kind!=='output')$('inputsView').click();
  reading=true;controls();const errors=[];
  try{
    const role=mode==='photo'?'photo':'main';
    if(kind){
      const data=await call('pick',{kind});path(data.folder);
      queue.push(...data.items);errors.push(...data.errors);
    }else{
      for(const f of files){
        $('tip').textContent='读入 '+f.name;
        try{queue.push(await call('upload/'+role,f))}
        catch(e){errors.push(f.name+' · '+e.message.slice(0,120))}
      }
    }
    if(!selected&&queue.length){selected=queue[0];controls();original()}
    if(errors.length)note(errors.slice(0,3).join('\n'),true);
  }finally{
    reading=false;paint();$('tip').textContent='单击看原片 · 双击看效果 · 右键管理素材';
  }
}
$('folder').onclick=()=>add([],'folder');
$('path').onclick=()=>desktop?add([],'output'):note('浏览器版保存在本机导出目录');
$('open').onclick=()=>call('open');
$('add').onclick=$('browse').onclick=()=>desktop&&mode!=='photo'?add([],'files'):$('files').click();
$('files').onchange=e=>{add([...e.target.files]);e.target.value=''};
window.ondragover=e=>e.preventDefault();
window.ondrop=e=>{e.preventDefault();add([...e.dataTransfer.files])};
$('clear').onclick=()=>{queue=[];selected=null;showJobs([],play,true);original();paint()};
$('original').onclick=original;
function switchTo(next){
  if(queue.length&&(mode==='photo')!==(next==='photo')){note('请先清空队列，再切换图片和视频');return false}
  if(next!==mode){original();$('tip').textContent='当前操作应用于整个队列';$('tip').className='note'}
  mode=next;
  const edit=mode==='edit',photo=mode==='photo';
  $('editPanel').hidden=!edit;$('quickPanel').hidden=edit;
  $('outputBlock').hidden=!edit;
  $('edit').classList.toggle('active',edit);$('quick').classList.toggle('active',!edit);
  $('files').accept=photo?'image/*':'video/*';$('folder').hidden=photo||!desktop;
  $('add').textContent=photo?'＋ 添加图片':'＋ 添加视频';$('hint').textContent=photo?'拖入图片':'拖入要处理的视频';
  controls();return true;
}
$('edit').onclick=()=>switchTo('edit');
$('quick').onclick=()=>$('choices').firstChild.click();
function draw(k){
  if(!selected)return note('请先添加视频',true);
  if(!video.src.endsWith(selected.key))original();
  video.pause();area=k;screen.classList.add('draw');
  note('拖动鼠标框选区域，按 Esc 取消');
}
window.onkeydown=e=>{if(e.key==='Escape'){area='';screen.classList.remove('draw');$('box').hidden=true;$('menu').hidden=true}};
screen.onpointerdown=e=>{
  if(!area)return;
  const rect=screen.getBoundingClientRect(),box=$('box');
  const pt=(v,p,size)=>Math.min(100,Math.max(0,Math.round((v-p)*100/size)));
  const x=pt(e.clientX,rect.left,rect.width),y=pt(e.clientY,rect.top,rect.height);
  screen.setPointerCapture(e.pointerId);
  let vals;
  screen.onpointermove=p=>{
    const a=pt(p.clientX,rect.left,rect.width),b=pt(p.clientY,rect.top,rect.height);
    vals=[Math.min(x,a),Math.min(y,b),Math.abs(x-a),Math.abs(y-b)];
    box.hidden=false;
    ['left','top','width','height'].forEach((s,i)=>box.style[s]=vals[i]+'%');
  };
  screen.onpointerup=()=>{
    screen.onpointermove=screen.onpointerup=null;
    if(area==='crop'&&vals&&vals[2]&&vals[3]){
      const [l,t,w,h]=vals;
      $('unit').value='percent';$('cropMode').value='manual';
      $('left').value=l;$('top').value=t;$('right').value=100-l-w;$('bottom').value=100-t-h;
      $('left').dispatchEvent(new Event('input',{bubbles:true}));
    }else if(area&&vals&&vals[2]&&vals[3]){
      [...'xywh'].forEach((s,i)=>$(area+s).value=vals[i]);
      $('delogo').checked=true;if(area==='s')$('second').checked=true;
      if(area==='d')$('anchor').value='manual';
      $('delogo').dispatchEvent(new Event('input',{bubbles:true}));
    }
    area='';screen.classList.remove('draw');setTimeout(()=>box.hidden=true,1500);
  };
};
$('reset').onclick=()=>{
  if(mode==='edit'){setup(draw,state.anchors);initCanvas('batch')}else $('choices').querySelector('.active').click();
  $('copies').value=1;seed=Date.now();original();
};
function report(rows){
  const stamp=new Date().toLocaleTimeString();
  for(const r of rows)reports.unshift(el('p',stamp+'  '+r.name+' · '+r.status+'\n'+(r.error||r.result||''),r.error?'error':''));
  $('recordsList').replaceChildren(...reports.slice(0,1000));
}
$('log').onclick=()=>$('report').showModal();$('close').onclick=()=>$('report').close();
async function run(preview){
  if(busy||reading||!selected)return;
  const data=recipe($(mode==='edit'?'editPanel':'quickPanel'));
  if(mode==='edit'){
    const size=canvas();
    if(size)Object.assign(data.options,size,{resize:true});
  }
  if(!preview)data.naming=exportRule();
  const copies=preview?1:Number($('copies').value);
  if(!Number.isInteger(copies)||copies<1||copies>100)return note('请填写 1–100 的整数',true);
  const keys=(preview?[selected]:queue.filter(x=>!data.options.skipDone||!x.done)).map(x=>x.key);
  if(mode==='folders'&&queue.some(item=>!item.group))return note('请用文件夹按钮导入视频，拖入的文件没有目录信息',true);
  if(!keys.length)return note('队列中的素材都已处理，可取消跳过已完成素材');
  busy=true;controls();video.pause();$('tip').className='note';$('tip').textContent='正在准备…';
  try{
    await call('start',{...data,keys,copies,mode,preview,seed});
    if(!preview)for(const item of queue)if(keys.includes(item.key))Object.assign(item,{status:'等待中',play:null,error:null});
    let initial=true;
    while(true){
      const {rows,active}=await call('state');
      if(!preview){showJobs(rows,play,initial);initial=false}
      const done=rows.filter(r=>r.status==='已完成').length;
      const failed=rows.filter(r=>r.error);
      const current=rows.find(r=>r.status==='处理中'||r.status.endsWith('%'));
      for(const item of preview?[]:queue){
        const grouped=['merge','montage','stack','folders'].includes(mode);
        const owner=mode==='folders'?queue.find(x=>x.group===item.group):queue[0];
        const row=rows.findLast(r=>r.key===(grouped?owner.key:item.key)&&r.status!=='等待中');
        if(row)Object.assign(item,{status:row.status,error:row.error,play:row.play,result:row.result});
        if(row&&mode==='edit')item.done=rows.filter(r=>r.key===item.key).every(r=>r.status==='已完成');
      }
      paint();
      $('tip').textContent=(preview?'预览':'已完成')+' '+done+' / '+rows.length+(current?' · '+current.status:'');
      if(!active){
        if(!preview||failed.length)report(rows);
        if(failed.length){note(failed[0].error,true);$('tip').textContent+=' · '+failed.length+' 条失败，请查看处理记录'}
        else if(done!==rows.length)$('tip').textContent+=' · 已停止';
        else{
          $('tip').classList.add('done');
          if(preview)play(rows[0].play,'效果预览 · 最长 6 秒',true);
          else{note('处理完成，已保存到输出目录');seed=Date.now();if(rows[0].play)play(rows[0].play,'已保存 · '+rows[0].result)}
        }
        break;
      }
      await new Promise(r=>setTimeout(r,350));
    }
  }finally{busy=false;paint()}
}
$('run').onclick=()=>run(false);$('previewBtn').onclick=()=>run(true);
$('cancel').onclick=()=>call('stop');
const state=await call('state');desktop=state.desktop;
initCanvas('batch');initNaming('批量处理');initQueue(()=>queue.length);
path(state.folder);setup(draw,state.anchors);tools(state.transitions,switchTo,state.offline);switchTo('edit');
