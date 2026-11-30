"""Measure two fixed-path browser drivers on three of the frozen bookstore tasks."""
import argparse
from datetime import datetime,timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from importlib.metadata import version
import json
from pathlib import Path
from threading import Thread

HERE=Path(__file__).resolve().parent
# The mapping is manually maintained automation knowledge. Gold answers are used only after execution.
PLAN={9001:("Travel","title"),9002:("Mystery","price"),9005:("Poetry","title")}


def selenium_task(url,shelf,field,driver_path):
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait
    options=webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--no-proxy-server")
    with webdriver.Chrome(options=options,service=Service(str(driver_path))) as browser:
        browser.get(url)
        wait=WebDriverWait(browser,8)
        wait.until(EC.element_to_be_clickable((By.LINK_TEXT,shelf))).click()
        selector=".product_pod h3 a" if field=="title" else ".product_pod .price_color"
        item=wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR,selector)))
        return (item.get_dom_attribute("title") if field=="title" else item.text.lstrip("£")),browser.capabilities["browserVersion"]


def playwright_task(url,shelf,field,_):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="chrome")
        page=browser.new_page()
        page.goto(url)
        page.get_by_role("link",name=shelf,exact=True).click()
        value=(page.locator(".product_pod h3 a").first.get_attribute("title") if field=="title"
               else page.locator(".product_pod .price_color").first.inner_text().lstrip("£"))
        return value,browser.version


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--engine",choices=["selenium","playwright"],required=True)
    p.add_argument("--driver",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    gold=json.loads((HERE/"book_gold.json").read_text(encoding="utf8"))["cases"]
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self,*args):pass
    rows=[]
    with ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=HERE/"book-snapshot")) as server:
        Thread(target=server.serve_forever,daemon=True).start()
        task=selenium_task if args.engine=="selenium" else playwright_task
        for tid,(shelf,field) in PLAN.items():
            expected=gold[str(tid)]["value"]
            try:
                value,browser=task(f"http://127.0.0.1:{server.server_port}/index.html",shelf,field,args.driver)
                rows.append(dict(id=tid,answer=value,expected=expected,passed=value==expected,browser=browser))
            except Exception as exc:
                rows.append(dict(id=tid,expected=expected,passed=False,error=str(exc)[:350]))
        server.shutdown()
    result=dict(engine=args.engine,version=version(args.engine),utc=datetime.now(timezone.utc).isoformat(),rows=rows)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
    print([(r["id"],r["passed"]) for r in rows])
