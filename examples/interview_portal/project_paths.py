"""Compose the three sibling interview repositories without workstation-specific paths."""
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parents[2]
HR = Path(os.environ.get("HR_AGENT_REPO", WORKSPACE / "lnxx-hr-agent")).resolve()
BANK = Path(os.environ.get("BANK_AGENT_REPO", WORKSPACE / "LLaMA-Factory")).resolve() / "LLaMA-Factory"


def hr_service():
    path = str(HR / "examples/interview")
    if path not in sys.path:
        sys.path.insert(0, path)
    import hr_pair_service
    return hr_pair_service


def bank_service():
    path = str(BANK / "examples")
    if path not in sys.path:
        sys.path.insert(0,path)
    import material_desk
    return material_desk


def prepare_assets():
    """Copy the companion frontends and curated demo reports into the ignored runtime paths."""
    files = [(HR / "frontend/public/evaluation.html", ROOT / "hr-upgrade/frontend/public/evaluation.html")]
    for repo, name in ((HR, "hr"), (BANK, "bank")):
        for ext in ("js","html"):
            files.append((repo / f"examples/interview/live/{name}.{ext}", ROOT / f"live/{name}.{ext}"))
    for name in ("test-process.html","test-process.js","test-process.css","case-catalog.json","leave-repair.html","leave-repair-data.js"):
        files.append((HR / "examples/interview/live" / name, ROOT / "live" / name))
    for source in (HR / "examples/interview/reports/leave-repair").glob("*.json"):
        files.append((source, ROOT / "reports/leave-repair" / source.name))
    for batch in ("generated_before","generated_after","core_after"):
        files.append((HR / f"examples/interview/reports/{batch}/latest.json", ROOT / f"hr-run/{batch}/latest.json"))
    for file in (BANK / "examples/interview/runs").glob("*/*"):
        if file.suffix in (".html",".json",".jsonl"):
            files.append((file,ROOT / "bank-demo/runs" / file.parent.name / file.name))
    for source,dest in files:
        if source.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source,dest)
