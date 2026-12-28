import {$,el,btn} from '../common.js';
import {number as n,check as c,select as s,file,group as g,wide,changed} from './forms.js';

const range=(k,t,v=0,a=0,b=86400,step=.01)=>n(k,t,v,a,b,step,true);
const time=k=>[n(k+'Start','开始秒'),n(k+'End','结束秒'),el('p','结束填 0 表示持续到片尾')];
function layer(k,title,pos,content){
  const placement={tr:'右上',tl:'左上',br:'右下',bl:'左下',center:'居中',top:'顶部',bottom:'底部',random:'随机'};
  return g(title,'位置与时间',content,
    s(k+'Pos','位置',placement,pos),s(k+'Move','运动',{still:'固定',scroll:'滚动',bounce:'对角移动'}),
    n(k+'X','横偏移 px',6),n(k+'Y','纵偏移 px',6),
    n(k+'Alpha','不透明度',1,0,1,.05),...(content.tagName==='TEXTAREA'?[]:[n(k+'Width','宽度 %',24,1,100)]),...time(k));
}
function caption(k,name,title,pos){
  const t=el('textarea');t.dataset.key=name;t.id=name;t.maxLength=200;t.placeholder='输入文字，支持换行';
  return layer(k,title,pos,t);
}
function region(k,x,y,draw){
  return [wide(btn('在原片上框选区域',()=>draw(k),'tinted')),n(k+'x','左边 %',x),n(k+'y','上边 %',y),
    n(k+'w','宽度 %',20,1,99),n(k+'h','高度 %',10,1,99),...time(k)];
}
export function setup(draw,anchors){
  const list=$('groups');
  const strip=el('input');strip.id=strip.dataset.key='strip';strip.placeholder='移除文件名中的指定文字';strip.maxLength=100;
  list.replaceChildren(
    g('去头尾','截取片段',
      range('head','跳过开头 / 秒'),range('tail','去掉结尾 / 秒'),n('length','截取秒数'),el('p','截取填 0 保留剩余全部'),
      ),g('变速','分段 · 重组',range('speed','播放倍速',1,.25,4),c('pitch','随变速改变音调'),n('segment','分段秒数'),
      c('shuffle','随机重排分段'),el('p','分段填 0 为整条变速。设置段长后，可让各段在不同倍速间随机变化。')),
    g('裁剪','边距与框选',
      s('unit','边距',{percent:'百分比',pixel:'像素'}),s('cropMode','裁剪',{manual:'手动',all:'四边',tl:'左上',tr:'右上',bl:'左下',br:'右下',random:'随机角'}),
      n('left','左'),n('right','右'),n('top','上'),n('bottom','下'),range('inset','非手动裁剪 %',0,0,40),
      wide(btn('框选要保留的画面',()=>draw('crop'),'tinted')),
      n('mirror','倒影亮度',.5,0,1)),
    g('去水印','框选两处 · 分时处理',c('delogo','启用去水印'),s('removal','方式',{repair:'区域修补',blur:'模糊',block:'遮挡'}),
      wide(s('anchor','位置预设',{manual:'手动框选',...Object.fromEntries(anchors.map(v=>[v,v]))})),
      el('p','预设是近似位置，手动坐标按原片百分比计算。修补可能有痕迹，请先预览。'),...region('d',75,4,draw),
      g('第二处区域','可选',c('second','启用第二处'),...region('s',5,85,draw))),
    g('加水印','图片 · 透明度',layer('logo','主水印','tr',file('logo','选择图片',true)),
      c('randomLogo','随机选主水印',true),layer('extra','子水印','bl',file('extra','选择图片')),
      ),g('画中画','视频 · 背景',layer('pip','视频画中画','br',file('pip','选择视频')),
      g('背景画中画','背景图片与主片位置',file('back','选择背景图'),n('foreground','主片 %',85,10,100),
        n('backBlur','背景虚化',0,0,60),n('moveX','左右偏移',0,-100,100),n('moveY','上下偏移',0,-100,100))),
    g('加头尾','多文件随机选用',file('intro','片头视频',true),file('outro','片尾视频',true),
      file('frame','透明边框'),n('frameX','左右边距',0),n('frameY','上下边距',0),n('frameAlpha','不透明度',1,0,1,.05)),
    g('文本','三层文字 · SRT 烧录',n('font','字号 %',6,1,30),s('color','文字色',{white:'白',yellow:'黄',red:'红',lime:'绿',black:'黑'}),
      caption('caption','text','文字 1','top'),caption('title2','line2','文字 2','center'),caption('title3','line3','文字 3','bottom'),
      file('srt','导入 SRT',true),c('match','按同名匹配'),n('subsize','字幕字号',54,12,200),
      s('subpos','位置',{bottom:'底部',top:'顶部',center:'居中'}),s('subcolor','颜色',{FFFFFF:'白',FFFF00:'黄','00FF00':'绿'}),
      n('margin','边距',70),n('outline','描边',2),el('p','按同名匹配且未导入字幕时，查找本机选片旁的同名 SRT。也可先用快捷工具离线识别语音。')),
    g('背景音','原声 · 配乐 · 淡入淡出',n('sound','原声 %',100,0,200),n('music','配乐 %',25,0,200),
      file('bg','选择背景音',true),c('once','仅播放一次'),c('fadeBoth','原声也淡入淡出'),n('delay','延迟秒数'),n('fade','淡入淡出秒数'),
      el('p','默认循环播放，多选时每份随机使用一条。原声设为 0 可静音。')),
    g('画面调整','色彩 · 锐化 · 降噪',wide(s('effect','风格',{none:'原色',gray:'黑白',warm:'暖色',cold:'冷色',negative:'负片'})),
      range('brightness','亮度',0,-1,1),range('contrast','对比度',1,0,3),range('saturation','饱和度',1,0,3),
      range('sharp','锐化',0,0,2),range('noise','降噪',0,0,20),
      g('更多效果','滤镜 · 网格 · 开幕动画',c('cartoon','卡通'),c('emboss','浮雕'),c('mask','反向暗角'),
        c('smart','智能模糊'),c('glow','光晕'),c('mesh','网格'),
        n('cellW','格宽',90,5,4096,1),n('cellH','格高',90,5,4096,1),n('line','线宽',1,1,50,1),
        n('border','边框 px',0,0,500,1),n('opacity','不透明度',.5,0,1),s('edgeColor','线色',{white:'白',black:'黑',yellow:'黄',red:'红'}),
        n('mosaic','马赛克 px',0,0,256,1),n('wait','延迟秒数'),n('hold','持续秒数'),n('gap','间隔秒数'),
        s('opening','开幕',{none:'关闭',horizontal:'左右',vertical:'上下'}),n('openTime','开幕秒数',1,.1,60),
        n('fadeIn','渐入秒数'),n('fadeOut','渐出秒数'))),
    g('宫格分屏','多宫格 · 虚化',
      n('panels','宫格数',1,1,9,1),s('axis','方向',{auto:'自动',horizontal:'左右',vertical:'上下'}),
      c('soft','两端虚化'),c('grid','4 或 9 格用方阵',true),
    ),g('旋转翻转','角度与边缘',s('turn','旋转',{none:'无',left:'左转 90°',right:'右转 90°',h:'水平翻转',v:'垂直翻转'}),
      s('edges','边缘',{cut:'去黑边',keep:'原尺寸',full:'完全显示'}),range('angle','微旋转 °',0,-45,45),
    ),g('动态缩放','幅度与周期',range('zoom','动态缩放幅度',0,0,1),n('period','周期秒数',4,.5,120)),
    g('帧率与抽帧','移除重复帧',
      range('fps','帧率',0,0,120),range('skip','每 N 帧抽掉 1 帧',0,0,10000,1),c('dedup','移除重复帧'),
      el('p','帧率 0 跟随原片，指定范围 12–120。抽帧 0 为关闭。'),
    ),g('码率调整','清晰度与硬件加速',wide(s('encoder','H.264 编码',{cpu:'CPU · 兼容优先',nvenc:'NVIDIA',qsv:'Intel',amf:'AMD'})),
      wide(s('rate','码率模式',{crf:'动态质量',fixed:'指定目标码率',ratio:'原码率倍率'})),
      n('crf','质量值',20,0,51,1),n('kbps','目标 kb/s',3000,100,200000,1),range('ratio','原码率倍率',1,.2,8),
      el('p','质量值越小越清晰。硬件模式需要对应显卡和驱动，不兼容时请选择 CPU。')),
    g('批量选项','并行 · 文件名 · 封面',n('workers','并行数量',1,1,4,1),
      s('container','格式',{mp4:'MP4',source:'源格式'}),wide(strip),c('skipDone','跳过已完成素材'),
      file('cover','导入封面',true),c('matchCover','按同名匹配'),
      el('p','按同名匹配且未导入封面时，查找本机选片旁的同名图片。仅 MP4 支持写入封面。同名成片自动编号。')));
  list.oninput=e=>{
    if(e.target.id==='anchor')$('delogo').checked=true;
    if(['dx','dy','dw','dh'].includes(e.target.id))$('anchor').value='manual';
    changed(e.target);
  };
  const tabs=$('effectTabs');
  tabs.replaceChildren();
  const pages=[...list.children].slice(0,9);
  const order=['去水印','加水印','裁剪','画中画','去头尾','加头尾','变速','文本','背景音'];
  for(const title of order){
    const page=pages.find(p=>p.firstChild.firstChild.textContent===title);
    page.classList.add('tabPage');
    page.open=true;
    const tab=btn(title,()=>{
      pages.forEach(p=>p.hidden=p!==page);
      for(const b of tabs.children)b.setAttribute('aria-selected',String(b===tab));
      $('scroll').scrollTop=0;
    });
    tab.setAttribute('role','tab');
    tabs.append(tab);
    page.addEventListener('input',()=>tab.classList.add('used'));
  }
  tabs.firstChild.click();
  for(const d of [...list.children].slice(9)){
    const name=d.firstChild.firstChild.textContent;
    if(name==='批量选项')continue;
    d.open=true;
    d.className='adjust';
    const enabled=el('input');
    enabled.type='checkbox';enabled.setAttribute('aria-label','启用'+name);
    d.firstChild.prepend(enabled);
    d.firstChild.append(btn('预览',e=>{e.preventDefault();$('previewBtn').click()},'quiet'));
    const fields=d.lastChild;
    fields.oninput=()=>{enabled.checked=true};
    enabled.onclick=e=>e.stopPropagation();
    enabled.onchange=()=>{d.open=true;d.classList.toggle('changed',enabled.checked)};
  }
}
