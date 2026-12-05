"use strict";
const $ = id => document.getElementById(id);
const titles = {control: "优化前 · 公网脚本", optimized: "优化后 · 本机脚本"};
const labels = {total: "策略总耗时", firstFrame: "首屏截图", page: "页面操作", lookup: "检索", remainingArchive: "其余归档", other: "上下文与其他"};
const strategies = {direct: "直接操作", retrieval: "检索辅助"};
const sec = ms => (ms / 1000).toFixed(3) + " 秒";
const evidence = new Map();
let report, revision = 0;

function node(tag, text) {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  return n;
}
async function read(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(url + " · HTTP " + res.status);
  return res.json();
}
function details(parent, title, data) {
  const d = node("details");
  d.append(node("summary", title), node("pre", JSON.stringify(data, null, 2)));
  parent.append(d);
}
function link(parent, label, href) {
  const a = node("a", label);
  a.href = href;
  parent.append(a);
}
function card(name, job, side, position, stepIndex, ev) {
  const el = node("article"), row = job[side], stats = report.batches[name].bySide[side][position];
  el.append(node("h3", titles[name]));
  const metrics = node("div");
  metrics.className = "stats";
  for (const [label, value] of [
    ["策略 P50", sec(stats.p50)], ["策略 P95", sec(stats.p95)],
    ["独立评分通过率", (100 * stats.passed / stats.n).toFixed(0) + "%（" + stats.passed + "/" + stats.n + "）"],
    ["实际动作步数", stats.steps.join(" / ") + " 步"]
  ]) {
    const item = node("div");
    item.append(node("small", label), node("b", value)); metrics.append(item);
  }
  el.append(metrics, node("h3", "第 " + job.trial + " 轮 · " + strategies[job.first] + "先跑"));
  const step = ev.trajectory.steps[stepIndex];
  el.append(node("p", "提交 " + row.answer + " · 期望 " + row.expected + " · 评分 " + ev.receipt.score));
  const frame = step.frames.after || step.frames.before;
  if (frame) {
    const img = node("img");
    img.src = ev.images[frame]; img.alt = step.label + "的真实浏览器截图"; el.append(img);
  }
  el.append(node("p", step.label + " · " + step.task_state.status));
  const spans = node("table");
  spans.className = "stage-table";
  const scale = Math.max(...Object.keys(titles).map(version =>
    report.batches[version].jobs.find(j => j.trial === job.trial)[side].metrics.total));
  for (const [key, label] of Object.entries(labels)) {
    const tr = node("tr"), value = node("td", row.metrics[key].toFixed(2) + " ms");
    const meter = node("progress");
    meter.className = "stage-meter"; meter.max = scale; meter.value = row.metrics[key];
    meter.setAttribute("aria-label", label + "耗时");
    value.append(meter); tr.append(node("th", label), value); spans.append(tr);
  }
  el.append(spans);
  details(el, "当前步骤的状态、元素、动作与反馈", step);
  details(el, "浏览器分段、检索命中与脚本请求", {spans: ev.spans, hits: ev.hits, scriptRequests: ev.scriptRequests});
  const links = node("div"); links.className = "links";
  link(links, "完整轨迹与评分回执", row.evidence);
  link(links, "本机原始 Trace", "/web-demo/live-runs/" + job.id + "/bookstore/" + side + "/9002/trace.zip");
  el.append(links);
  return el;
}
async function render() {
  const current = ++revision;
  try {
    const side = $("strategy").value, position = $("position").value, step = Number($("step").value);
    const cards = await Promise.all(Object.keys(titles).map(async name => {
      const j = report.batches[name].jobs.find(job => job.trial === Number($("trial").value));
      const path = j[side].evidence;
      if (!evidence.has(path)) evidence.set(path, await read(path));
      return card(name, j, side, position, step, evidence.get(path));
    }));
    if (current === revision) $("cards").replaceChildren(...cards);
  } catch (error) {
    if (current === revision) $("cards").textContent = "读取本轮证据失败 · " + error.message;
  }
}
function selectTrials() {
  const previous = $("trial").value, side = $("strategy").value, position = $("position").value;
  const rows = report.batches.control.jobs.filter(j => position === "all" || (side === j.first) === (position === "first"));
  $("trial").replaceChildren(...rows.map(j => new Option("第 " + j.trial + " 轮", j.trial)));
  if (rows.some(j => String(j.trial) === previous)) $("trial").value = previous;
  render();
}
async function init() {
  report = await read("data.json");
  const {control, optimized} = report.batches, initial = control.gaps.total;
  $("finding").textContent = "上次固定检索先跑，两种策略的 P50 相差约 317 ms。本次优化前，检索先跑时平均慢 " +
    initial.retrievalFirst.toFixed(0) + " ms，直接先跑时直接策略平均慢 " + (-initial.directFirst).toFixed(0) +
    " ms。平衡顺序后的平均策略差为 " + initial.balanced.toFixed(1) + " ms。将同版本的阻塞脚本随快照本机提供后，先跑开销由 " +
    initial.firstPenalty.toFixed(0) + " 降至 " + optimized.gaps.total.firstPenalty.toFixed(0) + " ms。";
  if (control.firstScriptP50 !== null && optimized.firstScriptP50 !== null) {
    $("network").textContent = "HAR 显示，每个独立会话第一次请求 jQuery 的 P50 从 " +
      control.firstScriptP50.toFixed(1) + " 降至 " + optimized.firstScriptP50.toFixed(1) +
      " ms。这个请求属于页面加载，不能和页面操作耗时重复相加。";
  }
  for (const [key, label] of Object.entries(labels)) {
    const tr = node("tr");
    tr.append(node("th", label));
    for (const metric of ["firstPenalty", "balanced"])
      for (const batch of [control, optimized]) tr.append(node("td", batch.gaps[key][metric].toFixed(2)));
    $("gaps").append(tr);
  }
  $("host").textContent = [report.host.processor, report.host.os, report.host.browser, report.host.scorer].join(" · ");
  for (const id of ["strategy", "position"]) $(id).addEventListener("change", selectTrials);
  for (const id of ["trial", "step"]) $(id).addEventListener("change", render);
  selectTrials();
}
init().catch(e => { $("finding").textContent = "读取评测数据失败 · " + e.message; });
