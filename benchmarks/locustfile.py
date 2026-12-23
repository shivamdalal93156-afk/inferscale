import itertools
import json
import os
import time
from pathlib import Path

from locust import HttpUser, task

prompts = json.loads(
    Path(__file__).with_name("prompts").joinpath("mixed.json").read_text()
)
sequence = itertools.cycle(prompts)


class ChatUser(HttpUser):
    @task
    def stream(self):
        prompt, n = next(sequence)
        body = dict(
            model="mock",
            stream=True,
            max_tokens=n,
            messages=[dict(role="user", content=prompt)],
        )
        start = time.perf_counter()
        with self.client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer " + os.environ["API_KEY"]},
            json=body,
            stream=True,
            catch_response=True,
        ) as r:
            first = False
            if r.status_code != 200:
                return
            for line in r.iter_lines(chunk_size=1):
                if line == b"data: [DONE]":
                    break
                if (
                    line.startswith(b"data: ")
                    and not first
                    and any(
                        c["delta"].get("content")
                        for c in json.loads(line[6:]).get("choices", [])
                    )
                ):
                    self.environment.events.request.fire(
                        request_type="SSE",
                        name="TTFT",
                        response_time=1000 * (time.perf_counter() - start),
                        response_length=0,
                        exception=None,
                    )
                    first = True
            else:
                r.failure("Missing DONE")
            r.request_meta["response_time"] = 1000 * (time.perf_counter() - start)
