"""Run paired browser tasks. One fresh browser context and one HAR per episode."""
import argparse
from base64 import b64decode
from io import BytesIO
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import sys
from threading import Thread
from time import perf_counter
from urllib.parse import urlsplit
from zipfile import ZipFile

from playwright.sync_api import sync_playwright
from policies import HERE, NoMatch, bookstore, memory_index, stock_task
from trajectory import convert
import phase_trace
import catalog_bundle
from snapshot_asset import LOCAL_SRC, ORIGINAL_SRC, pinned

BOOKS="https://books.toscrape.com/"
STOCK=[
    {"id":9101,"kind":"pack","cap":60,"goal":"预算 60 美元，找最便宜的在售背包","gold":"P10"},
    {"id":9102,"kind":"bottle","cap":30,"goal":"预算 30 美元，找最便宜的在售水瓶","gold":"B18"},
    {"id":9103,"kind":"tent","cap":90,"goal":"预算 90 美元，查询是否有在售帐篷","gold":"NO_MATCH"},
]


def save(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")


class Episode:
    def __init__(self,page,folder,profile_first_frame=False):
        self.profile_first_frame = profile_first_frame
        self.first_frame = {}
        self.frame_timings = []
        self.capture_profile = "classic"
        self.cdp = None
        self.saved_frames = None
        self.page,self.folder=page,folder
        self.steps,self.hits,self.tool_calls=[],[],[]
        self.spans = []

    @contextmanager
    def measure(self, group, operation):
        utc, clock = phase_trace.start()
        try:
            yield
        finally:
            self.spans.append(dict(group=group, operation=operation, start=utc,
                                   ms=round((perf_counter()-clock)*1000, 3)))

    def event(self,key,label,state,detail="",frame=None):
        row=dict(key=key,label=label,state=state,detail=detail,frame=frame,
                 time=datetime.now(timezone.utc).isoformat())
        with (self.folder/"events.jsonl").open("a",encoding="utf8") as log:
            log.write(json.dumps(row,ensure_ascii=False)+"\n")

    def stage_frame(self, pending, image_bytes):
        # Only finalized immutable frames from this task pair enter the index.
        parts = dict(openMs=0., payloadMs=0., closeMs=0., linkMs=0., mode="write")
        source = self.saved_frames.get(image_bytes) if self.saved_frames is not None else None
        if source is not None:
            started = perf_counter()
            try:
                os.link(source, pending)
            except FileExistsError:
                # Never truncate a pre-existing link on the fallback path.
                raise
            except OSError as error:
                parts.update(mode="fallback", linkError=error.errno)
            else:
                parts["mode"] = "link"
            parts["linkMs"] = (perf_counter()-started)*1000
            if parts["mode"] == "link":
                return parts
        started = perf_counter()
        with pending.open("wb") as stream:
            opened = perf_counter()
            if stream.write(image_bytes) != len(image_bytes):
                raise OSError("Incomplete frame write")
            copied = perf_counter()
        closed = perf_counter()
        parts.update(openMs=(opened-started)*1000, payloadMs=(copied-opened)*1000,
                     closeMs=(closed-copied)*1000)
        return parts

    def photo(self, index):
        image=self.folder/f"{index:02}.jpg"
        pending=image.with_suffix(".part")
        with self.measure("archive", "screenshot"):
            started = perf_counter()
            if index and self.capture_profile != "classic":
                # This fixed-viewport snapshot has no editable controls in use.
                # The traced readiness call also delimits the end of this action.
                if self.capture_profile == "continuous":
                    self.page.wait_for_function("/* archive-viewport */ () => document.fonts.status === 'loaded'", timeout=8000)
                else:
                    self.page.evaluate("/* archive-viewport */ () => document.fonts.ready.then(() => true)")
                if self.cdp is None:
                    self.cdp = self.page.context.new_cdp_session(self.page)
                packet = self.cdp.send("Page.captureScreenshot", {"format":"jpeg", "quality":62,
                                       "optimizeForSpeed":self.capture_profile in ("network", "bundled", "viewport", "shared-css"), "fromSurface":True, "captureBeyondViewport":False})
                image_bytes = b64decode(packet["data"], validate=True)
            else:
                image_bytes = self.page.screenshot(type="jpeg", quality=62, timeout=8000)
            captured = perf_counter()
            if self.profile_first_frame:
                parts = self.stage_frame(pending, image_bytes)
            else:
                pending.write_bytes(image_bytes)
            flushed = perf_counter()
            try:
                pending.replace(image)
            except OSError:
                pending.unlink(missing_ok=True)
                raise
            written = perf_counter()
        if self.saved_frames is not None:
            self.saved_frames.setdefault(image_bytes, image)
        if self.profile_first_frame:
            self.frame_timings.append(dict(index=index, captureMs=(captured-started)*1000,
                                           writeMs=(flushed-captured)*1000, replaceMs=(written-flushed)*1000,
                                           bytes=len(image_bytes), **parts))
        if self.profile_first_frame and index == 0:
            # Read Paint Timing only after the real frame is archived. It overlaps
            # navigation and capture and must not be summed with host-side spans.
            self.first_frame = {
                "captureMs": (captured - started) * 1000,
                "writeMs": (written - captured) * 1000,
                "bytes": len(image_bytes),
                "paint": self.page.evaluate("""() => { /* first-frame-paint-timing */
                    const entry = performance.getEntriesByName("first-contentful-paint")[0];
                    const nav = performance.getEntriesByType("navigation")[0];
                    const resources = performance.getEntriesByType("resource")
                        .filter(r => /\.(css|js)$|\/fonts\//.test(r.name))
                        .map(r => ({url:r.name, start:r.startTime, end:r.responseEnd,
                                    bytes:r.transferSize, blocking:r.renderBlockingStatus}));
                    return {fcpMs: entry?.startTime ?? null, originMs: performance.timeOrigin,
                            responseStart:nav.responseStart, responseEnd:nav.responseEnd,
                            interactive:nav.domInteractive, dcl:nav.domContentLoadedEventEnd, resources};
                }"""),
            }

    def step(self,label,action):
        if len(self.steps)>=8:
            raise NoMatch("8 步预算已耗尽")
        start=perf_counter()
        row={"label":label,"ok":False}
        self.steps.append(row)
        index=len(self.steps)
        self.event(f"action-{index}",label,"running")
        try:
            with self.measure("page", label):
                value=action()
            row["ok"]=True
            if isinstance(value,(str,int,float,bool)):row["result"]=value
            return value
        finally:
            row["ms"]=round((perf_counter()-start)*1000)
            row["url"]=self.page.url
            self.photo(len(self.steps))
            self.event(f"action-{index}",label,"done" if row["ok"] else "failed",
                       f"{row['ms']} ms · {self.page.url}",index)


def export_trace_har(trace, target, browser_version):
    """Export the actual HAR entries already collected by Playwright tracing."""
    with ZipFile(trace) as archive:
        context = json.loads(archive.open("trace.trace").readline())
        entries = [json.loads(line)["snapshot"] for line in archive.read("trace.network").splitlines()]
    # HAR 1.2 makes pages optional. Remove their references when exporting
    # standalone request records. Bodies remain available in the native ZIP.
    for entry in entries:
        entry.pop("pageref", None)
        entry["response"]["content"].pop("_sha1", None)
    target.write_text(json.dumps({"log": {"version": "1.2",
        "creator": {"name": "Playwright Trace", "version": context["playwrightVersion"]},
        "browser": {"name": "chromium", "version": browser_version}, "entries": entries}},
        ensure_ascii=False, separators=(",", ":")), encoding="utf8")


def run_episode(browser,root,task,strategy,family,url,act,storage=None,trace_at_navigation=False,capture_profile="classic",saved_frames=None):
    folder=root/family/strategy/str(task["id"])
    folder.mkdir(parents=True)
    ep = Episode(None, folder, profile_first_frame=family=="bookstore" and task["id"]==9002)
    native_har = capture_profile in ("network", "bundled", "viewport", "shared-css")
    with ep.measure("setup", "new_context"):
        har_options = {} if native_har else {"record_har_path": folder/"network.har", "record_har_content": "omit"}
        ctx = browser.new_context(viewport={"width":1280,"height":850}, storage_state=storage,
                                  **har_options)
    ctx.set_default_timeout(6500)
    def start_trace():
        with ep.measure("setup", "start_trace"):
            # The fixed task already captures a full JPEG at each observed state.
            # Keep native actions, DOM snapshots and network events in both modes.
            ctx.tracing.start(snapshots=True, screenshots=capture_profile in ("classic", "continuous"))
    if not trace_at_navigation:
        start_trace()
    with ep.measure("setup", "new_page"):
        page = ctx.new_page()
    if trace_at_navigation:
        start_trace()
    ep.page = page
    ep.capture_profile = capture_profile
    ep.saved_frames = saved_frames
    answer=None
    error=""
    ep.event("context","建立独立浏览器会话","done",browser.version)
    ep.event("observe","打开页面并观察控件","running")
    try:
        with ep.measure("page", "initial_navigation"):
            page.goto(url,wait_until="domcontentloaded",timeout=30000)
        if family=="bookstore":
            with ep.measure("page", "wait_menu"):
                if capture_profile not in ("viewport","shared-css") or not page.evaluate("""() => {
                    const menu = document.querySelector('.side_categories');
                    return menu && menu.getClientRects().length > 0 &&
                           getComputedStyle(menu).visibility === 'visible';
                }"""):
                    page.locator(".side_categories").wait_for()
        if family=="webmcp" and strategy=="webmcp":
            page.wait_for_selector('body[data-webmcp="ready"]',state="attached")
        if family=="magento": page.locator("#nav").wait_for(timeout=25000)
        ep.photo(0)
        ep.event("observe","打开页面并观察控件","done",page.url,0)
        ep.event("operate","选择入口并执行页面动作","running")
        try:
            answer=act(ep)
            ep.event("operate","选择入口并执行页面动作","done")
            ep.event("submit","提交任务结果","done",str(answer))
        except NoMatch as exc:
            if len(ep.steps)<8:
                ep.step("结束任务 · "+str(exc),lambda:None)
            raise
    except Exception as exc:
        error=type(exc).__name__+" · "+str(exc).split("Call log:")[0].strip()[:450]
        observed=(folder/"00.jpg").exists()
        ep.event("operate" if observed else "observe",
                 "选择入口并执行页面动作" if observed else "打开页面并观察控件","failed",error)
    finally:
        with ep.measure("archive", "flush_trace_and_har"):
            ctx.tracing.stop(path=folder/"trace.zip")
            ctx.close()
            if native_har:
                export_trace_har(folder/"trace.zip", folder/"network.har", browser.version)
    record={"family":family,"strategy":strategy,"id":task["id"],"goal":task["goal"],"steps":ep.steps,
            "hits":ep.hits,"tool_calls":ep.tool_calls,"answer":answer,"error":error,
            "browser":browser.version,"start_url":url}
    with ep.measure("archive", "episode_and_trajectory"):
        save(folder/"episode.json",record)
        convert(folder,record)
    task_type=task.get("type","RETRIEVE")
    save(folder/"agent_response.json",{"task_type":task_type,"status":"UNKNOWN_ERROR" if error else "SUCCESS",
         "retrieved_data":None if error or task_type=="NAVIGATE" else [answer],"error_details":error or None})
    if ep.first_frame:
        save(folder/"first-frame.json", ep.first_frame)
        save(folder/"frame-timings.json", ep.frame_timings)
    save(folder/"strategy-spans.json", ep.spans)
    print(f"{family} {task['id']} {strategy}: {len(ep.steps)} steps, {error or 'submitted'}",flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--project",type=Path,default=HERE.parents[1])
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--task",type=int,help="Run one task ID with both policies")
    p.add_argument("--suites",nargs="+",choices=["bookstore","webmcp","magento"],default=["bookstore","webmcp","magento"])
    p.add_argument("--magento",default="http://localhost:7780/admin")
    p.add_argument("--book-first", choices=("scheduled","direct","retrieval"),
                   default="scheduled", help="Control order for paired diagnostic runs")
    p.add_argument("--headed",action="store_true")
    p.add_argument("--book-snapshot",action="store_true",help="Use the frozen upstream bookstore HTML at localhost")
    p.add_argument("--original-font-paths", action="store_true",
                   help="Replay the historical snapshot font URL handling for paired measurements")
    p.add_argument("--trace-at-navigation", action="store_true",
                   help="Test starting native tracing after blank-tab creation")
    p.add_argument("--default-frame-pipeline", action="store_true",
                   help="Replay the original headless 9002 frame scheduling")
    p.add_argument("--original-action-capture", action="store_true", help="Replay the previous 9002 capture and delivery settings")
    p.add_argument("--capture-profile", choices=("classic","continuous","steps","network","bundled","viewport","shared-css","linked-frames"),
                   default="linked-frames", help="Task 9002 evidence capture / snapshot delivery configuration")
    args=p.parse_args()
    book_tasks=json.loads((HERE/"tasks.json").read_text(encoding="utf8"))
    magento_tasks=json.loads((HERE/"magento_tasks.json").read_text(encoding="utf8"))
    catalogs={"bookstore":book_tasks,"magento":magento_tasks,"webmcp":STOCK}
    if args.task is not None:
        args.suites=[s for s in args.suites if any(t["id"]==args.task for t in catalogs[s])]
        if not args.suites: p.error("No such task in selected suites")
    sys.path.insert(0,str(args.project))
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    for suite in args.suites:
        if (out/suite).exists(): p.error("批次目录已含该任务集，请使用新的 --out")
    snapshot = (HERE / "book-snapshot").resolve()
    local_script = args.book_snapshot and "bookstore" in args.suites and pinned(snapshot)
    font_dir = snapshot / "static/oscar/fonts"
    # The upstream CSS uses a literal encoded '?' in these filenames. freeze_pages
    # preserves that spelling, while SimpleHTTPRequestHandler normally decodes it.
    encoded_fonts = {
        "/book-snapshot/static/oscar/fonts/" + f.name: f
        for f in font_dir.glob("*%3F*") if f.is_file()
    } if args.book_snapshot and not args.original_font_paths else {}
    fast_capture = (os.name == "nt" and not args.headed and args.book_snapshot and args.task == 9002
                    and args.suites == ["bookstore"] and not args.original_action_capture
                    and not args.default_frame_pipeline and not args.original_font_paths and args.capture_profile != "classic")
    profile = args.capture_profile if fast_capture else "classic"
    render_profile = "shared-css" if profile == "linked-frames" else profile
    native_har = render_profile in ("network", "bundled", "viewport", "shared-css")
    bundle = render_profile in ("bundled", "viewport", "shared-css")
    font_url = "/book-snapshot/static/oscar/fonts/fontawesome-webfont.woff%3Fv=3.2.1"
    class ShopHandler(SimpleHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = fast_capture
        # Avoid initializing the Windows registry MIME database on the first
        # HTML request. Unknown extensions retain the standard-library behavior.
        snapshot_types = {".html": "text/html", ".css": "text/css", ".js": "application/javascript",
                          ".jpg": "image/jpeg", ".png": "image/png", ".woff": "font/woff"}

        def guess_type(self, path):
            if "%3F" in Path(path).name:
                extension = Path(Path(path).name.partition("%3F")[0]).suffix
                font_type = {".woff": "font/woff", ".ttf": "font/ttf", ".eot": "application/vnd.ms-fontobject"}.get(extension)
                if font_type:
                    return font_type
            return self.snapshot_types.get(Path(path).suffix.lower()) or super().guess_type(path)

        def translate_path(self, path):
            font = encoded_fonts.get(urlsplit(path).path)
            return str(font) if font else super().translate_path(path)

        def end_headers(self):
            if native_har and self.path.startswith("/book-snapshot/") and not self.path.endswith(".html"):
                self.send_header("Cache-Control", "private, max-age=3600, immutable")
            super().end_headers()

        def send_head(self):
            if render_profile == "shared-css" and self.path == catalog_bundle.STYLESHEET:
                content = catalog_bundle.styles(snapshot)
                self.send_response(200)
                self.send_header("Content-Type", "text/css")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                return BytesIO(content)
            if bundle and self.path == catalog_bundle.BUNDLE:
                content = catalog_bundle.widgets(snapshot)
                self.send_response(200)
                self.send_header("Content-Type", "application/javascript")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                return BytesIO(content)
            if local_script:
                path = Path(self.translate_path(self.path))
                if path.suffix == ".html" and path.resolve().is_relative_to(snapshot) and path.is_file():
                    body = path.read_bytes().replace(ORIGINAL_SRC, LOCAL_SRC)
                    if bundle:
                        body = catalog_bundle.package(snapshot, body, shared_css=render_profile=="shared-css")
                        if render_profile in ("viewport","shared-css"):
                            body = catalog_bundle.defer_offscreen_covers(body)
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    if render_profile == "shared-css":
                        self.send_header("Link", f'<{catalog_bundle.STYLESHEET}>; rel=preload; as=style')
                    if fast_capture and font_url in encoded_fonts:
                        self.send_header("Link", f'<{font_url}>; rel=preload; as=font; type="font/woff"; crossorigin')
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    return BytesIO(body)
            return super().send_head()

        def log_message(self,*args): pass
        def do_GET(self):
            if self.path!="/shop.html" and not self.path.startswith("/book-snapshot/"):
                self.send_error(404);return
            super().do_GET()
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(ShopHandler,directory=str(HERE)))
    # Only the controlled catalog page is served over loopback.
    Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    try:
        launch = phase_trace.start()
        with sync_playwright() as pw:
            flags = ["--enable-features=WebMCP"]
            if os.name == "nt" and not args.headed and args.suites == ["bookstore"] and args.book_snapshot:
                flags.append("--disable-gpu")
            frame_barrier = (os.name == "nt" and not args.headed and args.book_snapshot
                             and args.suites == ["bookstore"] and args.task == 9002
                             and not args.default_frame_pipeline)
            if frame_barrier:
                flags.append("--run-all-compositor-stages-before-draw")
            browser=pw.chromium.launch(channel="chrome",headless=not args.headed,args=flags)
            phase_trace.finish(out, "browser", "browser_launch", launch)
            save(out/("environment-"+"-".join(args.suites)+".json"),{"browser":"Chrome "+browser.version,
                 "start_utc":datetime.now(timezone.utc).isoformat(),"step_budget":8,"suites":args.suites,
                 "frame_barrier": frame_barrier, "direct_capture": fast_capture, "continuous_filmstrip": profile in ("classic","continuous"),
                 "har_from_native_trace": native_har, "bundled_catalog": bundle, "capture_profile": profile,
                 "snapshot_jquery": "pinned-local" if local_script else "original-url"})
            if "bookstore" in args.suites:
                book_url=f"http://127.0.0.1:{server.server_port}/book-snapshot/index.html" if args.book_snapshot else BOOKS
                with phase_trace.span(out, "index", "memory_index_build"):
                    memory=memory_index(json.loads((HERE/"shelf_memory.json").read_text(encoding="utf8")))
                for i,task in enumerate(book_tasks):
                    if args.task is not None and task["id"]!=args.task: continue
                    direct_first = args.book_first == "direct" or (args.book_first == "scheduled" and i % 2 == 0)
                    saved_frames = {} if profile == "linked-frames" else None
                    for strategy in (("direct","retrieval") if direct_first else ("retrieval","direct")):
                        with phase_trace.span(out, "browser", strategy):
                            run_episode(browser,out,task,strategy,"bookstore",book_url,lambda ep:bookstore(ep,task,memory if strategy=="retrieval" else None),
                                        trace_at_navigation=args.book_snapshot and task["id"]==9002 and args.trace_at_navigation,
                                        capture_profile=render_profile, saved_frames=saved_frames)
            if "webmcp" in args.suites:
                url=f"http://127.0.0.1:{server.server_port}/shop.html"
                for i,task in enumerate(STOCK):
                    if args.task is not None and task["id"]!=args.task: continue
                    for strategy in (["dom","webmcp"] if i%2==0 else ["webmcp","dom"]):
                        run_episode(browser,out,task,strategy,"webmcp",url,lambda ep:stock_task(ep,task,strategy=="webmcp"))
            if "magento" in args.suites:
                from magento import run_magento
                run_magento(browser,out,args.magento,run_episode,task_id=args.task)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()

if __name__=="__main__":
    main()
