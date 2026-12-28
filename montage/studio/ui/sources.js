import {$,api,el,btn,meta,note,preview,state} from './common.js';
import {observeCover,resetCovers} from './covers.js';
import {initNaming,exportRule} from '/naming.js';
import {initCanvas,canvas} from '/canvas.js';

const roleIds=['a','b'];
const panel=(role,sel)=>$(role).querySelector(sel);
const items=role=>state.items.filter(x=>x.role===role);
const count=$('count');
initCanvas('mix');
let auto=true;

export function controls(){
  const a=state.selected.a.size,b=state.selected.b.size,total=a*b;
  $('equation').textContent='已选 '+a+' 条前贴 × '+b+' 条主视频';
  count.max=Math.min(total,100000);
  if(auto||+count.value>total)count.value=count.max;
  count.disabled=!total||state.busy;
  $('rename').disabled=state.busy;
  $('canvasOptions').inert=state.busy;
  if(!$('mixJobs').querySelector('.jobLine'))$('taskCount').textContent='预计 '+(count.value||0)+' 条';
  $('all').disabled=count.disabled;
  $('start').disabled=state.busy||!total||!count.value||!count.validity.valid;
  $('start').querySelector('span').textContent=total?'混剪 '+(count.value||0)+' 条':'开始混剪';
  for(const role of roleIds){
    const selected=state.selected[role],visible=filtered(role);
    const label=panel(role,'.chosen');
    label.textContent='已选 '+selected.size;
    label.classList.toggle('on',!!selected.size);
    const all=panel(role,'.select');
    all.disabled=state.busy||!visible.length;
    all.textContent=visible.length&&visible.every(x=>selected.has(x.key))?'取消全选':'全选';
    const remove=panel(role,'.remove');
    remove.disabled=state.busy||!items(role).some(x=>selected.has(x.key)&&!x.cloud);
    remove.title='仅移出已选本机素材，保留视频文件';
  }
  for(const button of document.querySelectorAll('.add,#connect,#config,#first,#folder,#browse,#destination,#firstFolder,#localA')){
    button.disabled=state.busy;
  }
  for(const input of document.querySelectorAll('article .row input'))input.disabled=state.busy;
}
function filtered(role){
  const query=panel(role,'input[type=search]').value.trim().toLowerCase();
  return items(role).filter(x=>!query||[x.name,x.creator,x.note].join(' ').toLowerCase().includes(query));
}
function details(x){
  if(x.missing)return '文件已移动，请重新导入';
  const seconds=x.duration?Math.ceil(x.duration):0;
  const info=seconds?[Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':'):
    x.size?(x.size/1048576).toFixed(1)+' MB':'';
  return [x.cloud?(x.file?'已缓存':'云端'):'本机',info,x.creator,x.date].filter(Boolean).join('  ·  ');
}
function draw(role){
  const list=panel(role,'.list'),visible=filtered(role);
  const empty=!items(role).length;
  panel(role,'.empty').hidden=!empty;
  panel(role,'.tools').hidden=empty;
  if(role==='a')$('connect').hidden=empty;
  else panel('b','.add').hidden=empty;
  if(role==='a')resetCovers();
  list.replaceChildren();
  if(!visible.length&&!empty)list.append(el('p','没有匹配结果，试试其他关键词。'));
  for(const x of visible){
    const row=el('label','','row'),box=el('input');
    box.type='checkbox';
    box.checked=state.selected[role].has(x.key);
    box.setAttribute('aria-label',x.name);
    box.onchange=()=>{
      if(box.checked)state.selected[role].add(x.key);
      else state.selected[role].delete(x.key);
      auto=true;
      controls();
    };
    const thumb=btn('',event=>{
      event.preventDefault();
      if(x.file)return preview(x.file,x.name);
      if(!state.busy)state.start({action:'preview',key:x.key},x.name);
    },'thumb');
    thumb.title=x.file?'预览视频':'下载并预览';
    thumb.setAttribute('aria-label',thumb.title);
    if((x.file&&!x.missing)||x.cover){
      const image=el('img');
      image.loading='lazy';
      image.onerror=()=>image.remove();
      image.alt='';
      if(x.cover)observeCover(image,x.key);
      else image.src='/thumb/'+x.file;
      thumb.append(image);
    }
    thumb.append(el('i',x.file?'\ue768':'\ue753'));
    const info=meta(x.name,details(x));
    if(x.note)info.title+='\n'+x.note;
    if(x.missing)info.classList.add('warn');
    row.append(box,thumb,info);
    list.append(row);
  }
}

export async function load(){
  const data=await api('catalog');
  state.items=data.items;
  state.web=data.web;
  $('version').textContent=data.displayVersion;
  document.title='混剪工坊 '+data.displayVersion;
  $('destination').querySelector('span').textContent=data.output;
  $('destination').title=data.output;
  $('destination').querySelector('i:last-child').hidden=data.web;
  $('mode').value=data.mode;
  $('connect').querySelector('span').textContent=data.refreshed?'刷新云端':'连接云端';
  $('cloudNote').textContent=data.refreshed?'目录更新于 '+data.refreshed+' · 仅下载勾选的前贴':'也可以拖入本机前贴';
  if(data.cloudError)$('cloudNote').textContent=data.cloudError;
  for(const role of roleIds){
    const ids=new Set(items(role).map(x=>x.key));
    for(const key of state.selected[role])if(!ids.has(key))state.selected[role].delete(key);
    draw(role);
  }
  controls();
}

async function change(role,action){
  if(state.busy)return;
  state.busy=true;
  controls();
  try{
    const result=await action();
    if(result?.keys?.length){
      panel(role,'input[type=search]').value='';
      for(const id of result.keys)state.selected[role].add(id);
      auto=true;
    }
    if(result?.errors?.length)note(result.errors.join('\n'),true);
  }finally{
    state.busy=false;
    await load();
  }
}
async function importFiles(role,files){
  if(!files.length)return;
  await change(role, async()=>{
    const keys=[], errors=[];
    for(const [i,file] of files.entries()){
      note('正在导入 '+(i+1)+' / '+files.length+' · '+file.name);
      try{keys.push(...await api('drop/'+role,file))}
      catch(e){errors.push(file.name+' · '+e.message)}
    }
    if(!errors.length)note('导入完成，已自动勾选');
    return {keys, errors:errors.slice(0,4)};
  });
}
function pick(role,kind='files'){
  if(state.web){
    if(kind==='output')return api('open');
    return (kind==='files'?panel(role,'input[type=file]'):$('tree')).click();
  }
  return change(role,async()=>{
    const result=await api('pick',{kind,role});
    if(result.keys?.length)note('已导入并选中 '+result.keys.length+' 条视频');
    return result;
  });
}
export function setup(){
  initNaming('混剪');
  for(const role of roleIds){
    panel(role,'.add').onclick=()=>pick(role);
    panel(role,'input[type=search]').oninput=()=>{draw(role);controls()};
    panel(role,'.select').onclick=()=>{
      const visible=filtered(role),set=state.selected[role];
      const add=!visible.every(x=>set.has(x.key));
      for(const item of visible)set[add?'add':'delete'](item.key);
      auto=true;
      draw(role);
      controls();
    };
    panel(role,'.remove').onclick=()=>change(role,()=>api('remove',{role,keys:[...state.selected[role]]}));
    for(const input of $(role).querySelectorAll('input[type=file]')){
      input.onchange=()=>{
        const files=[...input.files];
        input.value='';
        importFiles(role,input.id==='tree'?files.filter(f=>/\.(mp4|mov|mkv|webm|avi|m4v)$/i.test(f.name)):files);
      };
    }
    $(role).ondragover=e=>{e.preventDefault();$(role).classList.add('drag')};
    $(role).ondragleave=e=>{if(!$(role).contains(e.relatedTarget))$(role).classList.remove('drag')};
    $(role).ondrop=e=>{
      e.preventDefault();
      $(role).classList.remove('drag');
      importFiles(role,[...e.dataTransfer.files]);
    };
  }
  $('localA').onclick=()=>pick('a');
  $('browse').onclick=()=>pick('b');
  $('folder').onclick=$('firstFolder').onclick=()=>pick('b','folder');
  $('destination').onclick=()=>pick('b','output');
  $('first').onclick=$('connect').onclick=()=>state.start({action:'refresh'});
  $('config').onclick=()=>$('settings').showModal();
  $('apply').onclick=()=>{
    $('settings').close();
    state.start({action:'refresh',link:$('link').value,mode:$('mode').value});
  };
  count.oninput=()=>{auto=false;controls()};
  $('all').onclick=()=>{auto=true;controls()};
  $('start').onclick=async()=>{
    if(+count.value>50&&!confirm('本次将生成 '+count.value+' 条成片，确认开始？'))return;
    state.start({a:[...state.selected.a],b:[...state.selected.b],naming:exportRule(),canvas:canvas(),
                 count:auto&&state.selected.a.size*state.selected.b.size<=100000?null:+count.value});
  };
}
