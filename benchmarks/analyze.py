"""Recompute every report value from per-request records and run metadata."""

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import os

import matplotlib.pyplot as plt

from .run_experiment import out, percentile

root = Path(__file__).parent
quick = "--quick" in sys.argv
docs = root.parent / "docs"
docs.mkdir(exist_ok=True)
if quick or os.getenv("RESULTS_DIR"):
    docs = out
groups = defaultdict(list)


def summarize(folder):
    meta = json.loads((folder / "settings.json").read_text())
    with (folder / "raw.csv").open() as f:
        rows = list(csv.DictReader(f))
    workers = Counter(r["worker"] for r in rows)
    counts = [workers["w" + str(i)] for i in range(1, 4)]
    tt = [float(r["ttft"]) for r in rows if r["ttft"]]
    done = [float(r["latency"]) for r in rows if r["status"] == "ok"]
    n = len(rows)
    result = dict(
        tokens=sum(int(r["within"]) for r in rows) / meta["duration"],
        p50=percentile(tt, 0.5),
        p95=percentile(tt, 0.95),
        latency=percentile(done, 0.95),
        gap=max(counts) - min(counts),
        success=100 * len(done) / n,
        busy=sum(r["status"] == "503" for r in rows),
        hits=100 * workers["cache"] / n,
        reached=sum(counts),
        sent=n,
    )
    if meta["fault"]:
        failed = [r for r in rows if r["status"] != "ok"]
        result.update(
            detect=meta["detected"] - meta["down"],
            recover=meta["restored"] - meta["restart"],
            before=sum(not r["ttft"] for r in failed),
            mid=sum(bool(r["ttft"]) for r in failed),
            retried=sum(r["status"] == "ok" and int(r["retries"]) for r in rows),
            during=percentile(
                [
                    float(r["ttft"])
                    for r in rows
                    if r["ttft"]
                    and meta["down"] <= float(r["start"]) < meta["restored"]
                ],
                0.95,
            ),
        )
    return result, meta, rows


for file in sorted(out.glob("*/settings.json")):
    groups[file.parent.name.rsplit("-", 1)[0]].append(summarize(file.parent))


def values(group, k):
    return [r[k] for r, m, _ in groups[group] if r[k] is not None]


def med(group, k):
    return statistics.median(values(group, k))


def cell(group, k):
    v = values(group, k)
    if not v:
        return ""

    def fmt(x):
        return str(x) if isinstance(x, int) else f"{x:.2f}"

    return f"{fmt(statistics.median(v))} [{fmt(min(v))}–{fmt(max(v))}]"


def table(names, columns):
    lines = [
        "| Scenario | " + " | ".join(columns.values()) + " |",
        "|---|" + "---:|" * len(columns),
    ]
    for g in names:
        lines.append("| " + g + " | " + " | ".join(cell(g, k) for k in columns) + " |")
    return "\n".join(lines)


routing = [
    f"routing-{u}-{p}" for u in [16, 64] for p in ["round-robin", "least-connections"]
]
caches = ["cache-0", "cache-1"]
faults = ["fault-kill", "fault-fail"]
for g in routing + caches + faults:
    assert len(groups[g]) == (1 if quick else 3), g
plt.rcParams.update(
    {
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 11,
        "axes.titleweight": "bold",
        "axes.titlepad": 16,
        "axes.edgecolor": "#c1cbd5",
    }
)


def bars(names, labels, k, title, ylabel, filename):
    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    heights = [med(g, k) for g in names]
    bars = ax.bar(labels, heights, color=["#285495", "#008578"] * 2, width=0.62)
    ax.bar_label(bars, fmt="%.2f", padding=5)
    ax.set(ylim=(0, max(heights) * 1.23), ylabel=ylabel)
    ax.set_title(title, loc="left")
    fig.savefig(docs / filename, dpi=155)


bars(
    routing,
    ["RR · 16", "Least · 16", "RR · 64", "Least · 64"],
    "p95",
    "Time to first token at the 95th percentile",
    "Milliseconds",
    "routing.png",
)
bars(
    caches,
    ["Cache off", "Cache on"],
    "latency",
    "Time to finish a response at the 95th percentile",
    "Seconds",
    "cache.png",
)
runs = groups["fault-kill"]
fig, axes = plt.subplots(2, 1, figsize=(9, 5), layout="constrained", sharex=True)
for ax, ok, title, color in zip(
    axes, [True, False], ["Completed / s", "Failed / s"], ["#285495", "#bd4536"]
):
    for j, (_, m, rows) in enumerate(runs):
        counts = Counter(
            int(float(r["end"])) for r in rows if (r["status"] == "ok") == ok
        )
        ax.step(
            range(m["duration"]),
            [counts[i] for i in range(m["duration"])],
            where="post",
            color=color,
            alpha=0.58,
        )
    ax.axvspan(m["duration"] / 2, m["duration"] * 0.75, color="#efae44", alpha=0.17)
    ax.set_ylabel(title)
    ax.set_ylim(bottom=0)
axes[0].set_title("Worker 1 killed · shaded interval until restart command", loc="left")
axes[1].set_xlabel("Seconds from measurement start")
fig.savefig(docs / "fault.png", dpi=155)
best = groups["cache-1"][0][1]["policy"]
rate = groups["fault-kill"][0][1]["rate"]
report = f"""# InferScale | Benchmark report

These are local mock workers. The numbers describe gateway behavior on this machine and cannot predict GPU performance. Each cell gives the median [minimum–maximum] across {len(runs)} run(s). See benchmarks/{out.name}/SCENARIO-RUN for settings.json and raw.csv. Raw times are in seconds except ttft in milliseconds.

## 1 · Which routing rule shortens the tail?

{table(routing, dict(tokens="tok/s", p50="P50 ms", p95="P95 ms", latency="P95 total s", gap="Count gap", success="Success %", busy="503"))}

![Routing comparison](routing.png)

At 64 users the lower median P95 selected **{best}** for the remaining experiments. The signed change from round-robin to least-connections was {100 * (med(routing[3], "p95") / med(routing[2], "p95") - 1):+.2f}%. Compare the ranges before interpreting small differences. A low count gap measures assignment balance, while a long answer can occupy a slot for six short answers.

## 2 · What does caching change?

{table(caches, dict(hits="Hit %", p50="P50 ms", p95="P95 ms", tokens="tok/s", sent="Sent", reached="Reached workers", latency="P95 total s", busy="503"))}

![Cache comparison](cache.png)

0 means off and 1 means on. At 32 users, median throughput changed by {100 * (med("cache-1", "tokens") / med("cache-0", "tokens") - 1):+.2f}%. Three of every ten submitted prompts repeat within each complete block. A repeat can still miss when the original stream is unfinished. Hit percentage measures avoided worker calls per request. Total calls also depend on how many requests users can send in the window.

Across all cache-enabled runs the total was **{sum(int(row["hit"]) for _, _, rows in groups["cache-1"] for row in rows)} cache hit(s) in {sum(len(rows) for _, _, rows in groups["cache-1"])} requests**. The workload issues duplicates just seven submissions after their originals, so concurrent misses are possible. The gateway does not combine equivalent requests already in progress.

## 3 · What breaks during an outage?

{table(faults, dict(detect="Detection s", before="Pre-text losses", mid="Mid-stream losses", retried="Retry OK", during="Fault P95 ms", recover="Recovery s", busy="503"))}

![Kill timeline](fault.png)

Offered rate was {rate:.3f} requests/s, 70% of the selected policy’s median completed requests/s at 64 users. One line per run. A kill terminates the worker process. The fail switch rejects new work and cuts active streams short. Successful retries are counted across the run. Once output starts, clients receive an interruption instead of a second answer. Recovery measures the interval from restart instruction to healthy status, not full throughput recovery.

## Method and limitations

Three workers with eight slots each and a base token delay of 20 ms. Each token waits 20 × (1 + active/4) ms plus scheduling overhead. Routing used 80% 8-token and 20% 48-token replies. Cache runs used 16-token replies. Clients immediately replace completed requests except in the fixed-rate fault test. Warm-up lasted {runs[0][1]["warm"]} s and drained before measurement. Routing and cache windows lasted {groups["cache-0"][0][1]["duration"]} s. Fault windows lasted {runs[0][1]["duration"]} s with interruption halfway through.

Throughput counts text events received inside the window, including replayed tokens. Other request statistics follow requests started in the window through completion. Percentiles use nearest rank. TTFT includes streams with text and total latency uses completed streams. Success requires [DONE]. Worker counts use the final assigned worker. Fault P95 groups by request start from injection through observed recovery. Health transitions are sampled via /health every 50 ms plus HTTP overhead. Timings therefore include observation delay. Empty values mean no sample. The client and workers share one host. Three runs show variability but cannot establish statistical significance.

## Assistance

OpenAI Codex generated the implementation, tests, experiment scripts, analysis and explanatory material and ran local checks. The project brief supplied the architecture and experimental design. See requirements.txt for direct packages. Personal changes, independent checks and presentation practice should be documented separately.
"""
if (docs / "cache-control.csv").exists():
    with (docs / "cache-control.csv").open() as f:
        control = list(csv.DictReader(f))
    replay = [r for r in control if r["cache_enabled"] == "1" and r["repeat"] == "True"]
    report += f"""
## Supplemental cache check

In a separate diagnostic, 70 unique prompts finished before 30 repeats were submitted. **{sum(r["outcome"] == "HIT" for r in replay)} of {len(replay)} repeats hit** with caching enabled. This verifies reuse after completion. This one check uses a different arrival pattern and is excluded from the three-run results. See [raw data](cache-control.csv) and run `python -m benchmarks.cache_control` to reproduce it.
"""
if (out / "run.log").exists():
    report += """
## Run notes

All 24 timed trials used the baseline revision in the settings files. Dashboard and testing work took place separately on the same laptop, including a short load check during the first 16-user least-connections trial. Background work may have added noise. The fault runs used an arrival rate, so users=0 in their settings means there was no fixed user pool. Process termination can add a connection timeout to a health probe. Allow for that when comparing detection time against the nominal six seconds. See benchmarks/results/run.log for gateway transitions and [the monitor study](innovation.md) for browser observations.
"""
(docs / "report.md").write_text(report, encoding="utf8")
print("Saved", docs / "report.md")
