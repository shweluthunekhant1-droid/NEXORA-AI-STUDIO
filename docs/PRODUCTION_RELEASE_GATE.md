# NEXORA Official Production Release Gate

**Audit date:** 2026-12-10 (refreshed after live docs deploy `ae58c2b`)  
**Current service:** Render preview at https://nexora-ai-studio.onrender.com  
**Deployed branch:** `feature/scene-image-upload`  
**Release status:** NOT APPROVED FOR OFFICIAL PRODUCTION

## Evidence recorded

- Latest deployed commit: `ae58c2b5514efbbaa39ec096e7633896fba6db20` (release-gate documentation refresh; includes the previously deployed Supabase Auth and owner-scoped project code).
- Provider integration commit: `30b677897968fa85ecc70c0b102f3d1118c88a92`.
- GitHub Actions `NEXORA checks` run #335 and `NEXORA Python CI` run #169 both completed successfully on commit `ae58c2b5514efbbaa39ec096e7633896fba6db20`. Run #335 passed workflow tests and Docker image build. Run #169 passed compile, unit tests, ephemeral PostgreSQL owner-migration tests, and its configured Supabase connectivity check.
- Latest Render deploy: `dep-dcd8bpgjo6nc739ckdog`, commit `ae58c2b5514efbbaa39ec096e7633896fba6db20`, status `live`.
- Render service: `NEXORA-AI-STUDIO` (`srv-dcd4nrqvcj2c73bhl0f0`), plan `free`, deployed from `feature/scene-image-upload` rather than `main`; this remains a preview deployment.
- The Render deploy record confirms the latest deployment reached `live`. Earlier hosted service logs confirm the app started successfully and returned `GET /` with HTTP 200. Render's internal `HEAD /` probe returned 405 because no health-check path is configured; the service still reached `live`. The Python CI Supabase connectivity step passed against its configured preview hostname, which is separate from the primary service URL; do not treat that as proof that the primary service's `/health` route or its live account/storage mode is enabled.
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

## Sign-off

Each blocker needs a dated test result, owner, and reviewer. Official production release remains blocked until all rows are complete and reviewed. A green CI run, successful deployment, or HTTP 200 health response is not sufficient evidence by itself.
