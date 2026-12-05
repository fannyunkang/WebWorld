"""Compare the slowest individual executions against matched, observed normal runs."""
import argparse
import json
from pathlib import Path
from statistics import median
from zipfile import ZipFile

from build_stage_latency import HERE, SIDES, SOURCE, paired_report, read, save, stage_episode
from build_order_gap import summarize

METRICS = ("total", "fcp", "setup", "nav", "firstFrame", "operate", "archive", "other")


def milestones(path, evidence):
    with ZipFile(path / "trace.zip") as archive, archive.open("trace.trace") as stream:
        navigation = None
        first_frame = None
        for line in stream:
            event = json.loads(line)
            if navigation is None and event.get("method") == "goto" and event["type"] == "before":
                navigation = event["startTime"]
            if navigation is not None and event["type"] == "screencast-frame" and event["timestamp"] >= navigation:
                first_frame = event["timestamp"] - navigation
                break
    if first_frame is None:
        raise ValueError(f"No native filmstrip for {path}")
    capture = evidence["screenshotTrace"]
    ready = next(e["time"] for e in capture["logs"] if e["message"] == "fonts loaded")
    paint = evidence["firstFrame"]["paint"]
    font = next(r for r in paint["resources"] if "/fonts/" in r["url"])
    return dict(filmstripMs=first_frame, postFontCaptureMs=capture["end"]-ready,
                fontWaitMs=capture["fontWaitMs"], fontEnd=font["end"], dcl=paint["dcl"])


def comparisons(rows, key):
    # Nearest-rank P95 of 40 is the third-largest value. Show all tied tails.
    cutoff = sorted(r["metrics"][key] for r in rows)[37]
    tails = sorted((r for r in rows if r["metrics"][key] >= cutoff),
                   key=lambda r: (-r["metrics"][key], r["trial"], r["side"]))
    pairs = []
    for slow in tails:
        cohort = [r for r in rows if r["side"] == slow["side"] and r["first"] == slow["first"]]
        center = median(r["metrics"][key] for r in cohort)
        peers = [r for r in cohort if r["trial"] != slow["trial"] and r["metrics"][key] < cutoff]
        same_state = [r for r in peers if r["warm"] == slow["warm"]]
        normal = min(same_state or peers, key=lambda r: (abs(r["metrics"][key]-center), r["trial"]))
        pairs.append(dict(slow=slow["ref"], normal=normal["ref"], center=center))
    return pairs


def collect(batch, root, assets, prefix=""):
    rows = []
    for j in batch["jobs"]:
        for side in SIDES:
            r = j[side]
            path = root / j["id"] / "bookstore" / side / "9002"
            ev = read(assets/r["evidence"])
            rows.append(dict(ref=f"{j['trial']}-{side}", id=j["id"], trial=j["trial"], side=side,
                             first=side==j["first"], warm=ev["scorerSession"]["warm"],
                             evidence=prefix+r["evidence"], base=prefix, marks=milestones(path,ev),
                             metrics={k:r["metrics"][k] for k in METRICS}, score=r["score"],
                             steps=r["steps"], answer=r["answer"]))
    return dict(rows=rows, stats=batch["stats"], **{k: comparisons(rows,k) for k in ("total","fcp")})


def crossover(src, root):
    rows = []
    for job in read(src/"crossover.json"):
        folder = root/job["id"]
        modified = read(folder/"environment-bookstore.json")["frame_barrier"]
        if modified == job["defaultFrames"] or modified != (job["trial"] % 4 in (2,3)):
            raise ValueError("Frame mode does not match the scheduled block")
        for side in SIDES:
            path = folder/"bookstore"/side/"9002"
            result = job["strategies"][side]
            if read(path/"eval_result.json")["score"] != result["score"]:
                raise ValueError("Crossover score mismatch")
            rows.append(dict(trial=job["trial"], id=job["id"], side=side, first=job["first"]==side,
                             modified=modified, **result, fcp=read(path/"first-frame.json")["paint"]["fcpMs"],
                             total=next(p["ms"] for p in job["phases"] if p["stage"]==side)))
    groups = {}
    for mode, modified in (("control",False),("optimized",True)):
        cohort = [r for r in rows if r["modified"] == modified]
        groups[mode] = {key:summarize([r[key] for r in cohort]) for key in ("total","fcp")}
    return dict(rows=rows, groups=groups)


def build(root, src, out):
    archive = HERE.parent/"web-demo/benchmarks/interview/stage-latency"
    old = read(archive/"data.json")["batches"]
    current = paired_report(src, root, out, stage_episode, METRICS)
    batches = {name:collect(b,root,out) for name,b in current["batches"].items()}
    for key,b in old.items():
        batches["history-"+key] = collect(b,root,archive,"../stage-latency/")
    save(out/"data.json",dict(host=current["host"],batches=batches,crossover=crossover(src,root)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=SOURCE/"tail-latency")
    parser.add_argument("--out", type=Path, default=HERE.parent/"web-demo/benchmarks/interview/tail-latency")
    args = parser.parse_args()
    build(args.run_root, args.source, args.out)
