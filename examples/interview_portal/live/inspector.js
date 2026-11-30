const trajectoryNames={direct:'直接操作',retrieval:'检索辅助',dom:'DOM 表单',webmcp:'原生 WebMCP'};
const familyNames={bookstore:'书店',magento:'Magento 后台',webmcp:'库存商品页'};
const phaseNames={observe:'初始观察',action:'执行动作',evaluation:'任务验收'};
const stateNames={succeeded:'执行成功',failed:'失败',passed:'通过',ungraded:'待验收'};
const methodNames={click:'点击元素',goto:'打开页面',selectOption:'选择选项',fill:'填写字段',innerText:'读取文本',getAttribute:'读取属性',evalOnSelectorAll:'读取元素集合',waitForSelector:'等待元素',evaluateExpression:'执行页面函数',evaluate:'独立评分',executeTool:'调用页面工具'};
const paramNames={selector:'定位器',name:'属性名',url:'目标地址',value:'输入值',options:'选项',strict:'严格匹配',timeout:'超时（ms）',state:'等待状态',waitUntil:'导航等待条件',arg:'传入参数',api:'工具接口',cap:'价格上限',kind:'商品类别',task_id:'任务编号'};
let catalog=[],taskLabels={},doc=null,activeURL='',stepIndex=0,side='after',loadSeq=0;
const initialQuery=new URLSearchParams(location.search);

function selectView(){
  const hash=location.hash.slice(1),view=hash==='flow'?'run':['comparison','visualization'].includes(hash)?'metrics':'trace';
  for(const [id,key] of [['trajectory','trace'],['runView','run'],['metricView','metrics']])$(id).hidden=view!==key;
  for(const a of document.querySelectorAll('.tabs a'))a.setAttribute('aria-current',a.dataset.view===view?'page':'false');
  document.title='WebWorld · '+({trace:'轨迹检查器',run:'现场对跑',metrics:'实验与模式比较'})[view];
  if(hash==='comparison')requestAnimationFrame(()=>$('comparison').scrollIntoView());
}
window.addEventListener('hashchange',selectView);selectView();
function options(el,values,selected){
  el.replaceChildren(...values.map(([v,title])=>new Option(title,v)));
  if(values.some(([v])=>v===selected))el.value=selected;
}
function selectBatch(task,strategy){
  const batch=catalog.filter(t=>t.batch===$('tb').value);
  const tasks=new Map(batch.map(t=>[String(t.task),familyNames[t.family]+' / '+t.task+' · '+(taskLabels[t.task]||'库存查询')]));
  options($('tt'),[...tasks].sort((a,b)=>Number(a[0])-Number(b[0])),String(task));
  const rows=batch.filter(t=>String(t.task)===$('tt').value);
  options($('ts'),rows.map(t=>[t.strategy,trajectoryNames[t.strategy]]),strategy);
  return rows.find(t=>t.strategy===$('ts').value);
}
function textValue(value){
  if(value==null)return '未记录';
  if(typeof value==='object')return JSON.stringify(value,null,2);
  return String(value);
}
function propertyGroup(title,rows){
  const section=node('section'),dl=node('dl');section.append(node('h4',title),dl);
  for(const [label,value] of rows){
    const text=textValue(value),dd=node('dd');
    if(text.length>220){const more=node('details');more.append(node('summary',text.slice(0,80)+'…'),node('pre',text));dd.append(more)}
    else dd.textContent=text;
    dl.append(node('dt',label),dd);
  }
  return section;
}
function renderFields(step){
  const action=step.action,calls=action.calls,call=calls.find(c=>c.id===$('call').value);
  const element=step.page_elements.find(e=>e.call_id===call?.id);
  const args=(action.type==='executeTool'&&call?.id===action.primary_call_id)?action.parameters:(call?.parameters||action.parameters);
  const feedback=step.execution_feedback;
  const items=element?[['定位器',element.selector],['标签',element.tag??'未记录'],['文本预览',element.text??'未记录'],
    ...Object.entries(element.attributes||{})]:[['目标',step.task_state.phase==='evaluation'?'评分器读取提交与证据':action.type==='executeTool'?'页面注册的工具接口':(call?'此调用未记录 DOM 定位器':'无 DOM 调用记录')]];
  const parameters=Object.entries(args).map(([k,v])=>[paramNames[k]||k,v]);
  const info=[['执行状态',stateNames[feedback.status]||feedback.status],['步骤耗时',feedback.duration_ms==null?'未计时':feedback.duration_ms+' ms']];
  if(call){info.push(['调用回执',call.error?call.error:call.result??(call.end_ms!=null?'已返回，无返回值':'未返回')])}
  if(feedback.error)info.push(['执行错误',feedback.error]);
  if(step.task_state.phase==='evaluation'){
    for(const [k,label] of [['submitted','实际提交'],['expected','预期'],['score','得分']])info.push([label,feedback.result[k]]);
  }else if(feedback.result!=null)info.push(['步骤结果',feedback.result]);
  $('fields').replaceChildren(
    propertyGroup('任务状态',[['任务 / 步骤',doc.task.id+' / '+step.index],['阶段',phaseNames[step.task_state.phase]],['步骤状态',stateNames[step.task_state.status]],['整题验收',stateNames[doc.status]],['操作前 URL',step.task_state.url_before],['操作后 URL',step.task_state.url_after]]),
    propertyGroup('页面元素',items),
    propertyGroup('动作参数',[['方法',call?.method||action.type],...(parameters.length?parameters:[['入参','无显式参数']])]),
    propertyGroup('执行反馈',info));
}
function renderFrame(){
  const s=doc.steps[stepIndex],path=s.frames[side];
  $('showAfter').setAttribute('aria-pressed',String(side==='after'));
  $('showBefore').setAttribute('aria-pressed',String(side==='before'));
  $('shot').hidden=!path;$('noShot').hidden=!!path;
  if(path)$('shot').src=new URL(path,new URL(activeURL,location.href)).href;
  else $('shot').removeAttribute('src');
  $('address').textContent=(side==='after'?s.task_state.url_after:s.task_state.url_before)||'未记录页面地址';
}
function renderStep(){
  const s=doc.steps[stepIndex],calls=s.action.calls;
  $('position').textContent=(stepIndex+1)+' / '+doc.steps.length;
  $('back').disabled=stepIndex===0;$('forward').disabled=stepIndex===doc.steps.length-1;
  $('actionKind').textContent=methodNames[s.action.type]||s.action.type;
  $('actionLabel').textContent=s.label;
  const f=s.execution_feedback;
  $('resultLine').textContent=s.task_state.phase==='evaluation'?'实际提交　'+textValue(f.result.submitted)+'　·　得分 '+textValue(f.result.score):
    [stateNames[f.status],f.duration_ms!=null?f.duration_ms+' ms':null].filter(Boolean).join('　·　');
  $('callLabel').hidden=!calls.length;
  options($('call'),calls.map(c=>[c.id,c.method+' · '+c.id]),s.action.primary_call_id);
  for(const [i,b] of [...$('stepList').children].entries())b.setAttribute('aria-current',String(i===stepIndex));
  renderFrame();renderFields(s);
}
function chooseStep(index){
  stepIndex=Math.max(0,Math.min(index,doc.steps.length-1));
  renderStep();
}
async function loadTrace(row,index=1){
  if(!row)return;
  const seq=++loadSeq;
  $('traceMessage').textContent='正在读取轨迹…';$('downloadTrace').hidden=true;
  try{
    const data=await api(row.url);if(seq!==loadSeq)return;
    doc=data;activeURL=row.url;side='after';
    $('inspector').hidden=false;$('traceMessage').textContent='';
    $('traceTitle').textContent=taskLabels[row.task]||data.task.goal;
    $('traceGoal').textContent=data.task.goal;
    $('traceGoal').hidden=$('traceTitle').textContent===data.task.goal;
    $('family').textContent=familyNames[row.family]+'　/　任务 '+row.task+'　/　'+trajectoryNames[row.strategy];
    $('verdict').textContent='任务'+(stateNames[data.status]||data.status);
    $('verdict').className='badge '+data.status;
    $('traceMeta').textContent='Chrome '+(data.browser||'未知');
    $('stepCount').textContent=(data.steps.length-2)+' 个动作';
    $('downloadTrace').href=row.url;$('downloadTrace').download='trajectory-'+row.task+'-'+row.strategy+'.json';$('downloadTrace').hidden=false;
    $('stepList').replaceChildren(...data.steps.map((s,i)=>{
      const b=node('button',null,'step-choice'),flag=node('span',s.task_state.status==='failed'?'×':s.task_state.status==='ungraded'?'○':'✓','step-icon '+s.task_state.status);
      const t=node('span');t.append(node('small',String(i).padStart(2,'0')+'　'+(methodNames[s.action.type]||s.action.type)),node('strong',s.label));
      b.append(flag,t);b.onclick=()=>chooseStep(i);return b;
    }));
    chooseStep(index);
  }catch(e){if(seq===loadSeq){$('traceMessage').textContent='加载轨迹失败 · '+e.message;$('inspector').hidden=true}}
}
async function catalogFor(batch,task,strategy,index){
  catalog=await api('/api/web/trajectories');
  const batches=[...new Set(catalog.map(t=>t.batch))];
  const labels={interview:'面试归档',paired:'检索修正前', 'round-01':'首次在线试跑'};
  options($('tb'),batches.map(b=>[b,labels[b]||'现场运行 · '+b.slice(0,8)]),batch);
  await loadTrace(selectBatch(task,strategy),index);
}
$('tb').onchange=()=>loadTrace(selectBatch($('tt').value,$('ts').value));
$('tt').onchange=()=>loadTrace(selectBatch($('tt').value,$('ts').value));
$('ts').onchange=()=>loadTrace(selectBatch($('tt').value,$('ts').value));
$('call').onchange=()=>renderFields(doc.steps[stepIndex]);
$('back').onclick=()=>chooseStep(stepIndex-1);$('forward').onclick=()=>chooseStep(stepIndex+1);
$('showBefore').onclick=()=>{side='before';renderFrame()};$('showAfter').onclick=()=>{side='after';renderFrame()};
(async()=>{try{
  const tasks=await api('/api/web/tasks');taskLabels=Object.fromEntries(tasks.map(t=>[t.id,t.title]));
  const i=Number(initialQuery.get('step')??1);
  await catalogFor(initialQuery.get('batch')||'interview',initialQuery.get('task')||9002,initialQuery.get('strategy')||'retrieval',Number.isInteger(i)?i:1);
}catch(e){$('traceMessage').textContent=e.message}})();
