import {$,api} from './common.js';

let rule=null;
const fields=['game','content','author','stamp'];
const values=()=>Object.fromEntries(fields.map(k=>[k,$(k).value.trim()]));

function today(){
  const d=new Date();
  return [d.getFullYear()%100,d.getMonth()+1,d.getDate()].map(n=>String(n).padStart(2,'0')).join('');
}

function sample({game,content,author,stamp}){
  return (game||'玩法名称')+'-展示-'+(content||'素材内容')+'-横幅1-'+(author||'名字')+'-'+(stamp||today())+'.mp4';
}

function preview(){
  $('rulePreview').textContent=sample(values());
  $('ruleError').hidden=true;
}

function summary(){
  $('rename').textContent=rule?'自动重命名 · 已启用':'自动重命名';
  $('ruleSummary').hidden=!rule;
  $('ruleSummary').textContent=rule?sample(rule):'';
}

export function exportRule(){
  summary();
  return rule;
}

export function initNaming(){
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
