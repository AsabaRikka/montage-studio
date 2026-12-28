import {$} from './common.js';

export function initCanvas(mode){
  const batch=mode==='batch',mix=mode==='mix';
  const host=$('canvasOptions');
  host.innerHTML=`<label>画面比例<select id="aspect">
    ${mix?'':'<option value="source">跟随原片</option>'}
    <option value="9:16">9 : 16 竖屏</option><option value="16:9">16 : 9 横屏</option>
    <option value="1:1">1 : 1 方形</option><option value="3:4">3 : 4</option>
    <option value="4:3">4 : 3</option><option value="4:5">4 : 5</option>
    <option value="custom">自定义</option></select></label>
    <label>分辨率<select id="pixels"></select></label>
    <div id="exact"><input type="number" id="width" aria-label="输出宽度" min="64" max="4096" step="2" value="1080">
    × <input type="number" id="height" aria-label="输出高度" min="64" max="4096" step="2" value="1920">
    <button type="button" id="swap" title="交换宽高">⇄</button></div>
    <label id="fitRow">画面适配<select id="fit"><option value="pad">完整显示</option>
    <option value="${batch?'fill':'crop'}">裁切铺满</option>
    ${batch?'<option value="blur">虚化背景</option><option value="stretch">拉伸</option><option value="reflect">倒影</option>':''}
    </select></label>`;
  if(mode==='banner'){
    const warning=document.createElement('small');
    warning.textContent='裁切会同时裁掉横幅边缘。保留完整标题请选择完整显示。';
    warning.hidden=true;host.append(warning);
    host.onchange=()=>warning.hidden=$('fit').value!=='crop'||$('aspect').value==='source';
  }
  const aspect=$('aspect'),pixels=$('pixels');
  // The banner page already owns a height slider.
  const w=host.querySelector('#width'),h=host.querySelector('#height');
  if(mode==='banner'){w.id='outW';h.id='outH'}
  const update=()=>{
    const source=aspect.value==='source',custom=aspect.value==='custom';
    $('exact').hidden=!custom;
    pixels.parentElement.hidden=custom;
    $('fitRow').hidden=source;
    if(!source&&!custom)[w.value,h.value]=pixels.value.split('x');
  };
  const change=()=>{
    const source=aspect.value==='source';
    pixels.replaceChildren();
    pixels.disabled=source;
    if(source)pixels.add(new Option('原始尺寸','source'));
    else if(aspect.value!=='custom'){
      const [a,b]=aspect.value.split(':').map(Number);
      for(const base of [540,720,1080,1440,2160]){
        const width=Math.round(base*a/Math.min(a,b)/2)*2,height=Math.round(base*b/Math.min(a,b)/2)*2;
        pixels.add(new Option(width+' × '+height,width+'x'+height,false,base===(mix?720:1080)));
      }
    }
    update();
  };
  aspect.onchange=change;pixels.onchange=update;
  $('swap').onclick=()=>{[w.value,h.value]=[h.value,w.value]};
  change();
}
export function canvas(){
  const form=$('canvasOptions');
  if($('aspect').value==='source')return null;
  const [w,h]=form.querySelectorAll('input');
  const width=+w.value,height=+h.value;
  if([width,height].some(x=>x<64||x>4096||x%2))throw Error('宽高需为 64–4096 之间的偶数');
  return {width,height,fit:$('fit').value};
}
