const $ = id => document.getElementById(id);
const labels = {browser_launch:'浏览器启动',direct:'直接操作',retrieval:'检索辅助',scorer_import:'评分器加载',grade_and_archive:'评分与归档'};
const ms = n => n.toLocaleString('zh-CN',{maximumFractionDigits:2})+' ms';
const sec = n => (n/1000).toFixed(3)+' 秒';
const cache = new Map();
let report, revision=0;

function el(tag, text, cls) {
  const n=document.createElement(tag);
  if(text!=null)n.textContent=text;
  if(cls)n.className=cls;
  return n;
}
async function load(url) {
  const r=await fetch(url);
  if(!r.ok)throw Error('无法读取 '+url);
  return r.json();
}
function detail(label,value) {
  const d=el('details');d.append(el('summary',label),el('pre',JSON.stringify(value,null,2)));return d;
}
function addLink(container,label,url) {
  const a=el('a',label);a.href=url;container.append(a);
}
function timeline(card,job,batch,limit) {
  card.append(el('h3','本轮阶段时间线'));
  if(!job.phases.length){
    card.append(el('p','这批历史作业保留了真实轨迹与端到端计时。切换到“本次同机复测”可查看分阶段计时。'));return;
  }
  for(const p of job.phases){
    const row=el('div',null,'band'),rail=el('div',null,'rail');
    const bar=el('span',null,'segment'+(p.worker==='scorer'?' scorer':''));
    bar.style.left=(100*p.offsetMs/limit)+'%';bar.style.width=(100*p.ms/limit)+'%';
    rail.append(bar);row.append(el('span',labels[p.stage]),rail,el('span',ms(p.ms)));card.append(row);
  }
  card.append(el('small','共同刻度：0 至 '+sec(limit)+'。绿色为浏览器进程，棕色为独立评分进程。'),
    detail('各阶段 P50 与本轮起点',job.phases.map(p=>({阶段:labels[p.stage],相对提交毫秒:p.offsetMs,本轮毫秒:p.ms,三轮P50毫秒:batch.phaseP50[p.stage]}))));
}
async function card(title,batch,i,strategy,index,limit) {
  const job=batch.jobs[i], row=job.strategies[strategy], box=el('article'),stats=el('div',null,'stats');
  box.append(el('h2',title),el('small','第 '+job.trial+' 轮 · '+job.id,'wrap'));
  for(const [k,v] of [['提交至评分 P50',sec(batch.p50)],['本轮提交至评分',sec(job.scoreCompleteMs)],
    ['两策略三轮通过率',batch.passed+'/'+batch.total+' · '+Math.round(100*batch.passed/batch.total)+'%'],
    ['本轮步数 · 直接 / 检索',job.strategies.direct.steps+' / '+job.strategies.retrieval.steps]]){
    const d=el('div');d.append(el('small',k),el('b',v));stats.append(d);
  }
  box.append(stats);timeline(box,job,batch,limit);
  const folder=row.folder+'/', source=folder+'trajectory.json';
  if(!cache.has(source))cache.set(source,load(source));
  const trajectory=await cache.get(source), step=trajectory.steps[index];
  box.append(el('h3',labels[strategy]+' · '+step.label),el('p','提交 '+row.answer+' / 期望 '+row.expected+' · 独立评分 '+row.score));
  if(step.frames.after){const img=el('img');img.src=folder+step.frames.after;img.alt=step.label+'后的浏览器截图';box.append(img);}
  box.append(detail('页面元素、动作与反馈',step));
  const links=el('div',null,'links');addLink(links,'标准化轨迹',source);addLink(links,'独立评分回执',folder+'eval_result.json');
  addLink(links,'本机原始 Trace','/web-demo/live-runs/'+job.id+'/bookstore/'+strategy+'/9002/trace.zip');
  box.append(links);return box;
}
async function render(){
  const version=++revision,key=$('baseline').value,i=Number($('trial').value),index=Number($('step').value),s=$('strategy').value;
  const before=report.batches[key],after=report.batches.optimized;
  const limit=Math.max(before.jobs[i].scoreCompleteMs,after.jobs[i].scoreCompleteMs);
  const pair=await Promise.all([card(key==='control'?'优化前 · 同机复测':'优化前 · 历史基线',before,i,s,index,limit),card('优化后 · 评分器预加载',after,i,s,index,limit)]);
  if(version!==revision)return;
  const delta=before.p50-after.p50;
  $('change').textContent='端到端 P50 '+(delta>=0?'减少 ':'增加 ')+sec(Math.abs(delta))+'（'+Math.abs(delta*100/before.p50).toFixed(1)+'%）';
  $('cards').replaceChildren(...pair);
}
function failed(e){$('change').textContent='报告加载失败 · '+e.message;}
async function main(){
  report=await load('data.json');const h=report.environment;
  $('env').textContent=h.processor+' · '+h.browser+' · '+h.scorer+' · 步数上限 '+h.stepBudget+' · 快照 '+h.snapshotManifestHash.slice(0,12)+'。每版按原顺序运行 9001、9002 三轮，本页选取 9002 的三次作业。';
  for(const id of ['baseline','trial','strategy','step'])$(id).onchange=()=>render().catch(failed);
  await render();
}
main().catch(failed);
