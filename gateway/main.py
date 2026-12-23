import asyncio
from contextlib import asynccontextmanager, suppress

import httpx
from fastapi import FastAPI

from . import cache, config, pool
from .api import router
from .scheduler import Scheduler


@asynccontextmanager
async def lifespan(app):
    state = app.state
    state.key, policy, state.enabled = config.settings()
    state.scheduler = Scheduler(pool.load(), policy)
    state.cache = cache.create()
    async with httpx.AsyncClient(trust_env=False, timeout=10) as state.client:
        task = asyncio.create_task(pool.monitor(state.scheduler, state.client))
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(title="InferScale", lifespan=lifespan)
app.include_router(router)
