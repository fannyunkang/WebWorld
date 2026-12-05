"""Join paired crossover measurements to native browser trajectories and independent verdicts."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import mean, median
from urllib.parse import urlsplit

from build_book_latency import HERE, SOURCE, read

SIDES = ("direct", "retrieval")
COMPONENTS = ("firstFrame", "page", "lookup", "remainingArchive", "other")


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf8")


def summarize(values):
    return dict(p50=median(values), p95=sorted(values)[ceil(.95*len(values))-1])


def record(job, folder, side, out):
    path = folder / "bookstore" / side / "9002"
    spans = read(path / "strategy-spans.json")
    total = next(p["ms"] for p in job["phases"] if p["stage"] == side)
    first = next(p["ms"] for p in spans if p["operation"] == "screenshot")
    sums = Counter()
    for p in spans:
        sums[p["group"]] += p["ms"]
    metrics = dict(total=total, firstFrame=first, page=sums["page"], lookup=sums["retrieval"],
                   remainingArchive=sums["archive"]-first, other=total-sum(sums.values()))
    if min(metrics.values()) < 0:
        raise ValueError(f"Overlapping timing spans: {path}")
    traj = read(path / "trajectory.json")
    receipt = read(path / "eval_result.json")
    episode = read(path / "episode.json")
    result = job["strategies"][side]
    verdict = traj["steps"][-1]["execution_feedback"]["result"]
    if (traj["trajectory_id"] != f"{job['id']}/bookstore/{side}/9002" or receipt["task_id"] != 9002
            or receipt["score"] != verdict["score"] or receipt["score"] != result["score"]
            or result["answer"] != verdict["submitted"] or result["expected"] != verdict["expected"]
            or len(episode["steps"]) != result["steps"]):
        raise ValueError(f"Inconsistent evidence: {path}")
    images = {}
    for frame in {f for s in traj["steps"] for f in s["frames"].values() if f}:
        if Path(frame).name != frame:
            raise ValueError("Unexpected frame path")
        image = (path / frame).read_bytes()
        dest = "frames/" + sha256(image).hexdigest() + ".jpg"
        if not (out / dest).exists():
            (out / dest).write_bytes(image)
        images[frame] = dest
    entries=read(path / "network.har")["log"]["entries"]
    scripts=[dict(url=e["request"]["url"], status=e["response"]["status"], ms=e["time"])
             for e in entries if ("ajax.googleapis.com" == urlsplit(e["request"]["url"]).hostname
             or urlsplit(e["request"]["url"]).path.endswith("/vendor/jquery-1.9.1.min.js"))]
    hashes={f:sha256((path/f).read_bytes()).hexdigest() for f in ("trace.zip","network.har")}
    evidence=dict(trajectory=traj,receipt=receipt,spans=spans,hits=episode["hits"],
                  images=images,scriptRequests=scripts,rawSha256=hashes)
    href=f"evidence/{job['id']}-{side}.json"
    save(out/href,evidence)
    return dict(**result,metrics=metrics,evidence=href,
                firstScriptMs=scripts[0]["ms"] if scripts else None)


def aggregate(jobs):
    summaries = {}
    for side in SIDES:
        groups = {}
        for position in ("all","first","second"):
            rows=[j[side] for j in jobs if position=="all" or (j["first"]==side)==(position=="first")]
            groups[position]=dict(n=len(rows),passed=sum(r["score"]==1 for r in rows),
                                  steps=sorted({r["steps"] for r in rows}),
                                  **summarize([r["metrics"]["total"] for r in rows]))
        summaries[side]=groups
    gaps = {}
    for key in ("total",*COMPONENTS):
        def delta(j):
            return j["retrieval"]["metrics"][key]-j["direct"]["metrics"][key]
        a,b=[mean(delta(j) for j in jobs if j["first"]==side) for side in ("retrieval","direct")]
        gaps[key]=dict(retrievalFirst=a,directFirst=b,balanced=(a+b)/2,firstPenalty=(a-b)/2)
    requests = [job[side]["firstScriptMs"] for job in jobs for side in SIDES]
    return dict(bySide=summaries, gaps=gaps,
                firstScriptP50=median(requests) if all(value is not None for value in requests) else None)


def build(root,out):
    (out/"frames").mkdir(parents=True,exist_ok=True)
    src=SOURCE/"order-gap"
    report={"batches":{}, "host":read(src/"host.json")}
    old=read(SOURCE/"retrieval-latency/host.json")
    for key in ("processor","physicalCpu","logicalCpu","ramGiB","os","python","browser","stepBudget","scorer","snapshotManifestHash"):
        if old[key]!=report["host"][key]:
            raise ValueError(f"Environment differs: {key}")
    for batch in ("control","optimized"):
        jobs=[]
        for i,j in enumerate(read(src/(batch+".json")),1):
            first="direct" if i%2 else "retrieval"
            observed=[p["stage"] for p in j["phases"] if p["stage"] in SIDES]
            if j["trial"]!=i or j["first"]!=first or observed!=[first,next(s for s in SIDES if s!=first)]:
                raise ValueError(f"Mismatch between planned and traced order in {j['id']}")
            jobs.append(dict(trial=i,first=first,id=j["id"],
                             **{s:record(j,root/j["id"],s,out) for s in SIDES}))
        if len(jobs)!=20 or len({j["id"] for j in jobs})!=20:
            raise ValueError("Expected twenty distinct paired jobs")
        report["batches"][batch]=dict(jobs=jobs,**aggregate(jobs))
    save(out/"data.json",report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root",type=Path,required=True)
    parser.add_argument("--out",type=Path,default=HERE.parent/"web-demo/benchmarks/interview/order-gap")
    args=parser.parse_args()
    build(args.run_root,args.out)
