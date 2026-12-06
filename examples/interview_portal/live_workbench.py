"""One fresh browser pair per interview run, with progress read from its artifacts."""
import atexit
from contextlib import ExitStack
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
from time import sleep
import sys
from threading import Lock, Thread
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
LAB = ROOT.parent / "arena_lab"
RUNS = ROOT / "web-demo/live-runs"
SCORER = os.environ.get("WEBARENA_PYTHON",sys.executable)


TITLES = {
    9001:"旅行书架首页的第一本书",9002:"查找侦探小说书架首本书的价格",
    9003:"查询诗集的商品编码",9004:"翻到浪漫小说第二页读取书名",
    9005:"用 verse 查找诗歌书架",9006:"找出科幻书架的最低价格",
    9007:"用 journeys 查找旅行书库存",9008:"查询悬疑书架第二页的价格",
    157:"打开所有客户列表",344:"查询商城累计评论数",
    374:"打开 Magento Blank 主题设置",375:"打开 Magento Luma 主题设置",
}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


TASKS = {t["id"]:dict(id=t["id"],family=family,title=TITLES[t["id"]],goal=t["goal"])
         for family,file in [("bookstore","tasks.json"),("magento","magento_tasks.json")]
         for t in read(LAB / file)}
gate = Lock()
sys.path.insert(0, str(LAB))
from scoring_worker import ScoringWorker
price_scorer = ScoringWorker()
atexit.register(price_scorer.close)


def manifest(folder, task, phase, message=""):
    path = folder / "job.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(id=folder.name, task=task, phase=phase, message=message,
                                   updated=datetime.now(timezone.utc).isoformat()),
                              ensure_ascii=False),encoding="utf8")
    # A simultaneous status read can briefly hold the destination open on Windows.
    for attempt in range(20):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            sleep(0.05)


def execute(folder, task):
    env = dict(os.environ,PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",NO_PROXY="localhost,127.0.0.1")
    try:
        family = TASKS[task]["family"]
        if family=="bookstore" and not (LAB/"book-snapshot/index.html").is_file():
            raise RuntimeError("请在 WebWorld 根目录先执行 python examples/arena_lab/freeze_pages.py 准备书店快照")
        commands = [
            ("running",[sys.executable,LAB/"bench.py","--out",folder,"--suites",family,
                        "--task",str(task),"--book-snapshot"]),
            ("scoring",[SCORER,LAB/"score.py",folder]),
        ]
        with ExitStack() as resources:
            scorer = None
            if task == 9002:
                price_scorer.start(SCORER, LAB, env)
            elif family == "bookstore":
                # Import in an isolated process while the browser runs. No result is
                # read until bench exits successfully and its Trace and HAR are closed.
                log = resources.enter_context((folder / "scoring.log").open("w", encoding="utf8"))
                scorer = resources.enter_context(subprocess.Popen(
                    [SCORER, LAB / "score.py", folder, "--wait-for-browser"], cwd=ROOT,
                    env=env, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                ))
                resources.callback(scorer.kill)
            for phase, command in commands:
                manifest(folder,task,phase)
                if phase == "scoring" and task == 9002:
                    price_scorer.grade(folder)
                    continue
                if phase == "scoring" and scorer is not None:
                    scorer.communicate(input=b"grade\n", timeout=180)
                    result = scorer
                else:
                    with (folder / (phase+".log")).open("w",encoding="utf8") as log:
                        result = subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
                if result.returncode:
                    lines = (folder/(phase+".log")).read_text(encoding="utf8",errors="replace").splitlines()
                    detail = next((s.strip() for s in reversed(lines) if "Error" in s), lines[-1] if lines else "")
                    hint = "请确认本机 Magento 已在 7780 端口启动，或选择书店任务。" if family=="magento" and phase=="running" else ""
                    raise RuntimeError(hint+detail[:270])
        if len(read(folder/"results.json")["episodes"]) != 2:
            raise RuntimeError("本轮未生成完整的双策略结果")
        manifest(folder,task,"done")
    except Exception as exc:
        manifest(folder,task,"error",str(exc)[:400])
    finally:
        gate.release()


def start(task):
    if type(task) is not int or task not in TASKS:
        raise ValueError("请选择列表中的浏览器任务")
    if not gate.acquire(blocking=False):
        raise BlockingIOError("本机已有任务正在运行，请稍后再试")
    try:
        folder = RUNS / uuid4().hex
        folder.mkdir(parents=True)
        manifest(folder,task,"queued")
        Thread(target=execute,args=(folder,task),daemon=True).start()
        return {"id":folder.name}
    except Exception:
        gate.release()
        raise


def recover():
    for path in RUNS.glob("*/job.json"):
        job = read(path)
        if job["phase"] not in ("done","error"):
            manifest(path.parent,job["task"],"error","上次服务已退出，请重新运行。")


def status(run_id):
    if not re.fullmatch(r"[0-9a-f]{32}",run_id) or not (RUNS/run_id/"job.json").is_file():
        raise KeyError("找不到运行记录")
    folder = RUNS / run_id
    job = read(folder/"job.json")
    task = TASKS[job["task"]]
    prefix = "/web-demo/live-runs/"+run_id+"/"
    rows = {r["strategy"]:r for r in read(folder/"results.json")["episodes"]} if job["phase"]=="done" else {}
    progress = {}
    for strategy in ("direct","retrieval"):
        path = folder/task["family"]/strategy/str(task["id"])
        pictures = sorted(path.glob("[0-9][0-9].jpg"))
        row = rows.get(strategy,{})
        relative = path.relative_to(folder).as_posix()+"/"
        events={}
        journal=path/"events.jsonl"
        if journal.is_file():
            for line in journal.read_text(encoding="utf8").splitlines():
                try:event=json.loads(line)
                except ValueError:continue
                events[event["key"]]=event
        elif row:  # Replay an older run from its stored evidence.
            if pictures:events["observe"]=dict(state="done",frame=0)
            for i,s in enumerate(row["steps"],1):
                events[f"action-{i}"]=dict(label=s["label"],state="done" if s["ok"] else "failed",frame=i,detail=str(s["ms"])+" ms")
            events["context"]=dict(state="done")
            events["operate"]=dict(state="failed" if row.get("error") else "done")
            if row.get("answer") is not None:events["submit"]=dict(state="done",detail=str(row["answer"]))
        if row:
            events["grade"]=dict(state="done" if row["score"]==1 else "failed",
                                 detail=row.get("reason") or "评分器已验收")
        elif job["phase"]=="scoring":events["grade"]=dict(state="running")
        progress[strategy] = dict(frames=[prefix+relative+p.name for p in pictures],
            trajectory=prefix+relative+"trajectory.json" if (path/"trajectory.json").exists() else None,
            timeline=events,expected=row.get("expected"),
            started=path.is_dir(),steps=row.get("steps",[]),answer=row.get("answer"),
            score=row.get("score"),reason=row.get("reason") or row.get("error"),hits=row.get("hits",[]))
    return dict(**job,progress=progress,report=prefix+"index.html" if rows else None)


def trajectory_catalog():
    batches=[ROOT/"web-demo/benchmarks"/name for name in ("workbench-check","interview","paired","round-01")]
    batches.extend(sorted(RUNS.glob("*"),key=lambda p:p.stat().st_mtime,reverse=True))
    items=[]
    for batch in batches:
        for file in sorted(batch.glob("*/*/*/trajectory.json")):
            family,strategy,tid,_=file.relative_to(batch).parts
            if not tid.isascii() or not tid.isdecimal():
                continue  # Performance archives may contain run IDs at this depth.
            items.append(dict(batch=batch.name,family=family,strategy=strategy,task=int(tid),
                              url="/"+file.relative_to(ROOT).as_posix()))
    return items
