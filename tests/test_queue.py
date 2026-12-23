import asyncio

import pytest

from gateway.pool import Worker
from gateway.scheduler import Scheduler


def test_cancelling_waiter_frees_queue_position():
    async def exercise():
        worker = Worker("w1", "", 1)
        scheduler = Scheduler([worker], "least-connections")
        await scheduler.acquire()
        task = asyncio.create_task(scheduler.acquire())
        await asyncio.sleep(0)
        assert scheduler.waiting == 1
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert scheduler.waiting == 0 and worker.inflight == 1
        await scheduler.release(worker)
        assert worker.inflight == 0

    asyncio.run(exercise())
