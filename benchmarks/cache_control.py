"""Diagnostic for cache eligibility after originals finish. Separate from Experiment 2."""

import asyncio
import csv
import tempfile
import time
from pathlib import Path

import httpx

from cluster import Cluster


async def control():
    rows = []
    for enabled in (0, 1):
        with (
            tempfile.TemporaryDirectory() as tmp,
            Cluster(
                18900,
                CACHE=str(enabled),
                REQUEST_LOG=str(Path(tmp) / "requests"),
                POLICY="least-connections",
            ).running() as c,
        ):
            async with httpx.AsyncClient(
                base_url=c.base, headers=c.headers, trust_env=False, timeout=20
            ) as client:

                async def ask(i, repeat):
                    start = time.monotonic()
                    body = dict(
                        model="mock",
                        messages=[dict(role="user", content=f"Example {i}")],
                        stream=True,
                        temperature=0,
                        max_tokens=16,
                    )
                    response = await client.post("/v1/chat/completions", json=body)
                    assert "[DONE]" in response.text
                    rows.append(
                        [
                            enabled,
                            i,
                            repeat,
                            response.headers["x-cache"],
                            time.monotonic() - start,
                        ]
                    )

                for first, last in [(0, 32), (32, 64), (64, 70)]:
                    await asyncio.gather(*(ask(i, False) for i in range(first, last)))
                await asyncio.gather(*(ask(i, True) for i in range(30)))
    with Path("docs/cache-control.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["cache_enabled", "prompt", "repeat", "outcome", "seconds"])
        writer.writerows(rows)
    print("Cache hits", sum(r[3] == "HIT" for r in rows))


if __name__ == "__main__":
    asyncio.run(control())
