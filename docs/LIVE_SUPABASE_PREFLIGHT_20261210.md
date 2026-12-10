# Live Supabase Account-Mode Preflight — 2026-12-10

This document records the read-only preflight and the subsequent approved additive owner-column migration on Supabase project `NEXORA-AI-STUDIO` (`mkttlxkvyealrncsyhuh`). The migration added only a nullable ownership column, foreign key, index, and column comment; it did not modify or delete project rows.

## Observed state

- Supabase project status: `ACTIVE_HEALTHY` (PostgreSQL 17).
- `public.nexora_projects`, `nexora_assets`, `nexora_render_jobs`, and `nexora_settings`: RLS enabled; zero rows in each table.
- The four tables have no client RLS policies. This is intentional for the current server-only secret-key architecture.
- Verified table privileges: `anon` and `authenticated` have no SELECT or INSERT privileges on these four tables; `service_role` has SELECT. The backend must continue to keep its secret key server-side.
- Private bucket `nexora-private`: `public=false`; zero objects; configured 50 MiB object limit and MIME allowlist.
- Auth users: zero.
- `public.nexora_projects.owner_id`: present as nullable UUID, with FK to `auth.users(id)` and owner/update index.
- Applied migration: `20261210105055 add_nexora_project_owner`.
- Post-migration verification confirmed the column, foreign key, and index; all four NEXORA application tables still contain zero rows.
- The Supabase security advisor reports four informational `RLS Enabled No Policy` findings. They are expected under the current design and must not be “fixed” by adding broad client policies.

## What this means

The live Supabase project now has the additive `owner_id` schema required by the account-mode branch. It is still not ready for account mode: Render remains in shared-token preview mode, Supabase server-secret configuration and Auth email settings are not verified, and two-account end-to-end tests remain outstanding. Do not set `NEXORA_AUTH_MODE=supabase` or advertise account registration until those checks pass.

The additive owner migration in `supabase/migrations/20261210_add_nexora_project_owner.sql` adds a nullable foreign key to `auth.users(id)` and an index. CI has verified its behavior against ephemeral PostgreSQL, including idempotency and preservation of legacy NULL ownership. This is not equivalent to a live Supabase migration test.

## Safe next sequence

1. Configure Supabase Auth email confirmation, SMTP delivery, and an HTTPS redirect allowlist; test real email delivery.
2. Configure Render with the Supabase URL, publishable key, and server-only secret key without exposing secrets in Git or browser code.
3. Use two separate test accounts and browser profiles to verify registration, login, refresh, recovery, logout, and cross-account isolation.
4. Only after those checks, enable `NEXORA_AUTH_MODE=supabase` and `NEXORA_STORAGE_BACKEND=supabase` in a controlled deployment.
5. Verify persistent project metadata and private media upload/download, then complete Android browser acceptance.

## Audit evidence

- Table metadata and row counts: Supabase `list_tables`.
- Grants, RLS flags, and policy counts: read-only PostgreSQL privilege query.
- Bucket privacy and object count: read-only Storage metadata query.
- Auth user count and `owner_id` presence: read-only SQL query.
- CI migration verification: GitHub Actions run `48526853609` (ephemeral PostgreSQL only).

No secrets, user identifiers, or authentication tokens are recorded in this document. The owner migration was applied after the initial read-only audit and verified through Supabase schema metadata and migration history.
