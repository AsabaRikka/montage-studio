export const $ = id => document.getElementById(id);
export const state = {
  videos: [], video: null, cards: [], card: null, loading: false,
  demo: {w:1080,h:1920,auto:0,duration:12}
};
export const current = () => state.video || state.demo;
export const height = v => v.custom ?? (v.auto || Math.round(v.h * .105));
export const update = () => document.dispatchEvent(new Event('studio-update'));

let timer;
export function toast(message, error=false){
  clearTimeout(timer);
  $('toast').textContent=message;
  $('toast').classList.toggle('error',error);
  $('toast').hidden=false;
  timer=setTimeout(()=>$('toast').hidden=true,error?6800:2900);
}

export async function api(route, data={}){
  const file=data instanceof File;
  const headers={'X-Studio':'local'};
  if(file) headers['X-Name']=encodeURIComponent(data.name);
  const response=await fetch('/api/'+route,{method:'POST',headers,body:file?data:JSON.stringify(data)});
  if(!response.ok) throw Error((await response.json()).error || '请求未完成');
  if(response.headers.get('Content-Type')==='image/png')return URL.createObjectURL(await response.blob());
  return response.json();
}

export function showImage(img,url){
  if(img.src.startsWith('blob:')) URL.revokeObjectURL(img.src);
  img.src=url;
}

export function icon(code){
  const i=document.createElement('i');
  i.textContent=String.fromCharCode(code);
  return i;
}

export function naming(title,suggestion,action){
  $('namingTitle').textContent=title;
  $('nickname').value=suggestion.slice(0,48);
  $('naming').onsubmit=async e=>{
    e.preventDefault();
    const name=$('nickname').value.trim();
    if(!name) return $('nickname').focus();
    $('nameBox').close();
    await action(name);
  };
  $('dismiss').onclick=()=>$('nameBox').close();
  $('nameBox').showModal();
  $('nickname').select();
}
