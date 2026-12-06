"""Public test specifications, kept separate from the inputs to the browser policies."""
import json
from pathlib import Path


def case_catalog(lab, tasks):
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))

    gold = read(lab / "book_gold.json")["cases"]
    references = read(Path(__file__).with_name("magento_reference.json"))
    cases = []
    for family, filename in (("bookstore", "tasks.json"), ("magento", "magento_tasks.json")):
        for spec in read(lab / filename):
            tid = spec["id"]
            if family == "bookstore":
                ref = gold[str(tid)]
                expected = ref["value"]
                source = {"file": "book_gold.json", "page": ref["source_url"], "sha256": ref["sha256"]}
                check = "对照冻结书店参考答案，独立校验提交值。"
            else:
                expected = references["cases"][str(tid)]
                source = {"file": references["file"], "version": references["version"], "sha256": references["sha256"]}
                check = ("WebArena-Verified 核对目标导航的网络事件。"
                         if spec["type"] == "NAVIGATE" else "WebArena-Verified 核对提交的检索结果。")
            cases.append(dict(tasks[tid], input=spec, expected=expected, reference=source, assertion=check))
    return cases
