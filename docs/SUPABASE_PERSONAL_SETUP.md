# NEXORA personal Supabase workspace

The personal Supabase project is provisioned in the Singapore region on the quoted $0/month Free project tier.

## Provisioned resources

- PostgreSQL schema: `nexora_projects`, `nexora_assets`, `nexora_render_jobs`, `nexora_settings`.
- All four tables have Row Level Security enabled.
- Table privileges are revoked from `PUBLIC`, `anon`, and `authenticated`; only the trusted `service_role` has table CRUD grants.
- Private Storage bucket: `nexora-private`.
- Bucket object visibility: private.
- Bucket maximum object size: 50 MiB (the Free-tier per-file ceiling).
- No public Storage policies are created. The trusted backend must use a server-side secret key.

## Project metadata adapter

The FastAPI backend now has an opt-in Supabase PostgREST adapter for project JSON:
- Set `NEXORA_STORAGE_BACKEND=supabase`, `SUPABASE_URL`, and server-only `SUPABASE_SECRET_KEY`.
- Create, list, read and update project records through `public.nexora_projects`.
- The secret key is used only in server-side Python requests; it is never sent to dashboard JavaScript.
- Cloud mode fails closed on missing credentials or REST errors instead of silently pretending that local-only writes succeeded.
- The filesystem remains the default when `NEXORA_STORAGE_BACKEND=filesystem`.

Before enabling cloud mode, confirm that `nexora_projects` is exposed to the Data REST API and that the `service_role` has the required table grants. Supabase changed Data API exposure defaults in 2026; do not assume a table is automatically exposed. Keep RLS enabled and do not grant `anon` or `authenticated` access.

## Important remaining limitation

Only project metadata/JSON is synchronized to Supabase in this increment. Uploaded images, videos, audio, and rendered exports still use the configured local filesystem; the private Storage bucket is provisioned but not yet connected to upload/download routes. This is not yet a full cloud backup or multi-device media sync. Do not deploy Supabase mode until server secrets and Data API exposure have been configured and the live create/read/update/list smoke test has passed.

## Next integration steps

1. Configure server-only environment variables and verify live Data API table exposure.
2. Run a live project create/read/update/list smoke test against the personal Supabase project.
3. Implement private Storage upload/download for image/video/audio, enforcing the 50 MiB object ceiling.
4. Store private object paths in project metadata and support render-time media materialization.
5. Add integration tests for object upload/download, auth denial, quota handling and cleanup.
6. Run Supabase security/performance advisors and a restore/export drill before relying on cloud data.

## Free-tier operating notes

Free storage quota is limited; monitor usage and egress. Free projects may pause after inactivity. Keep independent backups because the Free tier does not provide the same automatic backup guarantees as paid tiers. No paid AI provider, paid hosting, or billing upgrade is enabled by this setup.
