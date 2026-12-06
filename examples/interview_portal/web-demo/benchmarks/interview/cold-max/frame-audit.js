"use strict";
const el=id=>document.getElementById(id);
const node=(tag,txt)=>{const e=document.createElement(tag);if(txt!==undefined)e.textContent=txt;return e;};
const link=(href,text)=>{const a=node("a",text);a.href=href;return a;};
const ms=value=>value.toFixed(2);
const put=(table,values)=>{const tr=node("tr");for(const value of values){const td=node("td");td.append(value);tr.append(td);}table.append(tr);};
let report, images=[];
function draw(view){
  const {box,size}=report.incident;
  const x=Math.max(0,box[0]-26),y=Math.max(0,box[1]-18);
  const crop=view==="full"?[0,0,...size]:[x,y,Math.min(size[0],box[2]+26)-x,Math.min(size[1],box[3]+18)-y];
  for(const [img,canvas] of images){
    canvas.width=crop[2];canvas.height=crop[3];const ctx=canvas.getContext("2d");
    ctx.drawImage(img,...crop,0,0,canvas.width,canvas.height);
    if(view==="full"){ctx.strokeStyle="#db542f";ctx.lineWidth=3;ctx.strokeRect(box[0]-3,box[1]-3,box[2]-box[0]+6,box[3]-box[1]+6);}
  }
  for(const b of el("toggle").children)b.setAttribute("aria-pressed",String(b.dataset.view===view));
}
function rows(){
  const runs=report.batches[el("batch").value].rows.filter(r=>r.arm===Number(el("arm").value));
  el("runs").replaceChildren();
  for(const r of runs)put(el("runs"),[r.trial,r.cold?"冷":"热",(r.side==="direct"?"直接":"检索")+(r.first?"先跑":"后跑"),ms(r.metrics.total)+" / "+ms(r.metrics.fcp),r.steps+" / "+r.answer+" / "+r.score,r.frameDifferences.length,link(r.evidence,"轨迹及回执")]);
}
async function init(){
  const response=await fetch("frame-audit.json");if(!response.ok)throw Error("无法读取实测数据");report=await response.json();
  const i=report.incident,[bad,good]=i.traces;
  el("geometry").textContent="旧对照第 "+i.trial+" 轮 · "+(i.cold?"冷":"热")+"评分器 · 直接策略"+(i.first?"先跑":"后跑")+"。差异区域 x=["+i.box[0]+", "+i.box[2]+")、y=["+i.box[1]+", "+i.box[3]+")，共 "+i.pixels.toLocaleString("zh-CN")+" 个像素（"+(100*i.pixels/(i.size[0]*i.size[1])).toFixed(2)+"%）。";
  images=await Promise.all([[i.actual,"异常实拍"],[i.reference,"同轮参考图"],[i.diff,"像素差异图"]].map(async ([src,title])=>{
    const fig=node("figure"),cap=node("figcaption",title),c=node("canvas");c.setAttribute("aria-label",title);c.setAttribute("role","img");cap.append(link(src,"打开原图"));fig.append(cap,c);el("views").append(fig);
    const img=new Image();img.src=src;await img.decode();return [img,c];
  }));
  draw("crop");el("toggle").onclick=e=>{if(e.target.dataset.view)draw(e.target.dataset.view);};
  el("finding").textContent="《Tipping the Velvet》封面请求报 "+bad.failure+"，没有收到 HTTP 响应。约 "+ms(bad.screenshotStart-bad.coverEnd)+" ms 后开始截图。参考执行中同一地址返回 HTTP "+good.status+"，图片为 "+good.bytes+" 字节。";
  for(const [label,key] of [["请求开始","coverStart"],["请求结束（估算）","coverEnd"],["首次内容绘制","paint"],["截图调用开始","screenshotStart"],["截图调用返回","screenshotEnd"]])put(el("timeline"),[label,ms(bad[key]),ms(good[key])]);
  el("resource").textContent=bad.path;el("traces").append(link(bad.trace,"异常原始 Trace"),link(good.trace,"同轮参考 Trace"));
  el("replay").textContent="受控 Chrome 回放采用相同 HTML、字体与图片。返回封面时图片自然宽度为 "+i.replay[0].element.naturalWidth+" 像素，阻断时为 "+i.replay[1].element.naturalWidth+"。两个完整首屏 JPEG 的 SHA-256 分别复现了历史参考图与异常图。";
  const verdict=Object.values(report.batches).filter(b=>b.arms[1].passedGate).length;
  el("gate").textContent="新默认 "+verdict+"/2 批通过全部门槛。策略 P95 ≤ "+report.totalLimit+" ms，FCP P95 ≤ "+report.fcpLimit+" ms，同时核验两步提交 47.82、独立评分和三张真实截图。";
  for(const [key,b] of Object.entries(report.batches))for(const [arm,s] of b.arms.entries())put(el("stats"),[(key==="first"?"第一批":"第二批")+" · "+(arm?"新默认":"旧对照"),ms(s.total.p95),ms(s.fcp.p95),s.correct+"/"+s.n,s.firstFrames+"/"+s.n,s.exactFrames+"/"+(s.n*3),s.coverOk+"/"+s.n]);
  for(const [key,b] of Object.entries(report.batches)){
    const t=b.arms[1].tail;
    const f=t.frames.reduce((max,x)=>x.hostMs>max.hostMs?x:max);
    const p=node("p",(key==="first"?"第一批":"第二批")+"第 "+t.trial+" 轮，"+(t.side==="direct"?"直接":"检索")+"策略，总耗时 "+ms(t.metrics.total)+" ms。三张截图中最慢的是第 "+(f.index+1)+" 张，捕获 "+ms(f.captureMs)+" ms、写文件 "+ms(f.writeMs)+" ms、原子替换 "+ms(f.replaceMs)+" ms。");
    p.append(" ",link(t.trace,"下载原始 Trace")," · ",link(t.evidence,"查看主机分段计时"));el("tails").append(p);
  }
  el("method").textContent=report.browser+"。每批每配置 20 轮、40 次策略执行，冷启动评分器 4 轮，两种策略各先跑 10 轮。每轮重新启动浏览器，上下文独立。每批分别取第 38 个顺序统计量；上期默认配置测得策略 P95 "+ms(report.previous.total.p95)+" ms、FCP P95 "+ms(report.previous.fcp.p95)+" ms。";
  el("batch").onchange=el("arm").onchange=rows;rows();el("status").textContent="";
}
init().catch(e=>el("status").textContent=e.message);
