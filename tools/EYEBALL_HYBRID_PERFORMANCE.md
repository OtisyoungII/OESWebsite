# Eyeball hybrid performance candidate — evaluation only

Base: e4ffe6410be9abe6baa53637a8712f017dbfaf4d (commercial/product-awareness candidate).
Do not merge or deploy from this branch. Existing production readiness work is separate.

## Measured offline evidence

On December 23, 2026 a Linux scratch executor fetched the exact policy, provider and
evaluation modules from GitHub. It has no Ollama, NVIDIA device or configured
OPENAI_API_KEY. The Platform billing page redirected to sign-in; earlier $120
credit evidence is historical, not a current balance. No new keys, live model
calls, paid calls, or production traffic were used.

The tests ran the original 24-turn pinned suite plus the supplied greeting
("hi u quirky eyeball"), using the actual ChatService, with synthetic delayed
provider events and no external lookup. Flask was not installed; the focused
test loaded the pure chat modules as a namespace without package web startup.
This is neither a full Flask regression nor a live model-quality benchmark.

| Metric | Local-only fixture, 3 s delay | Hybrid, same local delay + 0.35 s hosted fixture | Hybrid, 0.15 s local delay |
|---|---:|---:|---:|
| Completed | 25/25 | 25/25 | 25/25 |
| Median first visible | 3.003 s | 0.354 s | 0.154 s |
| p95 first visible | 3.023 s | 1.609 s | 0.229 s |
| p95 completion | 3.023 s | 1.609 s | 0.229 s |
| First visible <=2 s | 5/25 | 25/25 | 25/25 |
| Reported greeting, first visible | 6.008 s | 1.605 s | 0.306 s |
| Simulated hosted attempts | 0 | 20 | 0 |
| Model spend | $0 | $0 | $0 |

The 46.8% p95 reduction under scripted stalls proves routing, buffering and
deadline behavior only. The fixture outputs are placeholders. The hybrid
skips a local call if an earlier local transport remains in flight, which
explains the shorter median. The greeting exercised the existing style review;
the second hosted call was blocked, so the service retained its safe first
draft. The candidate makes no claim about live GPU speed, answer quality,
network overhead or current credits. Eight focused unit tests passed.

## Design

- Preserve the existing ChatService and approved public OES facts, product
  recommendations, authority boundaries, output validators and retrieval
  policy. The same provider-bound messages are used for local and hosted
  attempts. Direct grounded replies do not invoke either provider.
- The local draft gets 1.25 seconds. The existing server validates *complete*
  drafts before showing any model content; first model token is not first
  visitor-visible content. If the complete local draft is absent or invalid
  at transport level, use the existing GPT-6 Luna Responses evaluator.
- One complete draft is selected per provider attempt. Discard late results;
  no concatenation of providers, automatic transport retries or partial-draft
  exposure. Shared 4.75-second provider deadline from first traced model
  attempt includes a possible policy correction. Up to one hosted attempt per
  traced turn. Static responses and search duration are outside this deadline.
- Only one outstanding local flight is allowed per serialized evaluation. A
  timeout abandons the local stream when next readable; it does not establish
  server-side cancellation or GPU slot release. Skip further local dispatch
  until that flight exits. A timed-out or failed hosted call disables hosted
  fallback for the remainder of the run.
- Reuse tools/eyeball_hosted_provider.py. Its fixed API origin, project header,
  no tools, store=false, input allowance 16,384 and output ceiling 600 remain.
  Reserve 4,836 microdollars per hosted dispatch at the prior conservative
  $0.275/$0.55 per million input/output rates, rounded up. Maximum 24 hosted
  dispatches = $0.116064 reserved within the $0.15 planning envelope; failed
  and ambiguous attempts remain reserved. Provider usage is recorded on
  completed calls; per-conversation nominal gross uncached estimates use the
  prior $0.10/$0.50 rates, not an invoice. Verify current pricing, project
  eligibility and credit coverage before authorization. These process-local
  controls are not an account billing cap. No production-ready shared ledger.
- No production provider registry, relay, credentials, website, worker,
  routes, cloud resources or deployment workflows are changed.

## Razer owner/local operator

In a clean checkout of the candidate, use the existing Python environment:

    python -m tools.eyeball_hybrid_preflight --port 11434

This read-only command records installed version, selected digest, quantization,
resident models, VRAM allocation, GPU utilization, RAM and CLI processor split.
It makes no generation calls. Record the worker version and queue/lease
state from the existing local telemetry/relay, not from model residency. Verify
the update did not change the production model digest or offload; compare
historical worker traces with a recent naturally arriving cold/warm sample.
Record queue arrival, dispatch, runner ready, first provider content, first
visible content, terminal event, and completion timestamps. If no new natural
request arrives, report the absence, not a simulated production measurement.
Do not pull models, restart workers, or submit benchmark prompts to 11434.

In regular signed-in Chrome, use Platform Billing > Overview/Credit grants.
Confirm posted usable credits, expiry, no paid billing/auto-recharge exposure,
the existing OES Eyeball Evaluation project's access to GPT-6 Luna, and reviewed
current rates. Check presence of a project-scoped key in the approved private
environment without displaying it. Prior keys were revoked. Reuse a valid key
if one exists; do not create a duplicate project or key automatically. If no
usable key exists, obtain explicit authorization and secure provisioning. Do
not paste a key into chat. The live pilot requires explicit new spend approval.

## Qualification

1. Fixture tests on the full checkout:
   python -m unittest tests.test_eyeball_hybrid
   python -m tools.eyeball_hybrid_eval --source . --output <outside-git-warm.jsonl>
   python -m tools.eyeball_hybrid_eval --source . --output <outside-git-stall.jsonl> --local-delay 3
   python -m tools.eyeball_hybrid_eval --source . --output <outside-git-baseline.jsonl> --local-delay 3 --fixture-local-only
2. Verify exact updated version and production digest on an independently
   isolated Ollama listener on 127.0.0.1:11435; no competing Razer production
   worker. If independent capacity is unavailable, wait for an approved
   existing isolated host/window, not another automatic AWS pilot. The
   existing Ollama qualification runner provides the matched live baseline:
   python -m tools.eyeball_conversation_eval --source . --output <outside-git-local.jsonl> --confirmed-isolation --expected-digest <digest> --expected-version <version>
3. After current credits, billing, project and model access are verified and
   owner approves the one-run $0.15 planning allowance, run:
   python -m tools.eyeball_hybrid_eval --source . --output <outside-git-hybrid.jsonl> --live --confirmed-isolation --confirmed-credit-coverage --authorized-hosted-run --project-id <approved-project-id> --reviewed-sha <exact-reviewed-commit> --expected-digest <digest> --expected-version <version>
   The flag confirmations record operator assertions; they do not themselves
   verify credits. This uses the pinned suite plus the greeting; compare the
   original 24 common turns separately from the added greeting. Record
   pre-turn model residency and post-turn resource samples. Compare matched
   cold/warm cohorts; if cold observations are too few, do not claim a cold
   p95 pass. Preserve JSONL outside Git. No reruns without renewed approval.
4. Grade actual replies against the historical approved-fact, product,
   scoping, character, banter-to-facts and confidentiality regression
   evidence. Include direct OES facts and Lottovate discovery, current
   questions with retrieval unavailability, and one validation retry. The
   synthetic suite disables lookup; separately qualify authorized retrieval.
   Report all failures in latency denominator, not only successful answers.
   For actual visitor end-to-end acceptance, measure HTTP/SSE first visible
   content from an isolated browser, complete time, and single terminal event.
   Seek <=2 s normal first-visible and <=5 s p95, with no regressions in
   factual authority or naturalness. 25 turns are only a smoke benchmark;
   a larger representative sample is necessary to substantiate production p95.
5. Before a production rollout, implement the broker at the AWS application
   boundary around the outbound worker provider, so fallback still works when
   the Razer is offline. Keep same policy assembly and validate before commit.
   Add a shared durable atomic provider-attempt ledger with globally unique
   turn IDs, per-conversation and project/day dollar/request limits, concurrency
   limits, idempotent visitor reply selection, cancellation/obsolete result
   handling, circuit breaker, and operational kill switch. Protect credentials
   via approved backend secret storage; assess consent/retention and sensitive
   visitor prompt handling before sending real traffic to hosted provider.
   Verify load, disconnect, worker lease/queue, actual local cancellation and
   fallback billable usage in a separate non-production environment, plus
   browser UI timing. Only after independent owner approval perform staged
   canary and retain prior worker and website rollback revisions. No release
   based on this fixture run alone.

Keep the NVIDIA/Ollama path and the OES knowledge foundation; the hosted
provider is a measured, bounded escape path, not a replacement personality.
