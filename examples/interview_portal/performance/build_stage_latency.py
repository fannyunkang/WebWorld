"""Rebuild phase budgets, first-paint diagnostics and 9002 before/after evidence."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median
from zipfile import ZipFile

from build_first_frame import HERE, SIDES, SOURCE, episode, paired_report, read, save, summarize

STAGES = ("setup", "nav", "firstFrame", "operate", "archive", "other")
METRICS = ("total", *STAGES, "new_context", "start_trace", "new_page", "initial_navigation",
           "wait_menu", "fcp", "responseEnd", "dcl")


def phases(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def unix_ms(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000


def budget(spans, total):
    by_op = {s["operation"]: s["ms"] for s in spans}
    first = next(s["ms"] for s in spans if s["operation"] == "screenshot")
    nav = by_op["initial_navigation"] + by_op["wait_menu"]
    group = lambda name: sum(s["ms"] for s in spans if s["group"] == name)
    return dict(setup=group("setup"), nav=nav, firstFrame=first,
                operate=group("page")-nav+group("retrieval"), archive=group("archive")-first,
                other=total-sum(s["ms"] for s in spans))


def stage_episode(job, root, side, out):
    row = episode(job, root, side, out)
    ev = read(out / row["evidence"])
    m = row["metrics"]
    spans = ev["spans"]
    m.update(budget(spans, m["total"]))
    m.update({s["operation"]: s["ms"] for s in spans if s["operation"] in METRICS})
    paint = ev["firstFrame"]["paint"]
    m.update(responseEnd=paint["responseEnd"], dcl=paint["dcl"])
    if min(m[k] for k in STAGES) < 0 or abs(sum(m[k] for k in STAGES)-m["total"]) > .01:
        raise ValueError("Stage durations do not reconcile")
    ev["scorerTimeline"] = phases(root / "scorer-phases.jsonl")
    session = root / "scorer-session.json"
    ev["scorerSession"] = read(session) if session.exists() else {"warm": False}
    save(out / row["evidence"], ev)
    return row


def historical(root, previous):
    output = {}
    for version, batch in read(previous / "data.json")["batches"].items():
        rows = []
        for j in batch["jobs"]:
            for s in SIDES:
                r = j[s]
                ev = read(previous / r["evidence"])
                path = root / j["id"] / "bookstore" / s / "9002"
                with ZipFile(path / "trace.zip") as archive:
                    events = [json.loads(line) for line in archive.read("trace.trace").splitlines()]
                before = next(e for e in events if e.get("method") == "newPage" and e["type"] == "before")
                end = next(e["endTime"] for e in events if e.get("callId")==before["callId"] and e["type"]=="after")
                b = budget(ev["spans"], r["metrics"]["total"])
                b["newPage"] = end - before["startTime"]
                b["other"] -= b["newPage"]
                del b["setup"]  # historical Trace only independently identifies the native newPage call
                paint = ev["firstFrame"]["paint"]
                entries = read(path / "network.har")["log"]["entries"]
                markers = {}
                for label, needle in [("html", "/index.html"), ("css", "/css/styles.css"), ("font", "/fonts/")]:
                    req = next(e for e in entries if needle in e["request"]["url"])
                    markers[label] = unix_ms(req["startedDateTime"])-paint["originMs"]+req["time"]
                rows.append(dict(id=j["id"], side=s, first=j["first"]==s, fcp=paint["fcpMs"],
                                 marks=markers, phases=b, evidence="../first-frame/"+r["evidence"]))
        penalty = {k: mean(r["phases"][k] for r in rows if r["first"]) -
                      mean(r["phases"][k] for r in rows if not r["first"]) for k in rows[0]["phases"]}
        output[version] = dict(rows=rows, penalty=penalty,
                               fcp=median(r["fcp"] for r in rows),
                               cssEnd=median(r["marks"]["css"] for r in rows),
                               afterCss=median(r["fcp"]-r["marks"]["css"] for r in rows),
                               htmlEnd=median(r["marks"]["html"] for r in rows))
    return output


def font_test(root, trials):
    rows = []
    for j in trials:
        for s in SIDES:
            p = root / j["id"] / "bookstore" / s / "9002"
            paint = read(p / "first-frame.json")["paint"]
            req = next(e for e in read(p / "network.har")["log"]["entries"] if "/fonts/" in e["request"]["url"])
            fixed = not j["originalFonts"]
            if req["response"]["status"] != (200 if fixed else 404):
                raise ValueError("Font crossover did not change HTTP behavior")
            rows.append(dict(id=j["id"], trial=j["trial"], side=s, first=s==j["first"], fixed=fixed,
                             paint=paint, status=req["response"]["status"], result=j["strategies"][s],
                             traceSha256=sha256((p/"trace.zip").read_bytes()).hexdigest()))
    return rows


def job_timing(root, job):
    scorer = phases(root / "scorer-phases.jsonl")
    imports, grade = (next(s for s in scorer if s["stage"]==name)
                      for name in ("scorer_import", "grade_and_archive"))
    browser = phases(root / "browser-phases.jsonl")
    seen = [s for s in browser if s["stage"] in SIDES]
    start = min(unix_ms(browser[0]["start"]), unix_ms(imports["start"]))
    begin = unix_ms(imports["start"])
    overlap = [max(0, min(begin+imports["ms"], unix_ms(s["start"])+s["ms"]) -
                   max(begin, unix_ms(s["start"]))) for s in seen]
    return dict(id=job["id"], overlap=overlap, importMs=imports["ms"],
                observedMs=unix_ms(grade["start"])+grade["ms"]-start)


def build(src, root, out):
    report = paired_report(src, root, out, stage_episode, METRICS)
    for key, batch in report["batches"].items():
        batch["jobTiming"] = [job_timing(root/j["id"], j) for j in batch["jobs"]]
    report["history"] = historical(root, HERE.parent/"web-demo/benchmarks/interview/first-frame")
    report["fontTest"] = font_test(root, read(src/"font-crossover.json"))
    pilot = []
    for j in read(src/"navigation-trace.json"):
        for s in SIDES:
            p = root/j["id"]/"bookstore"/s/"9002"
            setup = sum(v["ms"] for v in read(p/"strategy-spans.json") if v["group"]=="setup")
            pilot.append(dict(id=j["id"], side=s, first=s==j["first"], setup=setup))
    report["tracePilot"] = dict(p50=summarize([r["setup"] for r in pilot])["p50"],
                                firstPenalty=mean(r["setup"] for r in pilot if r["first"]) -
                                mean(r["setup"] for r in pilot if not r["first"]), rows=pilot)
    save(out/"data.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=SOURCE/"stage-latency")
    parser.add_argument("--out", type=Path, default=HERE.parent/"web-demo/benchmarks/interview/stage-latency")
    args = parser.parse_args()
    build(args.source, args.run_root, args.out)
