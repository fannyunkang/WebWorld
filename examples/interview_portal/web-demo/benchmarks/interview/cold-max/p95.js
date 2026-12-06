"use strict";
const el=id=>document.getElementById(id);
const ms=v=>Number.isFinite(v)?v.toFixed(2):"—";
const node=(tag,text)=>{const item=document.createElement(tag);if(text!==undefined)item.textContent=text;return item;};
async function get(path){const r=await fetch(path);if(!r.ok)throw Error("读取失败 "+path);return r.json();}
const phases={setup:"上下文与开页",nav:"导航与菜单",firstFrame:"首屏截图",operate:"页面操作与检索",archive:"后续截图与归档",other:"其余开销",total:"策略总耗时"};
let data,step=0,revision=0;
function line(parent,values){const row=node("tr");for(const value of values)row.append(node("td",value));parent.append(row);}
async function render(){
  const token=++revision, batch=data.batches[el("batch").value], [a,b]=batch.metrics;
  const metrics=el("metrics");metrics.replaceChildren();
  for(const [label,key,stat] of [["策略最大值","total","maximum"],["策略 P95","total","p95"],["策略 P50","total","p50"],["FCP P95","fcp","p95"]])
    line(metrics,[label,...[a,b].map(v=>ms(v[key][stat])+" ms"),ms(b[key][stat]-a[key][stat])+" ms"]);
  line(metrics,["独立评分通过率",...[a,b].map(v=>(100*v.passed/v.n).toFixed(1)+"% · "+v.passed+"/"+v.n),"—"]);
  line(metrics,["截图哈希与历史一致",...[a,b].map(v=>v.exactFrames+"/"+(3*v.n)),"—"]);
  el("anomalies").replaceChildren();
  for(const r of batch.rows.filter(r=>r.frameDifferences.length)){
    const p=node("p","第 "+r.trial+" 轮 · "+(r.arm?"优化后":"优化前")+" · "+(r.side==="direct"?"直接":"检索")+"策略。");
    for(const d of r.frameDifferences){
      p.append(link("frames/"+d.actual+".jpg","步骤 "+d.index+" 实拍")," / ",link("frames/"+d.expected+".jpg","历史参考图")," · ");
    }
    p.append(link(r.evidence,"评分与轨迹"));el("anomalies").append(p);
  }
  el("gate").textContent=batch.passed?"策略 P95、FCP、截图与业务验收全部通过。现场 9002 默认使用共享样式表。":"该批次未达到全部验收门槛。";
  const choice=el("mode").value;
  let pair,titles;
  if(choice==="max" || choice==="p95"){
    const key=choice==="max"?"maximum":"p95";pair=batch.pairs.map(p=>p[key]);titles=["优化前","优化后"];el("scope").textContent="两种配置分别按全部 40 次执行排序取样。";
  }else{
    const selected=choice==="historical"?data.historical:batch.pairs[choice==="after"?1:0];
    pair=[selected.p95,selected.normal];titles=["决定 P95 的执行","匹配的正常热轮"];
    el("scope").textContent="排除 P95 样本后，在同策略、同先后位置的 "+selected.matches+" 次热执行中，取最接近中位数 "+ms(selected.median)+" ms 的真实一轮。";
  }
  const stages=el("stages");stages.replaceChildren();
  for(const [key,label] of Object.entries(phases)){const [x,y]=pair.map(r=>r.metrics[key]);line(stages,[label,ms(x),ms(y),ms(x-y)]);}
  const [oldSize,newSize]=batch.pairs.map(p=>p.p95.nativeTraceBytes);
  el("bytes").textContent="本批两版 P95 执行的原生 trace.trace 未压缩大小分别为 "+(oldSize/1024).toFixed(1)+" KiB 和 "+(newSize/1024).toFixed(1)+" KiB，可下载原始 ZIP 复核。";
  [...el("steps").children].forEach((btn,i)=>btn.setAttribute("aria-pressed",String(i===step)));
  const cards=await Promise.all(pair.map((r,i)=>replayCard(r,titles[i],step)));
  if(token===revision){el("replays").replaceChildren(...cards);el("status").textContent="";}
}
function refresh(){render().catch(e=>el("status").textContent=e.message);}
get("p95.json").then(report=>{
  data=report;
  for(const name of Object.keys(data.batches)){const opt=node("option",name==="shared-css"?"共享样式表":name);opt.value=name;el("batch").append(opt);}
  el("batch").value=Object.keys(data.batches).at(-1);
  for(const [i,label] of ["观察首屏","打开分类","读取价格","独立评分"].entries()){
    const button=node("button",label);button.className="step";button.onclick=()=>{step=i;refresh();};el("steps").append(button);
  }
  el("batch").onchange=el("mode").onchange=refresh;refresh();
}).catch(e=>el("status").textContent=e.message);
