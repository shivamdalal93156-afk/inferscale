import asyncio

import pytest

from gateway.cache import create, key
from gateway.policies import least_connections, round_robin
from gateway.pool import Worker
from gateway.scheduler import Busy, Scheduler


def test_policies():
    a, b, c = [Worker(n, "") for n in "abc"]
    a.inflight, b.inflight, c.inflight = 4, 1, 3
    assert least_connections([a, b, c]) is b
    b.healthy = False
    assert least_connections([a, b, c]) is c
    assert round_robin([a, b, c], 1) is c
    a.inflight = 3
    assert least_connections([a, c]) in (a, c)
    with pytest.raises(ValueError):
        least_connections([])
    with pytest.raises(ValueError):
        round_robin([], 0)


def test_health():
    w = Worker("a", "")
    for _ in range(2):
        w.mark(False)
    assert w.healthy
    w.mark(False)
    assert not w.healthy
    w.mark(True)
    assert w.healthy and not w.misses


def test_cache():
    c = create()
    c[key(dict(a=1, b=2))] = 42
    assert c[key(dict(b=2, a=1))] == 42
    assert c.ttl == 3600 and c.maxsize == 1000


def test_scheduler():
    async def check():
        s = Scheduler([Worker(n, "", 1) for n in "abc"], "round-robin", 0.02)
        ws = [await s.acquire() for _ in range(3)]
        with pytest.raises(Busy):
            await s.acquire()
        assert not s.waiting
        task = asyncio.create_task(s.acquire())
        await asyncio.sleep(0)
        await s.release(ws[1])
        assert await task is ws[1]
        s.waiting = 100
        with pytest.raises(Busy):
            await s.acquire()

    asyncio.run(check())
