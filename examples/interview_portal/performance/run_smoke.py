"""Run a quick three-project regression and compare business assertions with the frozen baseline."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from project_paths import HR, BANK

WEB = HERE.parents[2]


def results(kind, doc):
    if kind == "bank":
        for r in doc["rows"]:
            yield f"{r['case']}/{r['step']}", tuple(
                sorted(k for k, v in r["checks"].items() if not v)
            )
    elif kind == "hr":
        for r in doc["samples"]:
            yield r["case"] + " / " + r["model"], tuple(sorted(r["failures"]))
    else:
        for r in doc["samples"]:
            for strategy in ("direct", "retrieval"):
                v = r["strategies"].get(strategy, {})
                errors = []
                if r["error"]:
                    errors.append(r["error"])
                if not v.get("trajectory"):
                    errors.append("缺少轨迹")
                if v.get("score") != 1:
                    errors.append(v.get("reason") or "未通过评分")
                yield str(r["task"]) + " / " + strategy, tuple(sorted(errors))


def compare(previous, actual):
    if previous is None:
        return "新增用例" if not actual else "新增失败"
    if actual in previous:
        return "基线内波动" if len(previous) > 1 else ("持续失败" if actual else "通过")
    if not actual:
        return "已修复"
    return "新增失败" if () in previous else "失败原因变化"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--portal", default="http://127.0.0.1:8766")
    p.add_argument("--hr-base", default="http://127.0.0.1:18581")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    hr = HR / "examples/interview/performance"
    web = WEB / "examples/arena_lab/performance"
    bank = BANK / "examples/interview/performance"
    commands = [
        (
            "bank",
            bank / "smoke.json",
            [
                BANK.parent / ".agents/skills/bank-material-eval/scripts/run_acceptance.py",
                "--portal",
                a.portal,
            ],
        ),
        ("hr", hr / "baseline.json", [hr / "hr_stream.py", "--base", a.hr_base, "--rounds", "1"]),
        (
            "web",
            web / "baseline.json",
            [web / "web_job.py", "--portal", a.portal, "--rounds", "1", "--check-busy"],
        ),
    ]
    report = dict(
        started=datetime.now(timezone.utc).isoformat(), rows=[], errors=[], operational=[]
    )
    for kind, base, cmd in commands:
        target = a.out / (kind + ".json")
        res = subprocess.run([sys.executable, "-B", *cmd, "--out", target])
        if not target.is_file() or not base.is_file() or (res.returncode and kind != "bank"):
            report["errors"].append(kind + " · 基线缺失或执行器中断，退出码 " + str(res.returncode))
            continue
        before = {}
        for key, sig in results(kind, json.loads(base.read_text(encoding="utf8"))):
            before.setdefault(key, set()).add(sig)
        actual = json.loads(target.read_text(encoding="utf8"))
        if kind == "web":
            probe = actual["samples"][0].get(
                "busyProbe", dict(passed=False, status=None, detail="未执行")
            )
            report["operational"].append(dict(check="网页同类任务运行中重复提交", **probe))
            if not probe["passed"]:
                report["errors"].append("网页重复提交未得到 HTTP 409")
        seen = set()
        for key, sig in results(kind, actual):
            seen.add(key)
            report["rows"].append(
                dict(
                    project=kind,
                    case=key,
                    status=compare(before.get(key), sig),
                    failures=sig,
                    baseline=sorted(before.get(key, [])),
                )
            )
        for key in sorted(before.keys() - seen):
            report["errors"].append(kind + " · 缺少样本 " + key)
    (a.out / "smoke.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
    )
    return int(
        bool(report["errors"]) or any(r["status"] in ("新增失败", "失败原因变化") for r in report["rows"])
    )


if __name__ == "__main__":
    sys.exit(main())
