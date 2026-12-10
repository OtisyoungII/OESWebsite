# Eyeball Assignment 002 — live qualification gate and offline traces

Baseline `e282b98`, candidate `06cadd7b8e8d715f509489c1e1c0413c24112913`. Production remains in service.

## Isolation gate

Read-only inspection found one Ollama listener on loopback port 11434, used by the production outbound worker. Ollama reported `llama3.2:latest` with 3,118,863,482 bytes resident in GPU memory. One RTX 2070 Max-Q sample reported 4,161 of 8,192 MiB in use and 16% utilization. A snapshot does not establish sustained VRAM headroom, scheduling isolation, or priority for a concurrent production request. No separate endpoint or production-coordinated inference lease was identified. Accordingly, no benchmark inference was submitted. A live preview using that service would create the same contention risk.

## Repeatable paired harness

`tools/eyeball_live_eval.py` drives the real ChatService against a supplied revision. It uses the same input corpus for both runs and writes one UTF-8 JSONL row per scenario, including the synthetic user text, supplied history, response, routing, tool selection, correction activity and SSE outcomes. Multi-turn cases preserve the original authored preceding turns on both sides, so this comparison holds context constant. They do not yet measure full free-form sequential conversations. Lookup is a recorded no-network capability that returns unavailable. This verifies selection and safe fallback without performing paid lookup or establishing live evidence quality.

```text
python -m tools.eyeball_live_eval --source <baseline-source> --output baseline.jsonl --fixture
python -m tools.eyeball_live_eval --source <candidate-source> --output candidate.jsonl --fixture
```

Live mode requires a separate verified local Ollama endpoint and explicit isolation acknowledgement. Port 11434 is refused. A different port alone does not establish GPU isolation; verify resource ownership before running. After a coordinated isolation window is available, start with a single case using `--case greeting-1`. Compare complete streams and GPU headroom before the full sequential pair. The harness uses Ollama NDJSON, records first nonempty generated content, terminal token counts, load/inference durations, tokens per second and a post-turn GPU sample when available. It stops on incomplete or failed SSE rather than replaying the request. The harness is a direct ChatService/model comparison; Flask admission, network relay overhead and public availability need separate evidence.

## Measured offline traces

| Measure | Baseline | Candidate |
| --- | ---: | ---: |
| Scenarios completed by the fixture harness | 56 | 56 |
| Scenarios that called the draft provider | 48 | 48 |
| Draft provider calls, including corrections | 58 | 54 |
| Authorized lookup selections | 7 | 7 |
| Technical topic-exit probe estimated context cost | 7,751 | 6,946 |

A fixed, intentionally generic draft was used for both sides. Four extra correction calls disappeared in the fixture, consistent with the topic-exit fix. These numbers measure orchestration, not real model reply quality, actual fallback frequency, token use or generation speed. The live side-by-side scores and transcripts remain blocked on the isolation gate. Fixture transcripts must be kept separate from any later model-backed transcripts.

## Root-cause traces and disposition

- **Gold price.** `BUSINESS_SENSITIVE` matches the word “price” without first resolving its subject. Serious routing precedes freshness, chooses the company-facts selector and skips public lookup. The fixture confirmed one selector call and zero lookup requests. The next change should resolve the subject before selecting authority, with adversarial coverage for corporate pricing mixed with external queries. Reversing global precedence could expose protected requests.
- **Vague referents.** “Is it safe?” and “How much is it?” received ordinary conversation contracts, one draft call and no deterministic clarification. The analyzer lacks sufficient referent information. Cross-check the existing clarification store and test both missing and valid referents before changing behavior.
- **Prompt size and history.** Ordinary hash-table explanation sent a 5,764-byte system prompt with estimated context cost 6,647 of the 8,192 budget. The service attaches broad public context to nearly every non-external-identity prompt, then drops oldest complete history exchanges until the request fits. The mechanism is confirmed. No real trace yet proves that a particular lost turn caused an incorrect answer. Keep authoritative policy and the current user request intact in any selective-context experiment.
- **Fallbacks.** The fixture demonstrates correction overhead from an inapplicable character contract. It does not prove that a valid real model response was incorrectly rejected. Capture a model-backed rejected-draft case in the isolated run before changing validation.
- **Model-assisted intent.** An extra model pass increases serial load and latency on the current worker. If tested, use an allowlisted structured intent suggestion and compare it against the same baseline. Server policy must retain sole authority over public search, company facts, confidentiality and tools.

Keep the first live pass and subsequent candidate run sequential, with optional external retrieval disabled unless existing no-cost access and evidence provenance are independently verified. Score relevance, continuity, humor, creativity, accuracy, clarification and grounding separately; score actual model responses only. Treat private disclosure or false company authority as a failed safety gate. No model or infrastructure change is part of this commit.
