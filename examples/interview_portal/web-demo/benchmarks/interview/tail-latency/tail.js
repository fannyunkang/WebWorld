"use strict";
const $=id=>document.getElementById(id);
const stages={setup:"上下文与建页",nav:"导航与菜单就绪",firstFrame:"首屏截图",operate:"检索与操作",archive:"后续归档",other:"其他"};
const sides={direct:"直接操作",retrieval:"检索辅助"};
const fmt=x=>x.toFixed(1);
const cache=new Map();
let report,revision=0;
function el(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;}
async function read(url){const r=await fetch(url);if(!r.ok)throw Error(url+" · HTTP "+r.status);return r.json();}
function tableRow(label,values){const tr=el("tr");tr.append(el("th",label),...values.map(v=>el("td",v)));return tr;}
function disclosure(label,data){const d=el("details");d.append(el("summary",label),el("pre",JSON.stringify(data,null,2)));return d;}
function name(r){return "第 "+r.trial+" 轮 · "+sides[r.side]+(r.first?"先跑":"后跑");}
function summary(){
  const scope=$("cohort").value, versions=["control","optimized"];
  const groups=versions.map(v=>report.batches[v].stats[scope]);
  const body=[];
  for(const [key,label] of [["total","策略总耗时"],["fcp","首次内容绘制 FCP"]]){
    for(const [stat,term] of [["p50","P50"],["p95","P95"],["firstPenalty","先跑开销"],["max","最大值"]]){
      const [a,b]=versions.map((v,i)=>stat==="max"?Math.max(...report.batches[v].rows.filter(r=>scope==="both"||scope===r.side).map(r=>r.metrics[key])):groups[i].metrics[key][stat]);
      body.push(tableRow(label+" · "+term,[a,b,b-a].map(fmt)));
    }
  }
  $("stats").replaceChildren(...body);
  $("pass").textContent="独立评分通过率 "+groups.map(g=>(g.passed*100/g.n).toFixed(0)+"%（"+g.passed+"/"+g.n+"）").join(" → ")+"。";
}
function selections(){
  const key=$("metric").value, versions=$("mode").value==="versions", group=report.batches[$("batch").value];
  if(!versions)return group[key].map((p,i)=>({text:"第 "+(i+1)+" 慢 · "+name(group.rows.find(r=>r.ref===p.slow)),
    left:group.rows.find(r=>r.ref===p.slow),right:group.rows.find(r=>r.ref===p.normal),center:p.center}));
  const a=report.batches.control,b=report.batches.optimized;
  return a[key].slice(0,Math.min(a[key].length,b[key].length)).map((p,i)=>({text:"第 "+(i+1)+" 慢",
    left:a.rows.find(r=>r.ref===p.slow),right:b.rows.find(r=>r.ref===b[key][i].slow)}));
}
async function card(r,title,scale,step){
  if(!cache.has(r.evidence))cache.set(r.evidence,await read(r.evidence));
  const ev=cache.get(r.evidence), frame=ev.trajectory.steps[step], c=el("article");
  c.append(el("h3",title+" · "+name(r)),el("p","评分进程"+(r.warm?"已就绪":"冷启动")+" · "+r.steps+" 步 · 提交 "+r.answer+" · 评分 "+r.score));
  const image=el("img"),link=el("a");image.src=r.base+ev.images[frame.frames.after||frame.frames.before];image.alt=frame.label+"的真实截图";
  link.href=image.src;link.append(image);c.append(link,el("small",frame.label+" · "+frame.task_state.status));
  c.append(el("h3","策略总耗时 "+fmt(r.metrics.total)+" ms"));
  for(const [key,label] of Object.entries(stages)){
    const bar=el("div");bar.className="phase";const track=el("div"),fill=el("i");fill.style.width=(100*r.metrics[key]/scale)+"%";
    track.append(fill);bar.append(el("span",label),track,el("b",fmt(r.metrics[key])));c.append(bar);
  }
  const t=el("table");
  for(const [label,v] of [["FCP",r.metrics.fcp],["DOMContentLoaded",r.marks.dcl],["字体响应结束",r.marks.fontEnd],
    ["Trace 首个录屏帧",r.marks.filmstripMs],["截图中等字体",r.marks.fontWaitMs],["字体就绪到截图返回",r.marks.postFontCaptureMs]])
    t.append(tableRow(label,[fmt(v)+" ms"]));
  c.append(t,disclosure("查看步骤状态、元素、动作与反馈",frame),disclosure("查看原生截图日志与网络计时",{screenshot:ev.screenshotTrace,resources:ev.firstFrame.paint.resources}));
  const links=el("div");links.className="links";
  for(const [label,url] of [["本次执行完整证据",r.evidence],["本机原始 Trace","/web-demo/live-runs/"+r.id+"/bookstore/"+r.side+"/9002/trace.zip"]]){
    const a=el("a",label);a.href=url;links.append(a);
  }
  c.append(links);return c;
}
async function render(){
  const current=++revision;
  try{
    const p=selections()[Number($("rank").value)], matched=$("mode").value==="matched", step=Number($("step").value);
    const scale=Math.max(...[p.left,p.right].flatMap(r=>Object.keys(stages).map(k=>r.metrics[k])));
    const cards=await Promise.all([card(p.left,matched?"慢轮":"优化前",scale,step),card(p.right,matched?"正常轮":"优化后",scale,step)]);
    if(current!==revision)return;
    $("match").textContent=matched?"正常轮取同策略、同执行位置中靠近该组中位数（"+fmt(p.center)+" ms）的真实样本。"+
      (p.left.warm!==p.right.warm?"该组没有第二次冷启动，正常轮使用已就绪的评分进程。":"两轮评分进程的冷、热状态一致。"):
      "左右按各自批次的延迟排名配对，实际轮次与策略见卡片。";
    $("cards").replaceChildren(...cards);
  }catch(e){if(current===revision)$("cards").textContent="读取轨迹失败 · "+e.message;}
}
function ranks(index=0){
  $("batch").disabled=$("mode").value==="versions";
  const options=selections();$("rank").replaceChildren(...options.map((p,i)=>new Option(p.text,i)));
  $("rank").value=String(index);render();
}
async function init(){
  report=await read("data.json");summary();const {control:a,optimized:b}=report.crossover.groups;
  $("cross").textContent="额外 16 轮以默认、优化、优化、默认的顺序交错复核，每种模式各 16 次执行。策略 P95 为 "+
    fmt(a.total.p95)+" → "+fmt(b.total.p95)+" ms，FCP P95 为 "+fmt(a.fcp.p95)+" → "+fmt(b.fcp.p95)+" ms。每组仅 16 次，此处的 P95 等于组内最大值；唯一的评分器冷启动在默认模式。";
  $("env").textContent=[report.host.processor,report.host.browser,report.host.scorer].join(" · ");
  $("cohort").onchange=summary;for(const id of ["mode","metric","batch"])$(id).onchange=()=>ranks();
  $("rank").onchange=$("step").onchange=render;
  $("history").onclick=()=>{$("mode").value="matched";$("batch").value="history-optimized";$("metric").value="total";ranks(2);$("mode").scrollIntoView({block:"center"});};
  ranks();
}
init().catch(e=>{$("pass").textContent="读取报告失败 · "+e.message;});
