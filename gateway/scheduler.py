import asyncio

from .policies import available, least_connections, round_robin


class Busy(Exception):
    pass


class Scheduler:
    def __init__(self, workers, policy, timeout=10):
        if policy not in ("round-robin", "least-connections"):
            raise ValueError(policy)
        self.workers = workers
        self.policy = policy
        self.timeout = timeout
        self.cursor = self.waiting = 0
        self.changed = asyncio.Condition()

    async def acquire(self, exclude=None, budget=None):
        async with self.changed:

            def ready():
                return bool(available(self.workers, exclude))

            if not ready():
                if self.waiting >= 100:
                    raise Busy
                self.waiting += 1
                try:
                    async with asyncio.timeout(
                        self.timeout if budget is None else budget
                    ):
                        await self.changed.wait_for(ready)
                except TimeoutError:
                    raise Busy
                finally:
                    self.waiting -= 1
            if self.policy == "round-robin":
                w = round_robin(self.workers, self.cursor, exclude)
                self.cursor = (self.workers.index(w) + 1) % len(self.workers)
            else:
                w = least_connections(self.workers, exclude)
            w.inflight += 1
            return w

    async def release(self, w):
        async with self.changed:
            w.inflight -= 1
            self.changed.notify_all()
