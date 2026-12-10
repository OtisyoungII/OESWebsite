# Eyeball Assignment 005 portability handoff

Assignment 007 reconstructed this qualification change from the available Assignment 005 report. The original Razer commit `8442126016d576508845617e7fc077dfc504a1e0` was unavailable. This reconstruction is based on the accepted intelligence candidate `2bb2560572da5497d616f2e9f063a756c2d977ec`.

## Offline checks

From the research checkout, use the repository's Python environment and run:

```text
python -m unittest discover -s tests -q
python -m tools.eyeball_intelligence_eval
python -m tools.eyeball_live_eval --source . --fixture --output candidate-fixture.jsonl
```

An optional desktop dependency can skip an individual check. Windows file locking and Windows launcher UI checks require Windows. The portable launcher and telemetry checks still run when a desktop dependency is unavailable. Assignment 005 reported 347 passing Windows tests and 342 passing Linux tests with five skips for the unavailable original commit. Those totals describe the historical run only.

Fixture mode uses the packaged synthetic prompts and a stand-in reply. It does not contact the model, a search service, or a resource sampler. Each row includes the fixture SHA-256, source Git revision when available, generation settings, and local evaluation timing. The original production comparison baseline is `e282b989458a03e27a1a37aa2a9a88d0adbe3460`. Use the same research harness for both source checkouts.

## Read-only macOS capacity check

Coordinate the observation window with the Mac workspace owner. Sample these counters in a representative workload over at least 60 seconds:

```sh
memory_pressure -Q
sysctl hw.memsize kern.memorystatus_vm_pressure_level vm.swapusage
vm_stat | awk '/page size of|Pages free:|Pages occupied by compressor:|Swapins:|Swapouts:/'
ps -axo pid=,rss=,pcpu=,ucomm= | sort -k2,2nr | head -12
```

Record timestamps and calculate swap-in and swap-out differences from the first and last readings using the reported page size. Record resident memory by process name without command arguments. High swap occupancy may predate the check. Increasing swap counters indicate activity during the observation. Keep inventory checks within the development directories and known installation paths. Camera, microphone, protected personal data, and additional device permissions are outside the qualification scope.

## Live gate for a separately authorized evaluation

Use a dedicated local Ollama listener bound to `127.0.0.1:11435`, with one parallel request and one loaded model. A dedicated port and explicit isolation confirmation do not establish usable memory or isolation from other workloads. Establish capacity and confirm ownership of the listener before running a smoke case. The harness verifies `/api/version` and `/api/tags` before any synthetic prompt is submitted. Supply `--port 11435`, `--confirmed-isolation`, `--expected-ollama-version` with the approved exact version, and `--expected-model-digest` with the exact manifest digest:

`sha256:a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`

Use `llama3.2:latest`, Q4_K_M, 8,192 context and 600 output tokens, then start with `--case greeting-1` and a new output path. Keep the model, version, generation settings and lookup-disabled fixture harness consistent across revisions. Live rows include platform resource observations and model timings when available. Test fixture results alone do not establish live quality. Production deployment and model installation are outside this handoff.
