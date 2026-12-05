"""Publish measured strategy spans, retrieval hits and independently scored replay evidence."""
import argparse
import json
from pathlib import Path
from statistics import median

from build_book_latency import HERE, SOURCE, capture, read

GROUPS = ("retrieval", "page", "archive")
STRATEGIES = ("retrieval", "direct")


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]


def package(job, folder, out):
    totals = {r["stage"]:r["ms"] for r in lines(folder / "browser-phases.jsonl")}
    build = lines(folder / "index-phases.jsonl")[0]["ms"]
    result = {"id":job["id"], "trial":job["trial"], "endMs":job.get("scoreCompleteMs"),
              "indexMs":build, "strategies":{}}
    for strategy in STRATEGIES:
        path = folder / "bookstore" / strategy / "9002"
        episode = read(path / "episode.json")
        spans = read(path / "strategy-spans.json")
        parts = {k:sum(s["ms"] for s in spans if s["group"] == k) for k in GROUPS}
        parts["other"] = round(totals[strategy]-sum(parts.values()),3)
        if parts["other"] < 0:
            raise ValueError(f"Overlapping spans in {path}")
        metrics = {**parts, "total":totals[strategy],
                   "firstFrame":next(s["ms"] for s in spans if s["operation"]=="screenshot")}
        row = job["strategies"][strategy]
        # The counterbalanced CLI experiment stores its reference in the scorer receipt.
        if "expected" not in row:
            row["expected"] = read(path / "trajectory.json")["steps"][-1]["execution_feedback"]["result"]["expected"]
        dest = out / "runs" / job["id"] / strategy
        hashes = capture(folder, dest, job, strategy)
        result["strategies"][strategy] = dict(**row,metrics=metrics,spans=spans,hits=episode["hits"],
                                              folder=dest.relative_to(out).as_posix(),rawSha256=hashes)
    return result


def build(root, out):
    src = SOURCE / "retrieval-latency"
    env, old = read(src / "host.json"), read(SOURCE / "book-latency/host.json")
    for key in ("processor","physicalCpu","logicalCpu","ramGiB","os","python","browser","stepBudget",
                "scorer","snapshotManifestHash"):
        if env[key] != old[key]:
            raise ValueError("Environment differs: "+key)
    report = {"host":env,"batches":{}}
    order = None
    for batch in ("control","optimized","order-control"):
        data = read(src / (batch+".json"))
        if batch == "order-control":
            selected = data
        else:
            sequence = [(r["trial"],r["task"]) for r in data["samples"]]
            if order is not None and sequence != order:
                raise ValueError("Workload order changed")
            order = sequence
            selected = [r for r in data["samples"] if r["task"]==9002]
        if [r["trial"] for r in selected] != [1,2,3]:
            raise ValueError(f"Missing trials in {batch}")
        jobs = [package(j,root / j["id"],out) for j in selected]
        summary = {}
        for strategy in STRATEGIES:
            rows = [j["strategies"][strategy] for j in jobs]
            summary[strategy] = {key:median(r["metrics"][key] for r in rows) for key in rows[0]["metrics"]}
            summary[strategy].update(passed=sum(r["score"]==1 for r in rows),
                                     steps=median(r["steps"] for r in rows))
        report["batches"][batch] = dict(jobs=jobs,summary=summary,indexP50=median(j["indexMs"] for j in jobs))
    (out / "data.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-root",type=Path,required=True)
    p.add_argument("--out",type=Path,default=HERE.parent / "web-demo/benchmarks/interview/retrieval-latency")
    args=p.parse_args()
    build(args.run_root,args.out)
