"use strict";
const el=id=>document.getElementById(id);
const ms=n=>Number.isFinite(n)?n.toFixed(2):"—";
const node=(tag,txt)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;return n;};
async function get(url){const r=await fetch(url);if(!r.ok)throw Error("读取失败 "+url);return r.json();}
const line=(id,values)=>{const tr=node("tr");for(const v of values)tr.append(node("td",v));el(id).append(tr);};
let report,step=1,revision=0;
function setup(){
  const count=Object.values(report.batches).filter(b=>b.passed).length;
  el("gate").textContent="候选 "+count+"/2 批通过。门槛为策略 P95 ≤ "+report.totalLimit+" ms、FCP P95 ≤ "+report.fcpLimit+" ms、每次两步提交 47.82 并通过独立评分、每张实拍均与参考图一致。";
  for(const [batch,b] of Object.entries(report.batches))for(const [arm,a] of b.arms.entries()){
    const m=a.metrics;
    line("metrics",[(batch==="first"?"第一批":"第二批")+" · "+(arm?"优化后":"优化前"),ms(m.total.p95),ms(m.total.maximum),ms(m.fcp.p95),m.correct+"/"+m.n,m.exactFrames+"/120",m.modes.link+"/120",ms(m.stage.p95)]);
  }
  for(const [i,label] of ["观察首屏","打开分类","读取价格","独立评分"].entries()){
    const btn=node("button",label);btn.onclick=()=>{step=i;refresh();};el("steps").append(btn);
  }
  el("batch").onchange=el("mode").onchange=refresh;
}
async function render(){
  const generation=++revision,key=el("batch").value,type=el("mode").value;
  let pair,titles;el("mode").disabled=key==="historical";
  if(key==="historical"){
    pair=report.history;titles=["历史慢轮","同条件正常轮"];
    el("scope").textContent="固定配置、评分器冷启动、检索策略和后跑位置。回放默认定位到打开分类后的截图。";
  }else{
    const arms=report.batches[key].arms;pair=arms.map(a=>a.selected[type]);titles=["优化前 · 逐帧写入","优化后 · 相同帧硬链接"];
    el("scope").textContent=type==="write"?"分别选取三张截图中出现最长暂存耗时的执行。左侧最慢是第 "+(1+slowIndex(pair[0]))+" 张，右侧是第 "+(1+slowIndex(pair[1]))+" 张。":"每种配置分别在该批 40 次执行中排序取样。";
  }
  const frames=pair.map(r=>r.frames[Math.min(step,2)]);
  [...el("steps").children].forEach((b,i)=>b.setAttribute("aria-pressed",String(i===step)));
  el("io").replaceChildren();el("left").textContent=titles[0];el("right").textContent=titles[1];
  line("io",["发布方式",...frames.map(f=>({link:"硬链接",fallback:"链接失败后写入",write:"写文件"}[f.mode]||"写文件"))]);
  for(const [k,label] of [["captureMs","浏览器捕获"],["writeMs","暂存总计"],["openMs","　打开暂存文件"],["payloadMs","　写入 JPEG"],["closeMs","　关闭文件"],["linkMs","　创建硬链接"],["replaceMs","原子替换"]])
    line("io",[label+"（ms）",...frames.map(f=>ms(f[k]))]);
  line("io",["新写 JPEG 字节",...frames.map(f=>f.mode==="link"?0:f.bytes)]);
  const cards=await Promise.all(pair.map((r,i)=>replayCard(r,titles[i],step)));
  if(generation===revision){el("replays").replaceChildren(...cards);el("status").textContent="";}
}
function slowIndex(row){return row.frames.reduce((a,b)=>a.writeMs>b.writeMs?a:b).index;}
function refresh(){render().catch(e=>el("status").textContent=e.message);}
get("frame-write.json").then(data=>{report=data;setup();refresh();}).catch(e=>el("status").textContent=e.message);
