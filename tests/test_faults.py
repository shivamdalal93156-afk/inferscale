"""Exercise the boundary between retry and visible interruption."""

import time

import httpx

from cluster import Cluster


def test_midstream_failure_and_health(tmp_path):
    path = "/v1/chat/completions"
    with (
        Cluster(
            18700,
            REQUEST_LOG=str(tmp_path / "requests"),
            POLICY="round-robin",
            CACHE="1",
            TOKEN_DELAY="0.01",
            MONITOR="1",
        ).running() as c,
        httpx.Client(base_url=c.base, headers=c.headers, trust_env=False) as client,
    ):
        assert client.get("/admin/workers").is_success
        assert client.get("/openapi.json").is_success
        body = dict(
            model="mock",
            stream=True,
            temperature=0,
            messages=[dict(role="user", content="Test")],
            max_tokens=60,
        )
        with client.stream("POST", path, json=body) as stream:
            lines = stream.iter_lines()
            assert "tok0" in next(lines)
            client.post(c.url(1) + "/fail").raise_for_status()
            rest = "".join(lines)
            assert "interrupted" in rest and "[DONE]" not in rest
        fresh = client.post(path, json=body)
        assert fresh.headers["x-cache"] == "MISS" and "[DONE]" in fresh.text

        def check(expected):
            deadline = time.monotonic() + 9
            while time.monotonic() < deadline:
                w = client.get("/health").json()["workers"]["w1"]
                if w["healthy"] == expected:
                    return w
                time.sleep(0.1)
            raise AssertionError("Health state never changed")

        assert check(False)["misses"] >= 3
        client.post(c.url(1) + "/fail?enabled=false").raise_for_status()
        assert check(True)["misses"] == 0


def test_two_failures_and_no_cache(tmp_path):
    with (
        Cluster(
            18800,
            REQUEST_LOG=str(tmp_path / "requests"),
            POLICY="round-robin",
            CACHE="0",
            MONITOR="0",
        ).running() as c,
        httpx.Client(base_url=c.base, headers=c.headers, trust_env=False) as client,
    ):
        assert client.get("/admin/workers").status_code == 404
        body = dict(
            model="mock",
            stream=True,
            temperature=0,
            messages=[dict(role="user", content="Test")],
            max_tokens=1,
        )
        for i in (1, 2):
            client.post(c.url(i) + "/fail").raise_for_status()
        assert client.post("/v1/chat/completions", json=body).status_code == 502
        assert (
            client.post("/v1/chat/completions", json=body).headers["x-cache"]
            == "BYPASS"
        )
        assert all(
            w["inflight"] == 0 for w in client.get("/health").json()["workers"].values()
        )
