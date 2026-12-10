# NEXORA Official Production Release Gate

**Audit date:** 2026-12-10 (latest preview deployment verification)  
**Current service:** Render preview at https://nexora-ai-studio.onrender.com  
**Deployed branch:** `feature/scene-image-upload`  
**Release status:** NOT APPROVED FOR OFFICIAL PRODUCTION

## Latest verified evidence

- Latest deployed commit: `7a915249e875b8baa9fdd804c3ffc7ec1eb45c77` (align preview CI health probe with the current Render service).
- Latest Render deploy: `dep-dcd8j6r0i94c73b6qt80`, commit `7a915249e875b8baa9fdd804c3ffc7ec1eb45c77`, status `live`.
- Render logs confirm application startup, `HEAD /` → HTTP 200, `GET /` → HTTP 200, `GET /health` → HTTP 200, and the platform message `Your service is live`.
- GitHub Actions `NEXORA Python CI` run #183 (`48533385967`) completed successfully, including compile, full unit tests, PostgreSQL owner migration test, and the deployed preview health/HEAD probe.
- GitHub Actions `NEXORA checks` run #349 (`48533385944`) completed successfully; workflow tests and Docker image build passed.
- CI now probes the current Render URL, `https://nexora-ai-studio.onrender.com`, rather than the stale preview URL.
- The Termux hosted acceptance runner and Android acceptance guide now use the current preview URL. The runner prompts locally for credentials and does not print or upload them.
- Render service: `NEXORA-AI-STUDIO` (`srv-dcd4nrqvcj2c73bhl0f0`), plan `free`, deployed from `feature/scene-image-upload` rather than `main`; this remains a preview deployment.
- PR #1 remains open and draft. The feature branch has not been merged into `main`.
- Supabase schema audit found four NEXORA tables; all have RLS enabled and no client policies. The nullable `nexora_projects.owner_id` FK and owner/update index are applied and verified. Render account mode remains disabled.
- Supabase security/performance/health checks completed. The only reported item was an informational RLS-enabled-without-policy lint notice on those four tables.
- Prior authenticated storage smoke test reported successful materialization and cleanup.
- At the last data audit, all four NEXORA tables had zero rows. The previously downloaded encrypted backup was 248 bytes and therefore does not demonstrate recovery of real project media.

## Release blockers

| Area | Current state | Required evidence |
|---|---|---|
| Hosting | Render Free preview; current deploy is live | Approved production hosting, durable storage, capacity, domain and uptime plan |
| AI providers | fal adapter integrated; no `FAL_KEY`; paid switches off | Add approved provider credentials and complete deliberate real-generation tests for each advertised capability |
| Storage / Backup | Supabase private bucket exists; Render still uses ephemeral filesystem because server secret is not configured | Enable Supabase metadata/media storage; verify upload/download, schedule off-platform backup and pass isolated restore drill |
| Identity | Supabase Auth and owner-scoped code deployed in preview; shared-token mode remains active | Configure server-only secret and SMTP/Auth settings; complete two-account live isolation, recovery, refresh and logout tests |
| Rate limiting | In-process limits | Shared/distributed edge limits and concurrency controls |
| Privacy | Technical safeguards only | Published privacy notice, terms, retention/deletion policy, subprocessors and incident contact |
| Android acceptance | Not independently verified on the user's device | Recorded end-to-end acceptance evidence |
| Operations | Preview deployment only | Secret rotation, monitoring, alerting, rollback and support ownership |

## Security notes

- Keep Supabase secret keys and provider keys server-side only.
- Do not create broad RLS policies to silence the informational linter finding. Implement ownership and authorization first.
- Never restore a backup into a database containing live user data during a drill.
- Do not enable paid provider calls by default or use provider credentials without explicit account-owner approval.
- Render Free local files are not durable storage. `SUPABASE_URL`, the publishable key, and the canonical recovery redirect are staged in Render; `SUPABASE_SECRET_KEY` is not configured, so the application intentionally remains on filesystem storage.
- The latest Render environment-variable audit confirmed that `SUPABASE_SECRET_KEY`, `FAL_KEY`, and SMTP credentials are not present. Secret values were not retrieved or exposed.
- The successful deployment and CI runs verify the preview build and automated tests only. They do not prove live Supabase mode, provider generation, Android UI acceptance, durable storage, or production readiness.
- The hosted Termux acceptance script deliberately refuses to run write tests unless the health endpoint reports connected Supabase database and private media bucket. It downloads an encrypted backup only after those checks and does not perform a production restore.

## Sign-off

Each blocker needs a dated test result, owner, and reviewer. Official production release remains blocked until all rows are complete and reviewed. A green CI run, successful deployment, or HTTP 200 health response is not sufficient evidence by itself.
