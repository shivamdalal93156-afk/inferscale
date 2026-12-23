import asyncio
import json
import time

import httpx
from fastapi.responses import JSONResponse, Response

from . import cache, metrics
from .scheduler import Busy


class Broken(Exception):
    pass


async def events(response):
    async for line in response.aiter_lines():
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if payload == "[DONE]":
            yield "data: [DONE]\n\n", False, True
            return
        data = json.loads(payload)
        if "error" in data:
            raise Broken
        text = any(c.get("delta", {}).get("content") for c in data.get("choices", []))
        yield line + "\n\n", text, False
    raise Broken


class Relay(Response):
    media_type = "text/event-stream"

    def __init__(self, state, body, row, start):
        self.state, self.payload, self.row, self.start = state, body, row, start
        super().__init__(
            headers={"X-Request-ID": row["id"], "Cache-Control": "no-cache"}
        )
        del self.headers["content-length"]

    async def __call__(self, scope, receive, send):
        async def watch():
            while (await receive())["type"] != "http.disconnect":
                pass

        watcher = asyncio.create_task(watch())
        run = asyncio.create_task(self.pipe(scope, receive, send))
        try:
            await asyncio.wait([watcher, run], return_when=asyncio.FIRST_COMPLETED)
        finally:
            watcher.cancel()
            if not run.done():
                run.cancel()
            try:
                await run
            except (asyncio.CancelledError, OSError):
                pass
            finally:
                metrics.record(self.row, self.start)

    async def pipe(self, scope, receive, send):
        state, row = self.state, self.row
        scheduler = state.scheduler

        async def error(code):
            row["status"] = code
            headers = {"X-Request-ID": row["id"]}
            if code == 503:
                headers["Retry-After"] = "2"
            await JSONResponse(
                {"error": {"message": "Busy" if code == 503 else "Upstream failed"}},
                code,
                headers,
            )(scope, receive, send)

        async def begin():
            self.headers["X-Cache"] = row["cache"]
            self.headers["X-Retries"] = str(row["retries"])
            await send(
                dict(type="http.response.start", status=200, headers=self.raw_headers)
            )

        async def emit(chunk, last=False):
            await send(
                dict(type="http.response.body", body=chunk.encode(), more_body=not last)
            )

        k = None
        if state.enabled and self.payload.get("temperature") == 0:
            k = cache.key(self.payload)
            saved = state.cache.get(k)
            if saved:
                row.update(cache="HIT", worker="cache")
                await begin()
                for chunk, text, last in saved:
                    if text and "ttft" not in row:
                        row["ttft"] = time.monotonic() - self.start
                    await emit(chunk, last)
                row["status"] = 200
                return
            row["cache"] = "MISS"
        exclude = None
        for attempt in range(2):
            t = time.monotonic()
            try:
                w = await scheduler.acquire(
                    exclude, max(0, scheduler.timeout - row["queue"])
                )
            except Busy:
                return await error(503)
            finally:
                row["queue"] += time.monotonic() - t
            row.update(worker=w.name, retries=attempt)
            if attempt:
                metrics.retries.inc()
            started = False
            chunks = []
            try:
                async with state.client.stream(
                    "POST", w.url + "/v1/chat/completions", json=self.payload
                ) as r:
                    if 400 <= r.status_code < 500:
                        return await error(r.status_code)
                    r.raise_for_status()
                    async for chunk, text, last in events(r):
                        if not started:
                            if last or len(chunks) > 64:
                                raise Broken
                            chunks.append((chunk, text, last))
                            if not text:
                                continue
                            row["ttft"] = time.monotonic() - self.start
                            await begin()
                            started = True
                            for part, _, _ in chunks:
                                await emit(part)
                        else:
                            if k:
                                chunks.append((chunk, text, last))
                            await emit(chunk, last)
                            if last:
                                row["status"] = 200
                                if k:
                                    state.cache[k] = chunks
                                return
            except (httpx.HTTPError, Broken, ValueError, TypeError, AttributeError):
                w.failures += 1
                if started:
                    row["status"] = "interrupted"
                    return await emit(
                        'data: {"error":{"message":"Stream interrupted"}}\n\n', True
                    )
                exclude = w
            finally:
                await scheduler.release(w)
        await error(502)
