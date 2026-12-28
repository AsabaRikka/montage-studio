export const $ = id => document.getElementById(id);
export const el = (tag, text='', cls='') => {
  const node=document.createElement(tag);
  node.textContent=text;
  node.className=cls;
  return node;
};
export const btn=(text, onClick, cls='')=>{
  const b=el('button',text,cls);
  b.onclick=onClick;
  return b;
};
export const state={items:[], selected:{a:new Set(),b:new Set()}, busy:false, web:false};
export async function api(route, data={}){
  const file=data instanceof File;
  const headers={'X-Studio':'local'};
  if(file)headers['X-Name']=encodeURIComponent(data.name);
  const response=await fetch('/mix/'+route,{method:'POST',headers,body:file?data:JSON.stringify(data)});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'本机服务请求失败');
  return result;
}
let timeout;
export function note(text, error=false){
  const toast=$('toast');
  clearTimeout(timeout);
  toast.textContent=text;
  toast.hidden=false;
  toast.classList.toggle('warn',error);
  timeout=setTimeout(()=>toast.hidden=true,error?6800:3300);
}
export function preview(file,name){
  const modal=$('preview'),video=modal.querySelector('video');
  modal.querySelector('strong').textContent=name;
  video.src='/play/'+file;
  video.onerror=()=>{
    modal.close();
    note('无法预览，请检查视频路径或编码。',true);
  };
  modal.onclose=()=>{video.onerror=null;video.pause();video.removeAttribute('src');video.load()};
  modal.showModal();
  video.play().catch(()=>{});
}
export function meta(name, detail){
  const box=el('div','','meta');
  box.title=name;
  box.append(el('strong',name),el('small',detail));
  return box;
}
window.addEventListener('unhandledrejection',e=>{
  note(e.reason?.message==='Failed to fetch'?'本机服务连接中断，请重新打开混剪工坊。':e.reason?.message||String(e.reason),true);
});
