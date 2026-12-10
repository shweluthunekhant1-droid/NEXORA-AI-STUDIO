# Enabling NEXORA Supabase Account Mode (Preview Only)

This document describes the required configuration for a future isolated preview. It does not authorize production rollout.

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

Never place these values in Git, frontend code, issue comments, or chat. Never use the Supabase secret key as the publishable key. The account mode intentionally fails closed if Supabase project storage is not selected.

## Database migration

Apply `supabase/migrations/20261210_add_nexora_project_owner.sql` only to a disposable isolated test project first. It adds a nullable `owner_id` and an index; it does not assign legacy records to anyone.

The existing production project rows have not been migrated by this PR. Do not turn on account mode against the existing database until a verified ownership assignment or explicit legacy archive plan exists. A NULL owner row is not visible to account users.

## Verification checklist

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

- This implementation currently provides password-recovery email initiation; the complete recovery-link completion screen and password-update flow still need end-to-end implementation and verification.
- Distributed rate limiting, account deletion/export, email-change flow, support contact, privacy/retention disclosures, and incident response remain release requirements.
- No production migration, Render environment change, provider key, paid generation, or deployment is performed by this branch.
