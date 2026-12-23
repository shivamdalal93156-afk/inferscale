import csv
import json
import math
from pathlib import Path


def test_recorded_trials():
    root = Path(__file__).resolve().parents[1] / "benchmarks/results"
    trials = list(root.glob("*/settings.json"))
    assert len(trials) == 24
    for trial in trials:
        meta = json.loads(trial.read_text())
        with trial.with_name("raw.csv").open() as f:
            rows = list(csv.DictReader(f))
        times = sorted(float(r["ttft"]) for r in rows if r["ttft"])
        assert times[math.ceil(0.95 * len(times)) - 1] == meta["p95"], trial
        assert meta["warm"] == 20
        assert meta["duration"] == (180 if meta["fault"] else 120)
