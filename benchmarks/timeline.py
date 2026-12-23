"""Build a public, aggregate-only timeline from a recorded outage."""

import csv
import json
from pathlib import Path


def timeline():
    trial = Path("benchmarks/results/fault-kill-1")
    meta = json.loads((trial / "settings.json").read_text())
    with (trial / "raw.csv").open() as f:
        rows = list(csv.DictReader(f))
    frames = []
    for i in range(meta["duration"] * 2):
        t = i / 2
        active = [0, 0, 0]
        failed = completed = 0
        for r in rows:
            end = float(r["end"])
            if float(r["start"]) <= t < end:
                active[int(r["worker"][1:]) - 1] += 1
            if t <= end < t + 0.5:
                if r["status"] == "ok":
                    completed += 1
                else:
                    failed += 1
        frames.append([*active, completed, failed])
    return dict(
        frames=frames,
        **{k: meta[k] for k in ["down", "detected", "restart", "restored"]},
    )
