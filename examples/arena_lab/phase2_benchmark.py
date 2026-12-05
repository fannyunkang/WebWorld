"""Paired browser benchmark on two frozen layouts of the public practice bookstore."""
import argparse
from collections import Counter
from contextlib import ExitStack
from datetime import datetime, timezone
from decimal import Decimal
from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from io import BytesIO
import json
from pathlib import Path
from statistics import mean
import sys
from threading import Thread
from time import perf_counter
from urllib.parse import urlsplit

from PIL import Image
from playwright.sync_api import sync_playwright
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from fixed_baselines import PLAN
from policies import HERE, NoMatch, bookstore, memory_index

sys.path.insert(0, str(HERE.parents[1]))
SHELVES = {**{tid: entry[0] for tid, entry in PLAN.items()}, 9003:"Poetry", 9004:"Romance",
           9006:"Science Fiction", 9007:"Travel", 9008:"Mystery"}
METHODS = ["selenium", "playwright", "direct", "retrieval"]
LAYOUTS = ["original", "updated"]


def load(name):
    return json.loads((HERE/name).read_text(encoding="utf8"))


def serve(stack, snapshot, overlay):
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            file = Path(self.translate_path(self.path)).resolve()
            if not file.is_relative_to(snapshot) or not file.is_file():
                return self.send_error(404)
            if not overlay or file.suffix != ".html":
                return super().do_GET()
            body = file.read_bytes().replace(b"</body>", overlay + b"</body>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(snapshot))))
    Thread(target=server.serve_forever, daemon=True).start()
    stack.callback(server.shutdown)
    return f"http://127.0.0.1:{server.server_port}/index.html"


class Episode:
    def __init__(self, page, image, location, frames):
        self.page, self.image, self.location, self.frames = page, image, location, frames
        self.steps, self.hits = [], []
        self.capture_ms = 0

    def snapshot(self):
        start = perf_counter()
        with Image.open(BytesIO(self.image())) as picture:
            picture.thumbnail((896, 595))
            data = BytesIO()
            picture.convert("RGB").save(data, format="JPEG", quality=70)
        raw = data.getvalue()
        name = sha256(raw).hexdigest()[:32] + ".jpg"
        file = self.frames/name
        if not file.exists():
            file.write_bytes(raw)
        self.capture_ms += (perf_counter()-start)*1000
        return "frames/"+name

    def step(self, label, action):
        if len(self.steps) >= 8:
            raise NoMatch("超出 8 步预算")
        row = {"label":label, "before":urlsplit(self.location()).path, "ok":False}
        self.steps.append(row)
        start = perf_counter()
        try:
            result = action()
            row["ok"] = True
            if isinstance(result, str):
                row["result"] = result
            return result
        finally:
            row["ms"] = round((perf_counter()-start)*1000)
            row["after"] = urlsplit(self.location()).path
            row["frame"] = self.snapshot()


def fixed(ep, task, driver=None):
    shelf, field = SHELVES[task["id"]], task["field"]
    if driver is not None:
        wait = WebDriverWait(driver, 2, poll_frequency=.1)
        element = lambda selector: wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, selector)))
        open_shelf = lambda: wait.until(EC.element_to_be_clickable((By.LINK_TEXT, shelf))).click()
        click = lambda selector: element(selector).click()
        title = lambda: element(".product_pod h3 a").get_dom_attribute("title")
        price = lambda: element(".product_pod .price_color").text.lstrip("£")
        prices = lambda: [e.text for e in driver.find_elements(By.CSS_SELECTOR, ".product_pod .price_color")]
        detail = lambda: wait.until(EC.visibility_of_element_located(
            (By.XPATH, f"//tr[th[normalize-space()='{field}']]/td"))).text
    else:
        page = ep.page
        open_shelf = lambda: page.get_by_role("link", name=shelf, exact=True).first.click()
        click = lambda selector: page.locator(selector).first.click()
        title = lambda: page.locator(".product_pod h3 a").first.get_attribute("title")
        price = lambda: page.locator(".product_pod .price_color").first.inner_text().lstrip("£")
        prices = lambda: page.locator(".product_pod .price_color").all_inner_texts()
        detail = lambda: page.locator(f"xpath=//tr[th[normalize-space()='{field}']]/td").inner_text()
    ep.step("打开分类 "+shelf, open_shelf)
    if task["page"] == 2:
        ep.step("打开下一页", lambda: click("li.next a"))
    if field in ("UPC","Availability"):
        ep.step("打开首本书的商品详情", lambda: click(".product_pod h3 a"))
        read = detail
    elif field == "min_price":
        read = lambda: str(min(Decimal(p.strip().lstrip("£")) for p in prices()))
    else:
        read = price if field == "price" else title
    return ep.step("读取页面并提交 "+field, read)


def run(method, browser, driver_file, url, task, memory, frames):
    with ExitStack() as stack:
        driver = None
        if method == "selenium":
            opts = webdriver.ChromeOptions()
            opts.add_argument("--headless=new")
            opts.add_argument("--no-proxy-server")
            driver = stack.enter_context(webdriver.Chrome(options=opts, service=Service(str(driver_file))))
            chrome = driver.capabilities["browserVersion"]
            driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride",
                {"width":1280,"height":850,"deviceScaleFactor":1,"mobile":False})
            driver.set_page_load_timeout(15)
            goto = driver.get
            ep = Episode(None, driver.get_screenshot_as_png, lambda:driver.current_url, frames)
        else:
            ctx = browser.new_context(viewport={"width":1280,"height":850})
            stack.callback(ctx.close)
            page = ctx.new_page()
            page.set_default_timeout(2000)
            chrome = browser.version
            goto = lambda addr: page.goto(addr, wait_until="load", timeout=15000)
            ep = Episode(page, page.screenshot, lambda:page.url, frames)
        start = perf_counter()
        goto(url)
        initial = ep.snapshot()
        answer = None
        failure = ""
        try:
            if method in ("direct","retrieval"):
                answer = bookstore(ep, task, memory if method=="retrieval" else None)
            else:
                answer = fixed(ep, task, driver)
        except NoMatch as exc:
            ep.step("结束任务 · "+str(exc), lambda:None)
            failure = str(exc)
        except Exception as exc:
            failure = type(exc).__name__ + "：" + (ep.steps[-1]["label"] if ep.steps else "打开页面")
        wall = (perf_counter()-start)*1000
        return dict(method=method, browser=chrome, answer=answer, error=failure, initial=initial,
                    ms=round(wall-ep.capture_ms), wallMs=round(wall), steps=ep.steps, hits=ep.hits)


def divergence(a, b):
    for i in range(max(len(a),len(b))):
        if i >= min(len(a),len(b)) or a[i]["label"] != b[i]["label"]:
            return {"step":i+1,"kind":"动作选择不同"}
        for key in ("ok","after","result"):
            if a[i].get(key) != b[i].get(key):
                return {"step":i+1,"kind":"执行反馈不同"}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    snapshot = (HERE/"book-snapshot").resolve()
    tasks = load("tasks.json")
    gold = load("book_gold.json")["cases"]
    for ref in gold.values():
        file = snapshot/urlsplit(ref["source_url"]).path.lstrip("/")
        if sha256(file.read_bytes()).hexdigest() != ref["sha256"]:
            raise ValueError(f"Frozen reference changed: {file.name}")
    if not args.driver.is_file():
        parser.error("ChromeDriver executable missing")
    args.out.mkdir(parents=True, exist_ok=False)
    frames = args.out/"frames"
    frames.mkdir()
    memory = memory_index(load("shelf_memory.json"))
    overlay = (HERE/"phase2_layout.html").read_bytes()
    report = dict(utc=datetime.now(timezone.utc).isoformat(), versions={x:version(x) for x in ("selenium","playwright")},
                  layoutHash=sha256(overlay).hexdigest(), goldHash=sha256((HERE/"book_gold.json").read_bytes()).hexdigest(),
                  tasks=tasks, groups=[], summary=[])
    with ExitStack() as stack:
        urls = [serve(stack,snapshot,b""),
                serve(stack,snapshot,overlay)]
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(channel="chrome")
        stack.callback(browser.close)
        for i,task in enumerate(tasks):
            for j,layout in enumerate(LAYOUTS):
                offset = (i+j)%len(METHODS)
                rows = {}
                for method in METHODS[offset:] + METHODS[:offset]:
                    row = run(method,browser,args.driver,urls[j],task,memory,frames)
                    if row["browser"] != browser.version:
                        raise ValueError("Browser versions differ across drivers")
                    expected = gold[str(task["id"])]["value"]
                    row["passed"] = not row["error"] and row["answer"] == expected
                    if row["passed"]:
                        reason = ""
                    elif not row["error"]:
                        reason = "提交值与标准答案不符"
                    elif row["error"].startswith("无法将"):
                        reason = "没有匹配到可见入口"
                    elif "Timeout" in row["error"]:
                        reason = "等待目标控件超时"
                    else:
                        reason = "执行异常"
                    row["reason"] = reason
                    rows[method] = row
                group = dict(id=task["id"],layout=layout,expected=expected,runs=rows,
                             divergence=divergence(rows["direct"]["steps"],rows["retrieval"]["steps"]))
                report["groups"].append(group)
                print(layout, task["id"], {m:r["passed"] for m,r in rows.items()},flush=True)
    for layout in LAYOUTS:
        for method in METHODS:
            rows = [g["runs"][method] for g in report["groups"] if g["layout"]==layout]
            report["summary"].append(dict(layout=layout,method=method,total=len(rows),
                passed=sum(r["passed"] for r in rows),avgSteps=round(mean(len(r["steps"]) for r in rows),2),
                avgMs=round(mean(r["ms"] for r in rows)), failures=dict(Counter(r["reason"] for r in rows if not r["passed"]))))
    (args.out/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")


if __name__ == "__main__":
    main()
