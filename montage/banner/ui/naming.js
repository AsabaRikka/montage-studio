import {$,api} from './common.js';

let rule=null,kind,cache={},selected='',draft;
const six=()=>({fields:['游戏名称','分类','素材类型','解说标题','素材来源','姓名与日期'].map((label,i)=>
  ({label,value:['守桥','C','福利解说','教你获得上百抽','原录屏','名字{日期}'][i]})),separator:'-',stamp:''});
function legacy(){
  const fields=['玩法名称','形式','素材内容','编号','名字','日期'].map((label,i)=>
    ({label,value:['','展示','',kind+'{序号}','','{日期}'][i]}));
  return {fields,separator:'-',stamp:''};
}
const today=()=>{const d=new Date();return [d.getFullYear()%100,d.getMonth()+1,d.getDate()].map(n=>String(n).padStart(2,'0')).join('')};
const sample=r=>r.fields.map(f=>f.value.trim()||f.label).join(r.separator)
  .replaceAll('{日期}',r.stamp||today()).replaceAll('{序号}','1')+'.mp4';
function summary(){
  const button=$('rename');
  button.classList.toggle('enabled',!!rule);
  button.querySelector('i').textContent=rule?'\ue73e':'\ue70f';
  button.querySelector('span').textContent=rule?'自动重命名 · 已启用':'自动重命名';
  button.title=rule?sample(rule):'设置'+kind+'成片的文件名';
  button.setAttribute('aria-label',button.querySelector('span').textContent);
  $('ruleSummary').hidden=!rule;
  $('ruleSummary').textContent=rule?sample(rule):'';
  $('ruleSummary').title=$('ruleSummary').textContent;
}
export function exportRule(){summary();return rule}
function error(msg){
  $('ruleError').textContent=msg;
  $('ruleError').hidden=!msg;
}
function preview(){
  draft.stamp=$('stamp').value.trim();
  draft.separator=$('separator').value;
  $('rulePreview').textContent=sample(draft);
  error('');
  $('addField').disabled=draft.fields.length>=16;
}
function action(text,label,fn,disabled=false){
  const b=document.createElement('button');
  Object.assign(b,{type:'button',textContent:text,title:label,disabled,onclick:fn});
  b.setAttribute('aria-label',label);return b;
}
function rows(){
  const wrap=$('nameFields');
  wrap.replaceChildren();
  draft.fields.forEach((f,i)=>{
    const row=document.createElement('div');
    const label=document.createElement('input'),value=document.createElement('input');
    Object.assign(label,{value:f.label,maxLength:24,placeholder:'字段名',required:true});
    Object.assign(value,{value:f.value,maxLength:80,placeholder:'输入内容',required:true});
    label.setAttribute('aria-label','字段名 '+(i+1));
    value.setAttribute('aria-label','字段值 '+(i+1));
    value.id=({0:'game',2:'content',4:'author'})[i]||'fieldValue'+i;
    label.oninput=()=>f.label=label.value;
    value.oninput=()=>f.value=value.value;
    value.onfocus=()=>{selected=value};
    function move(to){
      draft.fields.splice(i,1);
      if(to!==null)draft.fields.splice(to,0,f);
      rows();
    }
    row.append(label,value,action('↑','上移',()=>move(i-1),i===0),
      action('↓','下移',()=>move(i+1),i===draft.fields.length-1),
      action('×','移除字段',()=>move(null),draft.fields.length===1));
    wrap.append(row);
  });
  selected=wrap.lastChild.children[1];preview();
}
function applyDraft(data,name=''){
  draft=structuredClone(data);
  $('stamp').value=draft.stamp;
  $('separator').value=draft.separator;
  $('templateName').value=name;
  rows();
}
function list(name=''){
  const picker=$('templateList');
  picker.replaceChildren(new Option('选择已存模板',''));
  for(const k of Object.keys(cache))picker.add(new Option(k,k));
  picker.value=name;
  $('deleteTemplate').disabled=!name;
}
async function save(remove=false){
  const name=remove?$('templateList').value:$('templateName').value.trim();
  if(!name)return error('请先填写模板名称');
  const replace=Object.hasOwn(cache,name);
  if((remove||replace)&&!confirm((remove?'删除':'更新')+'模板「'+name+'」？'))return;
  try{
    cache=await api('templates',{op:remove?'delete':'save',name,rule:draft,replace});
    list(remove?'':name);
    if(remove)$('templateName').value='';
    error('');$('saved').textContent=remove?'模板已删除':'已保存到本机';
  }catch(e){error(e.message)}
}
export function initNaming(label='横幅'){
  kind=label;
  document.body.insertAdjacentHTML('beforeend',`
<dialog id="ruleBox" aria-labelledby="ruleTitle"><form id="ruleForm">
  <div class="nameBar"><h2 id="ruleTitle"></h2><button type="button" id="ruleClose" aria-label="取消修改">×</button></div>
  <div class="nameBar"><select id="templateList" aria-label="已存模板"></select>
    <button type="button" id="deleteTemplate">删除</button><button type="button" id="six">默认六字段</button>
    <button type="button" id="legacy">旧版规则</button></div>
  <div class="fieldTitle"><small>字段名称</small><small>文件名内容</small><small>排序 / 移除</small></div>
  <div id="nameFields"></div>
  <div class="nameBar"><button type="button" id="addField">＋ 新增字段</button>
    <button type="button" id="insertDate">插入日期</button><button type="button" id="insertNo">插入序号</button></div>
  <div class="nameBar"><label>分隔符<input id="separator" maxlength="5"></label>
    <label>日期<input id="stamp" inputmode="numeric" maxlength="6"></label><small>留空取导出当天</small></div>
  <div class="example"><small>首条预览 · 未插入序号时从第二条追加 _2、_3</small><output id="rulePreview"></output></div>
  <div class="nameBar"><input id="templateName" placeholder="模板名称" maxlength="40">
    <button type="button" id="saveTemplate">保存模板</button><small id="saved" role="status"></small></div>
  <p id="ruleError" role="alert" hidden></p>
  <div class="nameBar"><button type="button" id="ruleOff" class="quiet">恢复默认命名</button>
    <button class="primary" type="submit" id="ruleApply">应用规则</button></div>
</form></dialog>`);
  $('ruleTitle').textContent=kind+'自动重命名';
  const box=$('ruleBox');
  $('rename').onclick=async()=>{
    $('stamp').placeholder=today();$('ruleOff').disabled=!rule;
    $('saved').textContent='';list();applyDraft(rule||six());box.showModal();
    $('game').focus();$('game').select();
    try{cache=await api('templates');list()}catch(e){error(e.message)}
  };
  $('templateList').onchange=e=>{
    const name=e.target.value;
    $('deleteTemplate').disabled=!name;
    if(name)applyDraft(cache[name],name);
  };
  $('six').onclick=()=>{list();applyDraft(six())};
  $('legacy').onclick=()=>{list();applyDraft(legacy())};
  $('saveTemplate').onclick=()=>save();
  $('deleteTemplate').onclick=()=>save(true);
  $('addField').onclick=()=>{draft.fields.push({label:'新字段',value:''});rows();selected.focus()};
  function insert(token){
    selected.setRangeText(token,selected.selectionStart,selected.selectionEnd,'end');
    selected.dispatchEvent(new Event('input',{bubbles:true}));selected.focus();
  }
  $('insertDate').onclick=()=>insert('{日期}');
  $('insertNo').onclick=()=>insert('{序号}');
  $('ruleClose').onclick=()=>box.close();
  $('ruleOff').onclick=()=>{rule=null;summary();box.close()};
  $('ruleForm').oninput=()=>{$('saved').textContent='';preview()};
  $('ruleForm').onsubmit=async e=>{
    e.preventDefault();preview();
    const next=structuredClone(draft);$('ruleApply').disabled=true;
    try{
      await api('filename',next);
      if(!box.open||JSON.stringify(next)!==JSON.stringify(draft))return;
      rule=next;summary();box.close();
    }catch(err){error(err.message)}
    finally{$('ruleApply').disabled=false}
  };
  summary();window.addEventListener('focus',summary);
}
