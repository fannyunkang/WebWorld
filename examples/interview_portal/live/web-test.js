'use strict';
const strategies = ['direct','retrieval'];
const names = {direct:'直接操作', retrieval:'检索辅助'};
const labels = {queued:'已排队',running:'浏览器执行中',scoring:'独立评分中',done:'已评分',error:'运行中断'};
const cases = new Map();
let records = [], active = null, docs = {}, urls = {}, aligned = [], pos = 0, first = -1, serial = 0, timer;
const query = new URLSearchParams(location.search);
const format = value => value == null ? '未记录' : typeof value === 'string' ? value : JSON.stringify(value);
function list(entries) {
  const dl=node('dl');
  for (const [k,v] of entries) dl.append(node('dt',k),node('dd',format(v)));
  return dl;
}
function extra(title,value) {
  const d=node('details');d.append(node('summary',title),node('pre',JSON.stringify(value,null,2)));return d;
}
function frame(src,alt) {
  const box=node('div',null,'shot');
  if(!src) {box.textContent='此节点没有对应实拍';return box;}
  const img=node('img');img.alt=alt;img.src=src;
  img.onerror=()=>box.replaceChildren(node('span','截图文件未能读取'));
  box.append(img);return box;
}
function specification() {
  const c=cases.get(Number($('task').value));
  $('title').textContent=c.id+' · '+c.title;$('goal').textContent=c.goal;
  $('fields').replaceChildren(...list([
    ['测试环境',c.family==='bookstore'?'本机冻结书店快照':'本机 Magento 后台（需启动 7780 服务）'],
    ['输入字段',Object.entries(c.input).filter(([k])=>!['id','goal'].includes(k)).map(([k,v])=>k+' = '+v).join('　')],
    ['预期结果',c.expected],['验收方式',c.assertion]
  ]).children);
  $('spec').textContent=JSON.stringify({task:c.input,expected:c.expected,source:c.reference},null,2);
}
function controls() {
  $('prev').disabled=pos<=0;$('next').disabled=pos>=aligned.length-1;
  $('jump').disabled=first<0;$('step').disabled=!aligned.length;$('side').disabled=!aligned.length;
}
function card(key) {
  const c=node('article',null,'card'), h=node('h3',names[key]);c.append(h);
  if(!aligned.length) {
    const r=active?.progress?.[key], currentFrames=r?.frames||[];
    const rail=node('div',null,'rail');
    for(const [id,label] of Object.entries({context:'会话',observe:'观察',operate:'操作',submit:'提交',grade:'评分'})) {
      const s=r?.timeline?.[id]?.state || 'pending';
      rail.append(node('span',({done:'✓',failed:'×',running:'●',pending:'○'}[s] || '○')+' '+label,s==='failed'?'fail':''));
    }
    c.append(rail,frame(currentFrames.at(-1),names[key]+' 最新实拍'));
    const actions=Object.entries(r?.timeline || {}).filter(([k])=>k.startsWith('action-'));
    if(actions.length)c.append(node('p',actions.at(-1)[1].label));
    if(r?.reason)c.append(node('p',r.reason,'fail'));
    return c;
  }
  const finished=docs[key].steps.find(s=>s.task_state.phase==='evaluation');
  const score=finished?.execution_feedback.result?.score;
  const count=docs[key].steps.filter(step=>step.task_state.phase==='action').length;
  h.append(node('span',count+' 步　'+(score==null?'未评分':score===1?'✓ 通过 · 1':'× 未通过 · '+score),'badge '+(score===1?'pass':'fail')));
  const s=aligned[pos][key];
  if(!s){c.append(node('p','本策略在此位置没有对应操作。'));return c;}
  const path=s.frames?.[$('side').value];
  c.append(node('h4',s.label),frame(path ? new URL(path,new URL(urls[key],location.href)).href : null,names[key]+' · '+s.label),
    list([[$('side').value==='before'?'操作前页面':'操作后页面',$('side').value==='before'?s.task_state.url_before:s.task_state.url_after],['动作',s.action.type],['本步执行反馈',s.execution_feedback.status],
      ['本步结果',s.execution_feedback.result],['动作耗时',s.execution_feedback.duration_ms==null?'未记录':s.execution_feedback.duration_ms+' ms']]));
  if(s.execution_feedback.error)c.append(node('p',format(s.execution_feedback.error),'fail'));
  if(finished){const grade=finished.execution_feedback;
    c.append(node('p','最终提交　'+(grade.result?.submitted==null?'未提交':format(grade.result.submitted))+'　·　评分 '+format(score)));
    if(grade.error)c.append(node('p',format(grade.error),'fail'));
  }
  c.append(extra('页面元素与动作参数',{elements:s.page_elements,parameters:s.action.parameters,calls:s.action.calls}),extra('本步原始记录',s));
  return c;
}
function draw() {
  $('panes').replaceChildren(...strategies.map(card));$('step').value=String(pos);controls();
}
function reset() {
  aligned=[]; docs={};urls={};pos=0;first=-1;active=null;
  $('side').value='after';$('error').textContent='';$('delta').textContent='待两种策略的轨迹归档后比较。';
  $('step').replaceChildren();draw();
}
async function replay(paths, token) {
  const pair=await Promise.all(strategies.map(k=>api(paths[k])));
  if(token!==serial)return;
  if(!pair.every((d,i)=>d.task.id===Number($('task').value) && d.task.strategy===strategies[i]))
    throw new Error('轨迹与所选任务或策略不匹配');
  docs=Object.fromEntries(strategies.map((k,i)=>[k,pair[i]]));urls=paths;
  aligned=alignTrajectory(...pair);first=aligned.findIndex(row=>difference(row));
  $('step').replaceChildren(...aligned.map((r,i)=>new Option(r.label+(i===first?' · 首次分歧':''),i)));
  $('delta').textContent=first<0?'未发现分歧：两侧业务动作、参数、页面、反馈和评分一致。':
    '首次分歧在'+aligned[first].label+'：'+difference(aligned[first])+'。';
  pos=first<0?0:first;draw();
}
function groups(task) {
  const result=new Map();
  for(const r of records.filter(r=>r.task===task && strategies.includes(r.strategy))){
    if(!result.has(r.batch))result.set(r.batch,{});
    result.get(r.batch)[r.strategy]=r.url;
  }
  return new Map([...result].filter(([,p])=>strategies.every(k=>p[k])));
}
function options(task,preferred) {
  const ids=[...groups(task).keys()].sort((a,b)=>Number(b==='workbench-check')-Number(a==='workbench-check'));
  if(preferred && !ids.includes(preferred))ids.unshift(preferred);
  $('batch').replaceChildren(...ids.map(id=>new Option(/^[0-9a-f]{32}$/.test(id)?'现场批次 · '+id.slice(0,8):'归档 · '+id,id)));
  if(preferred)$('batch').value=preferred;
}
function lock(value){$('run').disabled=value;$('task').disabled=value;$('batch').disabled=value;}
async function poll(id,token) {
  const job=await api('/api/web/runs/'+id);
  if(token!==serial)return;
  if(job.task!==Number($('task').value))throw new Error('所选任务与批次不一致');
  active=job;$('status').textContent=labels[job.phase]+'　·　批次 '+id;draw();
  if(job.phase==='error')throw new Error(job.message || '运行中断');
  if(job.phase==='done') {
    const paths=Object.fromEntries(strategies.map(k=>[k,job.progress[k].trajectory]));
    if(!strategies.every(k=>paths[k]))throw new Error('评分完成，但缺少双策略轨迹');
    await replay(paths,token);
    if(token===serial){
      for(const k of strategies)if(!records.some(r=>r.batch===id && r.strategy===k))records.unshift({batch:id,strategy:k,task:job.task,url:paths[k]});
      lock(false);
    }
  }else{
    lock(true);timer=setTimeout(()=>poll(id,token).catch(err=>failure(err,token)),650);
  }
}
function failure(err,token) {
  if(token!==serial)return;
  $('error').textContent=err.message;$('status').textContent='本次记录未能完成加载或执行';lock(false);
}
async function openBatch(id) {
  clearTimeout(timer);const token=++serial;reset();lock(false);
  if(!id){$('status').textContent='该任务暂无双策略归档，可以现场运行。';return;}
  $('status').textContent='读取批次 '+id;
  try {
    if(/^[0-9a-f]{32}$/.test(id))await poll(id,token);
    else if(/^smoke-[a-f0-9]{32}$/.test(id)){
      const base='/smoke-runs/'+id.slice(6)+'/web/'+$('task').value+'/';
      await replay(Object.fromEntries(strategies.map(k=>[k,base+k+'/trajectory.json'])),token);
      if(token===serial)$('status').textContent='已加载本次冒烟轨迹 · '+id.slice(6);
    }else {
      await replay(groups(Number($('task').value)).get(id),token);
      if(token===serial)$('status').textContent='已加载归档 · '+id;
    }
  }catch(err){failure(err,token);}
}
function selectTask(preferred) {
  specification();options(Number($('task').value),preferred);openBatch($('batch').value);
}
$('run').onclick=async()=>{
  clearTimeout(timer);const token=++serial;lock(true);reset();$('status').textContent='正在提交任务…';
  const task=Number($('task').value);
  try{
    const job=await api('/api/web/runs',{task});
    options(task,job.id);
    history.replaceState(null,'','?'+new URLSearchParams({task,run:job.id}));
    await poll(job.id,token);
  }catch(err){failure(err,token);}
};
$('task').onchange=()=>{history.replaceState(null,'','?task='+$('task').value);selectTask();};
$('batch').onchange=()=>{history.replaceState(null,'','?'+new URLSearchParams({task:$('task').value,run:$('batch').value}));openBatch($('batch').value);};
$('step').onchange=()=>{pos=Number($('step').value);draw();};
$('prev').onclick=()=>{pos--;draw();};$('next').onclick=()=>{pos++;draw();};
$('jump').onclick=()=>{pos=first;draw();};$('side').onchange=draw;
(async()=>{
  const [catalog,items]=await Promise.all([api('/api/web/cases'),api('/api/web/trajectories')]);
  records=items;
  for(const item of catalog){cases.set(item.id,item);$('task').add(new Option(item.id+' · '+item.title,item.id));}
  $('task').value=cases.has(Number(query.get('task')))?query.get('task'):'9005';
  selectTask(query.get('run'));
})().catch(err=>{$('error').textContent='无法读取测试工作台：'+err.message;});
