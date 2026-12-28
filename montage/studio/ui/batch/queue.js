import {$,el,meta,btn} from '../common.js';
let tasks=[],outputs=false;
export function refreshQueue(count){
  $('inputsView').classList.toggle('active',!outputs);
  $('jobsView').classList.toggle('active',outputs);
  $('list').hidden=outputs;$('jobList').hidden=!outputs;
  $('noJobs').hidden=!!(outputs?tasks.length:count);
  $('noJobs').querySelector('small').textContent=outputs?'开始处理后在这里查看进度':'添加文件，或将素材拖到这里';
  $('total').textContent=outputs?tasks.filter(r=>r.status==='已完成').length+' / '+tasks.length:count+' 条';
}
export function initQueue(count){
  $('inputsView').onclick=()=>{outputs=false;refreshQueue(count())};
  $('jobsView').onclick=()=>{outputs=true;refreshQueue(count())};
}
export function showJobs(rows,play,reset=false){
  tasks=rows;
  if(reset)outputs=!!rows.length;
  const list=$('jobList');
  list.replaceChildren();
  for(const r of rows){
    const line=el('div','','row');
    const field=meta(r.result||r.target||r.name,r.error||r.status);
    if(r.error){field.title=r.error;field.lastChild.className='error'}
    line.append(el('small',String(r.number).padStart(2,'0')),field);
    if(r.play)line.append(btn('查看',()=>play(r.play,r.result,true),'tinted'));
    list.append(line);
  }
}
