"""Audit the original 9002 cover failure and two independent, balanced reruns."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
from urllib.parse import urlsplit
from zipfile import ZipFile

from PIL import Image, ImageChops

from build_cold_max import HERE, SOURCE, read, run_group, save
from build_p95 import archive, stats

RUN = "498508b305df47acbf5019f0b054ff14"
COVER = "/book-snapshot/media/cache/26/0c/260c6ae16bce31c8f8c95daddd9f4a1c.jpg"
STAGES = ("direct","retrieval")


def requests(folder):
    return [e for e in read(folder/"network.har")["log"]["entries"] if urlsplit(e["request"]["url"]).path==COVER]


def trace_details(folder, out, side):
    with ZipFile(folder/"trace.zip") as z:
        events = [json.loads(l) for l in z.read("trace.trace").splitlines()]
        network = [json.loads(l)["snapshot"] for l in z.read("trace.network").splitlines()]
    origin = next(e["startTime"] for e in events if e.get("method")=="goto")
    camera = next(e for e in events if e.get("method")=="screenshot")
    end = next(e["endTime"] for e in events if e.get("callId")==camera["callId"] and e["type"]=="after")
    covers = [e for e in network if urlsplit(e["request"]["url"]).path==COVER]
    if len(covers)!=1:
        raise ValueError("Unexpected number of original cover attempts")
    resource = covers[0]
    start = resource["_monotonicTime"]-origin
    resp = resource["response"]
    probe = read(folder/"first-frame.json")["paint"]
    clock = events[0]["monotonicTime"]-events[0]["wallTime"]
    paint = probe["originMs"]+clock+probe["fcpMs"]-origin
    # Keep the archival tree usable on a second machine without live-runs.
    trace = f"traces/{RUN}-{side}.zip"
    digest = sha256((folder/"trace.zip").read_bytes()).hexdigest()
    if digest!=read(out/f"evidence/{RUN}-{side}.json")["rawSha256"]["trace.zip"]:
        raise ValueError("Original trace digest mismatch")
    copyfile(folder/"trace.zip",out/trace)
    return dict(side=side,trace=trace,sha256=digest,status=resp["status"],failure=resp.get("_failureText"),
                bytes=resp["content"]["size"],coverStart=start,coverEnd=start+resource["time"],
                screenshotStart=camera["startTime"]-origin,screenshotEnd=end-origin,paint=paint,
                call=camera["callId"],path=COVER)


def incident(root,out):
    record = read(out/"p95.json")["batches"]["shared-css"]["rows"]
    row = next(r for r in record if r["id"]==RUN and r["side"]=="direct")
    delta, = row["frameDifferences"]
    actual,reference = [f"frames/{delta[k]}.jpg" for k in ("actual","expected")]
    for name in (actual,reference):
        if sha256((out/name).read_bytes()).hexdigest()!=Path(name).stem:
            raise ValueError("Original frame digest mismatch")
    path = root/RUN/"bookstore"
    if (path/"direct/9002/00.jpg").read_bytes()!=(out/actual).read_bytes() or (path/"retrieval/9002/00.jpg").read_bytes()!=(out/reference).read_bytes():
        raise ValueError("Incorrect matched frames")
    with Image.open(out/actual) as a, Image.open(out/reference) as b:
        diff = ImageChops.difference(a.convert("RGB"),b.convert("RGB"))
    red,green,blue = diff.split()
    mask=ImageChops.lighter(red,ImageChops.lighter(green,blue)).point(lambda v:255 if v else 0)
    overlay = Image.new("RGB",mask.size,"#132a30")
    overlay.paste("#ff914d",mask=mask)
    overlay.save(out/"cover-pixel-diff.png")
    return dict(actual=actual,reference=reference,diff="cover-pixel-diff.png",box=mask.getbbox(),
                pixels=mask.histogram()[255],size=mask.size,trial=row["trial"],cold=row["cold"],first=row["first"],
                traces=[trace_details(path/side/"9002",out,side) for side in STAGES])


def build(root, src, out, snapshot):
    host=read(out/"data.json")["host"]
    issue=incident(root,out)
    manifest = snapshot/"sources.json"
    digest = sha256(manifest.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    if digest != host["snapshotManifestHash"]:
        raise ValueError("The frozen snapshot differs from the baseline")
    sources=read(manifest)
    for relative,url in (("index.html","https://books.toscrape.com/"),
                         ("catalogue/category/books/mystery_3/index.html","https://books.toscrape.com/catalogue/category/books/mystery_3/index.html")):
        if sha256((snapshot/relative).read_bytes()).hexdigest()!=sources[url]:
            raise ValueError("Frozen book page changed: "+relative)
    replay=read(src/"cover-replay.json")
    for r,key in zip(replay,("reference","actual"),strict=True):
        if r["sha256"]!=Path(issue[key]).stem:
            raise ValueError(f"Controlled replay did not reproduce {key}")
    issue["replay"]=replay
    prior=read(out/"p95.json")
    target=prior["batches"]["shared-css"]["metrics"][1]
    results={}
    seen=set()
    for name in ("first","second"):
        jobs=read(src/(name+".json"))
        ids={j["id"] for j in jobs}
        if len(jobs)!=40 or len(ids)!=40 or seen & ids:
            raise ValueError("Missing or repeated jobs")
        seen.update(ids)
        for job in jobs:
            env=read(root/job["id"]/"environment-bookstore.json")
            if env["browser"]!=host["browser"] or read(root/job["id"]/"results.json")["scorer"]!=host["scorer"] or env["step_budget"]!=8:
                raise ValueError("Runtime changed")
        rows=run_group(jobs,root,out,"frame-audit",profiles=("viewport","shared-css"))
        for r in rows:
            cover=requests(root/r["id"]/"bookstore"/r["side"]/"9002")
            r["coverStatus"]=[dict(status=e["response"]["status"],error=e["response"].get("_failureText")) for e in cover]
        arms=[]
        for arm in (0,1):
            group=[r for r in rows if r["arm"]==arm]
            if sum(r["cold"] for r in group)!=8 or sum(r["side"]=="direct" and r["first"] for r in group)!=10:
                raise ValueError("Invalid cold / first-position balance")
            s=stats(group)
            s["correct"]=sum(r["score"]==1 and r["answer"]=="47.82" and r["steps"]==2 for r in group)
            s["firstFrames"]=sum(not any(d["index"]==0 for d in r["frameDifferences"]) for r in group)
            s["coverOk"]=sum(bool(r["coverStatus"]) and all(e["status"]==200 for e in r["coverStatus"]) for r in group)
            s["passedGate"]=(s["total"]["p95"]<=prior["totalLimit"] and s["fcp"]["p95"]<=prior["fcpLimit"]
                             and s["correct"]==40 and s["exactFrames"]==120)
            # n=40, so nearest-rank P95 is the 38th value (index 37).
            tail=sorted(group,key=lambda r:r["metrics"]["total"])[37]
            archive(tail,root,out)
            s["tail"]=dict(id=tail["id"],trial=tail["trial"],side=tail["side"],trace=tail["trace"],
                           evidence=tail["evidence"],frames=tail["frames"],metrics=tail["metrics"])
            arms.append(s)
        results[name]=dict(arms=arms,rows=rows)
    save(out/"frame-audit.json",dict(incident=issue,batches=results,previous=target,
        totalLimit=prior["totalLimit"],fcpLimit=prior["fcpLimit"],browser=host["browser"],snapshotSha256=digest))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-root",type=Path,required=True)
    p.add_argument("--source",type=Path,default=SOURCE/"frame-audit")
    p.add_argument("--out",type=Path,default=HERE.parent/"web-demo/benchmarks/interview/cold-max")
    p.add_argument("--snapshot",type=Path,default=SOURCE.parent/"book-snapshot")
    a=p.parse_args()
    build(a.run_root,a.source,a.out,a.snapshot)
