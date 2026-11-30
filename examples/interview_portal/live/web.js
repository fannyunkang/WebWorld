const names = {direct:'直接操作',retrieval:'检索辅助'};
const phases = {queued:'已排队',running:'Chrome 正在操作',scoring:'校验两次提交',done:'对跑完成',error:'本轮中断'};
const panes = {};
let tasks = [], current = null, timer;
for (const [key,name] of Object.entries(names)) {
  const el = $('panel').content.firstElementChild.cloneNode(true);
  el.querySelector('h3').textContent = name;
  $('pair').append(el);
  panes[key] = {el,frame:0};
  for (const [selector,offset] of [['.prev',-1],['.next',1]]) {
    el.querySelector(selector).onclick = () => {panes[key].manual=true;panes[key].frame += offset; draw(key,false)};
  }
}
function draw(key,follow) {
  const {el} = panes[key], q = s => el.querySelector(s);
  const r = current?.progress[key] || {frames:[],steps:[],hits:[]};
  const last = r.frames.length-1;
  if (follow && !panes[key].manual) panes[key].frame = Math.max(0,last);
  const i = panes[key].frame, has = !!r.frames[i];
  const finished = r.score != null;
  let traceLink=q('.inspect-link');
  if(!traceLink){traceLink=node('a','检查本策略的 Trajectory ↗','inspect-link');q('.stage').after(traceLink)}
  traceLink.hidden=!r.trajectory;
  if(r.trajectory)traceLink.href='web.html?'+new URLSearchParams({batch:current.id,task:current.task,strategy:key,step:i})+'#trajectory';
  q('.tag').textContent = finished ? (r.score===1?'通过':'未通过') : r.started?'已启动':'待执行';
  q('.stage span').hidden = has; q('img').hidden = !has;
  if (has && q('img').getAttribute('src')!==r.frames[i]) {q('img').src=r.frames[i];q('img').alt=names[key]+'第 '+i+' 帧'}
  q('.prev').disabled = i<=0; q('.next').disabled = i>=last;
  q('.counter').textContent = has ? '第 '+i+' / '+last+' 步' : '尚无截图';
  q('.action').textContent = has ? (i===0?'起始页面':r.steps[i-1]?.label || '已捕获浏览器动作') : '';
  q('.answer').textContent = finished ? '提交结果　'+(r.answer??'未提交')+(typeof r.expected==='string'?'　·　预期 '+r.expected:'') : '提交结果　—';
  q('.reason').textContent = r.reason || '';
  q('details').hidden = !r.hits.length;
  q('details ul').replaceChildren(...r.hits.flat().map(h=>node('li',h.document+' · '+h.score)));
  const events=r.timeline||{};
  const icons={pending:'',running:'●',done:'✓',failed:'×'};
  const statusText={pending:'待执行',running:'进行中',done:'完成',failed:'失败'};
  q('.rail').replaceChildren(...Object.entries({context:'会话',observe:'观察',operate:'执行',submit:'提交',grade:'验收'}).map(([id,label])=>{
    const state=events[id]?.state||'pending',n=node('span',null,'rail-stage '+state);
    n.setAttribute('aria-label',label+' · '+statusText[state]);n.title=label+' · '+statusText[state];
    n.append(node('i',icons[state],'circle'),node('small',label));return n;
  }));
  const stages=[['context','建立独立浏览器会话'],['observe','打开页面并观察控件'],['operate','选择入口并执行页面动作'],
    ...Object.keys(events).filter(k=>k.startsWith('action-')).map(k=>[k,events[k].label]),
    ['submit','提交任务结果'],['grade','独立验收答案或访问路径']];
  const hints={context:'为当前策略创建独立上下文，记录网络访问与 Trace。',
    observe:'等待分类菜单或商城导航可见，保存第 0 帧。',
    operate:key==='direct'?'用任务词匹配页面上可见的入口，逐次点击、翻页或读取字段。':'用可见入口与操作手册匹配任务。书架名称精确命中时直接进入；需要检索时记录候选项。',
    submit:'提交读取到的字段或到达的页面，保留原始回答。',
    grade:'书店对照冻结的参考答案；官方商城按任务核对提交值或 HAR 中的导航事件。'};
  q('.timeline').replaceChildren(...stages.map(([id,label])=>{
    const e=events[id]||{},state=e.state||'pending',row=node('li',null,'step '+state);
    const icon=node('span',icons[state],'circle');
    icon.setAttribute('aria-label',statusText[state]);
    const body=node('div'),canJump=Number.isInteger(e.frame)&&!!r.frames[e.frame];
    const title=node(canJump?'button':'strong',label);
    if(canJump)title.onclick=()=>{panes[key].manual=true;panes[key].frame=e.frame;draw(key,false)};
    body.append(title);if(hints[id])body.append(node('small',hints[id]));if(e.detail)body.append(node('small',e.detail));
    row.append(icon,body);return row;
  }));
}
function describe() {
  const item = tasks.find(t=>t.id===Number($('task').value));
  $('goal').textContent = item?.goal || '';
  $('env').textContent = item?.family==='magento'?'官方 Magento 后台 · 需要本机商城服务':'公开书店冻结快照 · 可断网操作';
}
function busy(value) {$('run').disabled=value;$('task').disabled=value;$('example').disabled=value}
async function update(id) {
  try {
    current = await api('/api/web/runs/'+id);
    const ongoing = !['done','error'].includes(current.phase);
    $('headline').textContent=phases[current.phase];
    $('phase').textContent=(tasks.find(t=>t.id===current.task)?.title || '')+' · 运行 '+id.slice(0,8);
    $('error').textContent=current.message || '';
    $('report').hidden=!current.report;
    if(current.report) $('report').href=current.report;
    for(const key in panes) draw(key,true);
    busy(ongoing);
    if(ongoing) timer=setTimeout(()=>update(id),650);
  } catch(err) { $('error').textContent=err.message;busy(false) }
}
$('task').onchange = describe;
$('run').onclick = async () => {
  clearTimeout(timer);busy(true);$('error').textContent='';
  try {
    const {id}=await api('/api/web/runs',{task:Number($('task').value)});
    for(const pane of Object.values(panes)){pane.manual=false;pane.frame=0}
    sessionStorage.setItem('web-live-run',id);
    await update(id);
  } catch(err) {$('error').textContent=err.message;busy(false)}
};
(async()=>{
  try {
    tasks=await api('/api/web/tasks');
    for(const [family,label] of [['bookstore','书店快照'],['magento','官方商城']]){
      const group=node('optgroup');group.label=label;
      for(const task of tasks.filter(t=>t.family===family))group.append(new Option(task.id+' · '+task.title,task.id));
      $('task').append(group);
    }
    $('task').value='9002';describe();for(const key in panes)draw(key,true);busy(false);
    const id=sessionStorage.getItem('web-live-run');
    if(id){busy(true);await update(id);if(current){$('task').value=String(current.task);describe()}}
  } catch(err){$('error').textContent=err.message}
})();
$('example').onclick=async()=>{
  $('task').value='9002';describe();
  const id='9252960375954f959dd86ae9de6d1335';
  await update(id);
  if(current?.id===id){for(const k in panes){panes[k].manual=true;panes[k].frame=1;draw(k,false)}
    location.hash='flow';selectView();$('flow').scrollIntoView();}
};
(async()=>{
  try{
    const archive=await api('/web-demo/benchmarks/interview/results.json');
    for(const s of archive.summary.filter(s=>s.family==='bookstore')){
      const line=node('div',null,'metric-line'),bar=document.createElement('progress');
      bar.max=s.total;bar.value=s.passed;bar.setAttribute('aria-label',names[s.strategy]+'通过数');
      line.append(node('strong',names[s.strategy]),bar,node('span',s.passed+'/'+s.total+' 通过 · 平均 '+s.avg_steps+' 步'));
      $('bars').append(line);
    }
    const fixed=await api('fixed.json');
    const table=node('table'),head=node('tr');
    for(const v of ['执行方式','预先掌握的信息','通过 / 总数','9002 提交价格'])head.append(node('th',v));
    table.append(head);
    const ids=fixed[0].rows.map(r=>r.id);
    const methods=fixed.map(d=>[d.engine+' '+d.version+' 固定脚本','手写正确书架路径',d.rows]);
    for(const k of Object.keys(names)){
      const rows=archive.episodes.filter(r=>r.family==='bookstore'&&r.strategy===k&&ids.includes(r.id));
      methods.push(['Agent · '+names[k],k==='direct'?'可见菜单标签':'可见菜单与操作手册',rows.map(r=>({...r,passed:r.score===1}))]);
    }
    for(const [label,info,rows] of methods){
      const tr=node('tr');for(const v of [label,info,rows.filter(r=>r.passed).length+' / '+rows.length,rows.find(r=>r.id===9002)?.answer??'未提交'])tr.append(node('td',v));
      table.append(tr);
    }
    const wrap=node('div',null,'tablewrap');wrap.append(table);
    $('fixed').append(wrap,node('small','同一 Chrome 与书店快照，任务 '+ids.join('、')+'，每种方式每题一次。固定脚本预先写入正确路径；Agent 使用已归档的同题运行。这个对照衡量任务正确性。'));
  }catch(e){$('fixed').append(node('p','实验数据加载失败：'+e.message,'error'))}
})();
