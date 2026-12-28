import {api} from './common.js';

const pending=new Map();
let loading=false;

async function loadVisible(){
  if(loading)return;
  loading=true;
  try{
    while(pending.size){
      const batch=[...pending.entries()].slice(0,8);
      for(const [img] of batch)pending.delete(img);
      const keys=batch.map(([,key])=>key);
      let result;
      try{result=await api('covers',{keys})}
      catch{result={}}
      for(const [img,key] of batch){
        if(!img.isConnected)continue;
        if(result[key]){
          img.src='data:image/jpeg;base64,'+result[key];
          img.parentElement.title='下载并预览';
        }else{
          img.parentElement.title='暂无云端封面，点击下载并预览';
          img.remove();
        }
      }
    }
  }finally{
    loading=false;
  }
}

const observer=new IntersectionObserver(entries=>{
  for(const {target,isIntersecting} of entries){
    if(!target.isConnected||!isIntersecting)pending.delete(target);
    else if(!target.hasAttribute('src'))pending.set(target,target.dataset.key);
  }
  loadVisible();
},{root:document.querySelector('#a .list'),rootMargin:'100px 0px'});

export function observeCover(image,key){
  image.dataset.key=key;
  observer.observe(image);
}

export function resetCovers(){
  observer.disconnect();
  pending.clear();
}
