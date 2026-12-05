"""Grade completed episodes with WebArena-Verified and build a portable local dashboard."""
import phase_trace
IMPORT_START = phase_trace.start()
from contextlib import redirect_stdout, redirect_stderr
from time import perf_counter
import os
import traceback
import argparse
import sys
from collections import defaultdict, Counter
from importlib.metadata import version
import json
from trajectory import convert
from pathlib import Path
from statistics import mean

from webarena_verified import WebArenaVerified
from webarena_verified.api.internal.data_reader import WebArenaVerifiedDataReader
from webarena_verified.api.internal.evaluator import WebArenaVerifiedEvaluator
from webarena_verified.types.config import WebArenaVerifiedConfig
from webarena_verified.types.data import TaskSubset

HERE=Path(__file__).resolve().parent

def load(path): return json.loads(path.read_text(encoding="utf8"))
def save(path,data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")

def custom_dataset(tasks, gold):
    return [{"task_id":i,"intent_template_id":i,"sites":["shopping"],"start_urls":["__SHOPPING__"],
             "intent":g,"intent_template":g,"instantiation_dict":{},"revision":1,
             "eval":[{"evaluator":"AgentResponseEvaluator","results_schema":{"type":"array","items":{"type":"string"}},
                      "expected":{"task_type":"retrieve","status":"SUCCESS","retrieved_data":[gold[i]]}}]}
            for i,g in tasks.items()]

def failure(ep,payload):
    if payload["score"]==1: return ""
    msg=ep["error"]
    if "Page.goto" in msg or (not ep["steps"] and "Timeout" in msg): return "起始页面不可达"
    if "映射" in msg: return "没有匹配到可见入口"
    if "预算" in msg: return "超出步数预算"
    if "Timeout" in msg: return "等待页面或控件超时"
    if msg: return "执行异常"
    return "提交值或访问路径不符合验收条件"

def grade(root):
    grade_start = phase_trace.start()
    files=sorted(root.glob("*/*/*/episode.json"))
    if not files: raise ValueError("No episodes")
    episodes=[(p,load(p)) for p in files]
    tasks={e["id"]:e["goal"] for _,e in episodes if e["family"]!="magento"}
    gold={int(k):v["value"] for k,v in load(HERE/"book_gold.json")["cases"].items()}
    gold.update({9101:"P10",9102:"B18",9103:"NO_MATCH"})
    dataset=root/"custom_tasks.json"
    save(dataset,custom_dataset(tasks,gold))
    evaluators={}
    rows=[]
    for p,ep in episodes:
        family=ep["family"]; site=ep["start_url"]
        if family not in evaluators:
            conf=root/f"scorer-{family}.json"
            config={"environments":{"__SHOPPING_ADMIN__" if family=="magento" else "__SHOPPING__":{"urls":[site]}}}
            if family!="magento": config["test_data_file"]=str(dataset)
            save(conf,config)
            if family=="magento":
                evaluators[family]=WebArenaVerified(config=conf)
            else:
                cfg=WebArenaVerifiedConfig.from_file(conf)
                ids=sorted(tasks)
                subset=TaskSubset(task_ids=ids,checksum=TaskSubset.compute_checksum(ids))
                reader=WebArenaVerifiedDataReader(cfg,subset=subset)
                evaluators[family]=WebArenaVerifiedEvaluator(config=cfg,reader=reader)
        result=evaluators[family].evaluate_task(task_id=ep["id"],agent_response=p.parent/"agent_response.json",network_trace=p.parent/"network.har")
        payload=json.loads(result.model_dump_json())
        if str(payload["status"]).lower()=="error": raise RuntimeError(payload.get("error_msg") or str(payload)[:700])
        save(p.parent/"eval_result.json",payload)
        row=dict(ep,score=payload["score"],reason=failure(ep,payload),
                 path=p.parent.relative_to(root).as_posix(),initial=(p.parent/"00.jpg").exists())
        if family!="magento": row["expected"]=gold[ep["id"]]
        else: row["expected"]=next((ev.get("expected") for ev in payload.get("evaluators_results",[]) if ev.get("expected") is not None),None)
        rows.append(row)
        convert(p.parent,ep,payload["score"],row["expected"])
    groups=defaultdict(list)
    for r in rows: groups[r["family"],r["strategy"]].append(r)
    summary=[]
    for (family,strategy),items in groups.items():
        passed=[r for r in items if r["score"]==1]
        summary.append({"family":family,"strategy":strategy,"total":len(items),"passed":len(passed),
                        "success_pct":round(100*len(passed)/len(items),2),"avg_steps":round(mean(len(r["steps"]) for r in items),2),
                        "success_steps":round(mean(len(r["steps"]) for r in passed),2) if passed else None,
                        "failures":dict(Counter(r["reason"] for r in items if r["score"]!=1))})
    order={"magento":0,"bookstore":1,"webmcp":2}
    summary.sort(key=lambda s:(order[s["family"]],s["strategy"]))
    rows.sort(key=lambda r:(order[r["family"]],r["id"],r["strategy"]))
    previous=[]
    if root.name=="interview":
        for folder,label in [("paired","检索修改前 · 同一快照"),("round-01","第一次在线试跑 · 含网络故障")]:
            if (root.parent/folder/"index.html").is_file(): previous.append({"href":"../"+folder+"/index.html","label":label})
    out={"scorer":"webarena-verified "+version("webarena-verified"),"summary":summary,"episodes":rows,"previous":previous}
    save(root/"results.json",out)
    data=json.dumps(out,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    (root/"index.html").write_text((HERE/"dashboard.html").read_text(encoding="utf8").replace("/*RUN_DATA*/",data),encoding="utf8")
    phase_trace.finish(root, "scorer", "grade_and_archive", grade_start)
    print(json.dumps(summary,ensure_ascii=False))

def run_service():
    import_ms = (perf_counter() - IMPORT_START[1]) * 1000
    completed = 0
    for line in sys.stdin:
        root = Path(json.loads(line))
        ok = False
        with (root / "scoring.log").open("a", encoding="utf8") as log, redirect_stdout(log), redirect_stderr(log):
            try:
                save(root / "scorer-session.json", dict(pid=os.getpid(), warm=completed > 0,
                     importStart=IMPORT_START[0], sessionImportMs=import_ms))
                with (root / "scorer-phases.jsonl").open("a", encoding="utf8") as output:
                    stamp = phase_trace.start()[0] if completed else IMPORT_START[0]
                    output.write(json.dumps(dict(stage="scorer_import", start=stamp,
                                                 ms=0 if completed else import_ms)) + "\n")
                grade(root)
                completed += 1
                ok = True
            except Exception:
                traceback.print_exc()
        print(json.dumps(dict(id=root.name, ok=ok)), flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("run",type=Path,nargs="?")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--wait-for-browser", action="store_true",
                        help="Preload evaluator dependencies, then accept one ready signal on stdin")
    args=parser.parse_args()
    if args.serve:
        if args.run or args.wait_for_browser:
            parser.error("--serve accepts job paths on stdin")
        run_service()
        return
    if not args.run:
        parser.error("run directory required")
    root=args.run.resolve()
    phase_trace.finish(root, "scorer", "scorer_import", IMPORT_START)
    if args.wait_for_browser and sys.stdin.buffer.readline() != b"grade\n":
        raise SystemExit("Browser run did not authorize scoring")
    grade(root)

if __name__=="__main__": main()
