# Eyeball cold-start reliability

Production request `7094cbff6fbd484fb0223a3f25d3b7ae` had one inference attempt and failed at 85.016 seconds. Ollama spent 60.04 seconds waiting for the runner to become ready and then began processing a 1,253-token prompt. Its local chat request ended with HTTP 500 and the task was canceled at the worker timeout. Startup logged 5.0 GiB free system RAM, 7.0 GiB free GPU memory, and all 29 layers offloaded. The logs do not isolate the cause of the slow initialization or measure contemporaneous disk, driver or competing-workload timing.

The active server logged a five-minute default keep-alive. Passive observation found an empty Ollama process list while production reported the worker available. Warm operation in the incident used about 3 GiB more GPU memory than the idle observation. Current Windows process snapshots also show competing WSL and desktop workloads. Continuous GPU reservation needs workload measurements before enablement.

## Measurements

| Observation | Samples | Median | Range |
| --- | ---: | ---: | ---: |
| Recorded cold inference completions | 62 | 7.656 s | 3.764–77.750 s |
| Recorded warm inference completions | 88 | 1.139 s | 0.296–6.781 s |
| Recorded cold inference failures | 4 | 85.015 s | 85.000–85.016 s |

These are locally retained worker events. Completion and failure counts describe recorded attempts and do not establish a population-wide reliability rate. The two correlated public responses after the incident completed in 1.531 and 1.047 seconds. Idle expiry was observed passively. A live post-idle inference measurement remains pending an authorized observation of natural traffic.

## Readiness and bounded recovery

The relay derives offline and busy status from the existing lease and single-job ownership. The digest-checked worker reports resident, cold, loading or unknown through its authenticated heartbeat after the relay advertises support. Legacy worker traffic continues, with the UI reporting that readiness is being checked until the worker can report model state. The health response exposes only a coarse state. The chat dialog fetches that state while open and visible using the existing badge styling.

The worker keeps the production 85-second cold ceiling, starts the deadline before job-specific probes, and subtracts five seconds from the open allowance for reporting the result. Warm opens remain bounded to ten seconds. The existing failure path reports a terminal error, closes the failed transport and reconnects. There is no automatic inference retry. The readiness probe reads Ollama status and does not generate tokens.

An opt-in worker environment setting, `OES_WORKER_KEEP_ALIVE_MINUTES`, applies a finite five-to-fifteen-minute retention window to actual chat requests only. Leaving it unset uses the Ollama server default. The setting adds no warming requests and never pins the model indefinitely. If authorizing a trial, compare two naturally occurring idle intervals near ten minutes with the five-minute baseline. Record model presence, free RAM and VRAM, first response, completion and other workload performance. Revert to the default if normal workloads lose headroom or become slower.

## Qualification and rollout

- The production website serves the same web client and readiness endpoint on desktop and mobile. The shared web implementation is covered by Python relay and route tests plus JavaScript syntax checks. Physical iPhone, iPad, Android and macOS acceptance is pending. MacBook owns Apple device acceptance, Razer owns Android, and the website owner coordinates web and backend rollout. No separately distributed native build is involved.
- Deploy the backwards-compatible relay and web changes before updating the supervised worker, and verify the approved chat presentation on supported devices. Validate old-worker and new-worker heartbeat behavior, hold the default keep-alive for the first observation window, and measure natural idle transitions separately from warm responses. A rollback restores the prior website and worker versions or removes the opt-in keep-alive setting if only retention was changed.
- The verified AWS workload role permits log-group discovery but lacks `logs:DescribeLogStreams` and `logs:FilterLogEvents` for the production website log group. Local worker SQLite and Ollama logs supplied the incident evidence. Server-side queue history remains unverified.
