# Ten-minute live demonstration

Start the gateway using the README and open /admin/workers, /docs and the report. Use a second PowerShell tab in the project directory with the same API_KEY as the first. Keep the key off screen.

| Time | Action | Talking point |
|---|---|---|
| 0–1 | Show the README diagram | A single entry point shares work across three independent processes. The text is simulated. |
| 1–3 | Send the README streaming request. Restart with the other POLICY and refresh /health. | Tokens arrive progressively. Changing the policy changes how a free slot is chosen. |
| 3–4 | Send the same temperature-zero request twice after restart. | Compare X-Cache and the worker fields in the log. Restart clears memory. |
| 4–6 | Run the load command below. Trigger the outage in another tab and restore it. | Watch missed checks, in-flight counts and recovery. A stream already in progress can fail. |
| 6–7 | Run the isolated overload check. | The first six rejections happen quickly. The next one waits about ten seconds. |
| 7–9 | Show the three report charts and innovation page. | Explain units, sample size, tail latency, cache timing and recovery. Mention the variability. |
| 9–10 | Summarize limitations and what you personally tested. | Discuss the cost of keeping state in one process and what changes with real inference. |

## Commands

From the second terminal with the project environment active or use the local interpreter directly.

```powershell
.\.venv\Scripts\python -m locust -f benchmarks/locustfile.py --host http://127.0.0.1:8000 --headless -u 20 -r 5 -t 70s
```

In another tab, trigger a simulated failure. This affects only local mock worker 1.

```powershell
curl.exe -X POST http://127.0.0.1:8001/fail
Start-Sleep -Seconds 12
curl.exe -X POST 'http://127.0.0.1:8001/fail?enabled=false'
```

For an actual process kill in Compose use `docker compose kill w1`, wait eight seconds and run `docker compose up -d w1`. The automated kill benchmark uses its own child process on a separate port. Never terminate an arbitrary Python process.

```powershell
.\.venv\Scripts\python -m scripts.check_load
Get-Content logs/requests.jsonl -Tail 5
```

The overload command starts a separate cluster on 18500–18503. Its load will not appear on the main page. The script asserts that every observed 503 carries Retry-After and prints elapsed times.

If a demo fails, show the measured raw data and the saved outage screenshot and explain what failed live. Do not present the screenshot as a live measurement.
