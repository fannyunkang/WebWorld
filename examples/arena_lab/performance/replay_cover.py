"""Replay the recorded book page, changing only the second cover's response."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit
from zipfile import ZipFile

from playwright.sync_api import sync_playwright

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
from catalog_bundle import BUNDLE, widgets
from snapshot_asset import RELATIVE, pinned

TARGET = "/book-snapshot/media/cache/26/0c/260c6ae16bce31c8f8c95daddd9f4a1c.jpg"
HOME = "/book-snapshot/index.html"


def run(trace, snapshot, output):
    if not pinned(snapshot):
        raise ValueError("Missing pinned catalog assets")
    bodies = {}
    with ZipFile(trace) as z:
        for line in z.read("trace.network").splitlines():
            entry = json.loads(line)["snapshot"]
            response = entry["response"]
            file = response["content"].get("_file")
            if response["status"] == 200 and file:
                bodies[urlsplit(entry["request"]["url"]).path] = (response["content"]["mimeType"], z.read(file))
    # Native tracing omits script bodies. Use the same frozen jQuery and widget bundle.
    bodies["/book-snapshot/"+RELATIVE] = ("application/javascript", (snapshot/RELATIVE).read_bytes())
    bodies[BUNDLE] = ("application/javascript", widgets(snapshot))
    output.mkdir(parents=True, exist_ok=True)
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome",headless=True,args=["--disable-gpu","--run-all-compositor-stages-before-draw"])
        for omit in (False, True):
            ctx = browser.new_context(viewport=dict(width=1280,height=850))
            page = ctx.new_page()
            other_missing = []
            def serve(route):
                path = urlsplit(route.request.url).path
                if omit and path==TARGET:
                    route.abort("failed")
                elif path in bodies:
                    mime,body = bodies[path]
                    route.fulfill(status=200,content_type=mime,body=body)
                else:
                    other_missing.append(path)
                    route.abort("failed")
            page.route("**/*", serve)
            page.goto("http://127.0.0.1"+HOME,wait_until="load")
            page.evaluate("document.fonts.ready.then(() => true)")
            element=page.locator('img[alt="Tipping the Velvet"]').evaluate("""img => {
                const rect = e => {const {x,y,width,height}=e.getBoundingClientRect();return {x,y,width,height}};
                return {alt:img.alt,src:img.getAttribute('src'),complete:img.complete,
                    naturalWidth:img.naturalWidth,image:rect(img),container:rect(img.closest('.image_container'))};
            }""")
            shot=page.screenshot(type="jpeg",quality=62)
            if other_missing or bool(element["naturalWidth"])==omit:
                raise ValueError(f"Unexpected replay state: {other_missing}, {element}")
            results.append(dict(coverDelivered=not omit,element=element,sha256=sha256(shot).hexdigest()))
            ctx.close()
        browser.close()
    (output/"cover-replay.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")
    print([(r["coverDelivered"],r["sha256"],r["element"]["naturalWidth"]) for r in results])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace",required=True,type=Path)
    parser.add_argument("--snapshot",type=Path,default=LAB/"book-snapshot")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    run(args.trace,args.snapshot,args.out)
