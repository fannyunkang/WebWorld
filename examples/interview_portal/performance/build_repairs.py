"""Package paired HR spans and scored browser trajectories from real workbench runs."""
import argparse
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parents[2]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def archive_browser(run_root, job, out):
    key = job["id"]
    original = run_root / key / "bookstore/direct/9002"
    trajectory = read(original / "trajectory.json")
    score = job["strategies"]["direct"]
    verdict = trajectory["steps"][-1]["execution_feedback"]["result"]
    if (trajectory["trajectory_id"].split("/")[0] != key
            or trajectory["task"]["id"] != job["task"]
            or verdict["score"] != score["score"] or verdict["submitted"] != score["answer"]):
        raise ValueError(f"Trajectory and scorer disagree for {key}")
    dest = out / "runs" / key
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(original / "trajectory.json", dest / "trajectory.json")
    frames = {f for s in trajectory["steps"] for f in s["frames"].values() if f}
    for file in frames:
        if Path(file).name != file:
            raise ValueError("Unexpected frame path")
        shutil.copyfile(original / file, dest / file)
    return dict(**job, trajectory=f"runs/{key}/trajectory.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", required=True, type=Path)
    parser.add_argument("--hr", type=Path, default=WEB.parent / "lnxx-hr-agent/examples/interview/performance/repairs")
    parser.add_argument("--web", type=Path, default=WEB / "examples/arena_lab/performance/repairs")
    parser.add_argument("--out", type=Path, default=HERE.parent / "web-demo/benchmarks/interview/repairs")
    args = parser.parse_args()
    host = read(args.web / "host.json")
    baseline_host = read(HERE / "host.json")
    for key in ("processor", "ramGiB", "python", "browser", "scorer", "stepBudget",
                "modelThreads", "modelManifestHash", "snapshotManifestHash"):
        if host[key] != baseline_host[key]:
            raise ValueError(f"Phase 4 environment differs: {key}")
    data = {"host": host, "regression": read(args.web / "regression.json"), "runs": {}}
    for version in ("before", "after"):
        hr, web = [read(folder / (version + ".json")) for folder in (args.hr, args.web)]
        hrs = [r for r in hr["samples"] if r["case"] == "pair_leave_breakdown" and r["model"] == "qwen3:1.7b"]
        jobs = [r for r in web["samples"] if r["task"] == 9002]
        if [r["trial"] for r in hrs] != [1, 2, 3] or [j["trial"] for j in jobs] != [1, 2, 3]:
            raise ValueError("Expected three paired runs of both original cases")
        if not all(r["trace"] and r["traceNodes"] for r in hrs):
            raise ValueError("Missing HR trace")
        data["runs"][version] = dict(
            hr=hrs, web=[archive_browser(args.run_root, j, args.out) for j in jobs],
            started=dict(hr=hr["started"], web=web["started"]),
            hrPassed=sum(not r["failures"] for r in hr["samples"]), hrTotal=len(hr["samples"]),
            webPassed=sum(v["score"] == 1 and v["trajectory"] for j in web["samples"] for v in j["strategies"].values()),
            webTotal=2 * len(web["samples"]),
        )
    (args.out / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
