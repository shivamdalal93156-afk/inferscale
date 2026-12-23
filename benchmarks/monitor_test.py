"""Time visible transitions against the gateway health endpoint."""

import csv
import os
import statistics
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

from cluster import Cluster

docs = Path("docs")
docs.mkdir(exist_ok=True)
rows = []
with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
    browser = p.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "chrome"))
    page = browser.new_page(viewport={"width": 1360, "height": 860})
    with (
        Cluster(18600, MONITOR="1", REQUEST_LOG=str(Path(tmp) / "log")).running() as c,
        httpx.Client(trust_env=False) as client,
    ):
        page.goto(c.base + "/admin/workers")
        page.locator("#worker-0.ok").wait_for(timeout=10000)
        for i in range(3):
            for target in [False, True]:
                t = time.perf_counter()
                client.post(
                    c.url(1) + "/fail", params={"enabled": not target}
                ).raise_for_status()
                while (
                    client.get(c.base + "/health").json()["workers"]["w1"]["healthy"]
                    != target
                ):
                    assert time.perf_counter() - t < 12
                    time.sleep(0.025)
                api = time.perf_counter() - t
                page.locator("#worker-0." + ("ok" if target else "down")).wait_for(
                    timeout=5000
                )
                visible = time.perf_counter() - t
                rows.append([i + 1, "online" if target else "offline", api, visible])
                if i == 0 and not target:
                    page.screenshot(path=str(docs / "offline.png"), full_page=True)
                    page.set_viewport_size({"width": 390, "height": 844})
                    assert page.evaluate(
                        "document.documentElement.scrollWidth<=innerWidth"
                    )
                    page.set_viewport_size({"width": 1360, "height": 860})
            time.sleep(0.6 * i)
    browser.close()
with (docs / "monitor.csv").open("w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["trial", "transition", "health_seconds", "page_seconds"])
    writer.writerows(rows)


def value(status, index):
    nums = [r[index] for r in rows if r[1] == status]
    return f"{statistics.median(nums):.3f} [{min(nums):.3f}–{max(nums):.3f}]"


(docs / "innovation.md").write_text(
    f"""# Can someone spot a failed worker without reading JSON?

The baseline is polling GET /health. The optional page at /admin/workers reads that same endpoint every half second, shows each slot and retains a short history in the open tab. MONITOR=0 removes the page and preserves the health API. An amber state explains why the gateway may still attempt a worker during the first two misses.

## Test

A local Chromium browser watched three simulated outages and recoveries on worker 1. Each timer started immediately before POST /fail. The test polled /health approximately every 25 ms until its flag changed, then checked that the corresponding card was visible with the correct CSS class. The page was already open. Times include polling and browser scheduling. The measurements are paired observations, not a human usability study. See [raw observations](monitor.csv).

| State | Health API seconds | Visible card seconds |
|---|---:|---:|
| Offline | {value("offline", 2)} | {value("offline", 3)} |
| Online | {value("online", 2)} | {value("online", 3)} |

Values are median [minimum–maximum]. A card can only reflect the health loop's decision. Waiting for three misses reduces false alarms but delays removal. One good check restores eligibility. The page makes the change visible and adds polling work. It cannot improve routing speed or prove that a person notices sooner. In production I would protect the monitoring endpoint and measure overhead with many open tabs.

![Observed outage](offline.png)
""",
    encoding="utf8",
)
print(rows)
