import {$,el,btn,api,note} from '../common.js';

export function number(key,label,value=0,min=0,max=86400,step=.1,range=false){
  const wrap=el('label',label,'field'+(range?' wide':''));
  const a=el('input');
  Object.assign(a,{type:'number',id:key,value,min,max,step});
  a.dataset.key=key;
  if(range){
    const b=a.cloneNode(); b.id=key+'Max';delete b.dataset.key;b.hidden=true;
    b.setAttribute('aria-label',label+'上限');
    const row=el('span','','values');
    const toggle=btn('随机范围',e=>{
      e.preventDefault();
      b.hidden=!b.hidden;b.value=a.value;
      toggle.textContent=b.hidden?'随机范围':'改为固定';
      a.dispatchEvent(new Event('input',{bubbles:true}));
    });
    row.append(a,b,toggle);wrap.append(row);
  }else wrap.append(a);
  return wrap;
}
export function check(key,label,on=false){
  const node=el('label',label,'field');
  const a=el('input');Object.assign(a,{type:'checkbox',id:key,checked:on});
  a.dataset.key=key;node.prepend(a);return node;
}
export function select(key,label,options,def){
  const node=el('label',label,'field');
  const a=el('select');a.id=key;a.dataset.key=key;
  for(const [v,t] of Object.entries(options))a.add(new Option(t,v));
  if(def)a.value=def;
  node.append(a);return node;
}
export function file(role,label,multi=false){
  const row=el('div','','toolsRow wide');
  const input=el('input'),name=el('span','未选择');
  const accept={bg:'audio/*',pip:'video/*',intro:'video/*',outro:'video/*',srt:'.srt'};
  Object.assign(input,{type:'file',id:'file-'+role,hidden:true,multiple:multi,accept:accept[role]||'.png,.jpg,.jpeg,.webp,.bmp'});
  input.dataset.role=role;
  const clear=btn('移除',()=>{input.value='';input.keys=[];name.textContent='未选择';changed(row)},'quiet');
  input.onchange=async()=>{
    if(!input.files.length)return;
    const files=[...input.files];input.keys=[];input.value='';
    name.textContent='正在读入…';
    document.body.classList.add('reading');$('settingsPanel').inert=true;
    try{
      const keys=[];
      for(const f of files)keys.push((await api('batch/upload/'+role,f)).key);
      input.keys=keys;
      name.textContent=files.map(f=>f.name).join('、');name.title=name.textContent;
    }catch(e){name.textContent='读入失败';note(e.message,true)}
    finally{document.body.classList.remove('reading');$('settingsPanel').inert=false;changed(row)}
  };
  row.append(input,btn(label,()=>input.click()),name,clear);return row;
}
export function group(title,hint,...children){
  const d=el('details'),summary=el('summary',title),inner=el('div','','fields');
  summary.append(el('small',hint));inner.append(...children);d.append(summary,inner);
  return d;
}
export function wide(node){node.classList.add('wide');return node}
export function value(a){
  if(a.type==='checkbox')return a.checked;
  if(a.type!=='number')return a.value;
  const b=$(a.id+'Max');
  if(!a.value||a.validity.rangeOverflow||a.validity.rangeUnderflow)throw Error('请检查 '+a.closest('label').firstChild.textContent+' 的数值范围');
  if(!b||b.hidden)return Number(a.value);
  if(!b.value||Number(b.value)<Number(a.value))throw Error('随机上限不能小于下限');
  return [Number(a.value),Number(b.value)];
}
export function changed(node){
  let d=node.closest('details');
  while(d){d.classList.add('changed');d=d.parentNode.closest('details')}
}
export function recipe(panel){
  if(document.body.classList.contains('reading'))throw Error('请等待文件读入完成');
  const options={},assets={};
  for(const a of panel.querySelectorAll('[data-key]')){
    const group=a.closest('.adjust');
    if(!group||group.firstChild.querySelector('input').checked)options[a.id]=value(a);
  }
  for(const a of panel.querySelectorAll('[data-role]'))if(a.keys?.length)assets[a.dataset.role]=a.keys;
  return {options,assets};
}
