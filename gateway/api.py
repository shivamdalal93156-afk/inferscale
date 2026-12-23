import os
import secrets
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Request, Response, Security
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from . import metrics
from .proxy import Relay
from .schemas import Chat

router = APIRouter()

if os.getenv("MONITOR", "1") == "1":

    @router.get("/admin/workers")
    async def dashboard():
        return FileResponse(Path(__file__).with_name("status.html"))


def authorized(request):
    return secrets.compare_digest(
        request.headers.get("authorization", "").encode(),
        ("Bearer " + request.app.state.key).encode(),
    )


@router.get("/health")
async def health(request: Request):
    s = request.app.state.scheduler
    return {
        "policy": s.policy,
        "waiting": s.waiting,
        "workers": {
            w.name: dict(
                healthy=w.healthy,
                inflight=w.inflight,
                failures=w.failures,
                limit=w.limit,
                misses=w.misses,
                last_error=w.last_error,
            )
            for w in s.workers
        },
    }


@router.get("/metrics")
async def stats(request: Request):
    s = request.app.state.scheduler
    metrics.waiting.set(s.waiting)
    for w in s.workers:
        metrics.active.labels(w.name).set(w.inflight)
        metrics.health.labels(w.name).set(w.healthy)
        metrics.failures.labels(w.name).set(w.failures)
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@router.get("/v1/models")
async def models(request: Request):
    if not authorized(request):
        return JSONResponse({"error": "Unauthorized"}, 401)
    return {
        "object": "list",
        "data": [dict(id="mock", object="model", created=0, owned_by="inferscale")],
    }


@router.post(
    "/v1/chat/completions",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "example": {
                            "model": "mock",
                            "messages": [{"role": "user", "content": "Hello"}],
                            "stream": True,
                            "temperature": 0,
                        },
                    }
                }
            },
        },
    },
)
async def chat(request: Request, token=Security(HTTPBearer(auto_error=False))):
    start = time.monotonic()
    row = dict(
        id=uuid.uuid4().hex, status=499, cache="BYPASS", queue=0, retries=0, worker=None
    )

    def reject(status, msg):
        row["status"] = status
        metrics.record(row, start)
        return JSONResponse(
            {"error": {"message": msg}}, status, {"X-Request-ID": row["id"]}
        )

    if not authorized(request):
        return reject(401, "Unauthorized")
    try:
        body = await request.json()
        Chat.model_validate(body, strict=True)
        if body.get("max_tokens", 1) is None:
            body.pop("max_tokens")
    except ValueError:
        return reject(400, "Expected model, messages and stream=true")
    return Relay(request.app.state, body, row, start)
