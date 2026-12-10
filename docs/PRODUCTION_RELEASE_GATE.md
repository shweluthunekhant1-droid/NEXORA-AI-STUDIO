# NEXORA Official Production Release Gate

**Audit date:** 2026-12-10 (latest preview deployment verification)  
**Current service:** Render preview at https://nexora-ai-studio.onrender.com  
**Deployed branch:** `feature/scene-image-upload`  
**Release status:** NOT APPROVED FOR OFFICIAL PRODUCTION

## Latest verified evidence

- Latest deployed commit: `a72eebeccfe5e9947006ab8d0fe554008379713f` (Studio dashboard, render UX, and UI contract check updates).
- Latest Render deploy: `dep-dcda9s0k8p4c739u8q30`, commit `a72eebeccfe5e9947006ab8d0fe554008379713f`, status `live`.
- Render logs confirm application startup, `HEAD /` → HTTP 200, `GET /` → HTTP 200, and the platform message `Your service is live`. The latest UI deployment is live; `/health` and authenticated storage round-trip still need a fresh post-deploy check.
- GitHub Actions `NEXORA Python CI` run #197 (`48553477777`) completed successfully: compile, Studio UI contract/JavaScript syntax checks, full unit tests, and PostgreSQL owner migration test passed. The preview health step was skipped for this run.
- GitHub Actions `NEXORA checks` runs #362/#363 were still in progress at the time of this audit; workflow tests had passed and the Docker image build was pending.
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
| AI providers | fal queue adapter covers image/video/voice/music; registry advertises only fal; no `FAL_KEY`; both switches remain off; branch CI #255 passed | Only after adult account-owner review configure server-side credentials and complete separate deliberate tests for each capability |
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
- Render Free local files are not durable storage. Render's environment-variable name list now includes `SUPABASE_SECRET_KEY`, but its value was not inspected and its validity or active backend mode is not verified. Do not assume cloud persistence until `/health` reports Supabase connected and the authenticated project/media write-read-cleanup smoke test passes.
- The latest Render environment-variable name audit found `SUPABASE_SECRET_KEY` present, while `FAL_KEY` and SMTP credential names were absent. No secret values were retrieved. A previously exposed Supabase secret must be rotated before production; presence of the variable name does not prove that the value is valid or safe.
- The successful deployment and CI runs verify the preview build and automated tests only. They do not prove live Supabase mode, provider generation, Android UI acceptance, durable storage, or production readiness.
- The hosted Termux acceptance script deliberately refuses to run write tests unless the health endpoint reports connected Supabase database and private media bucket. It downloads an encrypted backup only after those checks and does not perform a production restore.

## Unified Studio UI completion update — 2026-12-10

The preview UI now includes a Studio Overview with project/scene counts and storage/provider indicators, project search, section navigation, the existing scene editor and media upload controls, clearer FFmpeg render status, and a direct MP4 download link with output metadata. Provider submission now checks server readiness before sending a request; the server-side paid-generation switches remain the final enforcement point, and per-request confirmation is still required.

A CI guard, `scripts/check_studio_ui.py`, checks the required UI/API wiring and parses inline JavaScript with Node.js when available. The latest successful Python CI run (#197) passed this check and the full Python test suite.

These changes improve the preview workflow but do not complete physical Android acceptance, live Supabase storage verification, provider generation validation, or production operations sign-off. Keep this service classified as a private preview.

## Sign-off

Each blocker needs a dated test result, owner, and reviewer. Official production release remains blocked until all rows are complete and reviewed. A green CI run, successful deployment, or HTTP 200 health response is not sufficient evidence by itself.


## Provider readiness integration correction — 2026-12-10

Branch: `feature/provider-integration-readiness-fix` (not deployed and not merged).

- Provider discovery now lists only fal for Image, Video, Voice, and Music because the server generation routes submit through the fal queue adapter. OpenAI is no longer shown as a selectable adapter until a separate OpenAI generation implementation exists.
- `.env.example` explicitly keeps both external-provider and paid-generation switches false and uses fal as the example Voice provider.
- Studio readiness now reads the top-level `external_generation_enabled` field returned by `GET /providers`. The generation API repeats the provider readiness check after project lookup, preserving project ownership/404 behavior.
- Queue submit and poll responses reject unknown lifecycle states. A fal `COMPLETED` response carrying an error is retained as a failed job and does not trigger an unnecessary result fetch.
- GitHub Actions NEXORA Python CI run #255 passed on commit `94d33e5e1519bc0e2f77eba126cb640c251e6478`: 120 unit tests passed, 4 environment-dependent tests were skipped, Studio UI contract/JavaScript checks passed, and the PostgreSQL owner migration check passed.
- Mocked tests cover successful fal queue submit parsing, invalid queue states, completed-job errors, provider-selection rejection, the Studio readiness property, cloud MP4/audio export persistence and cache-loss recovery, the 50 MiB storage limit, and export inclusion in encrypted backup/restore. These tests do not call fal or prove that provider credentials work.
- Live generation remains unverified because the preview has no configured `FAL_KEY`. Do not enable paid generation or deploy this branch as production based on code tests alone.


## Durable export follow-up — 2026-12-10

Branch: `feature/provider-integration-readiness-fix` (not deployed).

- MP4 and audio export files are now uploaded to the private Supabase bucket when `NEXORA_STORAGE_BACKEND=supabase` is actually active. Project metadata records a validated private-object reference; download routes can restore the file into the ephemeral Render cache after a restart.
- Replacing an export writes a new uniquely named object and updates project metadata before attempting to delete the previous object.
- Export files are limited to the current private Storage adapter's 50 MiB per-object cap. Larger exports are rejected with HTTP 413 rather than silently relying on ephemeral Render disk.
- Encrypted cloud backups now include generated MP4/M4A export objects as well as project-referenced image/video/audio assets. Restore validates the export references and restores those objects without overwriting existing project IDs.
- Mocked tests cover export persistence, cache-loss recovery, size-limit rejection, invalid references, and export inclusion in encrypted backup/restore. These are not live Supabase tests.
- GitHub Actions NEXORA Python CI run #255 passed on commit `94d33e5e1519bc0e2f77eba126cb640c251e6478`: 120 tests passed, 4 environment-dependent tests skipped, Studio UI contract/JavaScript checks passed, and PostgreSQL owner migration passed. The Render preview still deploys `feature/scene-image-upload`; this follow-up has not been deployed.
