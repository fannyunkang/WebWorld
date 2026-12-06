"""Publish task 9002's nearest-rank P95 and a matched, median warm comparator."""
import argparse
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import median
from zipfile import ZipFile

from build_cold_max import HERE, SOURCE, read, run_group, save, summarize


def total(row):
    return row["metrics"]["total"]


def matched(rows):
    ordered = sorted(rows, key=total)
    slow = ordered[ceil(.95 * len(ordered))-1]
    pool = [r for r in rows if r is not slow and not r["cold"]
            and (r["side"], r["first"]) == (slow["side"], slow["first"])]
    center = median(map(total, pool))
    normal = min(pool, key=lambda r:(abs(total(r)-center), r["trial"]))
    return dict(p95=slow, normal=normal, maximum=ordered[-1], matches=len(pool), median=center)


def archive(row, root, out):
    folder = root / row["id"] / "bookstore" / row["side"] / "9002"
    raw = (folder/"trace.zip").read_bytes()
    evidence = read(out/row["evidence"])
    if sha256(raw).hexdigest() != evidence["rawSha256"]["trace.zip"]:
        raise ValueError("Mismatched trace: " + row["id"])
    row["trace"] = f"traces/{row['id']}-{row['side']}.zip"
    (out/row["trace"]).write_bytes(raw)
    with ZipFile(folder/"trace.zip") as z:
        row["nativeTraceBytes"] = z.getinfo("trace.trace").file_size


def stats(rows):
    return dict(n=len(rows), exactFrames=3*len(rows)-sum(len(r["frameDifferences"]) for r in rows), passed=sum(r["score"]==1 for r in rows),
                total=dict(**summarize(list(map(total,rows))), maximum=max(map(total,rows))),
                fcp=summarize([r["metrics"]["fcp"] for r in rows]))


def build(src, root, out, candidates):
    history = read(out/"data.json")
    previous = matched([r for r in history["groups"]["formal"] if r["arm"]==1])
    report = dict(historical=previous, batches={}, totalLimit=1123.28, fcpLimit=200)
    for candidate in candidates:
        jobs = read(src/(candidate+".json"))
        if len(jobs)!=40 or len({j["id"] for j in jobs})!=40:
            raise ValueError("Expected 40 distinct paired jobs")
        for j in jobs:
            env = read(root/j["id"]/"environment-bookstore.json")
            result = read(root/j["id"]/"results.json")
            if (env["browser"] != history["host"]["browser"] or env["step_budget"] != 8
                    or result["scorer"] != history["host"]["scorer"]):
                raise ValueError(f"Runtime mismatch in {j['id']}")
        rows = run_group(jobs,root,out,"p95",profiles=("viewport",candidate))
        arms = [[r for r in rows if r["arm"]==a] for a in (0,1)]
        pairs = [matched(arm) for arm in arms]
        for pair in [previous,*pairs]:
            for key in ("p95","normal","maximum"):
                archive(pair[key],root,out)
        metrics = [stats(arm) for arm in arms]
        winner = metrics[1]
        passed = (winner["total"]["p95"] <= report["totalLimit"] and winner["fcp"]["p95"] <= report["fcpLimit"]
                  and winner["exactFrames"]==120 and winner["n"]==winner["passed"]==40 and all(r["answer"]=="47.82" and r["steps"]==2 for r in arms[1]))
        report["batches"][candidate]=dict(metrics=metrics, pairs=pairs, passed=passed, rows=rows)
    save(out/"p95.json",report)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root",required=True,type=Path)
    parser.add_argument("--source",type=Path,default=SOURCE/"p95")
    parser.add_argument("--out",type=Path,default=HERE.parent/"web-demo/benchmarks/interview/cold-max")
    parser.add_argument("--candidates",nargs="+",default=["shared-css"])
    args=parser.parse_args()
    build(args.source,args.run_root,args.out,args.candidates)
