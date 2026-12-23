import os
import secrets
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx


class Cluster:
    def __init__(self, port=8000, **options):
        self.port = port
        self.base = f"http://127.0.0.1:{port}"
        self.key = os.getenv("API_KEY") or secrets.token_hex(16)
        self.headers = {"Authorization": "Bearer " + self.key}
        self.options = dict(API_KEY=self.key, **options)
        self.processes = {}
        for i in range(1, 4):
            self.options[f"W{i}_URL"] = self.url(i)

    def url(self, i):
        return f"http://127.0.0.1:{self.port + i}"

    def start(self, i):
        module = "mock_worker" if i else "gateway"
        self.processes[i] = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                module + ".main:app",
                "--port",
                str(self.port + i),
                "--no-access-log",
                "--log-level",
                "warning",
            ],
            env={**os.environ, **self.options},
        )

    def stop(self, i):
        p = self.processes.pop(i)
        p.kill()
        p.wait()

    @contextmanager
    def running(self):
        try:
            for i in (1, 2, 3, 0):
                self.start(i)
            with httpx.Client(trust_env=False, timeout=0.5) as c:
                end = time.monotonic() + 45
                pending = set(self.processes)
                while pending:
                    if time.monotonic() > end:
                        raise RuntimeError("Startup timed out")
                    for i in list(pending):
                        if self.processes[i].poll() is not None:
                            raise RuntimeError(f"Process {i} exited")
                        try:
                            if c.get(self.url(i) + "/health").is_success:
                                pending.remove(i)
                        except httpx.HTTPError:
                            pass
                    time.sleep(0.1)
            yield self
        finally:
            for i in list(self.processes):
                self.stop(i)


if __name__ == "__main__":
    with Cluster().running() as c:
        print(c.base + "/docs", "Bearer", c.key, flush=True)
        while True:
            time.sleep(1)
