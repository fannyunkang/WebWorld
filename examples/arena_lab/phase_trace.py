"""Wall-clock placement and monotonic durations for joined browser/scorer traces."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from time import perf_counter


def start():
    return datetime.now(timezone.utc).isoformat(), perf_counter()


def finish(folder, worker, name, stamp):
    row = {"stage": name, "start": stamp[0], "ms": round((perf_counter()-stamp[1])*1000, 2)}
    with (folder / (worker + "-phases.jsonl")).open("a", encoding="utf8") as log:
        log.write(json.dumps(row) + "\n")


@contextmanager
def span(folder, worker, name):
    stamp = start()
    try:
        yield
    finally:
        finish(folder, worker, name, stamp)
