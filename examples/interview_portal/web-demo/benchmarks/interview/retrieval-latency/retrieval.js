const $=id=>document.getElementById(id);
const strategies={direct:'直接操作',retrieval:'检索辅助'};
const parts={retrieval:'索引查询',page:'页面操作',archive:'轨迹归档',other:'其他执行'};
const ms=n=>n.toLocaleString('zh-CN',{maximumFractionDigits:2})+' ms';
const seconds=n=>(n/1000).toFixed(3)+' 秒';
const traces=new Map();
let report,version=0;
function node(tag,text,cls){
  const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;
}
async function load(url){const r=await fetch(url);if(!r.ok)throw Error('无法读取 '+url);return r.json();}
function table(head,rows){
  const t=node('table',null,'breakdown');
  for(const [i,row] of [head,...rows].entries()){
    const tr=node('tr');row.forEach(x=>tr.append(node(i?'td':'th',x)));t.append(tr);
  }return t;
}
function detail(label,value){
  const e=node('details');e.append(node('summary',label),node('pre',JSON.stringify(value,null,2)));return e;
}
function link(label,url){const a=node('a',label);a.href=url;return a;}
async function card(key,s,i,step){
  const batch=report.batches[key], summary=batch.summary[s],job=batch.jobs[i], r=job.strategies[s];
  const box=node('article'),stats=node('div',null,'stats');
  box.append(node('h2',key==='control'?'优化前':'优化后'),node('small','第 '+job.trial+' 轮 · '+job.id,'wrap'));
  for(const [label,value] of [['策略 P50',seconds(summary.total)],['本轮策略耗时',seconds(r.metrics.total)],
    ['本轮动作数',r.steps+' 步'],['三轮通过率',summary.passed+'/3 · '+Math.round(100*summary.passed/3)+'%']]){
    const d=node('div');d.append(node('small',label),node('b',value));stats.append(d);
  }
  box.append(stats,node('h3','耗时拆分'),table(['区间','本轮','三轮 P50'],Object.entries(parts).map(([k,label])=>[label,ms(r.metrics[k]),ms(summary[k])])),
    node('small','归档中的首张截图 '+ms(r.metrics.firstFrame)+' · 作业共享索引构建 '+ms(job.indexMs),'metrics-note'),
    detail('逐项计时 Trace',r.spans));
  if(s==='retrieval'){
    const hits=r.hits.flat();
    box.append(node('h3','实际检索命中'),node('p',hits.map((x,i)=>(i+1)+'. '+x.document+'（'+x.score+'）').join('　')));
  }
  const url=r.folder+'/trajectory.json';
  if(!traces.has(url))traces.set(url,load(url));
  const trajectory=await traces.get(url),frame=trajectory.steps[step];
  box.append(node('h3',frame.label),node('p','实际价格 '+r.answer+' / 预期 '+r.expected+' · 独立评分 '+r.score));
  if(frame.frames.after){const img=node('img');img.src=r.folder+'/'+frame.frames.after;img.alt=frame.label+'后的真实页面';box.append(img);}
  const links=node('div',null,'links');links.append(link('完整轨迹',url),link('独立评分回执',r.folder+'/eval_result.json'),
    link('本机 Playwright Trace','/web-demo/live-runs/'+job.id+'/bookstore/'+s+'/9002/trace.zip'));
  box.append(detail('页面元素、动作与反馈',frame),links);return box;
}
async function render(){
  const n=++version,s=$('strategy').value,i=Number($('trial').value),step=Number($('step').value);
  const cards=await Promise.all(['control','optimized'].map(k=>card(k,s,i,step)));
  if(n!==version)return;
  const a=report.batches.control.summary[s].total,b=report.batches.optimized.summary[s].total;
  $('change').textContent=strategies[s]+' P50　'+seconds(a)+' → '+seconds(b)+'　'+(a>=b?'下降 ':'增加 ')+Math.abs(100*(1-b/a)).toFixed(1)+'%';
  $('cards').replaceChildren(...cards);
}
function failed(e){$('change').textContent='加载失败 · '+e.message;}
async function main(){
  report=await load('data.json');const h=report.host,b=report.batches;
  $('env').textContent=h.processor+' · '+h.browser+' · '+h.scorer+' · 快照 '+h.snapshotManifestHash.slice(0,12);
  $('order').textContent='旧版 9002 固定先运行检索辅助。仅交换执行顺序再跑三轮，耗时较长的一方随先后顺序改变。三轮中各策略使用新的浏览器上下文；同一作业共享一个 Chrome 进程。';
  $('orderRows').append(table(['优化前顺序对照 · P50','直接操作','检索辅助'],
    [['检索辅助先执行',seconds(b.control.summary.direct.total),seconds(b.control.summary.retrieval.total)],
     ['直接操作先执行',seconds(b['order-control'].summary.direct.total),seconds(b['order-control'].summary.retrieval.total)]]));
  for(const id of ['strategy','trial','step'])$(id).onchange=()=>render().catch(failed);
  await render();
}
main().catch(failed);
