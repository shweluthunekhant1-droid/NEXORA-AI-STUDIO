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

## Dashboard access troubleshooting

The configured project is `NEXORA-AI-STUDIO` (`mkttlxkvyealrncsyhuh`) and its owning Supabase organization is `viewplomwykxawjoytfm` (display name: `zionn9150-jpg's Org`). If the Supabase dashboard says "You don't have access to this project", first verify that the browser is signed into the Supabase account that is a member of that organization. A different GitHub display name or a connected GitHub integration does not by itself grant Supabase project membership. Open the project from the owning organization or ask an existing organization owner to invite the correct Supabase account. Do not create a replacement project or expose a secret key to resolve an account mismatch.

## Project metadata adapter

The FastAPI backend now has an opt-in Supabase PostgREST adapter for project JSON:
- Set `NEXORA_STORAGE_BACKEND=supabase`, `SUPABASE_URL`, server-only `SUPABASE_SECRET_KEY`, and (optionally) `SUPABASE_STORAGE_BUCKET=nexora-private`.
- Create, list, read and update project records through `public.nexora_projects`.
- The secret key is used only in server-side Python requests; it is never sent to dashboard JavaScript.
- Cloud mode fails closed on missing credentials or REST errors instead of silently pretending that local-only writes succeeded.
- The filesystem remains the default when `NEXORA_STORAGE_BACKEND=filesystem`.

Before enabling cloud mode, confirm that `nexora_projects` is exposed to the Data REST API and that the `service_role` has the required table grants. Supabase changed Data API exposure defaults in 2026; do not assume a table is automatically exposed. Keep RLS enabled and do not grant `anon` or `authenticated` access.

## Live connection smoke test

A cleanup-safe live test is available at `scripts/supabase_smoke.py`. From the repository root, run it only after configuring the server-side environment variables in the host environment (never paste the secret into chat or commit it):

```sh
NEXORA_STORAGE_BACKEND=supabase python -m scripts.supabase_smoke
```

It verifies project create/read/update/list and private Storage upload/download using a unique temporary test record/object, then attempts to delete both. A cleanup warning means the named test resource may remain and must be removed from the Supabase dashboard or by an administrator. The script never prints the secret key or raw API response bodies. Run it against the personal project before switching the live app from filesystem to Supabase mode.

## Important remaining limitation

Project metadata/JSON and uploaded image/video/audio assets now have opt-in Supabase adapters. Uploads go to the private bucket under a per-project object prefix; project reads materialize missing media into the local renderer workspace. Rendered exports remain on the configured local filesystem. This is not yet a full cloud backup or multi-device export sync. Do not deploy Supabase mode until server secrets, Data API exposure, and the live create/read/update/list plus private media upload/download smoke tests have passed.

## Next integration steps

1. Configure server-only environment variables and verify live Data API table exposure.
2. Run `scripts/supabase_smoke.py` and require every PASS plus both cleanup confirmations.
3. Run a live private Storage upload/download smoke test for real image, video and audio files, enforcing the 50 MiB object ceiling.
4. Add cloud deletion/cleanup and synchronize rendered exports if multi-device export access is required.
5. Add live integration tests for object upload/download, auth denial, quota handling and cleanup.
6. Run Supabase security/performance advisors and a restore/export drill before relying on cloud data.

## Free-tier operating notes

Free storage quota is limited; monitor usage and egress. Free projects may pause after inactivity. Keep independent backups because the Free tier does not provide the same automatic backup guarantees as paid tiers. No paid AI provider, paid hosting, or billing upgrade is enabled by this setup.
