"""Open the interview home and start missing local demo services."""
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from project_paths import HR
LOCAL = build_opener(ProxyHandler({}))


def ready(port):
    try:
        with LOCAL.open(f"http://127.0.0.1:{port}/", timeout=1) as response:
            return response.status == 200
    except (OSError, URLError):
        return False


def ensure_service(port, command, *, seconds=10, env=None):
    if ready(port):
        return True
    log = ROOT / "portal-assets" / f"service-{port}.log"
    with log.open("w", encoding="utf-8") as output:
        process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=output,
                                   stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if ready(port):
            return True
        if process.poll() is not None:
            break
        time.sleep(.4)
    print(f"Service {port} did not start. See {log}", flush=True)
    return False


if __name__ == "__main__":
    if not ensure_service(8766, [sys.executable, "interview_portal.py"]):
        sys.exit(1)
    print("Preparing HR demo services...", flush=True)
    env = dict(os.environ, PYTHONUTF8="1", INTERVIEW_KNOWLEDGE_SOURCE=
               str(HR/"backend/src/main/java/com/lnxx/hr/rag/KnowledgeService.java"))
    backend = ensure_service(8765, [sys.executable, str(HR/"examples/interview/hr-run/check_local.py"), "serve"],
                             seconds=90, env=env)
    client = ensure_service(8767, ["node", "portal-assets/hr-preview.mjs"])
    print("http://127.0.0.1:8766/", flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open("http://127.0.0.1:8766/")
    sys.exit(0 if backend and client else 1)
