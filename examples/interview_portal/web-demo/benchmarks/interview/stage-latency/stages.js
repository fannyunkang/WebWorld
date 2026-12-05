"use strict";
const $ = id => document.getElementById(id);
const versions = ["control","optimized"], sides = {direct:"直接操作",retrieval:"检索辅助"};
const stages = {total:"策略总耗时",setup:"上下文、Trace 和建页",nav:"首屏导航至菜单就绪",firstFrame:"首屏截图",
  operate:"检索与页面操作",archive:"后续截图与轨迹归档",other:"其他"};
const detail = {new_context:"创建上下文",start_trace:"启动 Trace",new_page:"创建标签页",
  initial_navigation:"首屏导航",wait_menu:"等待菜单可见",responseEnd:"主文档响应结束",dcl:"DOMContentLoaded 结束",fcp:"首次内容绘制 FCP"};
const fmt = x => x.toFixed(1);
const median = xs => { const a = xs.slice().sort((a,b)=>a-b);return (a[Math.floor((a.length-1)/2)] + a[Math.floor(a.length/2)])/2; };
const cache = new Map();
let report, generation = 0;
function el(tag, text) { const n = document.createElement(tag); if(text !== undefined) n.textContent = text; return n; }
async function load(url) {const r=await fetch(url);if(!r.ok)throw Error(url+" · HTTP "+r.status);return r.json();}
function summary() {
  const groups = versions.map(v => report.batches[v].stats[$("cohort").value]);
  for (const [id, fields] of [["budget",stages],["detail",detail]]) {
    const rows = Object.entries(fields).map(([key,label])=>{
      const tr=el("tr"), h=el("th",label);h.scope="row";tr.append(h);
      if(key==="total")tr.className="total";
      for(const g of groups) for(const k of ["p50","p95","firstPenalty"])tr.append(el("td",fmt(g.metrics[key][k])));
      return tr;
    });
    $(id).replaceChildren(...rows);
  }
  const rate = g => (100*g.passed/g.n).toFixed(0)+"%（"+g.passed+"/"+g.n+"）";
  $("outcome").textContent="独立评分通过率 "+rate(groups[0])+" → "+rate(groups[1])+"。平均先跑开销 "+
    fmt(groups[0].metrics.total.firstPenalty)+" → "+fmt(groups[1].metrics.total.firstPenalty)+" ms。";
}
function explain() {
  const a=report.history.control,b=report.history.optimized,p=b.penalty;
  $("history").textContent="上期 40 次执行的先跑开销合计 "+fmt(Object.values(p).reduce((x,y)=>x+y,0))+
    " ms。原生建页占比最高；上期缺少独立计时的上下文设置等工作归入其余开销。";
  const palette={newPage:["原生建页","#205843"],nav:["首屏导航","#387960"],firstFrame:["首屏截图","#799f80"],
    operate:["页面操作与检索","#547a9a"],archive:["后续归档","#ad7843"],other:["其余","#858981"]};
  for(const [k,[label,color]] of Object.entries(palette)) {
    const band=el("span");band.style.flexGrow=p[k];band.style.background=color;$("stack").append(band);
    const item=el("span"),dot=el("i");dot.style.background=color;item.append(dot,label+" "+fmt(p[k])+" ms");$("key").append(item);
  }
  $("fcp").textContent="上期 FCP 的 P50 从 "+a.fcp+" 升至 "+b.fcp+" ms；主文档响应结束仅从 "+fmt(a.htmlEnd)+" 到 "+fmt(b.htmlEnd)+
    " ms，主样式表响应结束到 FCP 的间隔从 "+fmt(a.afterCss)+" 到 "+fmt(b.afterCss)+" ms。时间差集中在样式表抵达之后。";
  const font=report.fontTest;
  const paint=(rows,fixed)=>median(rows.filter(x=>x.fixed===fixed).map(x=>x.paint.fcpMs));
  $("experiment").textContent="额外交错切换原字体路径与修复路径，各采样 16 次。FCP P50 为 "+paint(font,false)+" → "+paint(font,true)+
    " ms。修复后浏览器实际下载并绘制图标字体。交错实验的差小于历史 26 ms，各组方向也有变化；浏览器调度与批次波动无法进一步分离。";
  for(let i=0;i<4;i++) {
    const block=font.filter(x=>Math.floor((x.trial-1)/4)===i);
    $("blocks").append(el("p","第 "+(i*4+1)+"–"+(i*4+4)+" 轮 · 原路径 "+paint(block,false)+" ms / 修复路径 "+paint(block,true)+" ms"));
  }
  const jobs=versions.map(v=>report.batches[v].jobTiming);
  const avg=arr=>arr.reduce((s,x)=>s+x,0)/arr.length;
  $("overlap").textContent="导入评分依赖与首个策略重叠的平均时间 "+jobs.map(batch=>fmt(avg(batch.map(j=>j.overlap[0])))).join(" → ")+
    " ms。覆盖双方的工作进程计时（最早导入或启动至评分完成）P50 "+jobs.map(batch=>fmt(median(batch.map(j=>j.observedMs)))).join(" → ")+" ms。";
  $("pilot").textContent="另一组 20 轮将原生 Trace 延后至建页后启动，初始化先跑开销为 "+fmt(report.tracePilot.firstPenalty)+
    " ms。正式版本保留从建页开始的完整 Trace。";
}
function disclosure(label,value) {const d=el("details"); d.append(el("summary",label),el("pre",JSON.stringify(value,null,2)));return d;}
async function card(version,idx,side,stepIndex) {
  const j=report.batches[version].jobs[idx],r=j[side];
  if(!cache.has(r.evidence))cache.set(r.evidence,await load(r.evidence));
  const e=cache.get(r.evidence),step=e.trajectory.steps[stepIndex],c=el("article");
  c.append(el("h3",version==="control"?"优化前 · 每轮启动评分进程":"优化后 · 复用评分进程"),
    el("p","第 "+j.trial+" 轮 · "+sides[side]+(side===j.first?"先跑":"后跑")+" · 评分进程"+(e.scorerSession.warm?"已就绪":"冷启动")),
    el("p",r.steps+" 步 · 提交 "+r.answer+" · 期望 "+r.expected+" · 独立评分 "+e.receipt.score));
  const img=el("img"),a=el("a"); img.src=e.images[step.frames.after || step.frames.before];img.alt=step.label+"的真实截图";a.href=img.src;a.append(img);
  c.append(a,el("p",step.label+" · "+step.task_state.status));
  const t=el("table");
  for(const [k,v] of Object.entries(stages)){
    const tr=el("tr");tr.append(el("th",v),el("td",fmt(r.metrics[k])+" ms"));t.append(tr);
  }
  c.append(t,disclosure("查看状态、元素、动作与反馈", step),
    disclosure("浏览器绘制、分段与评分时间线",{paint:e.firstFrame.paint, spans:e.spans, scorer:e.scorerTimeline}));
  const links=el("div");links.className="links";
  for(const [label,url] of [["完整轨迹与评分回执",r.evidence],["本机原始 Trace","/web-demo/live-runs/"+j.id+"/bookstore/"+side+"/9002/trace.zip"]]){
    const l=el("a",label);l.href=url;links.append(l);
  }
  c.append(links);return c;
}
async function replay(){
  const tick=++generation;
  try{const pair=await Promise.all(versions.map(v=>card(v,Number($("round").value),$("side").value,Number($("step").value))));
    if(tick===generation)$("cards").replaceChildren(...pair);
  }catch(e){if(tick===generation)$("cards").textContent="读取证据失败 · "+e.message;}
}
async function init(){
  report=await load("data.json");$("host").textContent=[report.host.processor,report.host.browser,report.host.scorer].join(" · ");
  $("round").replaceChildren(...report.batches.control.jobs.map((j,i)=>new Option("第 "+j.trial+" 轮",i)));
  $("cohort").onchange=()=>{summary();if($("cohort").value!=="both"){$("side").value=$("cohort").value;replay();}};
  for(const id of ["round","step","side"])$(id).onchange=replay;
  summary();explain();await replay();
}
init().catch(e=>{$("outcome").textContent="读取报告失败 · "+e.message;});
