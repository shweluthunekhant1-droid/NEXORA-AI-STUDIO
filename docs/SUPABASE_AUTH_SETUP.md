# Enabling NEXORA Supabase Account Mode (Preview Only)

This document describes the required configuration for a controlled account-mode preview. The nullable `owner_id` migration has been applied and verified on the connected Supabase project; production rollout is still blocked on secrets, email delivery, and live account-isolation QA.

## Required Supabase settings

1. Enable Supabase Auth email/password sign-in.
2. Keep email confirmation enabled for public account creation.
3. Configure the allowed site URL and password-recovery redirect URL to the exact HTTPS Studio origin.
4. Configure SMTP/email delivery and test verification and recovery messages.
5. Keep the NEXORA database tables private. Do not create broad `anon` or `authenticated` RLS policies. The backend uses a server-only Supabase secret key and always applies an owner filter in account mode.

## Environment variables

Set only in the Render service's secret environment settings:

- `NEXORA_AUTH_MODE=supabase`
- `NEXORA_STORAGE_BACKEND=supabase`
- `SUPABASE_URL=https://<project-ref>.supabase.co`
- `SUPABASE_PUBLISHABLE_KEY=<publishable-or-legacy-anon-key>`
- `SUPABASE_SECRET_KEY=<server-only-secret-key>`
- `NEXORA_COOKIE_SECURE=true`
- `NEXORA_AUTH_REDIRECT_URL=https://<your-studio-domain>/studio`
- `NEXORA_ADMIN_USER_IDS=<comma-separated Supabase Auth UUIDs for trusted operators only>`

The admin user list is an explicit allowlist. In Supabase account mode, admin storage smoke and cloud backup/restore routes fail closed for ordinary accounts when the allowlist is empty.

Never place these values in Git, frontend code, issue comments, or chat. Never use the Supabase secret key as the publishable key. The account mode intentionally fails closed if Supabase project storage is not selected.

## Database migration

The migration `supabase/migrations/20261210_add_nexora_project_owner.sql` adds a nullable `owner_id` foreign key to `auth.users(id)` and an index; it does not assign legacy records to anyone. CI verifies the migration against ephemeral PostgreSQL, including idempotency and preservation of legacy NULL rows. This does not replace a live Supabase validation.

A read-only live audit is recorded in [LIVE_SUPABASE_PREFLIGHT_20261210.md](LIVE_SUPABASE_PREFLIGHT_20261210.md). The initial audit found zero Auth users and zero NEXORA rows, and no applied migration history. The additive owner migration was subsequently applied and verified; all four NEXORA tables remain empty. RLS was enabled on all four application tables, with no client policies and no SELECT/INSERT grants for `anon` or `authenticated`; the private media bucket was non-public and empty.

Do not enable account mode yet. Configure the required Render secrets and Supabase Auth email settings, then complete two-account registration, login, refresh, recovery, logout, and cross-account isolation tests before switching the live service to account mode. A NULL owner row is not visible to account users.

## Verification checklist

- Configure `NEXORA_AUTH_REDIRECT_URL` to the exact HTTPS Studio URL and add it to Supabase Auth redirect allowlist.
- Set `NEXORA_ADMIN_USER_IDS` only for trusted operator UUIDs; leave it empty to disable account-mode admin operations.
- Create two separate verified test accounts.
- Sign in to each account on separate browser profiles.
- Confirm each account sees only its own projects.
- Confirm cross-account project IDs cannot read or mutate scenes, scripts, workflow, assets, generated media, audio exports, or video renders.
- Confirm logout clears both cookies.
- Confirm expired access tokens refresh with the rotated refresh token.
- Confirm recovery email delivery and the full password reset completion flow.
- Inspect logs for accidental credentials, email addresses, tokens, or request bodies.
- Run the full CI suite and a manual Android browser acceptance test.

## Known limitations before production

- Password recovery now includes a recovery-link completion screen and server-side password update. It still requires a configured HTTPS redirect URL, Supabase Auth redirect allowlisting, real SMTP delivery, and live end-to-end verification.
- Distributed rate limiting, account deletion/export, email-change flow, support contact, privacy/retention disclosures, and incident response remain release requirements.
- The nullable owner migration has been applied and verified. Render now has the Supabase URL, publishable key, and canonical recovery redirect configured, but no server-only secret key has been added and no account-mode switch has been enabled. No provider key or paid generation has been enabled.
