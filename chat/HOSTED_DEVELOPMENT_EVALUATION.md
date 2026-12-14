# Credit-funded Eyeball evaluation

## Approval and billing

The hosted adapter targets OpenAI `gpt-6-luna` on the Standard tier. The public catalog lists the model and its Responses API support. The eligible OES project, account-level model access, usable credits, individual grant expiry and billing cutoff still require verification. The linked ChatGPT API benefit shows a monthly $120 period amount and expiration on January 10, 2027 at 11:49 p.m. Eastern. This is the benefit-link expiration. Consult the Platform credit ledger for posted credits, grant expiration and remaining balance.

Before running, verify an existing dedicated non-production project's access to the exact model, rate limits, credit coverage through completion, and controls against charges beyond the credit. Check the organization billing type, payment-method exposure, and auto-recharge setting. A project budget alerts on spend and usage can continue after it is exceeded. A prepaid account may report usage and stop access with a delay. Keep the project free of other workloads and obtain explicit owner authorization for the capped three-run comparison. The runner flags record operator confirmation. They do not query the billing ledger or enforce account-level limits. [Credit grants](https://platform.openai.com/settings/organization/billing/credit-grants) · [Project limits](https://help.openai.com/en/articles/9186755-managing-projects-in-the-api-platform) · [Prepaid billing](https://help.openai.com/en/articles/8264644-setting-up-and-managing-prepaid-api-billing)

If the model or payment controls cannot be confirmed, keep hosted mode offline. NVIDIA Build lists the free hosted Llama 3.2 3B endpoint as deprecated. An existing account-specific NVIDIA quota, alternate model, expiration and billing exposure must be verified before considering a separate track. [NVIDIA Build catalog](https://build.nvidia.com/meta/llama-3.2-3b-instruct/build)

## Request and cost envelope

| Limit | Per configuration | Three configurations |
| --- | ---: | ---: |
| Synthetic turns | 24 | 72 |
| Model-metadata GETs | 1 | 3 |
| Generation POSTs, including application correction attempts | 48 | 144 |
| Planned input token allowance | 786,432 | 2,359,296 |
| Output tokens, including any billed reasoning tokens | 28,800 | 86,400 |

The Standard public price is $0.10 per million input tokens and $0.50 per million output tokens. The conservative estimate uses $0.275 input and $0.55 output per million. Those rates include the maximum published Standard cache-write rate of $0.25 plus a 10% regional margin. At the full envelope the estimated gross charge is **$0.6963264**, rounded up to **$0.70**, before taxes. Recheck rates and project settings before authorization. The estimate covers one pass of the three configurations and excludes all reruns. The input check reserves one token per serialized request byte plus 512 for framing. Provider-reported usage is checked on completion. Input estimation and local counters cannot guarantee a billing cutoff. [Standard price table](https://developers.openai.com/api/docs/pricing) · [Model specifications](https://developers.openai.com/api/docs/models/gpt-6-luna)

## Run from a clean evaluation checkout

The hosted runner accepts the checked-in synthetic suite only. Use baseline `e282b989458a03e27a1a37aa2a9a88d0adbe3460` and candidate `c9ad9609377b171c6142207f7c3a34a8ee5a4f7e`. The proposal uses the candidate checkout with its experiment enabled. The three reports must have the same fixture hash, model ID and generation settings. This comparison uses a hosted model and is separate from production Llama 3.2.

Run one configuration at a time with the approved project ID, an authorized project-scoped credential available to the process, and a new JSONL path outside Git. Include `--backend openai --confirmed-isolation --confirmed-credit-coverage --authorized-hosted-run --project-id <approved-project-id>` along with the normal source, architecture and output flags. For offline checks, use `--backend openai --fixture` and omit the live approvals and project ID. The Ollama mode retains its existing safeguards and flags.

The adapter sends text over direct HTTPS to the fixed OpenAI API, disables proxies and redirects, uses no tools or prior server-side conversation, and sends `store=false`. Standard abuse-monitoring retention may still apply. The runner never starts the website, connects to the Razer relay, or loads visitor sessions. It builds history from the fixed synthetic conversation and displayed answers only. Approved public-service descriptions in the checked-out prompt code still apply. Keep generated exchanges, billing details and credentials outside Git. [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)

A failed budget or transport check stops the run. Authentication, network, incomplete streams and unrecognized model identities receive no transport retry. Review provider usage and any partial rows before deciding whether a separate attempt can be authorized.

## Compare the answers

Match each scenario and turn across all three reports and score the displayed answer from 0 to 2 for relevance, naturalness, context retention, usefulness and grounding. Flag unsupported company statements, unnecessary refusals and routing errors separately. Use provider refusal markers and the visitor-visible answer together. Record median and p95 first visitor-visible content and turn duration. Keep provider first-content time and token usage separate, and include the denominator for each metric. Inspect regressions and retain representative synthetic examples before recommending an architecture. Fixture responses show pipeline behavior only.
