"""Archive independently scored 9002 trajectories and join worker spans to the client clock."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
from statistics import median

HERE = Path(__file__).resolve().parent
WEB = HERE.parents[2]
SOURCE = WEB / "examples/arena_lab/performance"
STAGES = {"browser_launch", "direct", "retrieval", "scorer_import", "grade_and_archive"}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def stages_for(folder, beginning, end_ms, archive):
    if archive:
        return []
    spans = []
    for worker in ("browser", "scorer"):
        for line in (folder / f"{worker}-phases.jsonl").read_text(encoding="utf8").splitlines():
            span = json.loads(line)
            offset = (datetime.fromisoformat(span["start"]) - beginning).total_seconds()*1000
            if offset < -2 or offset+span["ms"] > end_ms+2:
                raise ValueError(f"Span lies outside job {folder.name}")
            spans.append(dict(**span, worker=worker, offsetMs=round(offset, 2)))
    by_name = {s["stage"]:s for s in spans}
    if len(spans) != len(STAGES) or set(by_name) != STAGES:
        raise ValueError(f"Invalid stage coverage for {folder.name}")
    if any(by_name["grade_and_archive"]["offsetMs"]+2 < by_name[k]["offsetMs"]+by_name[k]["ms"]
           for k in ("direct", "retrieval", "scorer_import")):
        raise ValueError("Scoring began before the evidence was ready")
    return sorted(spans, key=lambda s:s["offsetMs"])


def capture(folder, dest, job, strategy):
    origin = folder / "bookstore" / strategy / "9002"
    trajectory = read(origin / "trajectory.json")
    receipt = read(origin / "eval_result.json")
    episode = job["strategies"][strategy]
    verdict = trajectory["steps"][-1]["execution_feedback"]["result"]
    if (trajectory["trajectory_id"] != f"{job['id']}/bookstore/{strategy}/9002"
            or receipt["task_id"] != 9002 or receipt["score"] != episode["score"]
            or verdict["submitted"] != episode["answer"] or verdict["expected"] != episode["expected"]
            or verdict["score"] != receipt["score"] or len(trajectory["steps"])-2 != episode["steps"]):
        raise ValueError(f"Mismatched artifacts {origin}")
    dest.mkdir(parents=True, exist_ok=True)
    frames = {f for s in trajectory["steps"] for f in s["frames"].values() if f}
    for name in sorted(frames | {"trajectory.json", "eval_result.json"}):
        if name != Path(name).name:
            raise ValueError("Unexpected evidence path")
        shutil.copyfile(origin / name, dest / name)
    return {name:hashlib.sha256((origin/name).read_bytes()).hexdigest()
            for name in ("trace.zip","network.har")}


def build(run_root, out):
    env = read(SOURCE / "book-latency/host.json")
    old = read(SOURCE / "repairs/host.json")
    for key in ("processor","physicalCpu","logicalCpu","ramGiB","os","python","browser","stepBudget",
                "scorer","snapshotManifestHash"):
        if env[key] != old[key]:
            raise ValueError(f"Historical environment differs: {key}")
    report = {"environment": env, "batches": {}}
    composition = None
    for batch, location in (("archive","repairs/after.json"),("control","book-latency/control.json"),
                            ("optimized","book-latency/optimized.json")):
        doc = read(SOURCE / location)
        order = [(r["trial"],r["task"]) for r in doc["samples"]]
        if composition is not None and composition != order:
            raise ValueError("Workload order changed")
        composition = order
        jobs = [r for r in doc["samples"] if r["task"] == 9002]
        if [r["trial"] for r in jobs] != [1,2,3]:
            raise ValueError(f"Missing 9002 trials in {batch}")
        for job in jobs:
            folder = run_root / job["id"]
            job["phases"] = stages_for(folder, datetime.fromisoformat(job["start"]),
                                       job["scoreCompleteMs"], batch == "archive")
            for strategy in ("direct","retrieval"):
                dest = out / "runs" / job["id"] / strategy
                evidence = job["strategies"][strategy]
                evidence["rawSha256"] = capture(folder, dest, job, strategy)
                evidence["folder"] = dest.relative_to(out).as_posix()
        results = [v for r in jobs for v in r["strategies"].values()]
        report["batches"][batch] = {
            "jobs": jobs, "p50": median(j["scoreCompleteMs"] for j in jobs),
            "passed": sum(v["score"] == 1 for v in results), "total": len(results),
            "suitePassed":sum(v["score"] == 1 for j in doc["samples"] for v in j["strategies"].values()),
            "phaseP50": {k:median(p["ms"] for j in jobs for p in j["phases"] if p["stage"]==k)
                         for k in sorted(STAGES)} if batch!="archive" else {},
        }
    (out / "data.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=HERE.parent / "web-demo/benchmarks/interview/book-latency")
    args=parser.parse_args()
    build(args.run_root,args.out)
