# Eyeball development and evaluation

## Environment decision

Use a separate existing computer with a verified local Ollama listener first. The Mac M3 is the existing candidate. On that computer, check `memory_pressure`, `vm_stat 2 1`, `sysctl vm.swapusage`, Ollama version, already-installed model digest, and active workloads before starting anything. Baseline parity requires the same installed digest and generation settings. A different already-installed model is useful for a separate comparison when both revisions are run on that model. No download is required for the preflight.

The Razer has an i7-10750H with 6 cores and 12 threads, approximately 15.9 GiB of visible RAM, and an RTX 2070 Max-Q with 8 GiB VRAM. The observed free physical RAM was about 2.6 GiB. The GPU used 1,495 MiB at the sampled instant. CPU-only inference may be technically possible but sustained RAM headroom is unverified. GPU capacity while production is idle cannot be reserved when production starts loading or generating. Do not start a second local GPU workload based on that snapshot.

## Production priority

One scheduler could share one runner if it owns admission for every production and dev request. Always prioritize production, cap the dev queue and context, cancel a running dev stream when production arrives, reject stale output, and dispatch production only after release of inference capacity is confirmed. Cancellation ends that dev case with no automatic retry. A client socket close alone does not prove Ollama released its slot. Production already calls Ollama directly, so an evaluator-only scheduler cannot enforce these guarantees. Before considering a shared scheduler, prove actual cancellation-to-slot-release time on an isolated host with a simulated production arrival. Measure worst observed delay against the production latency budget. A future production admission change needs separate approval. The current project does not depend on that change.

## Alternatives and cost gates

- **NVIDIA.** The [NVIDIA Developer Program](https://docs.api.nvidia.com/nim/docs/product) advertises free hosted NIM API prototyping. [Inception](https://www.nvidia.com/en-us/startups/) separately advertises partner offers. OES-specific remaining hosted quota, available model, throughput and expiry were not verified. Check the signed-in account's exact model entitlement, remaining quota, and behavior when quota runs out. A different hosted model is a comparative track, not the identical-digest baseline.
- **AMD.** [AMD Developer Cloud](https://www.amd.com/en/developer/resources/cloud-access/amd-developer-cloud.html) advertises an initial $100 grant to qualified applicants. No OES balance, eligible compute rate, expiration or automatic billing behavior was verified. An AMD cloud machine would require ROCm-compatible model tooling. Hosted model APIs would be a distinct model track. Avoid starting a machine until funding, stop behavior and charges for retained resources are verified.
- **AWS.** Account profile `oes` returned an expired CLI session during this audit. [Eligible Activate credits](https://startups.aws.com/faq?lang=en-US&sc_channel=ps) can offset some third-party Bedrock model charges. Confirm payer credit type and sharing, remaining balance, expiry, Ohio model access and exact per-token rates before considering use. There is no assumed free Bedrock allowance.
- **OpenAI.** The signed-in promo check returned `already_linked`, a $120 monthly benefit, and expiry January 10, 2027 at 11:49 PM Eastern. It does not prove deposited or remaining balance, target project access, or billing exclusivity. As a price example, 100 total model attempts at 3,000 input and 300 billed output tokens each would cost $0.135 gross at published GPT-5 mini rates of $0.25 and $2.00 per million input and output tokens. Confirm model access and measure actual billable tokens, including any reasoning tokens. A prepaid balance can have delayed cutoff. Keep provider calls disabled until credit coverage and a bounded run are authorized. [API pricing](https://developers.openai.com/api/docs/pricing) and [prepaid billing](https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing).

## Reproduce

Use the checked-in `tools/eyeball_conversation_sequences.json` with the portable runner. The runner works with a clean baseline or development checkout and an independently verified Ollama on loopback port 11435. It has no production relay or external search integration. It carries only displayed synthetic exchanges through each scenario and honors history exclusion. All JSONL output must go outside Git. For provenance, the provider and resource sampler originated in `8442126016d576508845617e7fc077dfc504a1e0` on the portable qualification branch.

Run these from the candidate checkout with the repository's Python dependencies. Use a new output filename for each run.

```powershell
python tools/eyeball_conversation_eval.py --source $baseline --output $baselineOutput --confirmed-isolation --expected-digest $digest --expected-version $version
python tools/eyeball_conversation_eval.py --source $candidate --output $candidateOutput --confirmed-isolation --expected-digest $digest --expected-version $version
python tools/eyeball_conversation_eval.py --source $candidate --output $proposalOutput --architecture proposal --confirmed-isolation --expected-digest $digest --expected-version $version
```

Use `--model` and the corresponding digest for a second model and repeat the baseline, candidate, and proposal on that model. Compare matched scenario and turn with identical fixture hash. The runner records the seed, context, output ceiling, model identity, version, calls, time to provider content, time to visitor-visible content, and terminal token metrics when available. The same seed and settings aid reproducibility without guaranteeing identical generation across engines. Review relevance, naturalness, continuity, usefulness and grounding on separate 0-2 scales. Flag fabricated facts, unnecessary refusals and bad tool routing separately. Timings from `--fixture` are plumbing checks only.

The default website application never opts into the proposal experiment. The experiment asks the model to select one approved service and propose a workflow-specific action and measure. Server-owned formats render them as suggestions. It rejects malformed fields and falls back to the approved overview. The slot validator is intentionally narrow English and can still admit odd or irrelevant phrases. This is an evaluation candidate, not a general-purpose claim validator or a substitute for live quality review.
