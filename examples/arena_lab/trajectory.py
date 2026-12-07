"""Convert an episode and its Playwright trace into the project's Trajectory v1 format."""
import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import time
from uuid import uuid4
from zipfile import ZipFile

SCHEMA_VERSION = "1.0"
ARG_KEYS = {"selector", "name", "url", "value", "options", "strict", "timeout", "state",
            "waitUntil", "button", "clickCount", "key", "modifiers", "index", "arg", "expression"}


class Element(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tag = None
        self.attrs = {}
        self.text = []

    def handle_starttag(self, tag, attrs):
        if self.tag is None:
            self.tag = tag
            self.attrs = {k:v for k,v in attrs if k in {"id","class","role","aria-label","type",
                          "title","name","data-sku","data-role","href"} and v is not None}

    def handle_data(self, data):
        self.text.append(data)


def wire(value):
    """Unpack scalar, array and object values used by Playwright's wire protocol."""
    if not isinstance(value,dict): return value
    for k in ("s","n","b"):
        if k in value: return value[k]
    if "a" in value: return [wire(v) for v in value["a"]]
    if "o" in value: return {v["k"]:wire(v["v"]) for v in value["o"]}
    if value.get("v") in ("undefined","null"): return None
    return value


def compact(value):
    # Keep method results readable. The trace.zip retains the full payload.
    if isinstance(value,str) and len(value)>260:return value[:260]+"…"
    if isinstance(value,list):return [compact(v) for v in value[:12]]
    if isinstance(value,dict):return {k:compact(v) for k,v in value.items()}
    return value


def trace_groups(path):
    groups=[]
    batch=[]
    calls={}
    if not path.is_file():return [],None
    version=None
    epoch=None
    with ZipFile(path) as z, z.open("trace.trace") as stream:
        for line in stream:
            event=json.loads(line)
            kind=event["type"]
            if kind=="context-options":
                version=event.get("playwrightVersion")
                if "wallTime" in event and "monotonicTime" in event:
                    epoch=event["wallTime"]-event["monotonicTime"]
            elif kind=="frame-snapshot":
                snap=event["snapshot"]
                if snap.get("isMainFrame") and snap.get("callId") in calls:
                    calls[snap["callId"]]["url_"+snap["phase"]]=snap.get("frameUrl")
            elif kind=="before":
                method=event.get("method")
                if method == "evaluateExpression" and "/* first-frame-paint-timing */" in event.get("params", {}).get("expression", ""):
                    continue
                params = event.get("params", {})
                if method == "newCDPSession" or event.get("class") == "CDPSession":
                    continue
                viewport_boundary = method in ("waitForFunction","evaluateExpression") and "/* archive-viewport */" in params.get("expression", "")
                if method=="screenshot" or viewport_boundary:
                    groups.append(batch)
                    batch=[]
                elif method!="newPage":
                    args={k:v for k,v in event.get("params",{}).items() if k in ARG_KEYS}
                    if "arg" in args:args["arg"]=wire(args["arg"].get("value"))
                    call=dict(id=event["callId"],method=method,parameters=args,
                              start_ms=event.get("startTime"),end_ms=None,result=None,error=None)
                    if epoch is not None and call["start_ms"] is not None:
                        call["timestamp"]=datetime.fromtimestamp((epoch+call["start_ms"])/1000,timezone.utc).isoformat()
                    calls[call["id"]]=call
                    batch.append(call)
            elif event.get("callId") in calls:
                call=calls[event["callId"]]
                if kind=="log" and "locator resolved to" in event.get("message",""):
                    msg=event["message"]
                    if "<" in msg:
                        parsed=Element()
                        parsed.feed(msg[msg.index("<"):])
                        call["matched"]={"tag":parsed.tag,"attributes":parsed.attrs,
                                         "text":" ".join("".join(parsed.text).split()) or None}
                elif kind=="after":
                    result=event.get("result",{})
                    call.update(end_ms=event.get("endTime"),error=compact(event.get("error")),
                                result=compact(wire(result.get("value",result or None))))
    if batch:groups.append(batch)
    return groups,version


def step(index,label,phase,state,calls,before,after,ms,frames,error=None,result=None):
    before=next((c["url_before"] for c in calls if c.get("url_before")),before)
    if phase=="observe":
        after=next((c["url_after"] for c in reversed(calls) if c.get("url_after")),after)
    elements=[]
    for call in calls:
        selector=call["parameters"].get("selector")
        if selector:
            element={"call_id":call["id"],"selector":selector,**call.get("matched",{})}
            elements.append(element)
    primary=next((c for c in calls if c["method"] in ("click","fill","selectOption","goto","press")),
                 calls[-1] if calls else None)
    if ms is None and calls and calls[-1]["end_ms"] is not None:
        ms=round(calls[-1]["end_ms"]-calls[0]["start_ms"])
    return dict(index=index,label=label,
        task_state=dict(phase=phase,status=state,url_before=before,url_after=after),
        page_elements=elements,
        action=dict(type=primary["method"] if primary else phase,primary_call_id=primary["id"] if primary else None,
                    parameters=primary["parameters"] if primary else {},calls=calls),
        execution_feedback=dict(status=state,duration_ms=ms,result=result,error=error),
        frames=frames)


def convert(folder, episode=None, score=None, expected=None):
    ep=episode or json.loads((folder/"episode.json").read_text(encoding="utf8"))
    scored=folder/"eval_result.json"
    if score is None and scored.exists():score=json.loads(scored.read_text(encoding="utf8"))["score"]
    groups,version=trace_groups(folder/"trace.zip")
    def frame(i):
        name=f"{i:02}.jpg"
        return name if (folder/name).is_file() else None
    initial=frame(0)
    task={k:ep[k] for k in ("id","goal","family","strategy")}
    steps=[step(0,"观察初始页面","observe","succeeded" if initial else "failed",
                groups[0] if groups else [],None,ep["start_url"] if initial else None,None,
                {"before":None,"after":initial},None if initial else ep.get("error"))]
    previous=steps[0]["task_state"]["url_after"]
    for i,row in enumerate(ep["steps"],1):
        calls=groups[i] if i<len(groups) else []
        error=next((c["error"] for c in calls if c["error"]),None)
        outcome=row.get("result")
        if outcome is None and calls:outcome=calls[-1]["result"]
        s=step(i,row["label"],"action","succeeded" if row["ok"] else "failed",calls,
               previous,row.get("url"),row.get("ms"),{"before":frame(i-1),"after":frame(i)},
               error or (ep.get("error") if not row["ok"] else None),outcome)
        if ep["strategy"]=="webmcp" and ep.get("tool_calls"):
            tool=ep["tool_calls"][0]
            s["action"].update(type="executeTool",parameters={"api":tool["api"],**tool["arguments"]})
            s["execution_feedback"]["result"]=tool["result"]
        steps.append(s)
        previous=row.get("url")
    status="passed" if score==1 else "failed" if score is not None else "ungraded"
    last=frame(len(ep["steps"]))
    verdict=step(len(steps),"独立任务验收","evaluation",status,[],previous,previous,None,
                 {"before":last,"after":last},ep.get("error") or None,
                 dict(submitted=ep.get("answer"),expected=expected,score=score))
    verdict["action"].update(type="evaluate",parameters={"task_id":ep["id"]})
    steps.append(verdict)
    batch=folder.parents[2].name
    data=dict(schema_version=SCHEMA_VERSION,trajectory_id=f"{batch}/{ep['family']}/{ep['strategy']}/{ep['id']}",
              task=task,status=status,browser=ep.get("browser"),playwright_version=version,
              source=["episode.json"]+(["trace.zip"] if version else [])+(["eval_result.json"] if scored.is_file() else []),
              converted_at=datetime.now(timezone.utc).isoformat(),steps=steps)
    dest=folder/"trajectory.json"
    if ep["family"] == "bookstore" and "hits" in ep:
        data["retrieval_hits"] = ep["hits"]
    tmp=folder/f".{uuid4().hex}.tmp"
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf8")
    for attempt in range(20):
        try:
            tmp.replace(dest)
            break
        except PermissionError:
            if attempt==19:raise
            time.sleep(.05)
    return data


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("batch",type=Path)
    args=parser.parse_args()
    report=args.batch/"results.json"
    rows={r["path"]:r for r in json.loads(report.read_text(encoding="utf8"))["episodes"]} if report.exists() else {}
    files=sorted(args.batch.glob("*/*/*/episode.json"))
    for f in files:
        row=rows.get(f.parent.relative_to(args.batch).as_posix(),{})
        convert(f.parent,score=row.get("score"),expected=row.get("expected"))
    print(f"{len(files)} trajectories written")
