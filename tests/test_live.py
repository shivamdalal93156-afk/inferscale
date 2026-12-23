import json
import time

import httpx
from openai import OpenAI

from cluster import Cluster


def test_live(tmp_path):
    log = tmp_path / "requests.jsonl"
    with (
        Cluster(
            18300, REQUEST_LOG=str(log), POLICY="round-robin", TOKEN_DELAY="0.002"
        ).running() as c,
        httpx.Client(base_url=c.base, trust_env=False) as client,
    ):
        path = "/v1/chat/completions"
        assert client.post(path).status_code == 401
        client.headers.update(c.headers)
        assert client.post(path, json={}).status_code == 400
        assert client.get("/docs").is_success
        body = dict(
            model="mock",
            stream=True,
            messages=[dict(role="user", content="Hi")],
            max_tokens=1,
        )
        for _ in range(300):
            assert "[DONE]" in client.post(path, json=body).text
        rows = [json.loads(line)["worker"] for line in log.read_text().splitlines()]
        assert [rows.count("w" + str(i)) for i in range(1, 4)] == [100] * 3
        client.post(c.url(1) + "/fail")
        r = client.post(path, json=body)
        assert r.headers["x-retries"] == "1" and "[DONE]" in r.text
        client.post(c.url(1) + "/fail?enabled=false")
        body["temperature"] = 0
        assert client.post(path, json=body).headers["x-cache"] == "MISS"
        assert client.post(path, json=body).headers["x-cache"] == "HIT"
        sdk = OpenAI(base_url=c.base + "/v1", api_key=c.key)
        assert sdk.models.list().data[0].id == "mock"
        assert (
            next(iter(sdk.chat.completions.create(**body))).choices[0].delta.content
            == "tok0 "
        )
        assert "gateway_ttft_seconds" in client.get("/metrics").text
        with client.stream("POST", path, json={**body, "max_tokens": 1000}) as stream:
            next(stream.iter_lines())
        time.sleep(0.2)
        assert not any(
            w["inflight"] for w in client.get("/health").json()["workers"].values()
        )
