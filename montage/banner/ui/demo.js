// Original, locally drawn sample for checking the layout before any video is loaded.
const ctx=document.getElementById('demo').getContext('2d');
let seed;
function rnd(){seed=seed*16807%2147483647;return seed/2147483647}
function rect(x,y,w,h,c){
  ctx.fillStyle=c;
  ctx.fillRect(Math.round(x),Math.round(y),Math.ceil(w),Math.ceil(h));
}
function disc(x,y,r,c){
  for(let dy=-r;dy<=r;dy++){
    const w=Math.round(Math.sqrt(r*r-dy*dy));
    rect(x-w,y+dy,w*2+1,1,c);
  }
}

function sky(){
  for(let i=0;i<15;i++)rect(0,12*i,270,12,['#4064ae','#5286cd','#68a1da','#8bc3ec','#b3def3','#ffd997','#ffc574','#f09264'][Math.floor(i/2)]);
  disc(140,124,32,'#ffe392');
  disc(140,124,26,'#fff8bf');
  for(let i=0;i<20;i++){
    const x=rnd()*305-25,y=50+rnd()*72;
    for(let j=0;j<8;j++)rect(x+rnd()*36,y+rnd()*5,5+rnd()*22,1+rnd()*3,i%3?'#fff2cf':'#ffe0bd');
  }
  for(let i=0;i<3;i++)for(let x=0;x<270;x+=2){
    const y=118+24*i-Math.abs(x-135)*.29+Math.sin(x*.064+i*3)*14+rnd()*6;
    rect(x,y,2,200,['#ae8296','#706289','#414e78'][i]);
  }
}

function tower(x,y,r,flag,t){
  const wall='#363340',brick='#a28672',light='#d8b28a';
  rect(x-r-1,y-r*2,r*2+2,2*r+1,wall);
  for(let j=0;j<r*2-2;j+=4){
    for(let k=0;k<r*2-3;k+=6){
      rect(x-r+1+k,y-r*2+j,5,3,k<r?(rnd()>.5?light:brick):'#786574');
    }
  }
  rect(x-2,y-r*1.5,4,7,wall);
  rect(x-r-3,y-2*r-3,2*r+6,5,wall);
  for(let i=0;i<=r+4;i++){
    rect(x-i,y-3*r-7+i,i*2+1,2,'#4a293b');
    if(i>1)rect(x-i+2,y-3*r-7+i,i-1,1,'#f15d39');
    if(i>1)rect(x+1,y-3*r-7+i,i-1,1,'#a23439');
  }
  if(flag){
    rect(x,y-3*r-21,1,15,'#482d3c');
    for(let i=0;i<16;i++)rect(x+1+i,y-3*r-21+Math.sin(t*3+i/4)*2,1,8-i*.25,'#dc3837');
  }
}

function coast(side){
  for(let y=157;y<480;y+=3){
    const w=47+Math.sin(y*.05)*14+Math.sin(y*.11)*6+rnd()*4;
    for(const [offset,c] of [[16,'#83d7cb'],[10,'#243e58'],[5,'#614960'],[0,'#406743'],[-5,'#76a347']]){
      rect(side?270-w-offset:0,y,w+offset,3,c);
    }
  }
  for(let i=0;i<140;i++){
    const y=144+rnd()*334,x=side?270-rnd()*44:rnd()*44;
    const r=4+Math.floor(rnd()*10);
    disc(x,y,r+1,'#193545');
    disc(x,y-3,r,'#205446');
    disc(x-2,y-6,r-2,i%3?'#30805a':'#519f53');
    disc(x-4,y-8,Math.floor(r*.45),'#80b54a');
  }
}

function bridge(){
  for(let y=160;y<481;y+=9){
    const w=24+(y-160)*.174;
    rect(135-w-8,y,w*2+16,10,'#312c3c');
    rect(135-w,y,w*2,9,'#71576a');
    for(let x=136-w;x<134+w;x+=15){
      rect(x,y,Math.min(14,134+w-x),8,rnd()>.5?'#af8a75':'#bc997e');
      rect(x,y,Math.min(14,134+w-x),1,'#e4ba8b');
    }
    for(const edge of [135-w-6,135+w-1]){
      rect(edge,y,7,8,'#826778');
      rect(edge,y,7,4,'#dfb489');
      if(y%36===16){
        rect(edge-2,y-5,11,10,'#514059');
        rect(edge-2,y-7,11,6,'#ffc78a');
      }
    }
  }
}

function knight(x,y,big,blue,step){
  const s=big?2:1;
  const dark='#272237',color=blue?'#429ae6':'#e94d32';
  ctx.save();ctx.translate(Math.round(x),Math.round(y));ctx.scale(s,s);
  rect(-6,-1,13,3,'#67495a');
  rect(-4,-3,3,3+step,dark);rect(1,-3,3,4-step,dark);
  rect(-5,-10,10,8,dark);rect(-4,-9,8,5,color);
  rect(-5,-15,10,7,dark);rect(-3,-17,6,3,dark);
  rect(-4,-14,8,3,'#b4bfd3');rect(-2,-16,5,3,'#ece5cf');
  rect(-4,-11,8,1,'#76658b');rect(0,-11,1,3,'#b4bfd3');
  rect(-1,-19,4,3,color);rect(3,-18,2,3,color);
  rect(-7,-8,6,6,dark);rect(-6,-8,4,5,'#ffbc4c');rect(-5,-7,2,3,color);
  rect(5,-6,2,4,dark);rect(4,-8,4,2,'#d9833c');rect(5,-15,2,7,'#eff9ff');
  ctx.restore();
}

export function illustrate(t){
  seed=235;
  sky();
  rect(0,156,270,324,'#247697');
  for(let j=0;j<1150;j++){
    const y=158+(rnd()*322+t*23)%322;
    rect(rnd()*270,y,2+rnd()*13,rnd()*2,j%3?'#3ea4af':'#60c4bf');
  }
  coast(false);coast(true);
  rect(75,130,120,39,'#604658');
  for(let j=0;j<11;j++)rect(77+11*j,125,7,24,'#a97969');
  tower(135,155,18,true,t);
  rect(110,139,50,33,'#95716a');
  disc(135,155,14,'#382c41');rect(121,155,29,16,'#382c41');
  tower(104,171,11,true,t);tower(166,171,11,true,t);
  tower(81,168,9,false,t);tower(189,168,9,false,t);
  bridge();
  for(let j=0;j<7;j++){
    const y=182+j*22+Math.sin(t*3+j)*3;
    for(let k=-1;k<=1;k++)knight(135+k*(16+j*2)+Math.sin(t*4+j)*3,y,false,false,Math.round(t*6+j)%2);
  }
  tower(54,413,18,true,t);tower(216,413,18,true,t);
  for(let j=0;j<2;j++)for(let k=-1;k<=1;k++)knight(135+k*37,385+j*45,true,true,0);
  for(let j=0;j<3;j++){
    const y=352-(t*85+j*32)%96,x=135+(j-1)*25;
    rect(x-1,y,3,16,'#e95734');rect(x,y,1,12,'#ffef96');
    disc(x,y,4,'#ff932d');disc(x,y,2,'#fff5aa');
  }
}
