"""Compare like-for-like business latency distributions against a same-machine baseline."""
import argparse
from collections import Counter
import json
from pathlib import Path


def signature(data):
    host = data["host"]
    hardware = {
        k: host.get(k)
        for k in (
            "os",
            "arch",
            "processor",
            "logicalCpu",
            "ramGiB",
            "python",
            "httpx",
            "browser",
            "scorer",
            "stepBudget",
            "modelThreads",
            "modelManifestHash",
            "snapshotManifestHash",
        )
    }
    bank, hr, web = data["bank"], data["hr"], data["web"]
    return [
        hardware,
        bank["locust"],
        bank["wait"],
        bank["warmup"],
        [(t["users"], t["seconds"], sorted(t["cases"])) for t in bank["tiers"]],
        Counter((r["case"], r["role"], r["model"]) for r in hr["rows"]),
        hr["warmups"],
        Counter(r["task"] for r in web["rows"]),
        web["poll"],
    ]


def metrics(report):
    values = {}
    for tier in report["bank"]["tiers"]:
        values[f"银行 {tier['users']} 用户 / P95"] = tier["timing"]["p95"]
    for g in report["hr"]["groups"]:
        values[g["model"] + " / 首个正文 P95"] = (
            g["first"]["p95"] if g["first"]["n"] == g["n"] else None
        )
        values[g["model"] + " / 完整回答 P95"] = (
            g["answer"]["p95"] if g["answer"]["n"] == g["n"] else None
        )
    web = report["web"]
    values["网页提交至评分 / P95"] = (
        web["complete"]["p95"] if web["complete"]["n"] == len(web["rows"]) else None
    )
    return values


def compare(base, candidates):
    if any(signature(v) != signature(base) for v in candidates):
        raise ValueError("机器、依赖版本、任务组成或负载参数不一致")
    rows = []
    reference = metrics(base)
    for name, ms in reference.items():
        sample = [metrics(c)[name] for c in candidates]
        if ms is None or ms <= 0 or any(v is None for v in sample):
            state = "缺少可比计时"
        else:
            above = [v > ms * 1.2 for v in sample]
            if len(above) >= 2 and all(above[-2:]):
                state = "连续两批超过基线 20%"
            else:
                state = "单批超过基线 20%" if above[-1] else "在阈值内"
        rows.append(dict(metric=name, baselineMs=ms, candidatesMs=sample, status=state))
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidates", type=Path, nargs="+")
    a = p.parse_args()
    read = lambda path: json.loads(path.read_text(encoding="utf8"))
    base = read(a.baseline)
    candidates = [read(path) for path in a.candidates]
    # Reusing one batch twice cannot satisfy the consecutive-batch rule.
    stamps = [
        (d["bank"]["started"], d["hr"]["started"], d["web"]["started"]) for d in [base, *candidates]
    ]
    if any(len(set(col)) != len(col) or list(col) != sorted(col) for col in zip(*stamps)):
        p.error("请依次提供基线与不同批次，按采集时间由早到晚排列")
    try:
        rows = compare(base, candidates)
    except ValueError as exc:
        p.error(str(exc))
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    raise SystemExit(int(any(r["status"] in ("缺少可比计时", "连续两批超过基线 20%") for r in rows)))
