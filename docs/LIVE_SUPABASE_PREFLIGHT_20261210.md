# Live Supabase Account-Mode Preflight — 2026-12-10

This is a read-only audit snapshot of Supabase project `NEXORA-AI-STUDIO` (`mkttlxkvyealrncsyhuh`). No database schema, Auth settings, Storage objects, Render environment variables, or deployments were changed during this audit.

## Observed state

- Supabase project status: `ACTIVE_HEALTHY` (PostgreSQL 17).
- `public.nexora_projects`, `nexora_assets`, `nexora_render_jobs`, and `nexora_settings`: RLS enabled; zero rows in each table.
- The four tables have no client RLS policies. This is intentional for the current server-only secret-key architecture.
- Verified table privileges: `anon` and `authenticated` have no SELECT or INSERT privileges on these four tables; `service_role` has SELECT. The backend must continue to keep its secret key server-side.
- Private bucket `nexora-private`: `public=false`; zero objects; configured 50 MiB object limit and MIME allowlist.
- Auth users: zero.
- `public.nexora_projects.owner_id`: not present.
- Supabase migration history returned no applied migrations.
- The Supabase security advisor reports four informational `RLS Enabled No Policy` findings. They are expected under the current design and must not be “fixed” by adding broad client policies.

## What this means

The current live Supabase project is not yet ready for NEXORA account mode. In particular, the application branch expects an `owner_id` column, but the live database does not have it. Keep Render in its existing shared-token preview mode. Do not set `NEXORA_AUTH_MODE=supabase` or advertise account registration until the owner migration and end-to-end account checks are completed.

The additive owner migration in `supabase/migrations/20261210_add_nexora_project_owner.sql` adds a nullable foreign key to `auth.users(id)` and an index. CI has verified its behavior against ephemeral PostgreSQL, including idempotency and preservation of legacy NULL ownership. This is not equivalent to a live Supabase migration test.

## Safe next sequence

1. Review and explicitly approve applying the additive owner migration to this Supabase project. The current audit found zero Auth users and zero NEXORA rows, but this does not replace approval for a live schema change.
2. Apply the migration and verify `owner_id`, the FK, and the index with read-only SQL.
3. Configure Auth email confirmation and an HTTPS redirect allowlist; test real email delivery.
4. Use two separate test accounts and browser profiles to verify registration, login, refresh, recovery, logout, and cross-account isolation.
5. Only after those checks, review Render environment changes. Do not expose the Supabase secret key in the browser or repository.

## Audit evidence

- Table metadata and row counts: Supabase `list_tables`.
- Grants, RLS flags, and policy counts: read-only PostgreSQL privilege query.
- Bucket privacy and object count: read-only Storage metadata query.
- Auth user count and `owner_id` presence: read-only SQL query.
- CI migration verification: GitHub Actions run `48526853609` (ephemeral PostgreSQL only).

No secrets, user identifiers, or authentication tokens are recorded in this document.
