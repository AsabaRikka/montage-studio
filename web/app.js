'use strict';

const $ = (id) => document.getElementById(id);
const labels = {a: '前贴', b: '主视频', music: '音乐'};
const statusText = {pending:'待处理', running:'导出中', complete:'已完成', failed:'失败', cancelled:'已放弃'};
const videoExt = '.mp4,.mov,.m4v,.mkv,.webm,.avi';
const audioExt = '.mp3,.wav,.m4a,.aac,.flac,.ogg';
const state = {
  role:'a', assets:[], picked:{a:new Set(), b:new Set()}, batch:'', batches:[],
  revision:0, plan:null, uploading:false, planning:false, action:false,
  detailKey:'', jobsKey:'', connectivity:false
};

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function button(label, act, cls='link') {
  const el = node('button', label, cls);
  el.type = 'button';
  el.addEventListener('click', act);
  return el;
}
function notice(message='', error=false) {
  $('notice').textContent = message;
  $('notice').dataset.error = String(error);
  $('notice').hidden = !message;
}
function invalidate() {
  state.revision++;
  state.plan = null;
  $('plan-section').hidden = true;
}
async function api(path, data) {
  const res = await fetch(path, data === undefined ? {} : {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
  });
  const body = await res.json();
  if (!res.ok) throw Error(body.error || '请求失败。');
  return body;
}
function duration(n) {
  const seconds = Math.floor(n);
  return Math.floor(seconds/60) + ':' + String(seconds%60).padStart(2,'0');
}
function assetsFor(role) {
  return state.assets.filter(x => x.role === role);
}
function syncControls() {
  const busy = state.batches.some(b => b.active);
  $('make-plan').disabled = state.planning || state.uploading || !state.connectivity;
  $('export').disabled = state.action || busy || !state.plan || !state.connectivity;
  $('export').title = busy ? '当前有任务在导出，请等待完成或暂停' : '';
  $('import').disabled = state.uploading || !state.connectivity;
  $('selection-summary').textContent = '已选前贴 ' + state.picked.a.size + ' · 主视频 ' + state.picked.b.size;
  $('select-all').hidden = state.role === 'music' || !assetsFor(state.role).length;
  if (!$('select-all').hidden) {
    $('select-all').textContent = assetsFor(state.role).every(x => state.picked[state.role].has(x.id)) ? '取消全选' : '全选';
  }
}
function preview(item, label) {
  const video = $('video'), audio = $('audio');
  for (const p of [video,audio]) {
    p.pause();
    p.removeAttribute('src');
    p.hidden = true;
    p.load();
  }
  $('placeholder').hidden = true;
  const player = item.role === 'music' ? audio : video;
  player.hidden = false;
  player.src = item.url;
  $('media-type').textContent = label;
  $('media-name').textContent = item.name;
  $('media-name').title = item.name;
  $('media-download').hidden = label !== '成片';
  if (label === '成片') $('media-download').href = item.url + '?download=1';
  player.play().catch(() => {});
  document.querySelector('.monitor').scrollIntoView({block:'nearest'});
}
for (const p of [$('video'), $('audio')]) {
  p.addEventListener('error', () => {
    if (!p.hidden && p.getAttribute('src')) notice('浏览器无法播放这个文件。若文件编码不受浏览器支持，仍可尝试混剪导出。', true);
  });
}
function renderLibrary() {
  const role = state.role;
  const assets = assetsFor(role);
  for (const tab of document.querySelectorAll('[data-role]')) {
    tab.setAttribute('aria-pressed', String(tab.dataset.role === role));
    tab.querySelector('span').textContent = assetsFor(tab.dataset.role).length;
  }
  $('import').lastElementChild.textContent = '导入' + labels[role];
  $('asset-empty').querySelector('strong').textContent = '还没有' + labels[role];
  $('asset-empty').hidden = Boolean(assets.length);
  $('files').accept = role === 'music' ? audioExt : videoExt;
  $('assets').replaceChildren(...assets.map(item => {
    const row = node('div', null, 'asset');
    const choice = node('input');
    choice.type = role === 'music' ? 'radio' : 'checkbox';
    choice.name = role === 'music' ? 'music-library' : role + '-asset';
    choice.setAttribute('aria-label', '选择 ' + item.name);
    choice.checked = role === 'music' ? $('settings').elements.music.value === item.id : state.picked[role].has(item.id);
    choice.addEventListener('change', () => {
      if (role === 'music') $('settings').elements.music.value = item.id;
      else if (choice.checked) state.picked[role].add(item.id);
      else state.picked[role].delete(item.id);
      invalidate();
      syncControls();
    });
    const meta = node('div'), name = node('strong',item.name,'asset-title');
    name.title = item.name;
    meta.append(name,node('small',duration(item.duration) + (item.width ? ' · '+item.width+' × '+item.height : '')));
    const actions = node('div',null,'asset-actions');
    const remove = button('移除', async () => {
      remove.disabled = true;
      try {
        await api('/api/remove/' + role + '/' + item.id, {});
        invalidate();
        await refresh(true);
        notice('已移出素材库，现有任务和文件已保留。');
      } catch (error) {notice(error.message,true);}
      finally {remove.disabled = false;}
    });
    remove.setAttribute('aria-label','移除 ' + item.name);
    const play = button('预览',() => preview(item,labels[role]));
    play.setAttribute('aria-label','预览 ' + item.name);
    actions.append(play, remove);
    row.append(choice,meta,actions);
    return row;
  }));
  syncControls();
}
function setAssets(items) {
  const mark = (list) => JSON.stringify(list);
  if (mark(items) === mark(state.assets)) return;
  state.assets = items;
  for (const role of ['a','b']) {
    const ids = new Set(assetsFor(role).map(x => x.id));
    const previous = state.picked[role];
    state.picked[role] = new Set([...previous].filter(v => ids.has(v)));
    if (state.picked[role].size !== previous.size) invalidate();
  }
  const music = $('settings').elements.music;
  const last = music.value;
  music.replaceChildren(new Option('不添加音乐',''), ...assetsFor('music').map(x => new Option(x.name,x.id)));
  if (assetsFor('music').some(x => x.id === last)) music.value = last;
  else if (last) invalidate();
  renderLibrary();
}
for (const tab of document.querySelectorAll('[data-role]')) {
  tab.addEventListener('click', () => {state.role = tab.dataset.role; renderLibrary();});
}
$('select-all').addEventListener('click', () => {
  const items = assetsFor(state.role);
  const selected = state.picked[state.role];
  if (items.every(x => selected.has(x.id))) selected.clear();
  else items.forEach(x => selected.add(x.id));
  invalidate();
  renderLibrary();
});

function upload(file, role) {
  return new Promise((resolve,reject) => {
    const req = new XMLHttpRequest();
    req.open('POST','/api/upload/' + role + '?name=' + encodeURIComponent(file.name));
    req.responseType = 'json';
    req.setRequestHeader('Content-Type','application/octet-stream');
    req.upload.onprogress = e => {
      if (e.lengthComputable && e.loaded < e.total) $('upload-progress').value = e.loaded/e.total*100;
      else $('upload-progress').removeAttribute('value');
    };
    req.onload = () => req.status === 201 ? resolve(req.response) : reject(Error(req.response?.error || '导入失败。'));
    req.onerror = () => reject(Error('本机服务连接中断。'));
    req.onabort = () => reject(Error('导入已中断。'));
    req.send(file);
  });
}
async function importFiles(files) {
  if (!files.length || state.uploading) return;
  const role = state.role;
  state.uploading = true;
  $('upload-state').hidden = false;
  syncControls();
  notice();
  let added = 0, duplicates = 0;
  const errors = [];
  try {
    for (const [index,file] of files.entries()) {
      $('upload-label').textContent = '导入 ' + (index+1) + '/' + files.length + ' · ' + file.name;
      $('upload-progress').value = 0;
      try {
        if (!file.size || file.size > 2*1024**3) throw Error('文件为空或超过 2 GB。');
        const data = await upload(file, role);
        if (data.duplicate) duplicates++;
        else added++;
        if (role !== 'music') state.picked[role].add(data.asset.id);
      } catch (error) {errors.push(file.name + '：' + error.message);}
    }
    if (added || duplicates) invalidate();
    await refresh(true);
    renderLibrary();
    notice('导入 ' + added + ' 条' + (duplicates ? '，跳过重复 ' + duplicates + ' 条' : '') +
           (errors.length ? '\n' + errors.slice(0,5).join('\n') + (errors.length > 5 ? '\n另有 ' + (errors.length-5) + ' 项失败。' : '') : '。'), Boolean(errors.length));
  } catch (error) {notice(error.message,true);}
  finally {
    state.uploading = false;
    $('files').value = '';
    $('upload-state').hidden = true;
    syncControls();
  }
}
$('import').addEventListener('click',() => $('files').click());
$('files').addEventListener('change',e => importFiles([...e.target.files]));
const zone = $('drop-zone');
zone.addEventListener('dragover', e => {if (e.dataTransfer.types.includes('Files')) {e.preventDefault();zone.classList.add('dragging');}});
zone.addEventListener('dragleave',e => {if (!zone.contains(e.relatedTarget)) zone.classList.remove('dragging');});
zone.addEventListener('drop',e => {e.preventDefault();zone.classList.remove('dragging');importFiles([...e.dataTransfer.files]);});
for (const type of ['dragover','drop']) window.addEventListener(type,e => {
  if (e.dataTransfer?.types.includes('Files')) e.preventDefault();
});

const settings = $('settings');
settings.addEventListener('input',e => {invalidate(); if(e.target.name === 'music' && state.role === 'music') renderLibrary();});
settings.addEventListener('submit',async (event) => {
  event.preventDefault();
  if (state.planning || state.uploading) return;
  invalidate();
  const revision = state.revision;
  const data = Object.fromEntries(new FormData(settings));
  data.count = Number(data.count);
  data.volume = Number(data.volume || 30);
  data.a = [...state.picked.a];
  data.b = [...state.picked.b];
  if (!data.a.length || !data.b.length) {
    notice('请先在素材库勾选至少一条前贴和一条主视频。', true);
    return;
  }
  state.planning = true;
  syncControls();
  notice();
  try {
    const result = await api('/api/plan',data);
    if (revision !== state.revision) return;
    state.plan = result;
    $('plan-summary').textContent = '计划 ' + result.pairs.length + ' 条 · 可用 ' + result.capacity + ' 组 · 已排除 ' + result.excluded + ' 组';
    $('pairs').replaceChildren(...result.pairs.map((p,i) => record(i+1,p.a,p.b)));
    $('plan-section').hidden = false;
    $('plan-section').scrollIntoView({block:'nearest'});
  } catch (error) {notice(error.message,true);}
  finally {state.planning = false; syncControls();}
});
$('export').addEventListener('click',async () => {
  if (!state.plan || state.action) return;
  state.action = true;
  syncControls();
  try {
    const batch = await api('/api/export',{token:state.plan.token});
    invalidate();
    state.batch = batch.id;
    notice('已开始导出。');
    await refresh(true);
    $('jobs').scrollIntoView({block:'start'});
  } catch (error) {notice(error.message,true);}
  finally {state.action = false; syncControls();}
});
function record(number,a,b,job) {
  const row = node('li',null,'record');
  const content = node('div');
  content.append(node('strong',a+' → '+b));
  if (job?.error) content.append(node('p',job.error));
  row.append(node('small',String(number).padStart(2,'0')),content);
  if (job) {
    const actions = node('div',null,'record-actions');
    actions.append(node('span',statusText[job.status] || job.status,'tag'));
    if (job.url) {
      const download = node('a','下载');
      download.href = job.url+'?download=1';
      download.download = job.name;
      actions.append(button('预览',() => preview(job,'成片')), download);
    }
    row.append(actions);
  }
  return row;
}
function renderDetail(b) {
  const counts = b.counts;
  const total = b.jobs.length;
  const done = counts.complete || 0;
  const pending = (counts.pending || 0) + (counts.running || 0);
  const failed = counts.failed || 0;
  $('batch-status').textContent = b.active ? (b.stopping ? '正在暂停' : '正在导出') :
    (failed ? '待重试' : pending ? '待继续' : counts.cancelled ? '已结束 · 含放弃项' : '导出完成');
  $('batch-count').textContent = done + ' / ' + total + ' 已完成' + (failed ? ' · ' + failed + ' 失败' : '');
  $('batch-bar').max = Math.max(1,total);
  $('batch-bar').value = done + (b.active ? Math.min(99,b.activity.percent || 0)/100 : 0);
  $('batch-message').textContent = b.activity.error || (b.active ? (b.activity.message || '正在准备素材…') : '');
  for (const [id,show] of [['pause',b.active],['resume',!b.active && (pending || failed)],['abandon',!b.active && (pending || failed)]]) {
    $(id).hidden = !show;
    $(id).disabled = state.action || (id === 'pause' ? b.stopping : state.batches.some(x=>x.active));
  }
  const key = b.id + JSON.stringify(b.jobs);
  if (key !== state.jobsKey) {
    state.jobsKey = key;
    $('job-list').replaceChildren(...b.jobs.map(j => record(j.number,j.a,j.b,j)));
  }
}
let refreshVersion = 0;
async function refresh(force=false) {
  const version = ++refreshVersion;
  try {
    const payload = await api('/api/state');
    if (version !== refreshVersion) return;
    state.connectivity = true;
    setAssets(payload.assets);
    state.batches = payload.batches;
    const bs = payload.batches;
    if (!bs.some(x=>x.id===state.batch)) state.batch = bs.find(x=>x.active)?.id || bs[0]?.id || '';
    const key = JSON.stringify(bs);
    if (key !== state.detailKey) {
      $('batches').replaceChildren(...bs.map(b => new Option(b.game+' · '+ new Date(b.created*1000).toLocaleString()+' · '+b.complete+'/'+b.total,b.id)));
      state.detailKey = key;
    }
    $('batches').value = state.batch;
    $('job-workspace').hidden = !state.batch;
    $('jobs-empty').hidden = Boolean(state.batch);
    syncControls();
    if (state.batch) {
      const batch = await api('/api/batches/'+state.batch);
      if (version === refreshVersion && batch.id === state.batch) renderDetail(batch);
    }
  } catch (error) {
    if (version === refreshVersion) {
      if (state.connectivity || force) notice('无法刷新工作台：'+error.message,true);
      state.connectivity = false;
      syncControls();
    }
    if (force) throw error;
  }
}
$('batches').addEventListener('change',e => {state.batch = e.target.value; refresh();});
$('refresh').addEventListener('click',()=>refresh(true).catch(()=>{}));
for (const action of ['pause','resume','abandon']) {
  $(action).addEventListener('click',async () => {
    if (!state.batch || state.action) return;
    if (action === 'abandon' && !window.confirm('放弃这个批次中所有未完成项并释放配对？已完成的成片会保留。')) return;
    state.action = true;
    for (const id of ['pause','resume','abandon']) $(id).disabled = true;
    syncControls();
    try {
      await api('/api/batches/'+state.batch+'/'+action,{});
      if (action === 'abandon') invalidate();
      notice({pause:'正在暂停导出。',resume:'正在继续导出。',abandon:'已放弃未完成项，完成的成片已保留。'}[action]);
    } catch (error) {notice(error.message,true);}
    finally {state.action = false; await refresh();}
  });
}
renderLibrary();
refresh(true).catch(()=>{});
async function poll() {
  if (!state.uploading && !state.action) await refresh();
  setTimeout(poll,1800);
}
setTimeout(poll,1800);
