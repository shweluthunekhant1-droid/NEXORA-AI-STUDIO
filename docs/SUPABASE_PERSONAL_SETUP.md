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

## Important current limitation

This schema and bucket are provisioned, but the current FastAPI application still reads and writes project JSON and media files on its configured filesystem. It does **not** yet read/write these Supabase tables or upload to the bucket. Do not treat Supabase as an active application backup or persistence target until the backend adapter and integration tests are implemented.

## Next integration steps

1. Add pinned Supabase Python client dependency after checking its current supported release.
2. Add server-only environment variables for the project URL and secret key; never use a secret/service-role key in dashboard JavaScript or commit it to Git.
3. Implement a persistence adapter behind the existing project storage interface, preserving local filesystem mode for offline development.
4. Add a Storage adapter that enforces the 50 MiB Free-tier upload cap and stores only private object paths in project metadata.
5. Add integration tests for create/read/update/delete, object upload/download, auth denial, and quota handling.
6. Run Supabase security/performance advisors and a restore/export drill before relying on cloud data.

## Free-tier operating notes

Free storage quota is limited; monitor usage and egress. Free projects may pause after inactivity. Keep independent backups because the Free tier does not provide the same automatic backup guarantees as paid tiers. No paid AI provider, paid hosting, or billing upgrade is enabled by this setup.
