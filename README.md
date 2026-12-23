# InferScale

[Try the recorded outage](https://inferscale-replay.vercel.app) · [Deployment guide](docs/deployment.md) · [Test workflow](.github/workflows/checks.yml)

A local streaming gateway with three mock AI servers. It shares requests, waits briefly when full, retries early failures, caches complete deterministic streams and exposes operational measurements. The mock produces numbered text tokens. No model download, GPU or account is needed.

**Start on Windows** — install Python 3.14, extract the project, then double-click **Start.cmd**. The first launch installs runtime packages in a project-local virtual environment and opens the [worker monitor](http://127.0.0.1:8000/admin/workers). Keep the console open. Press Ctrl+C there to stop. The displayed Bearer value is private and temporary unless you set API_KEY.

[Learn from zero](docs/learn.md) · [Benchmark report](docs/report.md) · [Live monitor experiment](docs/innovation.md) · [Demo](docs/demo.md) · [Personal log](docs/weekly-log.md)

## Dashboard tour

These screenshots come from a local run with three mock workers. The [public replay](https://inferscale-replay.vercel.app) shows a separate recorded benchmark.

![Twelve active requests distributed across three workers in the dark dashboard](docs/screenshots/routing.png)

### Failure and recovery

| Worker 1 offline | Worker 1 back online |
| --- | --- |
| [![Worker 1 marked offline while the other workers handle eight requests](docs/screenshots/outage.png)](docs/screenshots/outage.png) | [![Light dashboard showing all three workers available again](docs/screenshots/recovery.png)](docs/screenshots/recovery.png) |
| After three missed checks, the gateway routes new requests to workers 2 and 3. | One successful check restores worker 1. The event history retains the outage. |

### Request activity

The chart tracks active and queued requests while the tab is open. The peaks below came from successive batches of test requests.

![One minute of request activity during the local test](docs/screenshots/activity.png)

<details>
<summary>View the mobile dashboard</summary>

<img src="docs/screenshots/mobile.png" width="320" alt="Gateway counters and routing diagram on a phone-sized screen">

</details>

## Developer setup in PowerShell

Run commands in the folder containing cluster.py. Use Python 3.14 for the tested dependency versions. Save the API key in your own terminal environment. The example generates a new local key each time.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:API_KEY = python -c "import secrets; print(secrets.token_hex(24))"
$env:POLICY = 'least-connections'
$env:CACHE = '1'
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python cluster.py
```

For a second PowerShell window use `$env:API_KEY = Read-Host 'Paste the key without Bearer'` and paste the key printed by cluster.py. Do not include the word Bearer. Ports 8000–8003 must be free. Launch only one copy. The monitor is idle until you send requests. [Swagger UI](http://127.0.0.1:8000/docs) uses the Authorize button. Paste only the key.

## API guide

PowerShell examples use curl.exe. Save the JSON to a file to avoid differences between PowerShell versions. Run the chat command twice to observe MISS then HIT.

```powershell
$base = 'http://127.0.0.1:8000'
$auth = "Authorization: Bearer $env:API_KEY"
'{"model":"mock","messages":[{"role":"user","content":"Hello"}],"temperature":0,"max_tokens":32,"stream":true}' | Set-Content -Encoding ascii "$env:TEMP/inferscale-demo.json"
curl.exe -iN -H $auth -H 'Content-Type: application/json' --data-binary "@$env:TEMP/inferscale-demo.json" "$base/v1/chat/completions"
curl.exe -H $auth "$base/v1/models"
curl.exe "$base/health"
curl.exe "$base/metrics"
curl.exe "$base/admin/workers"
curl.exe "$base/docs"
curl.exe http://127.0.0.1:8001/health
curl.exe http://127.0.0.1:8001/metrics
curl.exe -N -H 'Content-Type: application/json' --data-binary "@$env:TEMP/inferscale-demo.json" http://127.0.0.1:8001/v1/chat/completions
curl.exe -X POST http://127.0.0.1:8001/fail
Start-Sleep -Seconds 8
curl.exe -X POST 'http://127.0.0.1:8001/fail?enabled=false'
```

For Unix shells export API_KEY, then run `sh scripts/smoke_test.sh`. The /v1 routes require the key. Only streaming text chat is implemented. Responses have X-Request-ID. Accepted streams add X-Cache and X-Retries. Expect 401 for bad credentials, 400 for malformed chat, 503 with Retry-After for queue rejection and 502 for exhausted upstream attempts. After streaming begins check for an error event or absent [DONE].

```python
import os
from openai import OpenAI

client = OpenAI(api_key=os.environ["API_KEY"], base_url="http://127.0.0.1:8000/v1")
for event in client.chat.completions.create(
    model="mock", messages=[{"role": "user", "content": "Hello"}], stream=True
):
    print(event.choices[0].delta.content or "", end="", flush=True)
```

## Architecture

```mermaid
flowchart LR
 C[Client] --> A[api.py + schemas.py]
 M[main.py + config.py] --> A
 A --> R[proxy.py]
 R --> K[cache.py]
 K -->|hit| C
 R -->|miss or bypass| S[scheduler.py]
 S --> P[policies.py]
 P --> W[pool.py]
 W -. health checks .-> B[3 x mock_worker/main.py]
 R -->|selected URL| B
 B -->|SSE| R
 R -->|SSE| C
 R --> L[metrics.py + JSONL]
 D[status.html] -->|poll health| A
```

Run a single gateway process. Restart after changing settings. POLICY accepts round-robin or least-connections. CACHE=0 bypasses storage. MONITOR=0 disables the page. TOKEN_DELAY controls the mock delay in seconds. REQUEST_LOG changes the chat log path. Worker addresses and limits are in config/workers.yaml. W1_URL through W3_URL override addresses. Local fault injection and the monitor have no authentication. Keep this demo on loopback.

## Docker alternative

With Docker Compose available, set API_KEY as above, then run `docker compose up --build`. Use `docker compose down` to stop. The host logs folder is mounted into the gateway. Docker was unavailable on the development laptop. The included GitHub workflow has a Compose smoke check for a Docker-enabled runner.

## Reproduce the evidence

Use the project virtual environment. In PowerShell, assign `$py = '.\.venv\Scripts\python.exe'`.

```powershell
& $py -m pytest -q
& $py -m ruff check .
& $py -m scripts.check_load
& $py -m benchmarks.analyze
```

The report is computed from existing CSVs. To run a new experiment, use a clean Git checkout with no previous results at the target output path. The runner resumes completed settings files. Use the alternate results directory described below to preserve the originals. The full run takes roughly an hour. Keep the laptop awake. The preview uses much shorter windows and just one trial. Both start dedicated processes on ports 18400–18403 and kill only their own worker during fault injection.

```powershell
& $py -m benchmarks.run_experiment --quick
& $py -m benchmarks.analyze --quick
$env:RESULTS_DIR = 'my-runs'
& $py -m benchmarks.run_experiment
& $py -m benchmarks.analyze
```

Unset RESULTS_DIR to return to the bundled measurements. The timed runner uses HTTPX for deterministic scheduling, exact text-event timestamps and process fault injection. Locust is a separate interactive load tool. The three-trial browser experiment requires local Chrome and Playwright. Run `& $py -m benchmarks.monitor_test`. It replaces the monitor evidence in docs. Work in a copy if preserving the original.

## Submission notes

The implementation, documentation and measurements were produced with OpenAI Codex assistance. Review the [personal log](docs/weekly-log.md), reproduce the results, explain changes in your own words and disclose assistance. Local commits document implementation stages. No personal hours or four-week history were invented. The interactive replay is hosted separately from the local gateway.

