"""Build the dashboard from measured reports in three sibling repositories."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parents[2]
SIBLINGS = WEB.parent
BANK = SIBLINGS / "LLaMA-Factory/LLaMA-Factory/examples/interview/performance"
HR = SIBLINGS / "lnxx-hr-agent/examples/interview/performance"
WEBRUN = WEB / "examples/arena_lab/performance"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def stats(values):
    v = sorted(x for x in values if x is not None)
    if not v:
        return {"n": 0, "p50": None, "p95": None, "min": None, "max": None}
    return dict(
        n=len(v),
        p50=round(v[math.ceil(0.5 * len(v)) - 1], 2),
        p95=round(v[math.ceil(0.95 * len(v)) - 1], 2),
        min=v[0],
        max=v[-1],
    )


def group_requests(rows):
    return dict(
        requests=len(rows),
        failed=sum(bool(r["error"]) for r in rows),
        timing=stats(r["ms"] for r in rows),
        http=dict(Counter(r["http"] for r in rows)),
        failures=dict(Counter(r["error"] for r in rows if r["error"])),
    )


def bank_view(load, smoke):
    tiers = []
    for p in load["profile"]:
        rows = p["samples"]
        cases = {
            name: group_requests([r for r in rows if r["case"] == name])
            for name in sorted({r["case"] for r in rows})
        }
        # bucket by completion timestamp; include samples rounded to the final boundary in the last bucket
        windows = [
            group_requests([r for r in rows if min(2, int(3 * r["s"] / p["seconds"])) == n])
            for n in range(3)
        ]
        rss = [r["portalRssMiB"] for r in p["resources"] if r["portalRssMiB"] is not None]
        tiers.append(
            dict(
                users=p["users"],
                seconds=p["seconds"],
                rps=p["rps"],
                cases=cases,
                windows=windows,
                rss=[min(rss), max(rss)] if rss else [],
                resources=p["resources"],
                **group_requests(rows)
            )
        )
    return dict(
        started=load["started"],
        locust=load["locust"],
        warmup=load["warmup"],
        wait=load["waitSeconds"],
        smoke=smoke["summary"],
        smokeRows=[
            dict(
                case=r["case"],
                step=r["step"],
                scenario=r["scenario"],
                passed=r["passed"],
                failures=[k for k, v in r["checks"].items() if not v],
            )
            for r in smoke["rows"]
        ],
        tiers=tiers,
    )


def hr_view(hr):
    groups = []
    for model in ("demo-rule-agent", "qwen3:1.7b"):
        rows = [r for r in hr["samples"] if r["model"] == model]
        groups.append(
            dict(
                model=model,
                n=len(rows),
                passed=sum(not r["failures"] for r in rows),
                first=stats(r["firstMs"] for r in rows),
                answer=stats(r["answerMs"] for r in rows),
                done=stats(r["doneMs"] for r in rows),
            )
        )
    return dict(
        started=hr["started"],
        rounds=hr["rounds"],
        warmups=len(hr["warmup"]),
        groups=groups,
        rows=hr["samples"],
    )


def web_view(web):
    rows = web["samples"]
    scores = [v for r in rows for v in r["strategies"].values()]
    return dict(
        started=web["started"],
        rounds=web["rounds"],
        rows=rows,
        submit=stats(r["submitMs"] for r in rows),
        complete=stats(r["scoreCompleteMs"] for r in rows),
        observed=stats(r["observedMs"] for r in rows),
        poll=web["pollSeconds"],
        planned=2 * len(rows),
        graded=len(scores),
        passed=sum(s["score"] == 1 and s["trajectory"] for s in scores),
    )


def build(args):
    deployment = read(args.host)
    data = dict(
        version=1,
        host=deployment,
        bank=bank_view(read(args.bank), read(args.bank_smoke)),
        hr=hr_view(read(args.hr)),
        web=web_view(read(args.web)),
    )
    data["regression"] = read(args.regression)
    data["inputSha256"] = {
        k: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for k, p in vars(args).items()
        if k != "out"
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key, default in (
        ("bank", BANK / "baseline.json"),
        ("bank-smoke", BANK / "smoke.json"),
        ("hr", HR / "baseline.json"),
        ("web", WEBRUN / "baseline.json"),
        ("host", HERE / "host.json"),
        ("regression", HERE / "smoke.json"),
    ):
        p.add_argument("--" + key, type=Path, default=default)
    p.add_argument("--out", type=Path, required=True)
    build(p.parse_args())
