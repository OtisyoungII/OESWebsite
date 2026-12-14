# Eyeball commercial intent and authority

Assignment 027 starts from `3d8653eb234c8d09762874886852fa95ca111c82`. The permanent Assignment 026 fixture preserves all 15 synthetic live turns, including visible responses, recorded drafts and route evidence. The Assignment 022 fixture preserves the five exact visible responses ending in `Progress measure — null`. The older runner did not capture the raw drafts for those five turns. The renderer regression recreates the visible defect using a string-valued optional slot and verifies that the rest of each historical response renders verbatim.

| Assignment 026 observation | Offline correction |
| --- | --- |
| FAIL · Shared calendar question received an existing-product disclaimer | Carry both proposed surfaces on the project and offer conditional design advice |
| FAIL · Free hosting question received an unsupported denial | Handle hosting terms with a server-authored unconfirmed status and a useful next step |
| PARTIAL · Website consultation answer introduced catalog sizes and colors | Remove the unrelated catalog example and use the visitor's requirements |
| PARTIAL · Double-booking answer assumed checking availability before confirmation was enough | Require atomic reservation and confirm only the winning request |
| PARTIAL · Class app answer omitted Friday and the proposed $20 charge | Keep the visitor's timing and customer charge in the scoping prompt as proposed requirements |
| PARTIAL · Cancellation answer assumed a refund | Release the slot and apply the stated cancellation policy if payment was collected |

## Reusable interfaces

- `classify_project(message, history, locale) -> ProjectDecision` returns scoped design advice, unconfirmed terms, or normal routing. A `ProjectContext` contains normalized service surfaces and the qualifying user-authored turns. It reconstructs context from up to five user turns within the existing ten-message, 12,000-character history contract. An unrelated user turn clears the active project. Relevant scope additions can extend the surfaces. Assistant prose is excluded.
- `render_unconfirmed_term(Term)` owns customer-specific pricing, hosting, delivery, and contractual inclusion responses for recognized project questions. The approved service catalog remains the source for established OES capabilities. Visitor premises and prior replies have no authority to confirm a commercial term. A future authorized quotation or contract source would require its own explicit authorization and verification.
- For scoped design advice, ChatService supplies bounded visitor requirements and validates the buffered draft before emission. It uses the existing single correction limit and safe fallback. Booking concurrency and cancellation safeguards are server-authored workflow advice. Ordinary conversation, approved products and external lookup continue through their existing paths.

Typed outcomes centralize decision precedence and make the topic lifetime testable. English and selected Spanish commercial requests have bounded signals that can miss paraphrases or requests outside the history window. Spanish capability replies use translated approved descriptions. Recognized Spanish scoping replies use server-authored conditional guidance because the English generated-draft authority validator does not establish Spanish coverage. The replay verifies routing and enforcement with a synthetic provider. The usefulness and naturalness of new generated drafts remain live qualification gates.

## AWS access alternative

If AWS evaluation resumes under a separate authorization, use the AWS-managed Session Manager document `AWS-StartPortForwardingSession` to forward only the managed evaluation node's loopback Ollama port to the evaluator's local port 11435. Keep inbound SSH and Ollama ports closed. Require an online SSM managed node, a supported SSM Agent, service endpoint connectivity, the local Session Manager plugin, and IAM restricted to the isolated test target and approved document. Session metadata can be audited, while port-forwarded payloads are outside Session Manager transcript logging. Keep synthetic transcripts and timings in the evaluator's artifacts. See the [AWS Session Manager procedure](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html). This documents an AWS-supported path. Account entitlement and target readiness have not been validated, and the pilot remains suspended.
