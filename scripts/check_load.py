"""Isolated overload and Locust exercise. No external service is contacted."""

import asyncio
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from cluster import Cluster


async def overload(c):
    async with httpx.AsyncClient(
        base_url=c.base,
        headers=c.headers,
        trust_env=False,
        timeout=20,
        limits=httpx.Limits(max_connections=150),
    ) as client:

        async def one():
            t = time.monotonic()
            async with client.stream(
                "POST",
                "/v1/chat/completions",
                json={
                    "stream": True,
                    "messages": [{"role": "user", "content": "Load"}],
                    "model": "mock",
                    "max_tokens": 400,
                },
            ) as r:
                if r.status_code == 503:
                    assert r.headers["Retry-After"] == "2"
                    return time.monotonic() - t
                async for _ in r.aiter_bytes():
                    pass

        tasks = [asyncio.create_task(one()) for _ in range(130)]
        try:
            waits = []
            for task in asyncio.as_completed(tasks, timeout=17):
                waits.append(await task)
                if len(waits) == 7:
                    break
            print("503 response times", waits, flush=True)
            assert waits[5] < 5 and 9 < waits[6] < 15
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as tmp,
        Cluster(18500, REQUEST_LOG=str(Path(tmp) / "log")).running() as cluster,
    ):
        subprocess.run(
            [
                sys.executable,
                "-m",
                "locust",
                "-f",
                "benchmarks/locustfile.py",
                "--host",
                cluster.base,
                "--headless",
                "-u",
                "3",
                "-r",
                "3",
                "-t",
                "6s",
                "--only-summary",
            ],
            env={**os.environ, "API_KEY": cluster.key},
            check=True,
        )
        asyncio.run(overload(cluster))
