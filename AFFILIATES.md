# OES Affiliate & Referral Hub

Review candidate: /affiliates. Individual entries have permanent
`/affiliates/<slug>` URLs, e.g. /affiliates/aquaperps. No new service or database.
The site uses the same navigation, footer, hosting and OES design.

## Maintain the registry

Edit `affiliate_registry.py`. Add an `Affiliate` entry once, with a unique stable
slug, platform name, category (`trading` or `technology`), an approved description,
and at least one founder-approved public referral code, HTTPS URL or public username.
Optional fields are omitted from the page when not supplied; unpublished links are
never fabricated. Keep provider-specific aliases distinct. Do not replace a live
slug or reuse it for another program: share links and analytics depend on it.
The website and Eyeball read their approved information from the same registry.
The current AquaPerps URL/code are founder supplied; the independent AquaFunded
website channel was already approved in the baseline and is retained unchanged.
No separate public username has been authorized yet. No discount, commission
amount, eligibility, partner claim or other trading benefit is asserted.

Run the focused affiliate tests and website suite before publishing changes.
Affiliate analytics use the existing bounded telemetry transport. See
[PRODUCT_INTELLIGENCE.md](PRODUCT_INTELLIGENCE.md#affiliate-referral-clicks).
A v2-compatible collector is needed to persist the new events; updating a local
collector during a production release is a separate operational step. Do not
deploy this GitHub review candidate or change AWS infrastructure without founder
approval.
