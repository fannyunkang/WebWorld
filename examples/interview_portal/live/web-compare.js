/* Compare business actions at the same ordinal, then the independent verdict. */
function alignTrajectory(direct, retrieval) {
  const phases = ['observe', 'action', 'evaluation'];
  const rows = [];
  for (const phase of phases) {
    const a = direct.steps.filter(s => s.task_state.phase === phase);
    const b = retrieval.steps.filter(s => s.task_state.phase === phase);
    for (let n = 0; n < Math.max(a.length, b.length); n++) {
      rows.push({direct:a[n], retrieval:b[n], label:phase === 'action' ? '操作 '+(n+1) : phase === 'observe' ? '初始观察' : '独立评分'});
    }
  }
  return rows;
}

function comparable(value) {
  if (Array.isArray(value)) return value.map(comparable);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.keys(value).sort().map(k => [k, comparable(value[k])]));
  }
  if (typeof value === 'string' && /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/)/.test(value)) {
    const url = new URL(value);
    return url.pathname.replace(/\/key\/[a-f0-9]{16,}(?=\/|$)/gi,'/key/{session}') + url.search + url.hash;
  }
  return value;
}
function difference(row) {
  const a = row.direct, b = row.retrieval;
  if (!a || !b) return '一侧没有对应步骤';
  const pairs = [
    ['动作选择',a.label,b.label], ['动作类型',a.action.type,b.action.type],
    ['动作参数',a.action.parameters,b.action.parameters],
    ['目标页面',a.task_state.url_after,b.task_state.url_after],
    ['执行状态',a.execution_feedback.status,b.execution_feedback.status],
    ['执行结果',a.execution_feedback.result,b.execution_feedback.result],
    ['错误反馈',a.execution_feedback.error,b.execution_feedback.error]
  ];
  const mismatch = pairs.find(([,x,y])=>JSON.stringify(comparable(x)) !== JSON.stringify(comparable(y)));
  return mismatch ? mismatch[0]+'不同' : '';
}
