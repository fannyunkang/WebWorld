const get = id => document.getElementById(id);
const fmt = n => n == null ? '缺测' : n.toLocaleString('zh-CN',{maximumFractionDigits:2})+' ms';
let report;
function el(tag,text,cls){
  const node=document.createElement(tag);
  if(text!=null)node.textContent=text;
  if(cls)node.className=cls;
  return node;
}
function disclosure(label,payload){
  const item=el('details');
  item.append(el('summary',label),el('pre',JSON.stringify(payload,null,2)));
  return item;
}
function card(title,batch,i){
  const r=batch.rows[i], box=el('article'), metrics=el('div',null,'metrics');
  box.append(el('h2',title),el('small',new Date(batch.started).toLocaleString('zh-CN',{hour12:false})));
  for (const [k,v] of [
    ['首个有效输出 P50',fmt(batch.firstP50)],['完整回答 P50',fmt(batch.fullP50)],
    ['三字段及回执通过率',batch.passed+'/'+batch.rows.length+' · '+Math.round(100*batch.passed/batch.rows.length)+'%'],
    ['整批 HR 回归',batch.suitePassed+'/'+batch.suiteSize],
  ]){
    const stat=el('div');stat.append(el('small',k),el('b',v));metrics.append(stat);
  }
  box.append(metrics,el('h3','第 '+r.trial+' 轮 · 执行顺序'));
  const list=el('ol');
  for(const n of r.traceNodes||[]){
    let label;
    if(n.name==='model') label=n.summary.tool_call_count?'Qwen 选择工具':'Qwen 组织回答';
    else if(n.name==='tool') label=n.summary.tool+' · '+n.status;
    else if(n.name==='plan_self_leave')label='按本人范围安排余额查询';
    else continue;
    const item=el('li',label);item.append(el('small',fmt(n.duration_ms)));list.append(item);
  }
  box.append(list,el('p','本轮首个正文 '+fmt(r.firstMs)+'，完整回答 '+fmt(r.answerMs)+'。'),
    el('h3','回答与验收'),el('p',r.answer||'未收到答案'));
  const fields=el('div',null,'fields');
  for(const f of r.fields)fields.append(el('span',f.field+' '+(f.observed.join(' / ')||'缺失')+' 天 '+(f.passed?'✓':'×'),f.passed?'pass':'fail'));
  box.append(fields,el('p',r.receiptOK?'✓ 收到成功余额回执':'未取得成功余额回执',r.receiptOK?'pass':'fail'));
  if(r.failures.length)box.append(el('p',r.failures.join('；'),'fail'));
  box.append(el('p','Trace　'+(r.trace||'缺失'),'trace'),disclosure('后端 Trace 节点',r.traceNodes),
    disclosure(r.receipts?'工具事件回执':'归档的工具节点',r.receipts||r.traceNodes.filter(n=>n.name==='tool')),
    disclosure('客户端 SSE 时间线',r.events));
  return box;
}
function render(){
  const i=Number(get('trial').value), key=get('baseline').value;
  const before=report.batches[key], after=report.batches.optimized;
  const delta=before.fullP50-after.fullP50;
  get('change').textContent='完整回答 P50 '+(delta>=0?'减少 ':'增加 ')+fmt(Math.abs(delta))+
    '（'+Math.abs(delta*100/before.fullP50).toFixed(1)+'%）';
  get('cards').replaceChildren(card(key==='control'?'优化前 · 同机复测':'优化前 · 上次基线',before,i),card('优化后 · 本次实测',after,i));
}
async function main(){
  const response=await fetch('data.json');if(!response.ok)throw Error('无法读取实测数据');
  report=await response.json();get('question').textContent=report.model+' · 员工账号　“'+report.question+'”';
  const h=report.environment;
  get('environment').textContent=h.processor+' · '+h.physicalCpu+' 核 / '+h.logicalCpu+' 线程 · '+h.ramGiB+' GiB · 模型推理 '+h.modelThreads+' 线程 · 模型清单 '+h.modelManifestHash.slice(0,12)+'。';
  get('trial').onchange=render;get('baseline').onchange=render;render();
}
main().catch(e=>{get('question').textContent='报告加载失败 · '+e.message;});
