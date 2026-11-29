# Eyeball public knowledge

The website and Eyeball share effective App Store destinations, price and service-status records. The website also reads explicitly published ChaseInGreen and Lottovate invitation records when the database reader is configured. Eyeball reads the approved registry for public fact selection, product overviews, pricing, service status and applicable destinations. Existing website presentation copy and affiliate attribution stay in their existing files. Public link clicks remain clicks. No additional chat analytics are collected.

## Publication model

- With no reader DSN, the source-controlled approval baseline is `oes-public-knowledge-v1`. The existing Maps notice switch applies in this mode.
- With a reader DSN, only effective rows in `effective_public_knowledge` enter the application. Failure returns no editable facts. Requests never fall back to the seed after a configured store fails.
- Drafts never enter the public view. Publication and withdrawal append an immutable revision with UTC dates and the authenticated owner ID. Expiration of the most recent effective revision does not resurrect a prior revision. A newer withdrawal cancels earlier scheduled publications for that ID. An older scheduled revision never overrides a newer effective decision.
- The dashboard shows the active set fingerprint, publication dates and recent audit entries. Restore makes an editable draft and requires a separate publish action. The current implementation lists the 100 most recent revisions and up to 100 drafts.
- The worker can propose fact IDs only. The application checks the proposed IDs and approved text against the effective registry again before rendering them. Grounded exchanges are excluded from browser prose history and use one-use company topic markers. Configure the dedicated PostgreSQL topic role and DSN to share the same conversation boundary across web workers. A fact already delivered to a visitor cannot be recalled.
- Enter only material intended for public release, including in drafts. The application has no connector to internal operations, Scout, private analytics or development records. Treat publication as approving the specific text, dates, links and translations. The registry does not translate automatically.
- For community invitations use `chaseingreen_community_invite` or `lottovate_community_invite` with the matching product, one approved Discord invite URL and a verified UTC expiration. General product-community questions link to the website product pages.

## Configuration and migration

See [the production activation checklist](EYEBALL_ACTIVATION_CHECKLIST.md) for configuration, the edge rule, owner MFA, and backup/restore.

Keep the dashboard disabled unless explicitly authorized. Separate the migration identity, authenticated owner writer role and public reader role. Use a dedicated PostgreSQL database or dedicated schema in an approved database. Configure a separate topic role for multi-worker deployments and set the required-database flag in production. Both `OES_KNOWLEDGE_DATABASE` and `OES_KNOWLEDGE_SCHEMA` must identify that target. Do not use the old analytics schema or analytics credentials.

1. Create the dedicated schema with a migration role as its owner. Configure `OES_KNOWLEDGE_MIGRATION_DSN` only in the migration shell and run `python -m migrate_owner_knowledge`. It verifies the selected database and schema, serializes migration runners and never replaces an existing approval or withdrawal.
2. Grant reader schema USAGE and SELECT on `effective_public_knowledge` only. The reader must have no inherited private table access or ability to assume the writer/migration roles. Restrict database CONNECT and schema CREATE as appropriate. The application refuses to read with a role that can select private tables.
3. Grant writer schema USAGE, SELECT on the dashboard tables/view, INSERT on `knowledge_revisions`, and INSERT/UPDATE/DELETE on `knowledge_drafts` and the three restored `analytics_owner_*` authentication tables. Grant USAGE on the identity sequences. The writer does not need DDL or revision UPDATE/DELETE privileges.
4. Configure `OES_KNOWLEDGE_PUBLIC_DSN` for the reader. Use an approved secure database connection. The server renders current knowledge on each request without a long-lived cache. Check connection limits and protect the owner route at the edge before live activation.
5. The owner dashboard at `/owner/knowledge/` adds these settings: `OES_OWNER_KNOWLEDGE_ENABLED=true`, `OES_KNOWLEDGE_OWNER_DSN`, `OES_OWNER_USERNAME`, `OES_OWNER_PASSWORD_HASH`, `OES_OWNER_TOTP_SECRET`, `OES_OWNER_SESSION_SECRET` and `OES_OWNER_CANONICAL_HOST`. Use the restored `owner_analytics.auth.password_hash` with an approved out-of-band credential procedure. Never log secrets or pass them on a command line. Verify HTTPS as seen by WSGI and strict cookie behavior behind the trusted production proxy. Keep `OES_OWNER_COOKIE_SECURE=true`.
6. Leave analytics activation variables disabled. The restored tables are owner authentication state, owner session digests and login-rate-limit state only. For rollback, disable owner routes first. Do not remove a configured reader as a rollback if it would revive withdrawn seed text. Preserve revision data and prefer restoring an approved revision via draft and publication.

## Validation

Run `python -m unittest discover -s tests`. To run the PostgreSQL tests, set `OES_TEST_KNOWLEDGE_PORT` to a freshly started **disposable loopback cluster** that has a test-only `oes_test_admin` account authorized to create and drop temporary roles and databases. The tests create unique database and role names, test native PostgreSQL behavior, and remove them afterward. Do not point the tests at an existing shared cluster.

Production activation still requires an isolated target, role verification, HTTPS and edge-rate-limit acceptance, backups and an owner MFA recovery procedure. The local onboarding screenshots remain outside the production build pending separate publication clearance.
