const $ = id => document.getElementById(id);
const methods = {selenium:'Selenium 固定脚本',playwright:'Playwright 固定脚本',direct:'直接操作',retrieval:'检索辅助'};
const layouts = {original:'原布局',updated:'新布局'};
const titles = {9001:'旅行书架首本书名',9002:'侦探小说首本价格',9003:'诗集商品编码',9004:'浪漫小说第二页书名',9005:'用 verse 查询书名',9006:'科幻书架最低价',9007:'用 journeys 查询库存',9008:'悬疑书架第二页价格'};
let data, group, position=0, lastStep=0;
function el(tag, text, cls) {
  const n=document.createElement(tag);
  if(text!==undefined)n.textContent=text;
  if(cls)n.className=cls;
  return n;
}
function metricValue(r,key){return key==='passed'?100*r.passed/r.total:r[key];}
function renderChart(){
  const key=$('metric').value, max=key==='passed'?100:Math.max(...data.summary.map(r=>metricValue(r,key)),1);
  $('chart').replaceChildren();
  for(const [m,name] of Object.entries(methods)){
    const row=el('div',undefined,'chartrow'), series=el('div',undefined,'series');
    row.append(el('b',name),series);
    for(const layout of Object.keys(layouts)){
      const r=data.summary.find(r=>r.layout===layout&&r.method===m),value=metricValue(r,key);
      const track=el('div',undefined,'track'), bar=el('div',undefined,'bar '+layout);
      const label=key==='passed'?value+'% · '+r.passed+'/'+r.total:key==='avgSteps'?value+' 步':value+' ms';
      bar.style.width=100*value/max+'%';track.append(bar);
      const caption=el('span',label);caption.setAttribute('aria-label',layouts[layout]+' '+label);
      series.append(track,caption);
    }
    $('chart').append(row);
  }
}
function showStep(step){
  position=step;
  $('prev').disabled=step===0;$('next').disabled=step===lastStep;
  $('rail').replaceChildren();
  for(let i=0;i<=lastStep;i++){
    const b=el('button',i===0?'始':String(i));
    b.setAttribute('aria-label',i===0?'初始页面':'第 '+i+' 步');
    if(i===step)b.setAttribute('aria-current','step');
    b.onclick=()=>showStep(i);$('rail').append(b);
  }
  $('pair').replaceChildren();
  for(const m of ['direct','retrieval']){
    const run=group.runs[m], current=run.steps[step-1];
    const lane=el('article',undefined,'lane'), head=el('div');
    head.append(el('h3',methods[m]),el('p',step===0?'初始观察':current?.label||'该策略已结束'));
    const shot=el('img');
    shot.alt=methods[m]+' · '+(step===0?'初始页面':current?'动作后页面':'终态页面');
    shot.src=step===0?run.initial:current?.frame||run.steps.at(-1)?.frame||run.initial;
    const body=el('div');
    if(current){
      body.append(el('small','操作前 '+current.before),el('small','操作后 '+current.after));
      if(current.result!==undefined)body.append(el('p','提交值　'+current.result));
      body.append(el('small','动作耗时 '+current.ms+' ms'));
    }
    if(step===1 && run.hits.length){
      const hits=run.hits.flat();
      body.append(el('p','检索候选　'+hits.map(h=>h.document+' ('+h.score+')').join('、')));
    }
    if(step>=run.steps.length){
      body.append(el('strong',run.passed?'通过验收':'失败 · '+run.reason),
        el('p','实际 '+(run.answer??'未提交')+'　/　预期 '+group.expected));
      if(run.error)body.append(el('small',run.error));
    }
    lane.append(head,shot,body);$('pair').append(lane);
  }
}
function selectRun(){
  group=data.groups.find(g=>g.id===Number($('task').value)&&g.layout===$('layout').value);
  const task=data.tasks.find(t=>t.id===group.id);
  $('goal').textContent=group.id+' · '+task.goal;
  $('gold').textContent='独立验收值　'+group.expected;
  $('verdicts').replaceChildren();$('caseRows').replaceChildren();
  for(const [m,label] of Object.entries(methods)){
    const r=group.runs[m];
    const chip=el('span',label+' · '+(r.passed?'通过':'失败')+' · '+r.steps.length+' 步 · '+r.ms+' ms','chip'+(r.passed?'':' bad'));
    chip.title=r.reason||'通过验收';$('verdicts').append(chip);
    const tr=el('tr');
    for(const value of [label,r.answer??'未提交',r.steps.at(-1)?.label||'无动作',r.reason||'通过验收'])tr.append(el('td',value));
    $('caseRows').append(tr);
  }
  const d=group.divergence;
  $('fork').textContent=d?'首处分歧 · 第 '+d.step+' 步 · '+d.kind:'两条轨迹的动作与反馈一致';
  $('jump').disabled=!d;
  lastStep=Math.max(group.runs.direct.steps.length,group.runs.retrieval.steps.length);
  const url=new URL(location.href);url.searchParams.set('task',group.id);url.searchParams.set('layout',group.layout);
  history.replaceState(null,'',url);
  showStep(d?.step||0);
}
async function main(){
  const res=await fetch('results.json');if(!res.ok)throw Error('批次结果读取失败');
  data=await res.json();
  $('status').hidden=true;$('content').hidden=false;
  $('stamp').textContent=new Date(data.utc).toLocaleString('zh-CN');
  const runs=data.groups.flatMap(g=>Object.values(g.runs));
  const design=[['固定 '+data.tasks.length+' 道任务','书名、价格、编码、库存与分页'],['生成 2 套布局','原侧栏 / 顶部导航与分类改名'],['实跑 '+runs.length+' 次','每个任务 × 2 布局 × 4 方式'],['对齐 '+data.groups.length+' 组轨迹','比较动作、目标、页面和读值']];
  for(const [name,note] of design){const li=el('li');li.append(el('b',name),el('small',note));$('design').append(li);}
  $('provenance').textContent='Chrome '+runs[0].browser+' · Playwright '+data.versions.playwright+' · Selenium '+data.versions.selenium+' · 布局指纹 '+data.layoutHash.slice(0,12)+' · 答案指纹 '+data.goldHash.slice(0,12);
  const splits=data.groups.filter(g=>g.divergence).length;
  $('paired').textContent=data.groups.length+' 组配对中，'+splits+' 组出现轨迹分歧，'+(data.groups.length-splits)+' 组动作和执行反馈一致。';
  for(const r of data.summary){
    const tr=el('tr'), reasons=Object.entries(r.failures).map(([k,v])=>k+' × '+v).join('，');
    for(const v of [layouts[r.layout]+' / '+methods[r.method],r.passed+'/'+r.total,r.avgSteps,r.avgMs+' ms',reasons||'全部通过'])tr.append(el('td',v));
    $('numbers').append(tr);
  }
  const params=new URLSearchParams(location.search);
  for(const t of data.tasks)$('task').add(new Option(t.id+' · '+titles[t.id],t.id));
  $('task').value=data.tasks.some(t=>String(t.id)===params.get('task'))?params.get('task'):'9002';
  $('layout').value=Object.hasOwn(layouts,params.get('layout'))?params.get('layout'):'original';
  $('metric').onchange=renderChart;$('task').onchange=$('layout').onchange=selectRun;
  $('prev').onclick=()=>showStep(position-1);$('next').onclick=()=>showStep(position+1);
  $('jump').onclick=()=>showStep(group.divergence.step);
  renderChart();selectRun();
}
main().catch(e=>{$('status').hidden=false;$('status').textContent='报告未能显示：'+e.message;});
