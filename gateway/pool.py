import asyncio
import json
import os
import time
from dataclasses import dataclass

import httpx
import yaml


@dataclass
class Worker:
    name: str
    url: str
    limit: int = 8
    inflight: int = 0
    healthy: bool = True
    misses: int = 0
    failures: int = 0
    last_error: str = ""

    def mark(self, ok):
        self.misses = 0 if ok else self.misses + 1
        if ok or self.misses >= 3:
            if self.healthy != ok:
                print(
                    json.dumps(dict(time=time.time(), worker=self.name, healthy=ok)),
                    flush=True,
                )
            self.healthy = ok


def load():
    with open("config/workers.yaml") as f:
        workers = [Worker(**row) for row in yaml.safe_load(f)]
    for w in workers:
        w.url = os.getenv(w.name.upper() + "_URL", w.url)
    return workers


async def monitor(scheduler, client):
    async def probe(w):
        try:
            response = await client.get(w.url + "/health", timeout=1)
            ok = response.is_success
            if not ok:
                w.last_error = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            w.last_error = type(exc).__name__
            ok = False
        w.mark(ok)

    while True:
        start = time.monotonic()
        await asyncio.gather(*(probe(w) for w in scheduler.workers))
        async with scheduler.changed:
            scheduler.changed.notify_all()
        await asyncio.sleep(max(0, 2 - time.monotonic() + start))
