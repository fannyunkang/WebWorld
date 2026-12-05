"""Build the interview comparison from the HR runner's three measured batches."""
import argparse
import hashlib
import json
import sys
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
WEB = HERE.parents[2]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def build(hr, out):
    sys.path.insert(0, str(hr / ".agents/skills/hr-agent-eval/scripts"))
    from compare_pair import inputs, leave_evidence

    case = next(case for case in inputs("leave") if case["id"] == "pair_leave_breakdown")
    root = hr / "examples/interview/performance"
    report = {"question": case["question"], "batches": {}, "model": "qwen3:1.7b",
              "environment": read(root / "leave-latency/environment.json")}
    archived_environment = read(WEB / "examples/arena_lab/performance/repairs/host.json")
    for key in ("processor", "os", "logicalCpu", "physicalCpu", "ramGiB", "python",
                "httpx", "modelThreads", "modelManifestHash"):
        if archived_environment[key] != report["environment"][key]:
            raise ValueError(f"Environment differs from the archived baseline: {key}")
    workload = None
    for key, path in {
        "archive": root / "repairs/after.json",
        "control": root / "leave-latency/control.json",
        "optimized": root / "leave-latency/optimized.json",
    }.items():
        doc = read(path)
        composition = [(r["trial"], r["case"], r["model"], r["role"]) for r in doc["samples"]]
        if workload is not None and workload != composition:
            raise ValueError(f"Case order or composition differs in {key}")
        workload = composition
        rows = [r for r in doc["samples"] if r["case"] == case["id"] and r["model"] == report["model"]]
        if [r["trial"] for r in rows] != [1, 2, 3] or any(r["role"] != case["username"] for r in rows):
            raise ValueError(f"Unexpected round or account in {key}")
        if any(not r["answerMs"] or not r["doneMs"] for r in doc["warmup"]):
            raise ValueError(f"Incomplete warmup in {key}")
        for row in rows:
            row["fields"] = leave_evidence(row["answer"], case["expectedLeaveDays"])
            row["receiptOK"] = any(n["name"] == "tool" and n["status"] == "SUCCESS"
                                   and n["summary"].get("tool") in {"leave_balance", "hr_get_leave_balance"}
                                   for n in row.get("traceNodes", [])) and bool(row["tools"])
            row["pass"] = row["receiptOK"] and not row["failures"] and all(f["passed"] for f in row["fields"])
        def timing(metric):
            values = [r[metric] for r in rows if r[metric] is not None]
            return median(values) if values else None
        report["batches"][key] = {
            "rows": rows, "started": doc["started"], "fullP50": timing("answerMs"),
            "firstP50": timing("firstMs"), "passed": sum(r["pass"] for r in rows),
            "suitePassed": sum(not r["failures"] for r in doc["samples"]), "suiteSize": len(doc["samples"]),
            "source": path.relative_to(hr).as_posix(),
            "sha256": hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hr", type=Path, default=WEB.parent / "lnxx-hr-agent")
    parser.add_argument("--out", type=Path, default=HERE.parent / "web-demo/benchmarks/interview/leave-latency/data.json")
    args = parser.parse_args()
    build(args.hr, args.out)
