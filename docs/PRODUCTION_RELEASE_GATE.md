# NEXORA Official Production Release Gate

**Audit date:** 2026-12-10 (refreshed after account-preview deploy 2fb6d2b)  
**Current service:** Render preview at https://nexora-ai-studio.onrender.com  
**Deployed branch:** `feature/scene-image-upload`  
**Release status:** NOT APPROVED FOR OFFICIAL PRODUCTION

## Evidence recorded

- Latest deployed commit: `2fb6d2b0d9fd4f051bcaf0090c901c2a4a1dd406` (Supabase Auth and owner-scoped project preview).
- Provider integration commit: `30b677897968fa85ecc70c0b102f3d1118c88a92`.
- GitHub Actions Python CI for the Auth branch passed, including unit tests, ephemeral PostgreSQL owner migration, and connected Supabase connectivity verification.
- Latest Render deploy: `dep-dcd89fvlk1mc73d97jh0`, commit `2fb6d2b0d9fd4f051bcaf0090c901c2a4a1dd406`, status `live`.
- Render service: `NEXORA-AI-STUDIO` (`srv-dcd4nrqvcj2c73bhl0f0`), plan `free`; this remains a preview deployment.
- Hosted service logs confirm the app started successfully and returned `GET /` with HTTP 200 after deployment; direct `/health` HTTP verification remains pending.
- Supabase schema audit found four NEXORA tables; all have RLS enabled and no client policies. The nullable `nexora_projects.owner_id` FK and owner/update index are now applied and verified. Render account mode remains disabled.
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

## Sign-off

Each blocker needs a dated test result, owner, and reviewer. Official production release remains blocked until all rows are complete and reviewed. A green CI run, successful deployment, or HTTP 200 health response is not sufficient evidence by itself.
