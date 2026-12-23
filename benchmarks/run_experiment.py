import asyncio
import csv
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from cluster import Cluster

root = Path(__file__).parent
quick = "--quick" in sys.argv
out = root / ("preview" if quick else os.getenv("RESULTS_DIR", "results"))
out.mkdir(exist_ok=True, parents=True)
clock = time.monotonic
try:
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=root.parent,
        text=True,
        stderr=subprocess.DEVNULL,
    ).strip()
except FileNotFoundError, subprocess.CalledProcessError:
    commit = "no local Git revision"
policies = ["round-robin", "least-connections"]


def percentile(values, p):
    import math

    return sorted(values)[math.ceil(p * len(values)) - 1] if values else None


async def run(label, policy, users, cache=False, fault="", rate=None):
    folder = out / label
    folder.mkdir(exist_ok=True)
    settings = folder / "settings.json"
    if settings.exists():
        return json.loads(settings.read_text())
    print(time.ctime(), label, policy, users, flush=True)
    prompts = json.loads(
        (
            root
            / "prompts"
            / ("repeat.json" if label.startswith("cache") else "mixed.json")
        ).read_text()
    )
    warm = 2 if quick else 20
    duration = (18 if quick else 180) if fault else (4 if quick else 120)
    meta = dict(
        commit=commit,
        workers=3,
        model="mock",
        policy=policy,
        users=users,
        cache=cache,
        fault=fault,
        rate=rate,
        warm=warm,
        duration=duration,
        platform=platform.platform(),
        python=sys.version,
    )
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "log"
        with Cluster(
            18400,
            POLICY=policy,
            CACHE=str(int(cache)),
            REQUEST_LOG=str(log),
            TOKEN_DELAY="0.02",
        ).running() as c:
            async with httpx.AsyncClient(
                base_url=c.base,
                headers=c.headers,
                timeout=25,
                trust_env=False,
                limits=httpx.Limits(max_connections=160, max_keepalive_connections=90),
            ) as client:
                rows = []

                async def request(i, start, phase):
                    prompt, n = prompts[i % len(prompts)]
                    if label.startswith("cache"):
                        prompt += f" {phase}-{i // 10}"
                    body = dict(
                        model="mock",
                        stream=True,
                        max_tokens=n,
                        temperature=0,
                        messages=[dict(role="user", content=prompt)],
                    )
                    t = clock()
                    first = None
                    count = within = 0
                    status = "transport"
                    rid = ""
                    hit = False
                    try:
                        async with client.stream(
                            "POST", "/v1/chat/completions", json=body
                        ) as r:
                            rid = r.headers.get("x-request-id", "")
                            hit = r.headers.get("x-cache") == "HIT"
                            status = (
                                "partial"
                                if r.status_code == 200
                                else str(r.status_code)
                            )
                            async for line in r.aiter_lines():
                                if line == "data: [DONE]":
                                    status = "ok"
                                    break
                                if line.startswith("data: ") and any(
                                    x["delta"].get("content")
                                    for x in json.loads(line[6:]).get("choices", [])
                                ):
                                    now = clock()
                                    if first is None:
                                        first = (now - t) * 1000
                                    count += 1
                                    within += int(now - start < duration)
                    except httpx.HTTPError:
                        pass
                    if phase == "measure":
                        rows.append(
                            dict(
                                id=rid,
                                start=t - start,
                                end=clock() - start,
                                ttft=first,
                                latency=clock() - t,
                                tokens=count,
                                within=within,
                                status=status,
                                hit=int(hit),
                            )
                        )

                async def inject(start):
                    await asyncio.sleep(duration / 2)
                    meta["down"] = clock() - start
                    if fault == "kill":
                        c.stop(1)
                    else:
                        (await client.post(c.url(1) + "/fail")).raise_for_status()

                    async def observe(target):
                        while clock() - start < duration:
                            if (await client.get("/health")).json()["workers"]["w1"][
                                "healthy"
                            ] == target:
                                return clock() - start
                            await asyncio.sleep(0.05)
                        raise RuntimeError("Health transition missing")

                    meta["detected"] = await observe(False)
                    await asyncio.sleep(
                        max(
                            0, meta["down"] + (6.5 if quick else 45) - (clock() - start)
                        )
                    )
                    meta["restart"] = clock() - start
                    if fault == "kill":
                        c.start(1)
                    else:
                        (
                            await client.post(c.url(1) + "/fail?enabled=false")
                        ).raise_for_status()
                    meta["restored"] = await observe(True)

                async def phase(seconds, name):
                    start = clock()
                    index = 0

                    async def user():
                        nonlocal index
                        while clock() - start < seconds:
                            i = index
                            index += 1
                            await request(i, start, name)

                    if rate:
                        tasks = (
                            [asyncio.create_task(inject(start))]
                            if name == "measure"
                            else []
                        )
                        while clock() - start < seconds:
                            tasks.append(
                                asyncio.create_task(request(index, start, name))
                            )
                            index += 1
                            await asyncio.sleep(max(0, start + index / rate - clock()))
                        await asyncio.gather(*tasks)
                    else:
                        await asyncio.gather(*(user() for _ in range(users)))

                await phase(warm, "warm")
                await phase(duration, "measure")
                await asyncio.sleep(0.3)
            logs = {x["id"]: x for x in map(json.loads, log.read_text().splitlines())}
            for row in rows:
                item = logs.get(row["id"], {})
                row.update(
                    worker=item.get("worker", ""),
                    retries=item.get("retries", 0),
                    queue=item.get("queue"),
                )
            with (folder / "raw.csv").open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            meta["p95"] = percentile(
                [r["ttft"] for r in rows if r["ttft"] is not None], 0.95
            )
            meta["rps"] = (
                sum(r["status"] == "ok" and r["end"] <= duration for r in rows)
                / duration
            )
            settings.write_text(json.dumps(meta, indent=2))
            return meta


async def main():
    runs = range(1, 2 if quick else 4)
    data = {p: [] for p in policies}
    for i in runs:
        for u in [16, 64]:
            for p in policies:
                m = await run(f"routing-{u}-{p}-{i}", p, u)
                if u == 64:
                    data[p].append(m)
    best = min(policies, key=lambda p: statistics.median(m["p95"] for m in data[p]))
    rate = 0.7 * statistics.median(m["rps"] for m in data[best])
    for i in runs:
        for enabled in [False, True]:
            await run(f"cache-{int(enabled)}-{i}", best, 32, enabled)
    for i in runs:
        for fault in ["kill", "fail"]:
            await run(f"fault-{fault}-{i}", best, 0, False, fault, rate)


if __name__ == "__main__":
    asyncio.run(main())
