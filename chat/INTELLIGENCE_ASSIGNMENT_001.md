# Eyeball Assignment 001 — architecture and evaluation baseline

Baseline: website release `e282b98`. This is an isolated development change. The active website and Razer worker are not modified.

## Current path

| Boundary | Observed behavior | Interpretation |
| --- | --- | --- |
| Browser and Flask | The browser sends bounded history, locale and observations to `/api/chat`. Flask checks origin and admission, then streams SSE. | History is request-local input, not independent memory or proof of company facts. Error and stop behavior are application concerns. |
| Situation and prompt | `chat/situation.py` orders regex-based intent decisions. `chat/service.py` combines identity, approved context, observations, routing contract, factual discipline and locale. `fit_messages` drops older history to fit the budget. | Long or mismatched instructions can dominate a small model. Losing older context may be a budget effect rather than weak inference. Most non-external-identity routes receive the broad public context, including plain conversation. |
| Authority and tools | `chat/policy.py` supplies server-owned public facts. `chat/capabilities.py` assigns authorized public lookup in code. Ordinary model drafts cannot invoke tools. External identity uses deterministic evidence sufficiency before inference. | Retrieval relevance, scope and source sufficiency are separate from answer quality. Preserve fail-closed behavior for unsupported identities, private claims and missing evidence. |
| Output and latency | Selected deterministic answers bypass the model. Generated drafts can be buffered for validation, and certain rejected drafts receive one bounded correction. The relay sends content-free frames while waiting. | SSE connection or first frame is not first generated token. A wording validator can cause a retry or fallback even when Ollama responds successfully. |
| Worker and model | AWS website relay → signed outbound Razer polling → Ollama loopback → validated result → public SSE. Relay state is process-local. Read-only inventory of the production worker checkout `f57c0136` found a 10-second warm/read limit, 85-second cold maximum, 5-second result reserve, an 8,192 context setting and a 600-token generation cap. The app delivers at most 90 seconds per job. | One active job per relay and one existing production GPU path. No inference capacity estimate follows from a single successful request. |

## Reproduce and compare

Run the following from this checkout using the existing OESWebsite development Python environment with Flask installed.

```text
python -m tools.eyeball_intelligence_eval
python -m tools.eyeball_intelligence_eval --json
python -m unittest discover -s tests -p test_situation.py -v
```

The versioned dataset contains **56 synthetic scenarios**, including eight multi-turn scenarios. Each case carries a human-review criterion. Eight cases assert a specific classifier action. The other cases collect observed route and grounding labels without claiming answer-quality or tool-execution results. The runner makes no provider or public lookup calls.

| Measure | Baseline with the same dataset | Isolated correction |
| --- | --- | --- |
| Multi-turn routing assertions | 4 / 8 | 8 / 8 |
| New technical or planning topics after banter | 0 / 4 escaped short character contract | 4 / 4 escaped it |
| Brief banter and greeting continuity | 2 / 2 | 2 / 2 |
| Approved OES and external identity precedence | 2 / 2 | 2 / 2 |
| Median local classifier plus contract construction | 52.40 microseconds in one run | 48.95 microseconds in one run |

These timings are local diagnostics with no warm-up or distribution analysis. No latency gain is claimed. Deterministic tests also verify that the fictional frame is explicit in the prompt and that ordinary drafted technical guidance reaches the normal response path.

## Root causes and residual gaps

1. **Confirmed routing defect.** Any recent playful turn forced almost any short-enough new request onto a brief character response. Bound implicit carryover to at most three words and 40 characters. Explicit protected, lookup, and character routes retain their existing priority. Very short topic switches can still be misclassified. This is a narrow mitigation, not semantic topic tracking.
2. **Confirmed prompt constraint.** The prior style prompt discouraged invented origins without distinguishing fiction from factual history. The casual contract now permits visitor-invited fiction with an explicit invented frame and bars treating it as OES history or authority. No punchline or answer to a specific question is hardcoded. Live humor and storytelling quality remain unmeasured.
3. **Other classifier gaps observed.** Casual slang sometimes stays on the ordinary path. The generic price-of-gold prompt selected an approved-facts action, and vague safety or price follow-ups did not select clarification in this probe. These are classifier observations, not proof of a bad final response. Inspect full ChatService and capability traces before altering precedence. Product fact selection and final response handling can override a raw classifier result.
4. **Unknown model contribution.** The evidence does not separate model capacity from prompt length, route choice, evidence quality and validator behavior. Compare outcomes with identical prompts and evidence and retain timings for each stage. Avoid prompt-specific tuning.

## Next evaluation and hardware

Use the fixed synthetic corpus with an isolated inference session during a separately coordinated quiet window. Keep model and output cap fixed for comparison. Replay each multi-turn case in order. For each turn capture route, expected/actual tool invocation, completion or fallback, first nonempty Ollama content, first public delta, total latency, prompt/generated token counts and durations when exposed, and sampled GPU utilization/VRAM. Score relevance, naturalness, factuality, continuity, uncertainty and tool choice independently on a 0–2 rubric (wrong, partial, correct). Treat confidential disclosure and fabricated OES authority as hard failures. Record missing metrics separately and never include customer messages. Compare latency distributions and quality scores separately; do not tune only to this corpus.

Razer reports RTX 2070 Max-Q with 8,192 MiB total VRAM. A single observation showed 1,084 MiB used and 21% utilization; it was not a benchmark. Ollama inventory reported `llama3.2:latest` Q4_K_M, approximately 2.02 GB on disk, plus locally installed `qwen2.5-coder:7b` Q4_K_M and `deepseek-coder:6.7b-instruct-q5_0` Q5_0. Installation is not proof that the larger coding models fit with the same context, improve conversation, or meet time limits. The public worker restricts the accepted model/digest. Prior measured public conversation took 9.11 seconds, and the historical warm greeting and cold timeout were 1.888 and 85.015 seconds respectively. None represents throughput. Tokens per second and concurrency above the current single-job limit were not measured. Larger-context or local model comparison belongs in a separate isolated evaluation. No new downloads, cloud allowances, billing access or DGX performance were assumed.

## Priorities and commercial boundary

1. Compare real baseline and patch output quality on the synthetic corpus during a controlled local window. Add only the missing opt-in terminal usage and timing instrumentation needed to distinguish model load, generation and transport.
2. Measure prompt/context budget per route, then trim broad public context from ordinary requests only where factual authority and regression results permit. Evaluate ambiguous follow-up handling and lookup precision separately. Compare installed models only when hardware and latency evidence justify it.
3. Keep OESWebsite as the first integration. Define a narrow service contract for authorized conversation requests, tenant configuration, knowledge sources and usage events. The application must authenticate a tenant before retrieval, credential use, or history access. Store later tenant knowledge, sessions, permissions and credentials under explicit isolation. Enforce authorization server-side and meter usage without private prompt content. Share release and evaluation tooling across tenants once isolation is proven. Do not extract or deploy an independent multi-tenant service in Assignment 001.

Production, DNS, infrastructure, provider settings and operating credentials are outside this change.
