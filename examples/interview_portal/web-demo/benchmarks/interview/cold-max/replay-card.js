function link(href, label) { const a=node("a",label); a.href=href; return a; }
async function replayCard(row, title, stepIndex) {
  const ev=await get(row.evidence), step=ev.trajectory.steps[stepIndex];
  const box=node("article");
  box.append(node("h3",title),node("p","第 "+row.trial+" 轮 · "+(row.cold?"评分器冷启动":"评分器热启动")+" · "+(row.side==="direct"?"直接策略":"检索辅助")+" · "+(row.first?"先跑":"后跑")));
  const facts=node("div"); facts.className="facts";
  for (const [label,value] of [["策略总耗时",ms(row.metrics.total)+" ms"],["FCP",ms(row.metrics.fcp)+" ms"],["验收",row.steps+" 步 · "+row.answer+" · "+(row.score===1?"通过":"失败")]]) {
    const f=node("div"); f.className="fact"; f.append(node("small",label),node("b",value)); facts.append(f);
  }
  box.append(facts);
  const budget=node("details");
  budget.append(node("summary","展开策略阶段耗时"),node("small","策略总耗时同时包括未单列的其余开销。"));
  for(const [key,label] of [["setup","上下文与开页"],["nav","导航与等菜单"],["firstFrame","首屏截图"],["operate","页面与检索"],["archive","后续截图归档"]]) {
    const val=row.metrics[key], line=node("div"); line.className="band";
    const rail=node("div"); rail.className="rail"; const fill=node("i"); fill.className="segment";
    fill.style.width=(100*val/row.metrics.total)+"%"; rail.append(fill);
    line.append(node("span",label),rail,node("span",ms(val)+" ms")); budget.append(line);
  }
  box.append(budget,node("h3",step.label));
  const frame=step.frames.after || step.frames.before;
  if(frame) {
    const img=node("img"); img.src=row.base+ev.images[frame]; img.alt=step.label+"的浏览器实拍"; box.append(img);
    const part=row.frames[Number(frame.slice(0,2))];
    const breakdown=part.captureMs!=null ? "捕获 "+ms(part.captureMs)+" / "+(part.mode==="link"?"链接暂存 ":"写入 ")+ms(part.writeMs)+" / 替换 "+ms(part.replaceMs) : "原生调用 "+ms(part.nativeMs)+" / 返回至保存 "+ms(part.afterNativeMs);
    box.append(node("p","截图 "+ms(part.hostMs)+" ms · "+breakdown+" ms"));
  }
  const details=node("details"); details.append(node("summary","任务状态、页面元素、动作参数与执行反馈"),node("pre",JSON.stringify({任务状态:step.task_state,页面元素:step.page_elements,动作参数:step.action,执行反馈:step.execution_feedback},null,2))); box.append(details);
  const links=node("div"); links.className="links"; links.append(link(row.trace,"下载原始 Trace"),link(row.evidence,"查看逐步证据与评分回执")); box.append(links);
  return box;
}
