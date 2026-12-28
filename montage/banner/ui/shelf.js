import {$,state,current,height,api,toast,showImage,update,naming,icon} from './common.js';
import {time} from './sources.js';

const keys=['title','sub','font','effect','bg','ink','band','small'];
const personal=item=>item.id.length===32;
let presets=[], suggestions=[], filter='全部', generation=false, multi=false, round=0;
let galleryVersion=0;
const draft=item=>state.cards.find(c=>c.id===item.id);

function editor(){
  const item=state.card;
  const text=item?.kind==='text';
  $('fields').hidden=!text;
  $('imageTip').hidden=text;
  $('save').disabled=!text;
  if(text)for(const k of keys)$(k).value=item[k];
  update();
  highlight();
}

function highlight(){
  $('multi').textContent=multi?'结束多选 · '+state.cards.length:'多选';
  for(const btn of $('gallery').querySelectorAll('button')){
    const selected=state.cards.some(c=>c.id===btn.dataset.id);
    btn.classList.toggle('selected',selected);
    btn.setAttribute('aria-pressed',String(selected));
    btn.querySelector('i').textContent=selected?'\ue73e':multi?'\ue739':'';
    btn.querySelector('small').textContent=multi&&selected?'第 '+(state.cards.findIndex(c=>c.id===btn.dataset.id)+1)+' 款':'';
    btn.classList.toggle('editing',state.card?.id===btn.dataset.id);
  }
}

function choose(item, force=false){
  const existing=draft(item);
  if(multi && existing && !force){
    if(state.cards.length===1)return toast('请至少保留一款横幅');
    state.cards=state.cards.filter(c=>c!==existing);
    if(state.card===existing)state.card=state.cards.at(-1);
  }else{
    state.card=existing||{...item};
    if(!multi)state.cards=[state.card];
    else if(!existing)state.cards.push(state.card);
  }
  editor();
}

function tile(item){
  const btn=document.createElement('button');
  btn.className='card';
  btn.dataset.id=item.id;
  const img=new Image();
  img.alt=item.kind==='image'?item.name:item.title;
  img.height=50;
  const row=document.createElement('div');
  row.className='row';
  const label=document.createElement('span');
  label.textContent=item.name;
  const spacer=document.createElement('div');
  spacer.className='grow';
  row.append(label,spacer,document.createElement('small'),icon(0xe739));
  btn.append(img,row);
  btn.onclick=()=>choose(item);
  btn.title='点击选择。多选时再次点击可取消选择';
  $('gallery').append(btn);
  return img;
}

async function draw(){
  const version=++galleryVersion;
  for(const img of $('gallery').querySelectorAll('img'))URL.revokeObjectURL(img.src);
  $('gallery').replaceChildren();
  $('gallery').scrollTop=0;
  const items=generation?suggestions:presets.filter(item=>{
    if(filter==='我的')return personal(item);
    if(filter==='全部')return true;
    return item.kind==='text'&&(filter==='双行')===!!item.sub;
  });
  $('summary').textContent=items.length+' 款横幅';
  if(!items.length)$('gallery').textContent=generation?'输入关键词生成备选横幅':'保存编辑结果、导入图片或截取原片，即可在这里复用。';
  const jobs=items.map(item=>({item,img:tile(item)}));
  highlight();
  async function load(){
    while(jobs.length && version===galleryVersion){
      const {item,img}=jobs.shift();
      try{
        const url=await api('render',{item,w:760,h:item.kind==='text'&&!item.sub?100:144});
        if(!img.isConnected)URL.revokeObjectURL(url);
        else{
          img.removeAttribute('height');
          showImage(img,url);
        }
      }catch(err){
        img.alt='加载失败 · '+item.name;
        toast(err.message,true);
      }
    }
  }
  await Promise.all([load(),load(),load()]);
}

function switchTab(smart,nextFilter=filter){
  generation=smart;
  filter=nextFilter;
  $('generator').hidden=!smart;
  $('filters').hidden=smart;
  $('shelf').classList.toggle('active',!smart);
  $('smart').classList.toggle('active',smart);
  for(const b of $('filters').children)b.classList.toggle('active',b.textContent===filter);
  draw();
}

async function reload(key){
  presets=await api('list');
  if(key)choose(presets.find(x=>x.id===key),true);
  switchTab(false,'我的');
}

export async function addPictures(files){
  let last;
  const errors=[];
  for(const file of files){
    try{last=await api('picture',file)}
    catch(err){errors.push(file.name+' · '+err.message)}
  }
  if(last)await reload(last);
  if(errors.length)toast(errors.join('\n'),true);
  else toast('已入库 '+files.length+' 张图片，透明区域填黑');
}

export async function initShelf(){
  document.addEventListener('assigned-card',e=>{
    state.card=e.detail;
    editor();
  });
  presets=await api('list');
  choose(presets.find(x=>x.id==='p0'));
  draw();
  $('shelf').onclick=()=>switchTab(false);
  $('smart').onclick=()=>{
    if(!$('topic').value && state.video){
      const name=state.video.name.split(/[. _-]/)[0].slice(0,16);
      $('topic').value=name;
    }
    switchTab(true);
  };
  for(const b of $('filters').children)b.onclick=()=>switchTab(false,b.textContent);
  $('multi').onclick=()=>{
    multi=!multi;
    if(!multi)state.cards=[state.card];
    highlight();
    update();
  };
  $('make').onclick=async()=>{
    const topic=$('topic').value.trim();
    if(!topic){$('topic').focus();return toast('请输入关键词，例如守桥')}
    if(multi && suggestions.some(draft))return toast('请先保存选中的生成款或结束多选，再换一批');
    const v=state.video;
    const items=await api('generate',{topic,tone:$('tone').value,lines:$('lines').value,round:round++,
                                      id:v?.id,height:v?height(v):null});
    suggestions=items.map((x,i)=>({...x,id:'auto'+round+'-'+i}));
    $('make').textContent='换一批';
    if(!multi)choose(suggestions[0]);
    draw();
  };
  $('topic').onkeydown=e=>{if(e.key==='Enter')$('make').click()};
  for(const k of keys)$(k).oninput=()=>{
    state.card[k]=$(k).value;
    update();
  };
  $('save').onclick=()=>{
    const item={...state.card};
    if(!item.title.trim())return toast('请填写主标题',true);
    naming('保存到我的横幅',item.title,async name=>{
      const key=await api('save',{...item,name});
      if(multi)state.cards=state.cards.filter(c=>c.id!==item.id);
      await reload(key);
      toast('横幅已保存');
    });
  };
  $('picture').onclick=()=>$('images').click();
  $('images').onchange=e=>{
    const files=[...e.target.files];
    e.target.value='';
    if(files.length)addPictures(files);
  };
  $('extract').onclick=()=>{
    const v=state.video;
    if(!v)return toast('请先导入视频');
    const data={id:v.id,height:height(v),time:time()};
    $('video').pause();
    naming('截取原片顶部 '+data.height+' px',v.name.split('.')[0],async name=>{
      await reload(await api('extract',{...data,name}));
      toast('原片横幅已截取入库');
    });
  };
}
