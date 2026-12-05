const $=id=>document.getElementById(id);
const cases={single:'单份有效',unsigned:'缺签章',corrected:'修正补交',sixty:'60 份',over_limit:'61 份上限',
  business_structured_leave_001:'本人年假',pair_leave_breakdown:'年假三字段',payroll_policy_hr:'薪酬 · HR',payroll_policy_employee:'薪酬 · 员工'};
const modes={'demo-rule-agent':'规则','qwen3:1.7b':'Qwen3 1.7B'};
let data;
function node(tag,text,cls){const el=document.createElement(tag);if(text!=null)el.textContent=text;if(cls)el.className=cls;return el;}
function ms(value){return value==null?'缺测':value.toLocaleString('zh-CN',{maximumFractionDigits:2})+' ms';}
function table(target,headers,rows){
  const wrap=node('div',null,'scroll'),t=node('table'),head=node('tr');
  headers.forEach(k=>head.append(node('th',k)));t.append(head);
  for(const row of rows){const tr=node('tr');row.forEach(v=>tr.append(node('td',v)));t.append(tr);}
  wrap.append(t);$(target).replaceChildren(wrap);
}
function facts(target,entries){
  $(target).replaceChildren();
  for(const [label,value] of entries){const f=node('div',null,'fact');f.append(node('small',label),node('b',value));$(target).append(f);}
}
function chart(target,items){
  const max=Math.max(1,...items.flatMap(i=>i.values).filter(Number.isFinite));$(target).replaceChildren();
  for(const {label,values} of items){
    const row=node('div',null,'barrow'),series=node('div',null,'series');row.append(node('b',label),series);
    for(const [i,value] of values.entries()){
      const track=node('div',null,'track'),bar=node('div',null,'bar'+(i||values.length===1?' dark':''));
      bar.style.width=(value==null?0:value/max*100)+'%';track.append(bar);series.append(track,node('span',ms(value)));
    }
    $(target).append(row);
  }
}
function tab(id){
  if(!['bank','hr','web'].includes(id))id='bank';
  document.querySelectorAll('section.view').forEach(s=>s.hidden=s.id!==id);
  for(const b of document.querySelectorAll('.tabs button'))b.setAttribute('aria-current',b.dataset.tab===id?'page':'false');
}
function go(id){history.replaceState(null,'','#'+id);tab(id);}
function renderBank(){
  const b=data.bank,t=b.tiers[$('tier').selectedIndex];
  $('loadContext').textContent='Locust '+b.locust+' · 每档 '+t.seconds+' 秒 · 预热 '+b.warmup+' 秒';
  chart('bankChart',b.tiers.map(t=>({label:t.users+' 用户',values:[t.timing.p50,t.timing.p95]})));
  $('bankSummary').textContent=b.smoke.passed+' / '+b.smoke.total+' 次材料全项通过。错误接受 '+b.smoke.FP+'/'+b.smoke.invalid+'，错误拒绝 '+b.smoke.FN+'/'+b.smoke.valid+'。';
  table('bankSmoke',['序列/步','场景','断言结果'],b.smokeRows.map(r=>[r.case+' / '+r.step,r.scenario,r.passed?'通过':r.failures.join('、')]));
  facts('bankFacts',[['采样请求',t.requests],['吞吐',t.rps+' 请求/秒'],['断言或请求失败',t.failed+' / '+t.requests],['P95',ms(t.timing.p95)]]);
  table('bankCases',['业务场景','请求数','HTTP 状态 × 次数','P50','P95','失败原因'],Object.entries(t.cases).map(([k,v])=>[
    cases[k]||k,v.requests,Object.entries(v.http).map(([code,n])=>code+' × '+n).join('，'),ms(v.timing.p50),ms(v.timing.p95),
    Object.keys(v.failures).length?Object.entries(v.failures).map(([s,n])=>s+' × '+n).join('，'):'全部符合预期']));
  table('bankWindows',['同档连续采样窗口','请求','失败','P95'],t.windows.map((w,i)=>[
    Math.round(i*t.seconds/3)+'–'+Math.round((i+1)*t.seconds/3)+' 秒',w.requests,w.failed,ms(w.timing.p95)]));
  const cpus=t.resources.map(r=>r.hostCpuPct);
  $('bankWindows').append(node('p','采样时门户进程 RSS '+(t.rss.length?t.rss.join('–')+' MiB':'缺测')+'；整机 CPU '+(cpus.length?Math.min(...cpus)+'–'+Math.max(...cpus)+'%':'缺测')+'。'));
}
function renderHR(){
  const h=data.hr;
  $('hrContext').textContent=h.rounds+' 轮独立会话 · '+h.rows.length+' 次正式问答 · '+h.warmups+' 次预热';
  chart('hrChart',h.groups.map(r=>({label:modes[r.model],values:[r.first.p50,r.answer.p50]})));
  table('hrStats',['模式','业务通过','首个有效 P50 / P95','完整回答 P50 / P95','done P50','有效计时数'],h.groups.map(r=>[
    modes[r.model],r.passed+' / '+r.n,ms(r.first.p50)+' / '+ms(r.first.p95),ms(r.answer.p50)+' / '+ms(r.answer.p95),ms(r.done.p50),r.answer.n]));
  $('hrRows').replaceChildren();
  for(const r of h.rows.filter(r=>$('hrFilter').value==='all'||r.failures.length)){
    const box=node('details',null,'sample'), ok=!r.failures.length;
    box.append(node('summary','第 '+r.trial+' 轮 · '+modes[r.model]+' · '+cases[r.case]+' · '+(ok?'通过':'失败')+' · '+ms(r.answerMs),ok?'pass':'fail'),
      node('p','首个正文 '+ms(r.firstMs)+' ('+(r.firstEvent||'缺失')+')　完整 '+ms(r.answerMs)+'　结束 '+ms(r.doneMs)),
      node('p','回答　'+(r.answer||'未收到')),node('p','成功工具　'+(r.tools.join('、')||'无')+'　引用　'+(r.citations.join('、')||'无')),
      node('p','判定　'+(r.failures.join('；')||'通过')),node('small','Trace　'+(r.trace||'缺失')),
      node('p',r.events.map(([name,at])=>name+' '+ms(at)).join(' → '),'muted'));$('hrRows').append(box);
  }
}
function renderWeb(){
  const w=data.web;
  $('webContext').textContent=w.rows.length+' 个双策略作业 · '+w.graded+' 条已评分轨迹';
  chart('webChart',w.rows.map(r=>({label:'R'+r.trial+' · '+r.task,values:[r.scoreCompleteMs]})));
  facts('webFacts',[['提交响应 P50',ms(w.submit.p50)],['评分完成 P50',ms(w.complete.p50)],['评分完成 P95',ms(w.complete.p95)],
    ['策略验收',w.passed+' / '+w.planned]]);
  $('webRows').replaceChildren();
  for(const r of w.rows){
    const passed=Object.values(r.strategies).filter(v=>v.score===1&&v.trajectory).length;
    const b=node('details',null,'sample');
    b.append(node('summary','R'+r.trial+' · '+r.task+' · '+ms(r.scoreCompleteMs)+' · '+(r.error?'作业失败':passed+'/2 策略通过'),passed===2?'pass':'fail'),
      node('p','运行 ID　'+(r.id||'未创建')),node('p','提交 '+ms(r.submitMs)+'　评分完成 '+ms(r.scoreCompleteMs)+'　客户端读到完成 '+ms(r.observedMs)));
    if(r.error)b.append(node('p',r.error,'fail'));
    for(const [k,v] of Object.entries(r.strategies))b.append(node('p',(k==='direct'?'直接':'检索辅助')+'　'+v.steps+' 步　实际 '+(v.answer??'未提交')+' / 预期 '+v.expected+'　'+(v.score===1&&v.trajectory?'通过':v.reason||'缺少轨迹或评分失败')));
    b.append(node('small',r.stages.map(s=>s.phase+' '+ms(s.seenMs)).join(' → ')));$('webRows').append(b);
  }
}
async function main(){
  const response=await fetch('data.json');if(!response.ok)throw Error('无法读取基线报告');
  data=await response.json();
  const {bank,hr,web,host}=data;
  $('content').hidden=false;
  $('machine').textContent=host.processor+' · '+host.physicalCpu+' 核 / '+host.logicalCpu+' 线程 · '+host.ramGiB+' GiB 内存 · '+new Date(hr.started).toLocaleDateString('zh-CN');
  const hrOK=hr.groups.reduce((n,g)=>n+g.passed,0);
  for(const [id,title,count,label] of [['bank','银行补件',bank.smoke.passed+'/'+bank.smoke.total,'材料断言通过'],['hr','HR 同题问答',hrOK+'/'+hr.rows.length,'回答通过'],['web','网页 Agent',web.passed+'/'+web.planned,'策略验收通过']]){
    const b=node('button');b.append(node('strong',title),node('b',count),node('small',label));b.onclick=()=>go(id);$('overview').append(b);
  }
  for(const t of bank.tiers)$('tier').add(new Option(t.users+' 个用户',t.users));
  $('tier').selectedIndex=bank.tiers.length-1;$('tier').onchange=renderBank;$('hrFilter').onchange=renderHR;
  for(const b of document.querySelectorAll('.tabs button'))b.onclick=()=>go(b.dataset.tab);
  renderBank();renderHR();renderWeb();tab(location.hash.slice(1));window.addEventListener('hashchange',()=>tab(location.hash.slice(1)));
  $('environment').textContent=host.os+' · Python '+host.python+' · httpx '+host.httpx+' · Qwen3 1.7B 本地已加载 / '+(host.modelThreads||'未知')+' 线程 · '+host.browser+' · '+host.scorer+' · Locust 闭环等待 '+bank.wait.join('–')+' 秒。';
  $('environment').append(node('p','模型清单 '+(host.modelManifestHash||'未知').slice(0,12)+' · 书店快照清单 '+(host.snapshotManifestHash||'未知').slice(0,12),'muted'));
  const rr=data.regression, counts={};
  for(const row of rr.rows)counts[row.status]=(counts[row.status]||0)+1;
  const regNew=rr.rows.filter(r=>['新增失败','失败原因变化'].includes(r.status)).length;
  $('regressionState').textContent='独立冒烟 '+rr.rows.length+' 条 · 新增或变化失败 '+regNew+' · 持续失败 '+(counts['持续失败']||0)+' · 执行异常 '+rr.errors.length;
  $('seeDiff').onclick=e=>{e.preventDefault();$('diff').open=true;$('diff').scrollIntoView();};
  const reasons=new Map();
  function recordFailure(project,reason,n=1){
    const name=project+' · '+reason;reasons.set(name,(reasons.get(name)||0)+n);
  }
  for(const t of bank.tiers)for(const [reason,n] of Object.entries(t.failures))recordFailure('银行',reason,n);
  for(const r of bank.smokeRows)if(!r.passed)recordFailure('银行材料',r.failures.join('、'));
  for(const r of hr.rows)if(r.failures.length)recordFailure('HR '+modes[r.model],r.failures.join('、'));
  for(const r of web.rows){
    if(r.error)recordFailure('网页作业',r.error);
    for(const [k,v] of Object.entries(r.strategies))if(v.score!==1||!v.trajectory)recordFailure('网页 '+(k==='direct'?'直接操作':'检索辅助'),v.reason||'缺少轨迹或评分失败');
  }
  if(reasons.size)table('reasons',['项目与失败证据','发生次数'],Array.from(reasons.entries()));
  else $('reasons').textContent='本批没有记录到失败。';
  $('diffSummary').textContent='独立冒烟复跑 · '+rr.rows.length+' 条 · '+Object.entries(counts).map(([k,v])=>k+' '+v).join(' / ');
  table('diffRows',['项目','回归用例','与基线比较','本轮失败原因'],rr.rows.map(r=>[
    ({bank:'银行',hr:'HR',web:'网页'})[r.project],r.case,r.status,r.failures.join('；')||'—']));
  for(const check of rr.operational||[])$('diffRows').append(node('p',check.check+' · HTTP '+(check.status??'缺测')+' · '+(check.passed?'符合预期':'失败')+' · '+check.detail,check.passed?'pass':'fail'));
  for(const error of rr.errors)$('diffRows').append(node('p',error,'fail'));
  const branch='interview/agent-workbenches-20261130';
  for(const [label,repo,path] of [['银行逐请求数据','LLaMA-Factory','LLaMA-Factory/examples/interview/performance/baseline.json'],
    ['HR 流式时间线','lnxx-hr-agent','examples/interview/performance/baseline.json'],['网页作业数据','WebWorld','examples/arena_lab/performance/baseline.json'],
    ['独立冒烟差异','WebWorld','examples/interview_portal/performance/smoke.json'],
    ['复跑与验收说明','WebWorld','examples/interview_portal/performance/README.md']]){
    const a=node('a',label);a.href='https://github.com/fannyunkang/'+repo+'/blob/'+branch+'/'+path;$('sources').append(a,'　');
  }
}
main().catch(e=>{$('machine').textContent='报告加载失败 · '+e.message;});
