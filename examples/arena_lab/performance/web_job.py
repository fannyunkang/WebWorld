"""Time the real portal's paired browser job from POST through independent scoring."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from time import perf_counter, sleep
from urllib.request import Request, ProxyHandler, build_opener
from urllib.error import HTTPError

HTTP = build_opener(ProxyHandler({}))


def get(url, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    with HTTP.open(
        Request(url, data=body, headers={"Content-Type": "application/json"}), timeout=10
    ) as res:
        return json.load(res)


def measure(base, task, trial, poll, check_busy=False):
    utc = datetime.now(timezone.utc)
    start = perf_counter()
    elapsed = lambda: round((perf_counter() - start) * 1000, 2)
    row = dict(
        task=task,
        trial=trial,
        start=utc.isoformat(),
        id=None,
        submitMs=None,
        scoreCompleteMs=None,
        observedMs=None,
        stages=[],
        strategies={},
        error="",
    )
    try:
        row["id"] = get(base + "/api/web/runs", {"task": task})["id"]
        row["submitMs"] = elapsed()
        if check_busy:
            try:
                extra = get(base + "/api/web/runs", {"task": task})
                row["busyProbe"] = dict(
                    passed=False, status=202, detail="重复提交被接收", id=extra.get("id")
                )
            except HTTPError as exc:
                row["busyProbe"] = dict(
                    passed=exc.code == 409,
                    status=exc.code,
                    detail=json.loads(exc.read()).get("error", ""),
                )
        while elapsed() < 370000:
            state = get(base + "/api/web/runs/" + row["id"])
            phase = state["phase"]
            if not row["stages"] or phase != row["stages"][-1]["phase"]:
                row["stages"].append(dict(phase=phase, seenMs=elapsed()))
            if phase == "error":
                row["error"] = state.get("message") or "任务运行中断"
                break
            if phase == "done":
                row["observedMs"] = elapsed()
                row["scoreCompleteMs"] = round(
                    (datetime.fromisoformat(state["updated"]) - utc).total_seconds() * 1000, 2
                )
                for strategy in ("direct", "retrieval"):
                    result = state["progress"][strategy]
                    row["strategies"][strategy] = dict(
                        score=result["score"],
                        answer=result["answer"],
                        expected=result["expected"],
                        steps=len(result["steps"]),
                        reason=result.get("reason") or "",
                        trajectory=bool(result["trajectory"]),
                    )
                break
            sleep(poll)
        else:
            row["error"] = "等待评分超时"
    except HTTPError as exc:
        row["error"] = f"HTTP {exc.code}"
    except (OSError, KeyError, ValueError) as exc:
        row["error"] = type(exc).__name__ + ": " + str(exc)[:180]
    return row


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--portal", default="http://127.0.0.1:8766")
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--tasks", nargs="+", type=int, default=[9001, 9002])
    p.add_argument(
        "--check-busy", action="store_true", help="Probe the 409 contract during the first job"
    )
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists() or a.rounds < 1:
        p.error("use a new output and positive rounds")
    data = dict(
        started=datetime.now(timezone.utc).isoformat(), rounds=a.rounds, pollSeconds=0.2, samples=[]
    )
    for trial in range(1, a.rounds + 1):
        for task in a.tasks if trial % 2 else a.tasks[::-1]:
            r = measure(
                a.portal, task, trial, data["pollSeconds"], a.check_busy and not data["samples"]
            )
            data["samples"].append(r)
            print(trial, task, r["scoreCompleteMs"], r["error"], flush=True)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
