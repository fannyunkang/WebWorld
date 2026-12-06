"""Audit balanced scorer sessions and publish per-frame timing and scored trajectories."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
import shutil
from pathlib import Path
from zipfile import ZipFile

from build_stage_latency import HERE, SIDES, SOURCE, read, save, stage_episode, job_timing
from build_order_gap import summarize


def frame_table(folder, ev):
    host = [s for s in ev["spans"] if s["operation"] == "screenshot"]
    with ZipFile(folder/"trace.zip") as archive:
        events = [json.loads(line) for line in archive.read("trace.trace").splitlines()]
    clock = events[0]["wallTime"] - events[0]["monotonicTime"]
    calls = [e for e in events if e["type"]=="before" and e.get("method")=="screenshot"]
    ends = {e["callId"]:e["endTime"] for e in events if e["type"]=="after"}
    measured = folder/"frame-timings.json"
    parts = read(measured) if measured.exists() else []
    frames = []
    for index, span in enumerate(host):
        row = dict(index=index, hostMs=span["ms"])
        if index < len(calls):
            call = calls[index]
            end = ends[call["callId"]]
            host_start = datetime.fromisoformat(span["start"]).timestamp()*1000
            row.update(nativeMs=end-call["startTime"], afterNativeMs=host_start+span["ms"]-clock-end)
        if parts:
            if len(parts) != len(host) or parts[index]["index"] != index:
                raise ValueError(f"Screenshot order mismatch {folder}")
            row.update(parts[index])
            if sum(row[k] for k in ("captureMs","writeMs","replaceMs")) > span["ms"] + 0.01:
                raise ValueError(f"Frame timing discrepancy {folder}")
        frames.append(row)
    return frames


def validate_final(folder, evidence, optimized, *, require_exact=True):
    # Compare every step with the historical, accepted viewport image.
    expected = ["f9eeb579b7d3bd9a7e93d82205710106c01b7183f073816437add479b976bc05",
                "0b9e72333802f132711850494bc66b433a0bdd5e1e97b9dfb619e2196cdcaaea"]
    differences = []
    for index in range(3):
        image = (folder / f"{index:02}.jpg").read_bytes()
        actual = sha256(image).hexdigest()
        reference = expected[min(index, 1)]
        if actual != reference:
            differences.append(dict(index=index, expected=reference, actual=actual))
            if require_exact:
                raise ValueError(f"Viewport changed at step {index}: {folder}")
    if optimized:
        with ZipFile(folder/"trace.zip") as archive:
            requests = [json.loads(line)["snapshot"] for line in archive.read("trace.network").splitlines()]
        har = read(folder/"network.har")["log"]["entries"]
        for entry in requests:
            entry.pop("pageref", None)
            entry["response"]["content"].pop("_sha1", None)
        if not requests or requests != har:
            raise ValueError(f"Network archive differs from native Trace: {folder}")
    if not all(evidence["trajectory"]["steps"][i]["action"]["calls"] for i in range(3)):
        raise ValueError(f"Missing native action evidence: {folder}")
    return differences


def run_group(jobs, root, out, group, profiles=None):
    diagnostic = group == "diagnostic"
    rows = []
    sessions = []
    for position,j in enumerate(jobs):
        arm = j["arm"]
        folder = root/j["id"]
        env = read(folder/"environment-bookstore.json")
        session = read(folder/"scorer-session.json")
        cold = position%5==0
        if cold:
            sessions.append(session["importStart"])
        order = [s["stage"] for s in j["phases"] if s["stage"] in SIDES]
        expected_first = "direct" if j["withinArm"]%2 else "retrieval"
        if (j["trial"]!=position+1 or j["withinArm"]!=position//2+1 or arm!=position%2 or j["block"]!=len(sessions)
                or session["importStart"]!=sessions[-1] or session["warm"]==cold
                or j["first"]!=expected_first or order[0]!=expected_first or set(order)!=set(SIDES)
                or env["frame_barrier"] != (bool(arm) if diagnostic else True)
                or (group in ("stepCapture","nativeNetwork","bundled","formal") and env["continuous_filmstrip"] != (arm == 0))
                or (group == "formal" and env["capture_profile"] != ("viewport" if arm else "classic"))
                or (group in ("bundled","formal") and env["bundled_catalog"] != bool(arm))
                or (group in ("nativeNetwork","bundled","formal") and env["har_from_native_trace"] != bool(arm))
                or (profiles and (env["capture_profile"] != profiles[arm] or env["continuous_filmstrip"]
                                  or not env["har_from_native_trace"] or not env["bundled_catalog"]))
                or bool(env.get("direct_capture")) != (profiles is not None or (bool(arm) and not diagnostic))):
            raise ValueError(f"Protocol mismatch {folder}")
        timing = job_timing(folder,j)
        for side in SIDES:
            r = stage_episode(j, folder, side, out)
            ev = read(out/r["evidence"])
            if r["score"] == 1 and (r["answer"] != "47.82" or r["steps"] != 2):
                raise ValueError(f"Unexpected passing trajectory {folder}/{side}")
            if (len(ev["images"]) != 3 or len(ev["trajectory"]["steps"]) != 4
                    or len(ev["trajectory"]["steps"][1]["action"]["calls"]) == 0
                    or len(ev["trajectory"]["steps"][2]["action"]["calls"]) == 0):
                raise ValueError(f"Missing action evidence in {folder}/{side}")
            differences = []
            if profiles or group in ("nativeNetwork","bundled","formal"):
                differences = validate_final(folder/"bookstore"/side/"9002", ev,
                                             profiles is not None or bool(arm), require_exact=not profiles)
            tab = frame_table(folder/"bookstore"/side/"9002", ev)
            rows.append(dict(trial=j["withinArm"], sequence=j["trial"], id=j["id"], arm=arm,
                             first=j["first"]==side, cold=cold, side=side, block=j["block"],
                             frames=tab, evidence=r["evidence"], base="", metrics=r["metrics"],
                             answer=r["answer"],steps=r["steps"],score=r["score"],pairMs=timing["observedMs"]))
            if profiles:
                rows[-1]["frameDifferences"] = differences
    if len(set(sessions))!=len(sessions):
        raise ValueError("Reused scorer import in a declared cold block")
    return rows


def history(root, previous):
    old = read(previous/"data.json")["batches"]
    rows = []
    for arm,key in enumerate(("control","optimized")):
        for r in old[key]["rows"]:
            ev = read(previous/r["evidence"])
            frames = frame_table(root/r["id"]/"bookstore"/r["side"]/"9002", ev)
            prefix = "../tail-latency/"
            rows.append(dict(r, arm=arm, cold=not r["warm"], frames=frames, base=prefix,
                             evidence=prefix+r["evidence"]))
    return rows


def build(src,root,out):
    (out/"frames").mkdir(parents=True,exist_ok=True)
    controls,optimized = [read(src/(k+"-host.json")) for k in ("control","optimized")]
    if any(controls[k]!=v for k,v in optimized.items() if k!="runtimeFiles"):
        raise ValueError("Benchmark hosts differ")
    groups = {}
    for name,filename,count in [("diagnostic","frame-diagnostic.json",20),("pilot","formal.json",40),("stepCapture","validation.json",40),("nativeNetwork","native-network.json",40),("bundled","bundled.json",40),("formal","viewport.json",40)]:
        jobs = read(src/filename)
        if len({j["id"] for j in jobs})!=count or len(jobs)!=count:
            raise ValueError(f"Unexpected job count in {filename}")
        groups[name] = run_group(jobs,root,out,name)
    groups["history"] = history(root,HERE.parent/"web-demo/benchmarks/interview/tail-latency")
    stats = {}
    for name,rows in groups.items():
        stats[name] = []
        for arm in (0,1):
            summaries = {}
            for key in ("all","cold","warm"):
                cohort = [r for r in rows if r["arm"]==arm and (key=="all" or r["cold"]==(key=="cold"))]
                summaries[key] = dict(n=len(cohort), passed=sum(r["score"]==1 for r in cohort))
                for metric in ("total","fcp"):
                    values = [r["metrics"][metric] for r in cohort]
                    summaries[key][metric] = dict(max=max(values), **summarize(values))
            stats[name].append(summaries)
    # Bundle both maxima and their matched warm comparators, so replays also
    # work on a second machine without the original local run folders.
    (out/"traces").mkdir(exist_ok=True)
    for rows in groups.values():
        for arm in (0, 1):
            candidates = [r for r in rows if r["arm"] == arm]
            cold = max((r for r in candidates if r["cold"]), key=lambda r:r["metrics"]["total"])
            warm = [r for r in candidates if not r["cold"]]
            matched = [r for r in warm if r["first"] == cold["first"] and r["side"] == cold["side"]]
            selected = [cold, max(warm,key=lambda r:r["metrics"]["total"]),
                        max(matched,key=lambda r:r["metrics"]["total"])]
            for r in selected:
                r["trace"] = f"traces/{r['id']}-{r['side']}.zip"
                shutil.copyfile(root/r["id"]/"bookstore"/r["side"]/"9002"/"trace.zip", out/r["trace"])
    save(out/"data.json",dict(groups=groups,stats=stats,host=optimized))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,default=SOURCE/"cold-max")
    parser.add_argument("--run-root",required=True,type=Path)
    parser.add_argument("--out",type=Path,default=HERE.parent/"web-demo/benchmarks/interview/cold-max")
    args=parser.parse_args()
    build(args.source,args.run_root,args.out)
