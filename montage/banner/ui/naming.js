import {$,api} from './common.js';

let rule=null;
let kind='横幅';
const fields=['game','content','author','stamp'];
const values=()=>Object.fromEntries(fields.map(k=>[k,$(k).value.trim()]));

function today(){
  const d=new Date();
  return [d.getFullYear()%100,d.getMonth()+1,d.getDate()].map(n=>String(n).padStart(2,'0')).join('');
}

function sample({game,content,author,stamp}){
  return (game||'玩法名称')+'-展示-'+(content||'素材内容')+'-'+kind+'1-'+(author||'名字')+'-'+(stamp||today())+'.mp4';
}

function preview(){
  $('rulePreview').textContent=sample(values());
  $('ruleError').hidden=true;
}

function summary(){
  const button=$('rename');
  button.classList.toggle('enabled',!!rule);
  button.querySelector('i').textContent=rule?'\ue73e':'\ue70f';
  button.querySelector('span').textContent=rule?'自动重命名 · 已启用':'自动重命名';
  button.title=rule?sample(rule):'设置'+kind+'成片的文件名和序号';
  button.setAttribute('aria-label',button.querySelector('span').textContent);
  $('ruleSummary').hidden=!rule;
  $('ruleSummary').textContent=rule?sample(rule):'';
  $('ruleSummary').title=$('ruleSummary').textContent;
}

export function exportRule(){
  summary();
  return rule;
}

export function initNaming(label='横幅'){
  kind=label;
  document.body.insertAdjacentHTML('beforeend',`
<dialog id="ruleBox" aria-labelledby="ruleTitle">
  <form id="ruleForm">
    <div class="row"><h2 id="ruleTitle">自动重命名</h2><button type="button" id="ruleClose" class="quiet" aria-label="取消修改"><i>&#xe711;</i></button></div>
    <label for="game">玩法名称</label>
    <input id="game" maxlength="40" required placeholder="例如 僵尸新娘">
    <label for="content">素材内容</label>
    <input id="content" maxlength="40" required placeholder="例如 桥面战机">
    <div class="pair">
      <label>名字<input id="author" maxlength="40" required placeholder="填写名字"></label>
      <label>日期 <small>留空取导出当天</small><input id="stamp" inputmode="numeric" maxlength="6"></label>
    </div>
    <div class="example">
      <small>首条文件名 · 每批按成片顺序从 1 编号</small>
      <output id="rulePreview"></output>
    </div>
    <p id="ruleError" role="alert" hidden></p>
    <div class="row">
      <button type="button" id="ruleOff" class="quiet">恢复默认命名</button>
      <button class="primary" type="submit" id="ruleApply">应用规则</button>
    </div>
  </form>
</dialog>
  `);
  $('ruleTitle').textContent=kind+'自动重命名';
  summary();
  const box=$('ruleBox');
  $('rename').onclick=()=>{
    for(const key of fields)$(key).value=rule?.[key]||'';
    $('stamp').placeholder=today();
    $('ruleOff').disabled=!rule;
    preview();
    box.showModal();
    $('game').focus();
  };
  $('ruleClose').onclick=()=>box.close();
  $('ruleOff').onclick=()=>{
    rule=null;
    summary();
    box.close();
  };
  $('ruleForm').oninput=preview;
  $('ruleForm').onsubmit=async e=>{
    e.preventDefault();
    const draft=values();
    $('ruleApply').disabled=true;
    try{
      // Confirm the local service understands this rule before enabling it.
      await api('filename',draft);
      if(!box.open || fields.some(k=>draft[k]!==$(k).value.trim()))return;
      rule=draft;
      summary();
      box.close();
    }catch(err){
      $('ruleError').textContent=err.message==='未知操作'?'当前服务是旧版本，请用新版启动器重新打开工具。':err.message;
      $('ruleError').hidden=false;
    }finally{
      $('ruleApply').disabled=false;
    }
  };
  window.addEventListener('focus',summary);
}
