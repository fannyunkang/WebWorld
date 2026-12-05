"use strict";
const el = id => document.getElementById(id);
const ms = value => Number.isFinite(value) ? value.toFixed(2) : "—";
const names = {
  history:["历史默认合成","历史逐帧合成"], diagnostic:["默认合成","逐帧合成"],
  pilot:["上期配置","直接截图＋连续录屏"], stepCapture:["上期配置","直接截图＋逐步留图"], nativeNetwork:["上期配置","逐步留图＋原生网络归档"], bundled:["上期配置","逐步留图＋合并静态资源"], formal:["上期配置","逐步留图＋视口加载"]
};
const node = (tag, text) => {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  return item;
};
const field = (row, text, tag="td") => row.append(node(tag,text));
const get = async path => {
  const res = await fetch(path);
  if (!res.ok) throw new Error("读取失败 " + path);
  return res.json();
};
let report, stepIndex = 0, revision = 0;
const maxRow = rows => rows.reduce((a,b) => a.metrics.total >= b.metrics.total ? a : b);
function summary(group, cohort) {
  const stats = report.stats[group].map(arm => arm[cohort]);
  const head = node("tr");
  ["指标",...names[group],"B − A"].forEach(name => field(head,name,"th"));
  el("columns").replaceChildren(head);
  const body = el("metrics");
  body.replaceChildren();
  for (const [label,metric,which] of [["策略最大值","total","max"],["策略 P95","total","p95"],["策略 P50","total","p50"],["FCP P95","fcp","p95"]]) {
    const values = stats.map(s=>s[metric][which]);
    const row=node("tr");
    [label,...values.map(v=>ms(v)+" ms"),ms(values[1]-values[0])+" ms"].forEach(v=>field(row,v)); body.append(row);
  }
  const row=node("tr");
  ["独立评分通过率",...stats.map(s=>(100*s.passed/s.n).toFixed(1)+"% · "+s.passed+"/"+s.n),"—"].forEach(v=>field(row,v)); body.append(row);
  const finalPair=report.stats.formal.map(arm=>arm.all);
  const prev=report.stats.history[1].all;
  const pass=finalPair[1].total.p95<=prev.total.p95 && finalPair[1].fcp.p95<=prev.fcp.p95 && finalPair[1].passed===finalPair[1].n && finalPair[1].total.max<finalPair[0].total.max;
  el("release").textContent=pass ? "现场工作台已采用通过本次验收的视口加载配置。" : "现场工作台沿用上期配置。本次候选可通过复跑命令显式启用，页面保留实测结果。";
  const observed = report.stats[group][1].all;
  el("gate").textContent = "配置 B 全批次相对上期门槛　策略 P95 ≤ 1123.28 ms："+(observed.total.p95<=1123.28?"达到":"超出")+"　·　FCP P95 ≤ 216 ms："+(observed.fcp.p95<=216?"达到":"超出");
  el("method").textContent = group==="history" ? "历史两批分别连续运行，各自仅第一轮冷启评分器。" : "A、B 逐轮交错，每 5 轮重启评分器，两个配置轮流承担冷启动。配置内直接与检索交替先跑。每 20 轮每版有 4 轮评分器冷启动，两个先跑方向各占 2 轮。";
}
function link(href, label) { const a=node("a",label); a.href=href; return a; }
async function card(row, title) {
  const ev=await get(row.evidence), step=ev.trajectory.steps[stepIndex];
  const box=node("article");
  box.append(node("h3",title),node("p","第 "+row.trial+" 轮 · "+(row.cold?"评分器冷启动":"评分器热启动")+" · "+(row.side==="direct"?"直接策略":"检索辅助")+" · "+(row.first?"先跑":"后跑")));
  const facts=node("div"); facts.className="facts";
  for (const [label,value] of [["策略总耗时",ms(row.metrics.total)+" ms"],["FCP",ms(row.metrics.fcp)+" ms"],["验收",row.steps+" 步 · "+row.answer+" · "+(row.score===1?"通过":"失败")]]) {
    const f=node("div"); f.className="fact"; f.append(node("small",label),node("b",value)); facts.append(f);
  }
  box.append(facts);
  const budget=node("details");
  budget.append(node("summary","展开策略阶段耗时"),node("small","策略总耗时同时包括未单列的其余开销。"));
  for(const [key,label] of [["setup","上下文与开页"],["nav","导航与等菜单"],["firstFrame","首屏截图"],["operate","页面与检索"],["archive","后续截图归档"]]) {
    const val=row.metrics[key], line=node("div"); line.className="band";
    const rail=node("div"); rail.className="rail"; const fill=node("i"); fill.className="segment";
    fill.style.width=(100*val/row.metrics.total)+"%"; rail.append(fill);
    line.append(node("span",label),rail,node("span",ms(val)+" ms")); budget.append(line);
  }
  box.append(budget,node("h3",step.label));
  const frame=step.frames.after || step.frames.before;
  if(frame) {
    const img=node("img"); img.src=row.base+ev.images[frame]; img.alt=step.label+"的浏览器实拍"; box.append(img);
    const part=row.frames[Number(frame.slice(0,2))];
    const breakdown=part.captureMs!=null ? "捕获 "+ms(part.captureMs)+" / 写入 "+ms(part.writeMs)+" / 替换 "+ms(part.replaceMs) : "原生调用 "+ms(part.nativeMs)+" / 返回至保存 "+ms(part.afterNativeMs);
    box.append(node("p","截图 "+ms(part.hostMs)+" ms · "+breakdown+" ms"));
  }
  const details=node("details"); details.append(node("summary","任务状态、页面元素、动作参数与执行反馈"),node("pre",JSON.stringify({任务状态:step.task_state,页面元素:step.page_elements,动作参数:step.action,执行反馈:step.execution_feedback},null,2))); box.append(details);
  const links=node("div"); links.className="links"; links.append(link(row.trace,"下载原始 Trace"),link(row.evidence,"查看逐步证据与评分回执")); box.append(links);
  return box;
}
async function render() {
  const current=++revision, group=el("group").value, cohort=el("cohort").value, mode=el("mode").value;
  summary(group,cohort);
  const rows=report.groups[group];
  let pair, titles;
  if(mode==="versions") {
    pair=[0,1].map(arm=>maxRow(rows.filter(r=>r.arm===arm && (cohort==="all" || r.cold===(cohort==="cold")))));
    titles=names[group]; el("scope").textContent="各取所选统计范围内策略总耗时最长的一次。";
  } else {
    const candidates=rows.filter(r=>r.arm===Number(mode));
    const cold=maxRow(candidates.filter(r=>r.cold));
    pair=[cold,maxRow(candidates.filter(r=>!r.cold && r.side===cold.side && r.first===cold.first))];
    titles=["冷轮 · "+names[group][Number(mode)],"热轮 · "+names[group][Number(mode)]];
    el("scope").textContent="固定同一配置、策略和先后位置，比较最慢冷轮与条件匹配的最慢热轮。上方统计范围仅影响指标表。";
  }
  for(const [i,button] of [...el("steps").children].entries()) button.setAttribute("aria-pressed",String(i===stepIndex));
  const cards=await Promise.all(pair.map((r,i)=>card(r,titles[i])));
  if(current===revision) { el("replays").replaceChildren(...cards); el("status").textContent=""; }
}
function refresh(){render().catch(e=>el("status").textContent=e.message);}
get("data.json").then(data=>{
  report=data;
  el("host").textContent=[data.host.processor,data.host.browser,data.host.scorer].join(" · ");
  ["观察首屏","打开分类","读取价格","独立评分"].forEach((name,i)=>{
    const btn=node("button",name); btn.className="step"; btn.onclick=()=>{stepIndex=i;refresh();}; el("steps").append(btn);
  });
  for(const id of ["group","cohort","mode"]) el(id).onchange=refresh;
  refresh();
}).catch(e=>el("status").textContent=e.message);
