export function bindLibrary({
  $, s, val, el, api, notice, info, action, inRole, picked, keys, controls, invalidate, capacity, refresh
}) {
  const titles={a:'添加你的 AI 前贴',b:'添加你的主视频',music:'添加你的背景音乐'};
  const extensions={a:'.mp4,.mov,.m4v,.mkv,.webm,.avi',music:'.mp3,.wav,.m4a,.aac,.flac,.ogg'};
  extensions.b=extensions.a;
  function preview(item,output=false) {
    if(!item.url) return;
    const player=$(item.role==='music'?'audio':'video');
    for(const n of [$('video'),$('audio')]) {n.pause();n.hidden=n!==player;n.removeAttribute('src');n.load();}
    $('media-name').textContent=item.name;
    $('media-download').hidden=!output;
    if(output) $('media-download').href=item.url+'?download=1';
    $('player-error').hidden=true;
    $('player-dialog').showModal();player.src=item.url;player.play().catch(()=>{});
  }
  for(const p of [$('video'),$('audio')]) p.onerror=()=>{
    if(!p.hidden&&p.getAttribute('src')) $('player-error').hidden=false;
  };
  $('player-dialog').addEventListener('close',()=>{
    for(const p of [$('video'),$('audio')]) {p.pause();p.removeAttribute('src');p.load();}
  });
  function markLibrary() {
    if(s.role!=='cloud') {
      const items=new Map(inRole(s.role).map(x=>[x.id,x]));
      for(const card of $('assets').children) {
        const item=items.get(card.dataset.id), on=s.selected[s.role].has(card.dataset.id);
        card.querySelector('input').checked=on;
        card.querySelector('.selection-label').textContent=on?'已选择':'选择素材';
        const seconds=Math.floor(item.duration);
        card.querySelector('small').textContent=Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0')+
          (item.width?' · '+item.width+' × '+item.height:'')+
          (item.role==='a'&&s.fixed.has(item.id)?' · 指定 '+s.fixed.get(item.id)+' 次':'');
      }
      $('selection-summary').textContent=items.size+' 条素材 · 已选 '+picked(s.role).length+' 条';
    }
    controls();
  }
  function renderLibrary() {
    const role=s.role;
    $('local-materials').hidden=role==='cloud';$('cloud-materials').hidden=role!=='cloud';
    for(const tab of document.querySelectorAll('[data-role]')) {
      tab.setAttribute('aria-pressed',String(tab.dataset.role===role));
      if(tab.firstElementChild) tab.firstElementChild.textContent=inRole(tab.dataset.role).length;
    }
    if(role==='cloud') {controls();return;}
    const list=inRole(role);
    $('intro-actions').hidden=role!=='a';$('files').accept=extensions[role];
    $('asset-empty').querySelector('strong').textContent=titles[role];
    $('asset-empty').querySelector('.icon').className='icon '+(role==='music'?'music':'video');
    $('asset-empty').hidden=!!list.length;
    $('assets').replaceChildren(...list.map((item,index)=>{
      const card=el('div',null,'asset'), label=el('label',null,'check'), check=el('input'), thumb=el('div',null,'thumb');
      card.dataset.id=item.id;card.title=item.name;check.type='checkbox';check.setAttribute('aria-label','选择 '+item.name);
      label.append(check,el('span',null,'selection-label'));
      thumb.append(el('span',null,'icon '+(role==='music'?'music':'video')));
      if(item.thumb) {
        const image=el('img');image.alt='';image.loading='lazy';image.src=item.thumb;image.onerror=()=>image.remove();thumb.append(image);
      }
      const select=event=>{
        const ids=s.selected[role];
        if(event.shiftKey&&s.anchor!==null)
          list.slice(Math.min(index,s.anchor),Math.max(index,s.anchor)+1).forEach(x=>ids.add(x.id));
        else if(ids.has(item.id)) ids.delete(item.id);else ids.add(item.id);
        s.anchor=index;invalidate();markLibrary();capacity();
      };
      check.onclick=select;
      card.onclick=e=>{if(!e.target.closest('label')&&e.detail<2){check.focus();select(e);}};
      card.ondblclick=()=>preview(item);
      card.append(label,thumb,el('strong',item.name),el('small'));
      return card;
    }));
    markLibrary();
  }
  function setAssets(assets) {
    if(JSON.stringify(assets)===JSON.stringify(s.assets)) return;
    s.assets=assets;let changed=false;
    for(const role of ['a','b','music']) {
      const ids=new Set(inRole(role).map(x=>x.id));
      for(const id of s.selected[role]) if(!ids.has(id)) {s.selected[role].delete(id);changed=true;}
    }
    for(const [key] of s.fixed) if(!inRole('a').some(x=>x.id===key)) s.fixed.delete(key);
    for(const name of ['music','b_music']) {
      const select=val(name),last=select.value;
      select.replaceChildren(new Option('不添加音乐',''),...inRole('music').map(x=>new Option(x.name,x.id)));
      if(inRole('music').some(x=>x.id===last)) select.value=last;else if(last) changed=true;
    }
    if(changed) invalidate();
    s.anchor=null;renderLibrary();capacity();
  }
  for(const btn of document.querySelectorAll('[data-role]')) btn.onclick=()=>{s.role=btn.dataset.role;s.anchor=null;renderLibrary();};
  for(const [id,all] of [['select-all',true],['clear-selection',false]]) $(id).onclick=()=>{
    s.selected[s.role]=new Set(all?inRole(s.role).map(x=>x.id):[]);invalidate();markLibrary();capacity();
  };
  $('play-selected').onclick=()=>{const items=picked(s.role);if(items.length===1) preview(items[0]);};
  $('remove-selected').onclick=()=>action(async()=>{
    const role=s.role,items=picked(role);
    for(const item of items) await api('/api/remove/'+role+'/'+item.id,{});
    invalidate();await refresh(true);notice('已移除 '+items.length+' 条素材。');
  });
  $('intro-count').onclick=()=>info('设置选中前贴 / 指定使用次数','将同一个次数应用到选中的前贴，用于高级组合计划。',true);
  for(const id of ['apply-fixed','clear-fixed']) $(id).onclick=()=>{
    if(id==='apply-fixed'&&!$('fixed-count').reportValidity()) return;
    for(const key of keys('a')) {
      if(id==='apply-fixed') s.fixed.set(key,Number($('fixed-count').value));else s.fixed.delete(key);
    }
    $('info-dialog').close();invalidate();markLibrary();
  };
  function upload(file,role) {
    return new Promise((resolve,reject)=>{
      const xhr=new XMLHttpRequest();xhr.open('POST','/api/upload/'+role+'?name='+encodeURIComponent(file.name));
      xhr.responseType='json';xhr.setRequestHeader('Content-Type','application/octet-stream');
      xhr.upload.onprogress=e=>{
        if(e.lengthComputable&&e.loaded<e.total) $('upload-progress').value=e.loaded/e.total*100;
        else $('upload-progress').removeAttribute('value');
      };
      xhr.onload=()=>xhr.status===201?resolve(xhr.response):reject(Error(xhr.response?.error||'导入失败。'));
      xhr.onerror=xhr.onabort=()=>reject(Error('本机导入中断。'));xhr.send(file);
    });
  }
  async function importFiles(files,folder=false) {
    const role=s.role;
    if(role==='cloud'||s.uploading||!s.online) return;
    if(folder) files=files.filter(f=>extensions[role].split(',').some(ext=>f.name.toLowerCase().endsWith(ext))&&
      ($('recursive').checked||f.webkitRelativePath.split('/').length<=2));
    if(!files.length){if(folder) notice('所选文件夹中没有可导入的素材。',true);return;}
    s.uploading=true;$('upload-state').hidden=false;notice();controls();
    let added=0,duplicates=0;const errors=[];
    try {
      for(const [index,file] of files.entries()) {
        $('upload-label').textContent='正在导入 '+(index+1)+' / '+files.length+' · '+file.name;$('upload-progress').value=0;
        try {
          if(!file.size||file.size>2*1024**3) throw Error('文件为空或超过 2 GB。');
          const data=await upload(file,role);s.selected[role].add(data.asset.id);
          if(data.duplicate) duplicates++;else added++;
        } catch(error) {errors.push(file.name+'：'+error.message);}
      }
      if(added||duplicates) invalidate();
      await refresh(true);markLibrary();capacity();
      notice('导入 '+added+' 条'+(duplicates?'，跳过重复 '+duplicates+' 条':'')+
        (errors.length?'；失败 '+errors.length+' 条\n'+errors.slice(0,5).join('\n'):'。'),!!errors.length);
    } catch(error) {notice(error.message,true);}
    finally {s.uploading=false;$('files').value='';$('folder-files').value='';$('upload-state').hidden=true;controls();}
  }
  for(const [btn,id] of [['import','files'],['import-folder','folder-files']]) {
    $(btn).onclick=()=>$(id).click();
    $(id).onchange=e=>importFiles([...e.target.files],id==='folder-files');
  }
  window.addEventListener('dragover',e=>{
    if(e.dataTransfer.types.includes('Files')) {
      e.preventDefault();if(s.page==='materials'&&s.role!=='cloud') $('drop-zone').classList.add('dragging');
    }
  });
  window.addEventListener('dragleave',e=>{if(!e.relatedTarget) $('drop-zone').classList.remove('dragging');});
  window.addEventListener('drop',e=>{
    if(!e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();$('drop-zone').classList.remove('dragging');if(s.page==='materials') importFiles([...e.dataTransfer.files]);
  });

  return {preview, renderLibrary, markLibrary, setAssets};
}
