# InferScale | Benchmark report

These are local mock workers. The numbers describe gateway behavior on this machine and cannot predict GPU performance. Each cell gives the median [minimum–maximum] across 3 run(s). See benchmarks/results/SCENARIO-RUN for settings.json and raw.csv. Raw times are in seconds except ttft in milliseconds.

## 1 · Which routing rule shortens the tail?

| Scenario | tok/s | P50 ms | P95 ms | P95 total s | Count gap | Success % | 503 |
|---|---:|---:|---:|---:|---:|---:|---:|
| routing-16-round-robin | 299.26 [299.19–300.92] | 61.77 [61.62–61.79] | 75.78 [66.66–75.85] | 2.83 [2.82–2.85] | 3 [0–6] | 100.00 [100.00–100.00] | 0 [0–0] |
| routing-16-least-connections | 304.19 [304.02–304.26] | 61.38 [61.35–61.46] | 64.44 [64.26–74.27] | 2.56 [2.56–2.57] | 50 [39–72] | 100.00 [100.00–100.00] | 0 [0–0] |
| routing-64-round-robin | 377.23 [375.79–377.28] | 1750.51 [1738.63–1761.57] | 1942.92 [1919.28–2031.46] | 4.76 [4.75–4.79] | 30 [19–52] | 100.00 [100.00–100.00] | 0 [0–0] |
| routing-64-least-connections | 377.18 [376.91–377.24] | 1751.27 [1748.48–1755.23] | 1936.84 [1934.95–1941.83] | 4.76 [4.76–4.78] | 11 [7–51] | 100.00 [100.00–100.00] | 0 [0–0] |

![Routing comparison](routing.png)

At 64 users the lower median P95 selected **least-connections** for the remaining experiments. The signed change from round-robin to least-connections was -0.31%. Compare the ranges before interpreting small differences. A low count gap measures assignment balance, while a long answer can occupy a slot for six short answers.

## 2 · What does caching change?

| Scenario | Hit % | P50 ms | P95 ms | tok/s | Sent | Reached workers | P95 total s | 503 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cache-0 | 0.00 [0.00–0.00] | 234.10 [233.75–291.76] | 888.16 [871.12–892.74] | 377.35 [377.05–377.61] | 2850 [2847–2852] | 2850 [2847–2852] | 1.83 [1.81–1.83] | 0 [0–0] |
| cache-1 | 0.00 [0.00–0.04] | 248.88 [229.17–250.97] | 933.51 [914.82–963.84] | 377.52 [377.15–377.55] | 2852 [2846–2853] | 2851 [2846–2853] | 1.87 [1.86–1.91] | 0 [0–0] |

![Cache comparison](cache.png)

0 means off and 1 means on. At 32 users, median throughput changed by +0.05%. Three of every ten submitted prompts repeat within each complete block. A repeat can still miss when the original stream is unfinished. Hit percentage measures avoided worker calls per request. Total calls also depend on how many requests users can send in the window.

Across all cache-enabled runs the total was **1 cache hit(s) in 8551 requests**. The workload issues duplicates just seven submissions after their originals, so concurrent misses are possible. The gateway does not combine equivalent requests already in progress.

## 3 · What breaks during an outage?

| Scenario | Detection s | Pre-text losses | Mid-stream losses | Retry OK | Fault P95 ms | Recovery s | 503 |
|---|---:|---:|---:|---:|---:|---:|---:|
| fault-kill | 6.95 [6.89–7.03] | 0 [0–0] | 4 [4–5] | 27 [27–28] | 2528.16 [2468.42–2541.64] | 3.00 [1.07–3.14] | 0 [0–0] |
| fault-fail | 5.71 [5.46–5.99] | 0 [0–0] | 4 [4–5] | 94 [90–98] | 2063.85 [2056.81–2074.18] | 0.81 [0.57–1.08] | 0 [0–0] |

![Kill timeline](fault.png)

Offered rate was 16.508 requests/s, 70% of the selected policy’s median completed requests/s at 64 users. One line per run. A kill terminates the worker process. The fail switch rejects new work and cuts active streams short. Successful retries are counted across the run. Once output starts, clients receive an interruption instead of a second answer. Recovery measures the interval from restart instruction to healthy status, not full throughput recovery.

## Method and limitations

Three workers with eight slots each and a base token delay of 20 ms. Each token waits 20 × (1 + active/4) ms plus scheduling overhead. Routing used 80% 8-token and 20% 48-token replies. Cache runs used 16-token replies. Clients immediately replace completed requests except in the fixed-rate fault test. Warm-up lasted 20 s and drained before measurement. Routing and cache windows lasted 120 s. Fault windows lasted 180 s with interruption halfway through.

Throughput counts text events received inside the window, including replayed tokens. Other request statistics follow requests started in the window through completion. Percentiles use nearest rank. TTFT includes streams with text and total latency uses completed streams. Success requires [DONE]. Worker counts use the final assigned worker. Fault P95 groups by request start from injection through observed recovery. Health transitions are sampled via /health every 50 ms plus HTTP overhead. Timings therefore include observation delay. Empty values mean no sample. The client and workers share one host. Three runs show variability but cannot establish statistical significance.

## Assistance

OpenAI Codex generated the implementation, tests, experiment scripts, analysis and explanatory material and ran local checks. The project brief supplied the architecture and experimental design. See requirements.txt for direct packages. Personal changes, independent checks and presentation practice should be documented separately.

## Supplemental cache check

In a separate diagnostic, 70 unique prompts finished before 30 repeats were submitted. **30 of 30 repeats hit** with caching enabled. This verifies reuse after completion. This one check uses a different arrival pattern and is excluded from the three-run results. See [raw data](cache-control.csv) and run `python -m benchmarks.cache_control` to reproduce it.

## Run notes

All 24 timed trials used the baseline revision in the settings files. Dashboard and testing work took place separately on the same laptop, including a short load check during the first 16-user least-connections trial. Background work may have added noise. The fault runs used an arrival rate, so users=0 in their settings means there was no fixed user pool. Process termination can add a connection timeout to a health probe. Allow for that when comparing detection time against the nominal six seconds. See benchmarks/results/run.log for gateway transitions and [the monitor study](innovation.md) for browser observations.
