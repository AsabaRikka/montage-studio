import {$,el,api,meta,note} from './common.js';
const labels={pending:'等待中',running:'正在混剪',complete:'已完成',failed:'失败',cancelled:'已放弃'};
let last,offset=0,request=0;
export async function showQueue(job){
  if(!job.bid)return;
  if(job.bid!==last?.bid)offset=0;
  last=job;
  const token=++request;
  $('taskCount').textContent=job.done+' / '+job.total;
  $('mixPage').hidden=job.total<=50;
  $('earlier').disabled=offset===0;
  $('later').disabled=offset+50>=job.total;
  $('range').textContent=(offset+1)+'–'+Math.min(offset+50,job.total);
  try{
    const rows=await api('queue',{offset});
    if(token!==request)return;
    const list=$('mixJobs');
    list.replaceChildren();
    for(const j of rows){
      const line=el('div','','jobLine');
      const state=labels[j.status]||j.status;
      line.append(el('small',String(j.number).padStart(2,'0')),meta(j.name,j.error||state+(j.status==='running'?' · '+job.percent+'%':'')));
      if(j.status==='failed')line.title=j.error;
      list.append(line);
    }
  }catch(e){if(token===request)note(e.message,true)}
}
$('earlier').onclick=()=>{offset-=50;showQueue(last)};
$('later').onclick=()=>{offset+=50;showQueue(last)};
