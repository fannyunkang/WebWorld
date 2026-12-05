"""Run the 9002 direct-first diagnostic with the same overlapping independent scorer."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

LAB = Path(__file__).resolve().parents[1]


def run(args):
    if args.out.exists():
        raise FileExistsError(args.out)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", NO_PROXY="localhost,127.0.0.1")
    rows = []
    for trial in range(1, 4):
        folder = args.run_root.resolve() / uuid4().hex
        folder.mkdir(parents=True)
        with (folder / "scoring.log").open("wb") as log, subprocess.Popen(
            [args.scorer_python, LAB / "score.py", folder, "--wait-for-browser"],
            env=env, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
        ) as scorer:
            try:
                subprocess.run([sys.executable, LAB / "bench.py", "--out", folder, "--suites", "bookstore",
                                "--task", "9002", "--book-snapshot", "--book-first", "direct"],
                               env=env, check=True, timeout=180)
                scorer.communicate(input=b"grade\n", timeout=180)
                if scorer.returncode:
                    raise RuntimeError(f"Independent scorer failed: {folder / 'scoring.log'}")
            finally:
                scorer.kill()
        phases = [json.loads(s) for s in (folder / "browser-phases.jsonl").read_text().splitlines()]
        episodes = json.loads((folder / "results.json").read_text(encoding="utf8"))["episodes"]
        rows.append(dict(trial=trial, id=folder.name, phases=phases, strategies={
            s["strategy"]:dict(score=s["score"], answer=s["answer"], steps=len(s["steps"])) for s in episodes
        }))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x",encoding="utf8") as f:
        json.dump(rows, f, indent=2)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-root", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--scorer-python", default=os.environ.get("WEBARENA_PYTHON",sys.executable))
    run(p.parse_args())
