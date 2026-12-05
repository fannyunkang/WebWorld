"""Join task 9002 screenshot measurements to original Trace, HAR and scored trajectories."""
import argparse
import json
from pathlib import Path
from statistics import mean
from urllib.parse import urlsplit
from zipfile import ZipFile

from build_order_gap import HERE, SOURCE, SIDES, read, record, save, summarize


def camera_trace(path):
    with ZipFile(path) as archive, archive.open("trace.trace") as stream:
        call = None
        logs = []
        for line in stream:
            event = json.loads(line)
            if call is None and event.get("method") == "screenshot" and event["type"] == "before":
                call = event
            elif call and event.get("callId") == call["callId"]:
                if event["type"] == "log":
                    logs.append(event)
                elif event["type"] == "after":
                    times = {log["message"]: log["time"] for log in logs}
                    return dict(callId=call["callId"], params=call["params"], logs=logs,
                                start=call["startTime"], end=event["endTime"],
                                fontWaitMs=times["fonts loaded"] - times["waiting for fonts to load..."])
    raise ValueError(f"Missing first screenshot in {path}")


def episode(job, root, side, out):
    row = record(job, root, side, out)
    path = root / "bookstore" / side / "9002"
    probe = read(path / "first-frame.json")
    native = camera_trace(path / "trace.zip")
    capture = probe["captureMs"]
    write = probe["writeMs"]
    if not (0 <= native["fontWaitMs"] <= capture and
            capture + write <= row["metrics"]["firstFrame"] + 0.001):
        raise ValueError(f"Screenshot timing boundaries disagree in {path}")
    entries = read(path / "network.har")["log"]["entries"]
    fonts = [dict(url=e["request"]["url"], status=e["response"]["status"],
                  mime=e["response"]["content"]["mimeType"], ms=e["time"])
             for e in entries if "/fonts/" in urlsplit(e["request"]["url"]).path]
    evidence = read(out / row["evidence"])
    evidence.update(firstFrame=probe, screenshotTrace=native, fontRequests=fonts)
    save(out / row["evidence"], evidence)
    row["metrics"].update(fcp=probe["paint"]["fcpMs"], capture=capture, write=write,
                          fonts=native["fontWaitMs"], captureOther=capture-native["fontWaitMs"])
    return row


FRAME_METRICS = ("firstFrame", "total", "fcp", "capture", "write", "fonts", "captureOther")


def stats(jobs, names=FRAME_METRICS):
    stats_by_side = {}
    for side in ("both", *SIDES):
        rows = [(j[s], j["first"] == s) for j in jobs for s in SIDES if side in ("both", s)]
        metrics = {}
        for name in names:
            values = [(r["metrics"][name], first) for r, first in rows if r["metrics"][name] is not None]
            first = [v for v, flag in values if flag]
            second = [v for v, flag in values if not flag]
            metrics[name] = dict(n=len(values), **summarize([v for v, _ in values]),
                                 firstPenalty=mean(first) - mean(second))
        stats_by_side[side] = dict(metrics=metrics, n=len(rows), passed=sum(r["score"] == 1 for r, _ in rows))
    return stats_by_side


def paired_report(src, root, out, read_episode=episode, names=FRAME_METRICS):
    (out / "frames").mkdir(parents=True, exist_ok=True)
    result = {"batches": {}}
    seen = set()
    for version in ("control", "optimized"):
        host = read(src / (version + "-host.json"))
        if "host" in result and any(value != result["host"][k] for k, value in host.items() if k != "runtimeFiles"):
            raise ValueError("Run environments differ")
        result["host"] = host
        jobs = []
        for i, job in enumerate(read(src / (version + ".json")), 1):
            order = [p["stage"] for p in job["phases"] if p["stage"] in SIDES]
            if (i != job["trial"] or order != list(SIDES[::1 if i % 2 else -1])
                    or job["first"] != order[0] or job["id"] in seen):
                raise ValueError(f"Invalid order or duplicate job {job['id']}")
            seen.add(job["id"])
            jobs.append(dict(id=job["id"], trial=i, first=order[0],
                             **{s: read_episode(job, root / job["id"], s, out) for s in SIDES}))
        if len(jobs) != 20:
            raise ValueError("Expected 20 rounds per version")
        result["batches"][version] = dict(jobs=jobs, stats=stats(jobs, names))
    return result


def build(src, root, out):
    save(out / "data.json", paired_report(src, root, out))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=SOURCE / "first-frame")
    parser.add_argument("--out", type=Path, default=HERE.parent / "web-demo/benchmarks/interview/first-frame")
    args = parser.parse_args()
    build(args.source, args.run_root, args.out)
