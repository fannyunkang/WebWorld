const byId = id => document.getElementById(id);
const versions = ['before', 'after'];
const names = {before:'修复前', after:'修复后'};
const state = {kind:'hr', trial:0, step:1};
const trajectories = new Map();
let report;
let revision = 0;

function element(tag, text, cls) {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
}
function details(label, value) {
  const block = element('details');
  block.append(element('summary', label), element('pre', JSON.stringify(value, null, 2)));
  return block;
}
function stats(box, rows) {
  const fields = element('dl');
  for (const [label, value] of rows) fields.append(element('dt', label),element('dd', value));
  box.append(fields);
}
const ms = n => n == null ? '缺测' : n.toLocaleString('zh-CN', {maximumFractionDigits:2}) + ' ms';
function passed(n, total) {return n + ' / ' + total + '（' + (n*100/total).toFixed(0) + '%）';}
function median(values) {
  const numbers = values.filter(Number.isFinite).sort((a,b) => a-b);
  return numbers.length ? numbers[Math.ceil(numbers.length/2)-1] : null;
}
async function read(path) {
  const response = await fetch(path);
  if (!response.ok) throw Error('读取失败 '+path);
  return response.json();
}
function hrCard(box, batch) {
  const rows = batch.hr, r = rows[state.trial];
  stats(box, [
    ['年假明细通过率', passed(rows.filter(x=>!x.failures.length).length, rows.length)],
    ['完整回答 P50', ms(median(rows.map(x=>x.answerMs)))],
    ['本轮首个正文 / 完整回答', ms(r.firstMs)+' / '+ms(r.answerMs)],
    ['成功工具', r.tools.join('、') || '无'],
  ]);
  box.append(element('p', r.answer),element('p',r.failures.join('；') || '三项数值与工具回执均通过', r.failures.length?'result fail':'result pass'),
    element('small', 'Trace '+r.trace),element('h3','服务端 Trace','evidence'));
  for (const n of r.traceNodes) {
    const timing = n.duration_ms == null ? '' : ' · '+ms(n.duration_ms);
    const label = n.name + (n.summary.tool?' · '+n.summary.tool:'') +
      (n.summary.tool_call_count != null?' · 调用 '+n.summary.tool_call_count+' 次':'');
    box.append(details(label+timing,n));
  }
  box.append(details('客户端 SSE 时间线（毫秒）',r.events));
}
async function webCard(box, batch) {
  const jobs = batch.web, job = jobs[state.trial], direct = job.strategies.direct;
  const trajectoryPath = job.trajectory;
  if (!trajectories.has(trajectoryPath)) trajectories.set(trajectoryPath,read(trajectoryPath));
  const t = await trajectories.get(trajectoryPath);
  const step = t.steps[state.step];
  stats(box, [
    ['直接策略通过率',passed(jobs.filter(j=>j.strategies.direct.score===1).length,jobs.length)],
    ['双策略作业 P50',ms(median(jobs.map(j=>j.scoreCompleteMs)))],
    ['本轮提交至评分',ms(job.scoreCompleteMs)],['直接操作步数',direct.steps],
    ['直接策略动作耗时合计',ms(t.steps.slice(1,-1).reduce((total,s)=>total+s.execution_feedback.duration_ms,0))],
  ]);
  box.append(element('p','提交 '+direct.answer+' / 期望 '+direct.expected+' · '+(direct.score===1?'通过':direct.reason),
    direct.score===1?'result pass':'result fail'),element('small','运行 '+job.id));
  if (step) {
    box.append(element('h3',step.label,'evidence'));
    if (step.frames.after) {
      const img=element('img');
      img.src=new URL(step.frames.after,new URL(trajectoryPath,location.href)).href;
      img.alt=step.label+'完成后的真实浏览器画面';box.append(img);
    }
    box.append(element('p', '页面 '+step.task_state.url_after),
      details('任务状态',step.task_state),details('页面元素',step.page_elements),
      details('动作参数',step.action),details('执行反馈',step.execution_feedback));
  }
  const download=element('a','打开本轮完整 Trajectory');download.href=trajectoryPath;
  box.append(download);
}
async function render() {
  const token=++revision, isHR=state.kind==='hr';
  byId('title').textContent=isHR?'Qwen 如何取得本人的年假明细？':'直接策略为什么读到了另一种价格？';
  byId('cause').textContent=isHR?'旧版已将请求分给 LeaveAgent。模型可以跳过余额查询直接交卷，Trace 显示工具调用数为 0。':
    '旧版按单词重叠选分类。detective stories 与 Short Stories 共享 stories，导致首步进入错误书架。';
  byId('change').textContent=isHR?'修复后，查询余额数值时首轮须调用该子 Agent 的授权工具，取得回执后交给 Qwen 组织回答。':
    '修复后，直接策略用内置题材词表将 detective 归入 mystery，再匹配可见分类。匹配时忽略 stories 等泛称，多个候选并列时停止猜测。';
  byId('stepLabel').hidden=isHR;
  for (const b of document.querySelectorAll('[data-kind]')) b.setAttribute('aria-current',b.dataset.kind===state.kind?'page':'false');
  const cards=await Promise.all(versions.map(async version=>{
    const box=element('article'),batch=report.runs[version];
    box.append(element('h3',names[version]+' · 第 '+(state.trial+1)+' 轮'));
    if(isHR) hrCard(box,batch); else await webCard(box,batch);
    return box;
  }));
  if(token!==revision)return;
  byId('pair').replaceChildren(...cards);
  byId('scope').textContent=versions.map(v=>{
    const b=report.runs[v];
    return names[v]+'整批业务断言：HR '+b.hrPassed+'/'+b.hrTotal+'，网页 '+b.webPassed+'/'+b.webTotal;
  }).join('。')+'。网页每批另含 9001 对照，HR 每批另含规则模式、原年假问法和薪酬双角色。';
}
function showError(error){byId('pair').textContent='证据读取失败 · '+error.message;}
async function main(){
  report=await read('data.json');
  const h=report.host;
  byId('machine').textContent=h.processor+' · '+h.physicalCpu+' 核 · Qwen3 1.7B · '+h.browser+' · '+h.scorer;
  const smoke=report.regression;
  const good=smoke.rows.filter(r=>!r.failures.length).length;
  const fixed=smoke.rows.filter(r=>r.status==='已修复').length;
  byId('smoke').textContent='独立冒烟回归：'+good+'/'+smoke.rows.length+' 条业务检查通过，其中 '+fixed+' 条由失败转为通过。执行异常 '+smoke.errors.length+' 项。';
  ['观察页面','选择书架','读取价格','独立评分'].forEach((s,i)=>byId('step').add(new Option(s,i)));
  byId('step').value=String(state.step);
  byId('step').onchange=e=>{state.step=Number(e.target.value);render().catch(showError);};
  byId('trial').onchange=e=>{state.trial=Number(e.target.value);render().catch(showError);};
  for(const b of document.querySelectorAll('[data-kind]'))b.onclick=()=>{state.kind=b.dataset.kind;render().catch(showError);};
  await render();
}
main().catch(showError);
