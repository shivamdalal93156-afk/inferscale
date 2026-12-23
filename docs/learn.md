# InferScale from the beginning

Read one section, perform its small experiment, then move on. Use the README commands. The first pass is about following one request. The second is about changing the code and predicting what will happen.

## 1. What actually runs?

An application is a program doing a job. A server is a program that waits for requests. A client is the program making a request. In this project curl, the browser, the OpenAI SDK and the load generator are clients. Your laptop runs four servers. The address 127.0.0.1 means this computer. A port identifies which server should receive a connection. The gateway listens on 8000. The three workers use 8001 through 8003.

A user of an AI writing app might ask for a summary. The app would send the prompt to the gateway and display incoming words. Here the worker simulates generation by waiting and returning tok0, tok1 and so on. The text has no knowledge or intelligence. The actual engineering problem is deciding who serves the user and what happens when something goes wrong.

**Try it.** Run the project. Open /health on ports 8000 and 8001. One lists workers. The other reports its own activity. Find the startup loop in cluster.py.

## 2. How to read Python here

- A variable names a value. A dictionary maps keys to values. A list preserves order. A class groups state and behavior. Each Worker object has its own inflight count.
- A function takes inputs and returns a result. A decorator such as @router.get registers the function for a URL. A type annotation describes the expected value. Pydantic checks the incoming data at runtime.
- async def defines an asynchronous function. await lets the event loop run other tasks while this task waits. The simulated delay uses asyncio.sleep so other clients can progress. A blocking time.sleep inside the worker would stall concurrent requests.
- yield gives one item to the consumer and pauses until the next item is requested. The worker is an asynchronous generator. An async for loop consumes its events.
- try/finally guarantees an attempted cleanup when execution leaves the protected block. async with manages resources such as the upstream connection. A process being forcibly killed cannot run its cleanup code.

**Trace it.** Read mock_worker/main.py from chat to generate to event. With one active request, the intended wait per token is 20 × (1 + 1/4) = 25 ms. Eight active requests make that 60 ms. These are configured delays. Measurements include other work.

## 3. How a request enters

HTTP is a conversation with a method, path, headers and optional body. GET reads information. POST submits data. JSON carries the model name and message list. The Bearer header carries a shared key. The response status tells the caller whether the server accepted the request.

Read gateway/main.py first. Its lifespan creates one HTTP client, one scheduler, a cache and a background health task. gateway/config.py reads environment variables at startup. gateway/api.py assigns a random request ID, compares the key, parses JSON and calls Chat.model_validate from schemas.py. Invalid credentials produce 401. Invalid chat content produces 400. A valid request creates a Relay.

**Trace it.** Change stream to false. Find the resulting 400 in logs/requests.jsonl. Restore true and locate the successful entry by its X-Request-ID. No prompt or API key should appear in the log.

## 4. Decide whether to call a worker

In gateway/proxy.py, Relay.pipe checks for temperature exactly zero and enabled caching. gateway/cache.py converts the submitted body to sorted JSON and hashes its bytes with SHA-256 to obtain a fixed-size lookup key. Sorting object fields ignores their order. Message list order still matters. The digest is a lookup identifier and does not encrypt a prompt.

A hit replays previously stored events. On a miss, the gateway saves events only after [DONE]. The cache keeps up to 1,000 entries for one hour with least-recently-used eviction under capacity pressure. A restart clears it. Concurrent identical requests can both miss before either finishes. Temperature zero is a project rule for reuse. It cannot guarantee identical behavior from every real model. A real multi-user service would also need tenant isolation and model versioning.

**Trace it.** Send the same zero-temperature body twice. Change max_tokens by one and send again. Expected sequence on an empty cache is MISS, HIT, MISS. With temperature 1 the response says BYPASS.

## 5. Share limited capacity

Read pool.py, policies.py and scheduler.py in that order. A worker is eligible if healthy, below its limit and different from an excluded failed worker. Round-robin keeps a cursor and searches cyclically. Least-connections finds the smallest inflight value with a random tie-break. For counts 4, 1, 3 choose B. If B is offline choose C. A long answer counts as one connection just like a short answer, so this rule cannot know remaining work.

An asyncio.Condition combines a lock with a way to sleep until state changes. The scheduler checks availability and increments the count under the same lock. Otherwise two callers could both see one free slot and both claim it. Waiting releases the lock. Releasing a slot decrements the count and wakes waiters, who check again. This gives bounded waiting without guaranteeing FIFO order.

There are 3 × 8 = 24 slots. Under a simultaneous burst of 130 long jobs with no completions, 24 start, 100 wait and 6 are refused immediately. Queued requests have a 10-second cumulative queue budget. Retry-After suggests waiting two seconds. A 10-second queue budget does not cap the duration of an accepted answer.

**Trace it.** Run tests/test_core.py. Change one worker's limit in a temporary copy and predict which tests change. Restore the original before comparing benchmark results.

## 6. Stream safely

Server-sent events are text records separated by blank lines. A typical record is `data: {"choices":[{"delta":{"content":"tok0 "}}]}`. The gateway reads lines with HTTPX. It keeps role-only events until the first nonempty text arrives. This leaves the HTTP status undecided until the upstream has demonstrated it can produce text.

Before text, a network failure, unexpected empty ending or worker 5xx releases the slot and allows one attempt on a different worker. The second worker receives the original question. It has no record of words already displayed. Once the client sees a prefix, silently restarting could repeat or contradict it. An interruption then becomes an error event and the response ends without [DONE]. The HTTP status has already been sent and cannot change. A client should check for the completion marker.

Relay.__call__ runs a disconnect watcher alongside the stream. Whichever finishes first ends the wait. Cancellation exits the upstream context and the finally block releases capacity. This is why a user closing a tab should not leave a worker permanently busy.

**Trace it.** Read tests/test_live.py and find the deliberately interrupted client. Compare its worker counts before and after cleanup.

## 7. Detect and show failure

The gateway probes all workers concurrently every two seconds. One failure might be temporary. Three consecutive misses mark a worker unhealthy. If misses occur at 2, 4 and 6 seconds, the card turns red around 6 seconds. If the first miss occurs immediately, the third occurs around 4 seconds. One successful check restores eligibility. Stream errors are counted separately so one burst of failed requests cannot impersonate three timed probes.

The page in gateway/status.html fetches /health every half second. It displays the gateway’s decision. It does not decide which worker to use. Last probe error is historical, so a green worker may retain a past error. A disconnected gateway leaves last-known values with a warning.

**Trace it.** Run the demo outage. Observe amber, red and green. Then inspect docs/monitor.csv for the difference between detecting a change and observing the browser update.

## 8. Read measurements from scratch

Imagine pressing Send at 0 ms. A connection opens at 10 ms. The first visible word arrives at 80 ms. The response finishes at 900 ms. Time to first token is 80 ms. Total latency is 900 ms. Neither is measured from connection opening. Queue time is the portion spent waiting to reserve a worker.

Sort 100 waits from smallest to largest. The 95th value is the nearest-rank P95. If 94 waits are 10 ms and six are 1,000 ms, the average is 69.4 ms while P95 is 1,000 ms. A small average can hide a slow minority. P50 describes the middle. Throughput divides tokens delivered by seconds. More tokens per second and lower waiting time measure different things.

gateway/metrics.py records a counter for events, a gauge for changing state and a histogram for durations. Prometheus buckets approximate distributions. Raw CSV rows allow direct sorting. Gateway times exclude part of the network journey. Benchmark TTFT is measured at the client. A request can have HTTP 200 and still fail before [DONE].

**Trace it.** Open one raw.csv. Filter to rows with a TTFT, sort numerically, and take position ceil(0.95 × count), starting at one. Compare with that run's settings.json. The report then takes the median of three such values. It does not pool all requests.

## 9. What to explain in a technical interview

Start with the client problem. Draw the four processes. Follow a single cache miss into the scheduler, then narrate what happens if the worker dies before versus after the first token. Show one raw row and explain the fields. End with a limitation you observed.

This design uses one gateway process. Starting multiple gateway processes would give each its own slot counters, cache and queue. A gateway crash remains a single point of failure. The worker simulators do not measure GPU memory, real tokenization, or model quality. The local monitor and fault switch need access controls before any public deployment. There is no real billing, distributed coordination, durable cache or per-user quota.

## 10. Practice only after the walkthrough

Read each question and predict the result before expanding the answer.

<details><summary>Why do 300 sequential requests split evenly?</summary>

With three eligible workers, round-robin advances one position after each successful reservation. One hundred full cycles give one hundred assignments each.

</details>

<details><summary>Why might a repeated request miss?</summary>

The original may be unfinished, expired or evicted. A changed body, disabled cache, nonzero temperature or restart can also prevent reuse.

</details>

<details><summary>A connection opens at 20 ms, text starts at 140 ms and ends at 1.2 seconds. What is TTFT?</summary>

140 ms. Total latency is 1,200 ms.

</details>

<details><summary>Which response should a client retry later?</summary>

A 503 with Retry-After. A 400 needs a corrected body and a 401 needs valid credentials.

</details>

<details><summary>What if all workers are offline?</summary>

A cached response can still be served. Other calls can wait up to the remaining queue budget, then receive 503. A full waiting room rejects immediately.

</details>

<details><summary>What prevents duplicate starts after a crash?</summary>

The proxy only retries before text. A mid-stream loss is visible to the client. This does not guarantee exactly-once upstream computation.

</details>

<details><summary>How would you improve the project next?</summary>

Use observed evidence. For example, if simultaneous repeats miss, coordinate identical in-progress requests and measure extra wait and worker calls. Consider cancellations and failed shared requests.

</details>
