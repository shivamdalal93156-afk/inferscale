# Can someone spot a failed worker without reading JSON?

The baseline is polling GET /health. The optional page at /admin/workers reads that same endpoint every half second, shows each slot and retains a short history in the open tab. MONITOR=0 removes the page and preserves the health API. An amber state explains why the gateway may still attempt a worker during the first two misses.

## Test

A local Chromium browser watched three simulated outages and recoveries on worker 1. Each timer started immediately before POST /fail. The test polled /health approximately every 25 ms until its flag changed, then checked that the corresponding card was visible with the correct CSS class. The page was already open. Times include polling and browser scheduling. The measurements are paired observations, not a human usability study. See [raw observations](monitor.csv).

| State | Health API seconds | Visible card seconds |
|---|---:|---:|
| Offline | 4.939 [4.621–5.709] | 5.254 [4.709–6.545] |
| Online | 1.528 [1.173–1.904] | 1.994 [1.838–2.105] |

Values are median [minimum–maximum]. A card can only reflect the health loop's decision. Waiting for three misses reduces false alarms but delays removal. One good check restores eligibility. The page makes the change visible and adds polling work. It cannot improve routing speed or prove that a person notices sooner. In production I would protect the monitoring endpoint and measure overhead with many open tabs.

![Observed outage](offline.png)
