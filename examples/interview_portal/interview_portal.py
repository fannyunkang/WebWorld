"""Serve only the published interview reports on the loopback interface."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import re
import smoke_overview as smoke
import live_workbench as live
from web_case_catalog import case_catalog
from project_paths import BANK, prepare_assets, hr_service, bank_service
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
HOME = "面试演示.html"
REPORTS = {
    HOME, "live/smoke.html", "live/smoke.js", "live/smoke.css",
    *(f"live/{file}" for file in ("web-test.html", "web-test.css", "web-test.js", "web-compare.js")),
    *(f"live/{file}" for file in ("web.html","bank.html","hr.html","workbench.css","common.js","web.js","bank.js","hr.js","fixed.json","inspector.js","inspector.css")),
    *(f"live/{f}" for f in ("test-process.html","test-process.js","test-process.css","case-catalog.json","leave-repair.html","leave-repair-data.js")),
    *(f"reports/leave-repair/{f}.json" for f in ("before-memory","after-memory","before-leave","after-leave","after-payroll")),
    "面试讲稿.html",
    *(f"portal-assets/{project}.jpg" for project in ("hr", "web", "bank")),
    "hr-upgrade/frontend/public/evaluation.html",
    *(f"hr-run/{batch}/latest.json" for batch in
      ("generated_before", "generated_after", "core_after")),
}
ARCHIVES = [
    ROOT / "bank-demo/runs/20261130-132634-547766",
    ROOT / "web-demo/runs/20261130-132239-800848",
    *(ROOT / "web-demo/benchmarks" / batch for batch in
      ("interview", "paired", "round-01", "workbench-check")),
]


class ReportHandler(SimpleHTTPRequestHandler):
    def json_response(self, status, payload):
        data = json.dumps(payload,ensure_ascii=False).encode("utf8")
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/smoke/latest":
            return self.json_response(200, smoke.latest())
        if path=="/api/web/trajectories":
            return self.json_response(200,live.trajectory_catalog())
        if path=="/api/hr/history":
            return self.json_response(200,hr_service().history())
        if path.startswith("/api/hr/pairs/"):
            try:return self.json_response(200,hr_service().status(path.rsplit("/",1)[-1]))
            except KeyError:return self.json_response(404,{"error":"未找到该批次"})
        if path == "/api/web/cases":
            return self.json_response(200, case_catalog(live.LAB, live.TASKS))
        if path == "/api/web/tasks":
            return self.json_response(200,list(live.TASKS.values()))
        if path == "/api/bank/companies":
            return self.json_response(200,bank_service().catalog())
        if path.startswith("/api/web/runs/"):
            try:
                return self.json_response(200,live.status(path.rsplit("/",1)[-1]))
            except KeyError:
                return self.json_response(404,{"error":"未找到本轮运行"})
        return super().do_GET()

    def do_POST(self):
        origin = self.headers.get("Origin")
        hosts = ("127.0.0.1:8766","localhost:8766")
        if self.headers.get("Host") not in hosts or (origin and origin != "http://"+self.headers["Host"]):
            return self.json_response(403,{"error":"请从本机工作台提交"})
        try:
            size = int(self.headers.get("Content-Length","0"))
            if not 0 < size <= 96000 or self.headers.get_content_type() != "application/json":
                raise ValueError("请求需要采用 JSON 格式，且小于 96 KB")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data,dict):
                raise ValueError("请求格式有误")
            if self.path == "/api/smoke/runs":
                return self.json_response(202, smoke.start(BANK.parent / ".agents/skills/bank-material-eval/scripts/run_acceptance.py"))
            if self.path == "/api/web/runs":
                return self.json_response(202,live.start(data.get("task")))
            if self.path == "/api/hr/pairs":
                return self.json_response(202,hr_service().start(data.get("suite"),data.get("repeats",1)))
            if self.path == "/api/bank/assess":
                return self.json_response(200,bank_service().assess(data.get("company"),data.get("submissions")))
            return self.json_response(404,{"error":"未知操作"})
        except BlockingIOError as exc:
            return self.json_response(409,{"error":str(exc)})
        except (ValueError,TypeError) as exc:
            return self.json_response(400,{"error":str(exc)})

    def send_head(self):
        path = unquote(urlsplit(self.path).path)
        if path == "/":
            self.path = "/" + HOME
        target = Path(self.translate_path(self.path)).resolve()
        allowed = target.is_relative_to(ROOT) and (
            target.relative_to(ROOT).as_posix() in REPORTS
            or smoke.ALLOWED.fullmatch(target.relative_to(ROOT).as_posix())
            or any(target.is_relative_to(folder) for folder in ARCHIVES)
            or re.fullmatch(r"web-demo/live-runs/[0-9a-f]{32}/(index\.html|results\.json|(bookstore|magento)/(direct|retrieval)/[0-9]+/([0-9]{2}\.jpg|episode\.json|trajectory\.json|network\.har|trace\.zip|eval_result\.json))",
                            target.relative_to(ROOT).as_posix())
        )
        if not allowed or not target.is_file():
            self.send_error(404)
            return None
        return super().send_head()


if __name__ == "__main__":
    prepare_assets()
    with ThreadingHTTPServer(("127.0.0.1", 8766),
                             partial(ReportHandler, directory=str(ROOT))) as server:
        live.recover()
        smoke.recover()
        print("http://127.0.0.1:8766/", flush=True)
        server.serve_forever()
