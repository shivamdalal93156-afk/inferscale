import json
import os
import time
from pathlib import Path

from prometheus_client import Counter, Gauge, Histogram

log = Path(os.getenv("REQUEST_LOG", "logs/requests.jsonl"))
log.parent.mkdir(exist_ok=True, parents=True)
requests = Counter("gateway_requests", "Chat outcomes", ["status"])
cache = Counter("gateway_cache", "Cache outcomes", ["result"])
retries = Counter("gateway_retries", "Another worker attempted")
active = Gauge("gateway_inflight", "Reserved slots", ["worker"])
health = Gauge("gateway_healthy", "Health", ["worker"])
failures = Gauge("gateway_worker_failures", "Stream failures", ["worker"])
waiting = Gauge("gateway_waiting", "Queue length")
hist = {
    k: Histogram(
        "gateway_" + k + "_seconds", k, buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30)
    )
    for k in ("ttft", "latency", "queue")
}


def record(row, start):
    row.update(time=time.time(), latency=time.monotonic() - start)
    requests.labels(str(row["status"])).inc()
    cache.labels(row["cache"]).inc()
    for k, h in hist.items():
        if row.get(k) is not None:
            h.observe(row[k])
    with log.open("a", encoding="utf8") as f:
        f.write(json.dumps(row) + "\n")
