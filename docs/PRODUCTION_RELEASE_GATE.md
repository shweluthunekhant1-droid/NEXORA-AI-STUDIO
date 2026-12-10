# NEXORA Official Production Release Gate

**Audit date:** 2026-12-10 (refreshed after deploy 7f40789)  
**Current service:** Render preview at https://nexora-ai-studio.onrender.com  
**Deployed branch:** `feature/scene-image-upload`  
**Release status:** NOT APPROVED FOR OFFICIAL PRODUCTION

## Evidence recorded

- Latest deployed commit: `7f407898df9e36cbdac4d66227451e972c3283d1` (release-gate documentation update).
- Provider integration commit: `30b677897968fa85ecc70c0b102f3d1118c88a92`.
- GitHub Actions Python CI for that commit: completed successfully.
- Latest Render deploy: `dep-dcd7bu0jo6nc739b6fn0`, commit `7f407898df9e36cbdac4d66227451e972c3283d1`, status `live`.
- Render service: `NEXORA-AI-STUDIO` (`srv-dcd4nrqvcj2c73bhl0f0`), plan `free`; this remains a preview deployment.
- Hosted service logs show successful `/health` responses after deployment.
- Supabase schema audit found four NEXORA tables; all have RLS enabled and no client policies. This is intentional while access remains server-only through the secret key.
- Supabase security/performance/health checks completed. The only reported item was an informational RLS-enabled-without-policy lint notice on those four tables.
- Prior authenticated storage smoke test reported successful materialization and cleanup.
- At the last data audit, all four NEXORA tables had zero rows. The previously downloaded encrypted backup was 248 bytes and therefore does not demonstrate recovery of real project media.

## Release blockers

| Area | Current state | Required evidence |
|---|---|---|
| Hosting | Render Free preview | Approved production hosting, durable storage, capacity, domain and uptime plan |
| AI providers | fal adapter integrated; no `FAL_KEY`; paid switches off | Account-owner-approved provider setup and successful deliberate test for each advertised capability |
| Backup | Manual encrypted export exists | Scheduled off-platform backup plus successful isolated restore drill |
| Identity | One shared owner token | Per-user accounts, project ownership and authorization tests |
| Rate limiting | In-process limits | Shared/distributed edge limits and concurrency controls |
| Privacy | Technical safeguards only | Published privacy notice, terms, retention/deletion policy, subprocessors and incident contact |
| Android acceptance | Not independently verified on the user's device | Recorded end-to-end acceptance evidence |
| Operations | Preview deployment only | Secret rotation, monitoring, alerting, rollback and support ownership |

## Security notes

- Keep Supabase secret keys and provider keys server-side only.
- Do not create broad RLS policies to silence the informational linter finding. Implement ownership and authorization first.
- Never restore a backup into a database containing live user data during a drill.
- Do not enable paid provider calls by default or use provider credentials without explicit account-owner approval.
- Render Free local files are not durable storage.

## Sign-off

Each blocker needs a dated test result, owner, and reviewer. Official production release remains blocked until all rows are complete and reviewed. A green CI run, successful deployment, or HTTP 200 health response is not sufficient evidence by itself.
