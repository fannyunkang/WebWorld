"""Collect reproducible machine and workload metadata without account or host identifiers."""
import argparse
import hashlib
import json
import platform
import re
from pathlib import Path
import subprocess
from importlib.metadata import version
import psutil


def collect(args):
    info = {
        "os": platform.platform(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "logicalCpu": psutil.cpu_count(),
        "physicalCpu": psutil.cpu_count(logical=False),
        "ramGiB": round(psutil.virtual_memory().total / 2**30, 2),
        "processor": platform.processor(),
    }
    if platform.system() == "Windows":
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
            capture_output=True,
            text=True,
            check=True,
        )
        info["processor"] = proc.stdout.strip()
    info["httpx"] = version("httpx")
    info["runtimeFiles"] = {}
    for name, path in (
        ("web_worker", args.web_worker),
        ("browser_runner", args.browser_runner),
        ("scorer", args.scorer),
        ("bank_intake", args.bank_intake),
        ("hr_stack", args.hr_stack),
    ):
        info["runtimeFiles"][name] = hashlib.sha256(
            path.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
    if args.web_run:
        env = json.loads((args.web_run / "environment-bookstore.json").read_text(encoding="utf8"))
        scored = json.loads((args.web_run / "results.json").read_text(encoding="utf8"))
        info.update(browser=env["browser"], stepBudget=env["step_budget"], scorer=scored["scorer"])
    if args.model_log:
        with args.model_log.open(encoding="utf8", errors="replace") as log:
            for line in log:
                match = re.search(r"threadpool init, n_threads = (\d+)", line)
                if match:
                    info["modelThreads"] = int(match.group(1))
                    break
    for key, path in (
        ("modelManifestHash", args.model_manifest),
        ("snapshotManifestHash", args.snapshot_manifest),
    ):
        if path:
            info[key] = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return info


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("web-worker", "browser-runner", "scorer", "bank-intake", "hr-stack", "out"):
        p.add_argument("--" + key, required=True, type=Path)
    p.add_argument("--web-run", type=Path)
    p.add_argument("--model-log", type=Path)
    p.add_argument("--model-manifest", type=Path)
    p.add_argument("--snapshot-manifest", type=Path)
    args = p.parse_args()
    data = collect(args)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
