import {$,el,btn} from '../common.js';
import {number as n,select,file,wide} from './forms.js';

const tasks={
  merge:['顺序合并','按队列顺序合成一个视频。画面以首条为准，支持 2–40 条。'],
  folders:['文件夹合并','用「文件夹」导入，每个子目录按文件名合成一条，单组 2–40 条。'],
  montage:['简单混剪','打乱队列顺序后拼接，每份独立随机。'],
  stack:['画面拼接','2–9 条视频同时展示，保留首条声音，以最短视频为准。'],
  split:['分割视频','按固定秒数分割，最后不足一段的内容保留。'],
  quiet:['去除静音','剪掉低于阈值且持续足够长的片段，同时裁掉对应画面。'],
  dub:['音视频合成','用选定音频替换原声，音频不足时循环。'],
  audio:['提取音频','导出 MP3，每条一份。'],
  silent:['提取画面','导出不含声音的 MP4，原视频编码需兼容 MP4。'],
  subs:['提取字幕','提取第一条内嵌文字字幕为 SRT，不识别画面中的字。'],
  speech:['语音转字幕','本机离线识别中文并生成 SRT。请先校对人名、品牌和数字再烧录。'],
  cover:['嵌入封面','给 MP4 写入封面图，不改变首帧。播放器需支持封面显示。'],
  photo:['图转视频','每张图片生成一条静态 MP4。请添加图片。'],
  snapshot:['截图','导出指定时间点的 JPG。'],
  freeze:['定帧视频','将指定时间点的画面定格为一段无声视频。'],
  gif:['导出 GIF','截取一段生成 480 像素宽的动图。']
};
export function tools(fades,onSelect,offline){
  const choices=$('choices');
  choices.replaceChildren();
  for(const [k,[title,desc]] of Object.entries(tasks)){
    const button=btn(title,()=>{
      if(!onSelect(k))return;
      for(const b of choices.children)b.classList.toggle('active',b===button);
      $('toolName').textContent=title;$('desc').textContent=desc;
      if(k==='speech'&&!offline)$('desc').textContent='需要离线扩展。将扩展包中的 OfflineTools 文件夹解压到最外层 MontageStudio.exe 旁，重新打开软件即可。导入和烧录已有 SRT 无需扩展。';
      const form=$('toolForm');form.replaceChildren();
      if(['merge','folders','montage'].includes(k)){
        const labels={fade:'淡化',fadeblack:'淡黑',fadegrays:'灰度渐变',fadewhite:'淡白',dissolve:'溶解',distance:'距离',
          circleclose:'圆形收拢',circlecrop:'圆形裁切',circleopen:'圆形展开',radial:'径向',rectcrop:'矩形',
          pixelize:'像素化',hblur:'横向模糊',horzclose:'横向闭合',horzopen:'横向展开',vertclose:'纵向闭合',
          vertopen:'纵向展开',squeezeh:'横向挤压',squeezev:'纵向挤压',hlslice:'左切片',hrslice:'右切片',vdslice:'下切片',vuslice:'上切片'};
        for(const [a,x] of Object.entries({wipe:'擦除',slide:'滑动',smooth:'平滑',diag:'对角'}))
          for(const [b,y] of Object.entries({left:'左',right:'右',up:'上',down:'下',tl:'左上',tr:'右上',bl:'左下',br:'右下'}))
            labels[a+b]=x+' · '+y;
        form.append(wide(select('transition','转场',{none:'直接拼接',...Object.fromEntries(fades.map(v=>[v,labels[v]||v]))})),n('fadeTime','转场秒数',.3,.01,10));
      }
      if(k==='dub')form.append(file('bg','选择音频'));
      if(k==='cover')form.append(file('frame','选择封面'));
      if(k==='quiet')form.append(n('threshold','阈值 dB',-35,-90,-1),n('minimum','至少秒数',.5,.05,60));
      if(['snapshot','freeze','gif'].includes(k))form.append(n('point','起始秒数'));
      if(['split','photo','freeze','gif'].includes(k))form.append(n('seconds','每段秒数',5,.1));
    });
    button.dataset.tool=k;
    choices.append(button);
  }
}
