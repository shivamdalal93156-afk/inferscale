import asyncio
import json
import os
import random
import time
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, StreamingResponse

app = FastAPI()
active = 0
failed = False
delay = float(os.getenv("TOKEN_DELAY", "0.02"))


@app.post("/fail")
async def fail(enabled: bool = True):
    global failed
    failed = enabled
    return {"failed": failed}


@app.get("/health")
async def health():
    if failed:
        raise HTTPException(503, "Simulated outage")
    return {"active": active}


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics():
    return f"worker_active {active}\nworker_failed {int(failed)}\n"


@app.post("/v1/chat/completions")
async def chat(body: dict):
    await health()

    async def generate():
        global active
        active += 1
        base = dict(
            id="chatcmpl-" + uuid.uuid4().hex,
            object="chat.completion.chunk",
            created=int(time.time()),
            model=body["model"],
        )

        def event(delta, finish=None):
            data = dict(
                base, choices=[dict(index=0, delta=delta, finish_reason=finish)]
            )
            return "data: " + json.dumps(data) + "\n\n"

        try:
            for i in range(body.get("max_tokens", random.randint(8, 48))):
                await asyncio.sleep(delay * (1 + active / 4))
                if failed:
                    return
                yield event({"content": f"tok{i} "})
            yield event({}, "stop")
            yield "data: [DONE]\n\n"
        finally:
            active -= 1

    return StreamingResponse(generate(), media_type="text/event-stream")
