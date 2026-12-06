"""Run the interview smoke suites via the same loopback APIs as the workbenches."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from threading import Lock, Thread
import time
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "smoke-runs"
BASE = "http://127.0.0.1:8766"
SUITES = {"payroll": 4, "leave": 6, "memory": 2}
WEB_TASKS = (9001, 9002, 9005)
PLAN = {"hr": (12, "薪酬双角色、年假三种问法、同会话追问；规则和 Qwen 各运行一次。"),
        "web": (6, "9001 书名、9002 价格、9005 书架别名；直接操作与检索辅助各运行一次。"),
        "bank": (24, "4 家企业的 10 条补件序列，核对收退、原因、双产品变化和条款。")}
ALLOWED = re.compile(r"smoke-runs/[a-f0-9]{32}/(?:status\.json|bank\.json|hr-(?:payroll|leave|memory)\.json|web/\d+/(?:direct|retrieval)/(?:trajectory\.json|\d{2}\.jpg))")
lock = Lock()
active = None


def now():
    return datetime.now(timezone.utc).isoformat()


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    for retry in range(25):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if retry == 24:
                raise
            time.sleep(.04)


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def request(path, body=None):
    req = Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                  headers={"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=20) as response:
        return json.load(response)


def run_job(path, payload, progress):
    job = request(path, payload)["id"]
    deadline = time.monotonic() + 650
    last = None
    while time.monotonic() < deadline:
        report = request(path + "/" + job)
        if report["phase"] == "done":
            return report
        if report["phase"] == "error":
            raise RuntimeError(report.get("message") or "执行器中断")
        state = (report["phase"], len(report.get("rows", [])))
        if state != last:
            progress(job, *state)
            last = state
        time.sleep(.7)
    raise TimeoutError("等待原用例完成超时，子批次 " + job)


def run_hr(folder, suite, progress):
    result = run_job("/api/hr/pairs", {"suite": suite, "repeats": 1}, progress)
    write(folder / f"hr-{suite}.json", result)
    rows = []
    for row in result["rows"]:
        business = row["business"]["passed"]
        reasons = [] if business is True else list(row["failures"]) or ["业务断言未通过或缺少判定"]
        if not row["turns"] or any(not t.get("trace") or not t.get("traceNodes") for t in row["turns"]):
            reasons.append("缺少本次请求的 Trace 节点")
        params = urlencode(dict(smoke=folder.name, run=result["id"], case=row["case"], model=row["model"]))
        rows.append(dict(case=row["case"], label=" → ".join(t["question"] for t in row["turns"]),
                         mode=row["role"]+" · "+row["model"], passed=not reasons, reasons=reasons,
                         strict=row["passed"], strictReasons=row["failures"], note=row["business"].get("note"),
                         link="/live/test-process.html?"+params))
    return rows


def run_web(folder, task, progress):
    result = run_job("/api/web/runs", {"task": task}, progress)
    rows = []
    for strategy, label in (("direct","直接操作"),("retrieval","检索辅助")):
        row = result["progress"][strategy]
        source = ROOT / "web-demo/live-runs" / result["id"] / "bookstore" / strategy / str(task)
        dest = folder / "web" / str(task) / strategy
        dest.mkdir(parents=True)
        trajectory = read(source / "trajectory.json")
        if trajectory["task"]["id"] != task or trajectory["task"]["strategy"] != strategy:
            raise ValueError("轨迹任务或策略与本次请求不符")
        frames = {f for step in trajectory["steps"] for f in step["frames"].values() if f}
        if not frames or not all(re.fullmatch(r"\d{2}\.jpg", f) for f in frames):
            raise ValueError("本次轨迹缺少可回放截图")
        for frame in frames:
            shutil.copyfile(source / frame, dest / frame)
        shutil.copyfile(source / "trajectory.json", dest / "trajectory.json")
        reasons = [] if row["score"] == 1 else [row["reason"] or "独立评分未通过"]
        rows.append(dict(case=str(task), label=trajectory["task"]["goal"], mode=label,
                         passed=not reasons, reasons=reasons, steps=len(row["steps"]), answer=row["answer"],
                         sourceRun=result["id"], link=f"/live/web-test.html?task={task}&run=smoke-{folder.name}"))
    return rows


def run_bank(folder, script):
    out = folder / "bank.json"
    proc = subprocess.run([sys.executable, "-B", str(script), "--portal", BASE, "--out", str(out)],
                          capture_output=True, timeout=360)
    if proc.returncode not in (0, 1) or not out.is_file():
        raise RuntimeError("银行验收脚本未产生完整报告：" + proc.stderr.decode(errors="replace")[-320:])
    report = read(out)
    rows = []
    for r in report["rows"]:
        reasons = [k for k,v in r["checks"].items() if not v]
        if not r.get("receipt"):
            reasons.append("缺少本次提交回执")
        params = urlencode(dict(smoke=folder.name, case=r["case"], step=r["step"]))
        rows.append(dict(case=f"{r['case']} / {r['step']}", label=r["scenario"]+" · "+r["docName"],
                         mode=r["companyName"], passed=r["passed"] and not reasons, reasons=reasons,
                         link="/live/bank.html?"+params+"#acceptance"))
    return rows


def worker(folder, report, bank_script):
    global active
    path = folder / "status.json"
    try:
        for name, project in report["projects"].items():
            project["state"] = "running"
            work = SUITES.items() if name == "hr" else [(t,2) for t in WEB_TASKS] if name == "web" else [("材料验收",24)]
            for key, planned in work:
                project["current"] = str(key)
                write(path, report)
                def progress(job, phase, completed):
                    project["current"] = f"{key} · {phase} · {job[:8]}" + (f" · {completed}/{planned}" if name=="hr" else "")
                    write(path, report)
                try:
                    if name == "hr":
                        rows = run_hr(folder, key, progress)
                    elif name == "web":
                        rows = run_web(folder, key, progress)
                    else:
                        rows = run_bank(folder, bank_script)
                    project["rows"].extend(rows)
                    if len(rows) != planned:
                        raise ValueError(f"预期 {planned} 条，实际 {len(rows)} 条")
                except Exception as exc:
                    project["errors"].append(f"{key} · {exc}")
            project["current"] = ""
            project["state"] = "error" if project["errors"] else "done"
            write(path, report)
        report["state"] = "done"
    finally:
        if report["state"] != "done":
            report["state"] = "interrupted"
        report["finished"] = now()
        try:
            write(path, report)
        finally:
            with lock:
                active = None


def start(bank_script):
    global active
    with lock:
        if active:
            return {"id": active}
        uid = uuid4().hex
        folder = RUNS / uid
        folder.mkdir(parents=True)
        report = dict(id=uid, started=now(), state="running", projects={
            name: dict(planned=count, scope=scope, current="", state="queued", rows=[], errors=[])
            for name,(count,scope) in PLAN.items()})
        write(folder / "status.json", report)
        active = uid
        try:
            Thread(target=worker, args=(folder,report,bank_script), daemon=True).start()
        except Exception:
            active = None
            raise
        return {"id": uid}


def latest():
    paths = sorted(RUNS.glob("*/status.json"), key=lambda p:p.stat().st_mtime, reverse=True)
    return {"id": paths[0].parent.name if paths else None}


def recover():
    for path in RUNS.glob("*/status.json"):
        report = read(path)
        if report["state"] == "running":
            report.update(state="interrupted", finished=now())
            for p in report["projects"].values():
                if p["state"] != "done" and p["state"] != "error":
                    p.update(state="error", current="")
                    p["errors"].append("首页服务已重启，本项未完成")
            write(path,report)
