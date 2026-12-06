"""Audit synchronous JPEG publication, paired browser traces, and two independent gates."""
import argparse
from hashlib import sha256
from pathlib import Path

from build_cold_max import HERE, SOURCE, read, run_group, save, summarize
from build_p95 import archive, stats

SLOW_JOB = "f080a39c9d584e1ea226cc16dcd6e2b7"


def history(root, out):
    rows = read(out/"frame-audit.json")["batches"]["first"]["rows"]
    slow = next(r for r in rows if r["id"] == SLOW_JOB and r["side"] == "retrieval")
    controls = [r for r in rows if r["id"] != SLOW_JOB and r["arm"] == slow["arm"]
                and all(r[k] == slow[k] for k in ("cold","first","side"))]
    normal, = controls  # The original block schedule has exactly one other cold match.
    for row in (slow, normal):
        archive(row, root, out)
    return [slow,normal]


def verify_storage(group, root):
    modes = {"write":0,"link":0,"fallback":0}
    reused_bytes = 0
    # Each new Chrome/task pair starts with an empty index.
    for job in dict.fromkeys(r["id"] for r in group):
        known = {}
        rows = sorted((r for r in group if r["id"]==job),key=lambda r:not r["first"])
        for row in rows:
            for f in row["frames"]:
                mode = f["mode"]
                image = root/job/"bookstore"/row["side"]/"9002"/f"{f['index']:02}.jpg"
                data = image.read_bytes()
                digest = sha256(data).hexdigest()
                if len(data)!=f["bytes"] or sum(f[k] for k in ("openMs","payloadMs","closeMs","linkMs")) > f["writeMs"]+.01:
                    raise ValueError(f"Invalid file timings at {image}")
                if mode=="link":
                    if not row["arm"] or digest not in known or not image.samefile(known[digest]):
                        raise ValueError(f"Unverified hard link at {image}")
                    reused_bytes += len(data)
                known.setdefault(digest,image)
                modes[mode] += 1
    return dict(modes=modes,reusedBytes=reused_bytes)


def arm_report(rows, root, out):
    frames = [f for r in rows for f in r["frames"]]
    metrics = stats(rows)
    metrics.update(verify_storage(rows,root))
    metrics["correct"] = sum(r["score"]==1 and r["steps"]==2 and r["answer"]=="47.82" for r in rows)
    metrics["stage"] = dict(**summarize([f["writeMs"] for f in frames]),maximum=max(f["writeMs"] for f in frames))
    ordered = sorted(rows,key=lambda r:r["metrics"]["total"])
    slow_write = max(rows,key=lambda r:max(f["writeMs"] for f in r["frames"]))
    selected = dict(p95=ordered[37],maximum=ordered[-1],write=slow_write)
    for row in selected.values():
        archive(row,root,out)
    return dict(metrics=metrics,selected=selected)


def build(root,src,out,snapshot):
    host = read(out/"data.json")["host"]
    digest = sha256((snapshot/"sources.json").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    if digest != host["snapshotManifestHash"]:
        raise ValueError("Frozen workload changed")
    limits = read(out/"frame-audit.json")
    report = dict(history=history(root,out),batches={},totalLimit=limits["totalLimit"],fcpLimit=limits["fcpLimit"],
                  browser=host["browser"],snapshotSha256=digest)
    seen=set()
    for name in ("first","second"):
        jobs=read(src/(name+".json"))
        ids={j["id"] for j in jobs}
        if len(jobs)!=40 or len(ids)!=40 or ids & seen:
            raise ValueError("Expected two disjoint batches of 40 paired jobs")
        seen.update(ids)
        for j in jobs:
            env=read(root/j["id"]/"environment-bookstore.json")
            if env["browser"]!=host["browser"] or env["step_budget"]!=8 or read(root/j["id"]/"results.json")["scorer"]!=host["scorer"]:
                raise ValueError("Runtime mismatch")
        rows=run_group(jobs,root,out,"file-write",profiles=("shared-css","linked-frames"))
        arms=[arm_report([r for r in rows if r["arm"]==arm],root,out) for arm in (0,1)]
        m=arms[1]["metrics"]
        passed=(m["total"]["p95"]<=report["totalLimit"] and m["fcp"]["p95"]<=report["fcpLimit"]
                and m["correct"]==m["n"]==40 and m["exactFrames"]==120 and m["modes"]["link"]>0)
        report["batches"][name]=dict(arms=arms,rows=rows,passed=passed)
    report["eligible"]=all(b["passed"] for b in report["batches"].values())
    save(out/"frame-write.json",report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root",type=Path,required=True)
    parser.add_argument("--source",type=Path,default=SOURCE/"frame-write")
    parser.add_argument("--out",type=Path,default=HERE.parent/"web-demo/benchmarks/interview/cold-max")
    parser.add_argument("--snapshot",type=Path,default=SOURCE.parent/"book-snapshot")
    args=parser.parse_args()
    build(args.run_root,args.source,args.out,args.snapshot)
