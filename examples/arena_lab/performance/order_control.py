"""Run task 9002 with a fixed or alternating strategy order and independent scoring."""
import atexit
from contextlib import ExitStack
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
    sys.path.insert(0, str(LAB))
    from scoring_worker import ScoringWorker
    worker = ScoringWorker()
    atexit.register(worker.close)
    rows = []
    arm_trials = [0, 0]
    for trial in range(1, args.rounds + 1):
        first = "retrieval" if args.alternate and trial % 2 == 0 else "direct"
        original_fonts = args.original_font_paths or (args.font_crossover and trial % 4 in (0, 1))
        default_frames = args.default_frame_pipeline or (args.frame_crossover and trial % 4 in (0, 1))
        arm = None
        within_arm = trial
        if args.cold_comparison:
            # Five jobs share one scorer. ABABA/BABAB swaps the cold job each block.
            arm = (trial - 1) % 2
            if (trial - 1) % 5 == 0:
                worker.close()
            arm_trials[arm] += 1
            within_arm = arm_trials[arm]
            first = "direct" if within_arm % 2 else "retrieval"
            default_frames = args.cold_comparison == "frames" and arm == 0
        folder = args.run_root.resolve() / uuid4().hex
        folder.mkdir(parents=True)
        with ExitStack() as resources:
            if args.reuse_scorer:
                worker.start(args.scorer_python, args.lab, env)
            else:
                log = resources.enter_context((folder / "scoring.log").open("wb"))
                scorer = resources.enter_context(subprocess.Popen(
                    [args.scorer_python, args.lab / "score.py", folder, "--wait-for-browser"],
                    env=env, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT))
                resources.callback(scorer.kill)
            profile = "classic"
            if args.cold_comparison == "capture":
                profile = args.candidate if arm else args.control
            subprocess.run([sys.executable, args.lab / "bench.py", "--out", folder, "--suites", "bookstore",
                            "--task", "9002", "--book-snapshot", "--book-first", first,
                            *(["--original-action-capture"] if args.original_action_capture or args.cold_comparison == "frames" else []),
                            *(["--capture-profile", profile] if profile != "default" else []),
                            *(["--default-frame-pipeline"] if default_frames else []),
                            *(["--original-font-paths"] if original_fonts else []),
                            *(["--trace-at-navigation"] if args.trace_at_navigation else [])],
                           env=env, check=True, timeout=180)
            if args.reuse_scorer:
                worker.grade(folder)
            else:
                scorer.communicate(input=b"grade\n", timeout=180)
                if scorer.returncode:
                    raise RuntimeError(f"Independent scorer failed: {folder / 'scoring.log'}")
        phases = [json.loads(s) for s in (folder / "browser-phases.jsonl").read_text().splitlines()]
        episodes = json.loads((folder / "results.json").read_text(encoding="utf8"))["episodes"]
        rows.append(dict(trial=trial, first=first, originalFonts=original_fonts, defaultFrames=default_frames,
                         id=folder.name, phases=phases, strategies={
            s["strategy"]:dict(score=s["score"], answer=s["answer"], expected=s["expected"], steps=len(s["steps"])) for s in episodes
        }))
        if arm is not None:
            rows[-1].update(arm=arm, withinArm=within_arm, block=(trial-1)//5+1)
        print(f"round {trial}/{args.rounds} · {first} first · {folder.name}", flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x",encoding="utf8") as f:
        json.dump(rows, f, indent=2)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-root", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--scorer-python", default=os.environ.get("WEBARENA_PYTHON",sys.executable))
    p.add_argument("--lab", type=Path, default=LAB)
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--alternate", action="store_true")
    p.add_argument("--original-font-paths", action="store_true",
                   help="Reproduce the pre-fix font-serving control on the same snapshot")
    p.add_argument("--font-crossover", action="store_true",
                   help="Test original/fixed/fixed/original font handling in balanced four-round blocks")
    p.add_argument("--reuse-scorer", action="store_true")
    p.add_argument("--trace-at-navigation", action="store_true")
    p.add_argument("--default-frame-pipeline", action="store_true")
    p.add_argument("--frame-crossover", action="store_true",
                   help="Test default/modified/modified/default frame scheduling in four-round blocks")
    p.add_argument("--original-action-capture", action="store_true")
    p.add_argument("--cold-comparison", choices=("frames","capture"))
    p.add_argument("--control", choices=("classic","viewport","shared-css"), default="classic")
    p.add_argument("--candidate", choices=("continuous","steps","network","bundled","viewport","shared-css","linked-frames","default"), default="viewport",
                   help="Use default to exercise the browser runner without a profile override")
    args=p.parse_args()
    if args.cold_comparison and (not args.alternate or not args.reuse_scorer or args.rounds % 20
                                or args.frame_crossover or args.font_crossover or args.default_frame_pipeline
                                or args.original_action_capture or args.original_font_paths or args.trace_at_navigation):
        p.error("Balanced cold comparison requires --alternate --reuse-scorer and 20-round multiples")
    if args.frame_crossover and (not args.alternate or args.default_frame_pipeline
                                 or args.font_crossover or args.rounds % 4):
        p.error("Frame crossover requires alternating order in complete four-round blocks")
    if args.font_crossover and (not args.alternate or args.original_font_paths or args.rounds % 4):
        p.error("Font crossover requires alternating order in complete four-round blocks")
    if args.rounds < 1 or (args.alternate and args.rounds % 2):
        p.error("Use a positive round count and an even count for counterbalanced runs")
    run(args)
