"use strict";
const $ = id => document.getElementById(id);
const versions = ["control", "optimized"];
const labels = {direct: "直接操作", retrieval: "检索辅助"};
const phases = {fcp: "首次内容绘制 FCP", capture: "截图调用", fonts: "其中 · 等字体就绪",
  captureOther: "其中 · 其余截图调用", write: "JPEG 写入并原子替换"};
const ms = value => value.toFixed(1);
const cache = new Map();
let report, revision = 0;

function element(tag, text) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
}
function tableRow(title, values) {
  const row = element("tr"); row.append(element("th", title));
  for (const value of values) row.append(element("td", value));
  return row;
}
async function read(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(path + " · HTTP " + response.status);
  return response.json();
}
function summary() {
  const [before, after] = versions.map(v => report.batches[v].stats[$("cohort").value]);
  const rows = [];
  for (const [key, group] of [["firstFrame", "首屏截图"], ["total", "策略总耗时"]]) {
    for (const [stat, label] of [["p50", "P50"], ["p95", "P95"], ["firstPenalty", "先跑开销"]]) {
      const a = before.metrics[key][stat], b = after.metrics[key][stat];
      rows.push(tableRow(group + " · " + label, [a, b, b-a].map(v => ms(v) + " ms")));
    }
  }
  const rate = b => (100*b.passed/b.n).toFixed(0) + "%（" + b.passed + "/" + b.n + "）";
  rows.push(tableRow("独立评分通过率", [rate(before), rate(after),
    ms(100 * (after.passed/after.n - before.passed/before.n)) + " 个百分点"]));
  $("metrics").replaceChildren(...rows);
  $("parts").replaceChildren(...Object.entries(phases).map(([key, label]) => {
    const a = before.metrics[key], b = after.metrics[key];
    return tableRow(label, [ms(a.p50) + " / " + ms(a.p95), ms(b.p50) + " / " + ms(b.p95),
      ms(a.firstPenalty) + " → " + ms(b.firstPenalty)]);
  }));
  $("finding").textContent = "字体地址映射修复后，等字体造成的先跑开销从 " +
    ms(before.metrics.fonts.firstPenalty) + " 变为 " + ms(after.metrics.fonts.firstPenalty) + " 毫秒。";
}
function details(label, value) {
  const d = element("details"); d.append(element("summary", label), element("pre", JSON.stringify(value, null, 2))); return d;
}
async function card(version, trial, side) {
  const job = report.batches[version].jobs[trial-1], row = job[side];
  if (!cache.has(row.evidence)) cache.set(row.evidence, await read(row.evidence));
  const ev = cache.get(row.evidence), el = element("article");
  el.append(element("h3", version === "control" ? "优化前 · 原字体路径" : "优化后 · 修复字体路径"),
    element("p", "第 " + trial + " 轮 · " + labels[side] + (job.first === side ? "先跑" : "后跑") +
      " · 提交 " + row.answer + " · " + row.steps + " 步 · 评分 " + ev.receipt.score));
  const fig = element("figure"), img = element("img"), original = element("a");
  img.src = ev.images[ev.trajectory.steps[0].frames.after]; img.width = 1280; img.height = 850;
  img.alt = "第 " + trial + " 轮" + labels[side] + "真实书店首屏";
  original.href = img.src; original.append(img);
  fig.append(original, element("figcaption", "点击查看原图 · " + ev.firstFrame.bytes + " 字节 · JPEG 质量 62"));
  el.append(fig);
  const t = element("table");
  for (const [key, label] of Object.entries({firstFrame:"首屏截图", total:"策略总耗时", ...phases})) {
    const value = row.metrics[key];
    t.append(tableRow(label, [value === null ? "未记录" : ms(value) + " ms"]));
  }
  el.append(t, details("截图日志与字体 HTTP 回执", {screenshot:ev.screenshotTrace, paint:ev.firstFrame.paint,
    fonts:ev.fontRequests}), details("逐步轨迹与独立评分", {steps:ev.trajectory.steps, receipt:ev.receipt}));
  const links = element("div"); links.className = "links";
  for (const [label, href] of [["完整证据 JSON", row.evidence], ["本机原始 Trace",
    "/web-demo/live-runs/"+job.id+"/bookstore/"+side+"/9002/trace.zip"]]) {
    const a = element("a", label); a.href = href; links.append(a);
  }
  el.append(links); return el;
}
async function replay() {
  const current = ++revision;
  try {
    const cards = await Promise.all(versions.map(v => card(v, Number($("round").value), $("side").value)));
    if (revision === current) { $("cards").replaceChildren(...cards); $("message").textContent = ""; }
  } catch (e) {
    if (revision === current) $("message").textContent = "加载该轮证据失败 · " + e.message;
  }
}
async function init() {
  report = await read("data.json");
  $("round").replaceChildren(...report.batches.control.jobs.map(j => new Option("第 " + j.trial + " 轮", j.trial)));
  $("host").textContent = [report.host.processor, report.host.browser, report.host.scorer].join(" · ");
  $("cohort").onchange = () => {
    summary();
    if ($("cohort").value !== "both") { $("side").value = $("cohort").value; replay(); }
  };
  $("side").onchange = $("round").onchange = replay;
  summary(); await replay();
}
init().catch(e => { $("message").textContent = "加载评测失败 · " + e.message; });
