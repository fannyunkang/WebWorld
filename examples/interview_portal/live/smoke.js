const names={hr:'HR 知识 Agent',web:'网页操作 Agent',bank:'银行材料 Agent'};
const states={queued:'待运行',running:'运行中',done:'已完成',error:'执行异常',interrupted:'已中断'};
const evidence={hr:'用例、回答与 Trace',web:'用例、双策略截图与评分',bank:'材料回执与双产品条款'};
const empty={
  hr:{planned:12,scope:'薪酬双角色、年假数值、多轮追问。'},
  web:{planned:6,scope:'任务 9001、9002、9005 的直接操作与检索辅助。'},
  bank:{planned:24,scope:'4 家企业、10 条材料补交与修正序列。'}
};
let timer;
let repairKey;

function passRate(rows){
  const passed=rows.filter(r=>r.passed).length;
  return rows.length ? passed+' / '+rows.length+'（'+(100*passed/rows.length).toFixed(1)+'%）' : '暂无判定';
}

async function repairColumn(report,title){
  const keys=['direct','retrieval'], labels=['直接操作','检索辅助'];
  const root='/smoke-runs/'+report.id+'/web/9005/';
  const docs=await Promise.all(keys.map(key=>api(root+key+'/trajectory.json')));
  if(!docs.every((doc,i)=>doc.task.id===9005 && doc.task.strategy===keys[i]))
    throw Error('9005 轨迹与策略不匹配');
  const divergence=alignTrajectory(...docs).find(row=>difference(row));
  const column=node('article'), heading=node('div',null,'heading');
  heading.append(node('h3',title),node('small',new Date(report.started).toLocaleString('zh-CN')));
  const all=Object.values(report.projects).flatMap(project=>project.rows);
  column.append(heading,node('small','批次 '+report.id),
    node('p','三项目通过率　'+passRate(all)),node('p','网页通过率　'+passRate(report.projects.web.rows)),
    node('p',divergence?'首次业务分歧 · '+divergence.label+'，'+difference(divergence):'首次业务分歧 · 无，两种策略的页面操作与评分一致','verdict'));
  for(const [i,doc] of docs.entries()){
    const actions=doc.steps.filter(s=>s.task_state.phase==='action');
    const grade=doc.steps.find(s=>s.task_state.phase==='evaluation')?.execution_feedback;
    const step=divergence ? divergence[keys[i]] : actions[0];
    const block=node('div',null,'repair-action');
    block.append(node('h4',labels[i]+' · '+actions.length+' 步 · 评分 '+(grade?.result?.score??'未评分')),
      node('p',step?.label||'此侧没有对应步骤'),node('small','最终提交　'+(grade?.result?.submitted??'未提交')));
    if(grade?.error)block.append(node('p',grade.error,'reason'));
    if(Array.isArray(doc.retrieval_hits)){
      const rounds=doc.retrieval_hits, hits=rounds[0]||[];
      block.append(node('small','手册检索 '+rounds.length+' 次'+(hits.length?' · 首位 '+hits[0].document+'（'+hits[0].score+'）':'')));
    }
    if(step?.frames.after){
      const fig=node('figure'), image=node('img');
      image.alt=title+' · '+labels[i]+' · '+step.label;
      image.src=root+keys[i]+'/'+encodeURIComponent(step.frames.after);
      fig.append(image,node('figcaption',(divergence?divergence.label:'操作 1')+' 后实拍'));
      block.append(fig);
    }
    column.append(block);
  }
  const link=node('a','逐步对照两种策略 →');
  link.href='/live/web-test.html?task=9005&run=smoke-'+report.id;column.append(link);
  return column;
}

async function drawRepair(current){
  const {before,verified}=$('verse').dataset;
  const key=current.state==='done' ? current.id : verified;
  if(repairKey===key)return;
  repairKey=key;
  const target=$('verse-pair');
  target.textContent='读取前后两批的轨迹与独立评分…';
  try{
    const get=id=>current.id===id?current:api('/smoke-runs/'+id+'/status.json');
    const [baseline,sample]=await Promise.all([get(before),get(verified)]);
    const after=current.state==='done' && current.started>=sample.started ? current : sample;
    const columns=await Promise.all([repairColumn(baseline,'修复前'),repairColumn(after,'修复后')]);
    if(key===repairKey)target.replaceChildren(...columns);
  }catch(err){if(key===repairKey)target.textContent='无法读取对照证据 · '+err.message;}
}
function entry(key,r){
  const div=node('div',null,'row');
  div.append(node('b',(r.passed?'✓ ':'× ')+r.case),node('small',r.mode),node('p',r.label));
  for(const reason of r.reasons)div.append(node('p',reason,'reason'));
  if(r.strict===false)div.append(node('p','严格断言差异 · '+r.strictReasons.join('、'),'meta'));
  const a=node('a',evidence[key]+' →');a.href=r.link;div.append(a);return div;
}
function draw(data){
  const projects=data?.projects||empty;
  let all=0,done=0,passed=0;
  const cards=[];
  for(const [key,p] of Object.entries(projects)){
    const rows=p.rows||[], good=rows.filter(r=>r.passed).length, bad=rows.filter(r=>!r.passed);
    all+=p.planned;done+=rows.length;passed+=good;
    const card=node('article');card.id=key;
    const head=node('div',null,'heading');head.append(node('h2',names[key]),node('small',states[p.state]||'待运行'));
    const pct=rows.length?(good/rows.length*100).toFixed(1)+'%':'—';
    const counts=node('div',null,'counts');counts.append(node('strong',pct),node('span','通过 '+good+' / 已判定 '+rows.length));
    const bar=node('progress');bar.max=p.planned;bar.value=rows.length;bar.setAttribute('aria-label','已判定进度');
    card.append(head,node('p',p.scope,'scope'),counts,bar,node('p','已判定 '+rows.length+' / 计划 '+p.planned+(p.current?' · '+p.current:''),'meta'));
    if(key==='hr' && rows.length)card.append(node('p','主指标按业务结果及 Trace 判定。严格断言通过 '+rows.filter(r=>r.strict).length+' / '+rows.length,'meta'));
    for(const err of p.errors||[])card.append(node('p',err,'reason'));
    if(bad.length){card.append(node('h3','失败原因'));for(const r of bad)card.append(entry(key,r));}
    else if(p.state==='done')card.append(node('p','本项目全部通过'));
    if(rows.length){
      const details=node('details');details.open=$(key)?.querySelector('details')?.open||false;
      details.append(node('summary','全部用例与证据（'+rows.length+'）'));
      for(const r of rows)details.append(entry(key,r));card.append(details);
    }
    cards.push(card);
  }
  $('projects').replaceChildren(...cards);
  $('total').textContent=done?'通过 '+passed+' / '+done+' · '+(100*passed/done).toFixed(1)+'%':'等待结果';
  $('coverage').textContent='已判定 '+done+' / '+all+'　·　失败 '+(done-passed)+'　·　未判定 '+(all-done);
  $('batch').textContent=data?states[data.state]+' · '+new Date(data.started).toLocaleString('zh-CN')+' · 批次 '+data.id:'暂无批次';
  $('start').disabled=data?.state==='running';
}
async function show(id){
  clearTimeout(timer);
  if(!/^[a-f0-9]{32}$/.test(id))throw Error('冒烟批次编号无效');
  const report=await api('/smoke-runs/'+id+'/status.json');
  if(report.id!==id)throw Error('批次编号与报告不一致');
  draw(report);
  drawRepair(report);
  if(report.state==='running')timer=setTimeout(()=>show(id).catch(fail),850);
}
function fail(err){$('error').textContent='加载失败 · '+err.message;$('start').disabled=false;}
async function start(){
  clearTimeout(timer);$('start').disabled=true;$('error').textContent='';
  try{const job=await api('/api/smoke/runs',{});history.replaceState(null,'','?run='+job.id);await show(job.id);}
  catch(err){fail(err);}
}
async function init(){
  draw(null);$('start').onclick=start;
  if(location.hash==='#start'){history.replaceState(null,'',location.pathname);await start();return;}
  const id=new URLSearchParams(location.search).get('run')||(await api('/api/smoke/latest')).id;
  if(id)await show(id);
}
init().catch(fail);
