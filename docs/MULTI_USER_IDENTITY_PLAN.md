# NEXORA Multi-user Identity and Project Ownership Plan

**Status:** Design and implementation gate; not a production feature.
**Base:** `feature/scene-image-upload`
**Date:** 2026-12-10

## Why this is required

The current application authenticates every visitor with one shared `NEXORA_API_TOKEN`. The token is compared in middleware and reused as the session cookie value. This is suitable only for a private single-owner preview. It does not identify an individual user, establish project ownership, or safely support multiple customers.

The current Supabase schema also has no owner column on `nexora_projects`. The backend uses a server-only Supabase secret key and intentionally denies direct table access to browser roles. Do not add broad client RLS policies to work around this.

## Target architecture

1. **Identity provider:** Supabase Auth email/password accounts, with email verification and password recovery enabled in the Supabase project settings. No custom password storage in NEXORA.
2. **Browser session:** the Studio submits credentials over HTTPS to the backend. The backend exchanges them with Supabase Auth and stores the short-lived access token and refresh token in separate `HttpOnly`, `Secure`, `SameSite=Lax/Strict` cookies. Never write tokens to localStorage, sessionStorage, URLs, logs, or HTML.
3. **Request identity:** middleware validates the access token against Supabase Auth's user endpoint (or a correctly configured JWT verifier with issuer, audience, signature and expiry validation). Invalid/expired sessions fail closed. Refresh is explicit and rotates tokens safely.
4. **Project ownership:** add nullable `owner_id uuid references auth.users(id)` to `nexora_projects`, index it, and make all project reads, lists, updates, deletes and asset operations owner-scoped. New projects must persist the authenticated user's ID.
5. **Authorization boundary:** every route accepting `project_id` must load the project through an owner-scoped lookup before touching its assets, renders, scripts, workflow, or provider jobs. Never trust a client-supplied owner ID.
6. **Storage isolation:** keep the private bucket and server-only secret key. Continue project-prefixed object paths, but authorize each object through its owning project before read, upload, or deletion.
7. **Compatibility:** keep shared-token authentication behind a temporary, explicitly named private-preview compatibility switch only. Production mode must reject shared-token login and require user identity. Do not silently assign old records to the first user.

## Database migration requirements

- Add `owner_id` as nullable first, so the migration is non-destructive.
- Add an index on `(owner_id, updated_at desc)`.
- Enable and test ownership policies only if browser access is intentionally introduced later. The planned backend-only service-role model can retain RLS with no client policies; server queries must always include owner filters.
- Audit existing rows before making `owner_id` NOT NULL. If rows exist, require an explicit verified owner-assignment procedure; never guess ownership.
- Apply DDL through a reviewed migration, not ad-hoc production SQL.

## Required automated tests

- Signup/login success and invalid credentials.
- Email-unverified account behavior and password reset response handling.
- Cookie flags, token expiry, refresh rotation, logout and CSRF protections.
- Missing, malformed, expired, wrong-issuer and revoked sessions.
- User A cannot list, read, update, delete, render, export, or access assets/provider jobs belonging to User B.
- Unknown project IDs return a non-disclosing not-found response.
- Filesystem preview mode and Supabase mode have consistent ownership semantics.
- All existing single-owner workflow, media, backup, and render tests continue to pass.
- No auth tokens, passwords, provider secrets or Supabase secret keys appear in logs or API responses.

## Rollout sequence

1. Implement identity/session module and focused unit tests without changing production settings.
2. Implement owner-aware persistence methods and project-scoped authorization for every route.
3. Add and test the nullable ownership migration against an isolated database or verified empty schema.
4. Update the Studio sign-in, sign-up, verification and password-recovery UI.
5. Run full CI and an isolated two-user integration test.
6. Deploy to preview with shared-token compatibility disabled for the test environment; verify account recovery and cross-user denial.
7. Only after evidence and an explicit owner review, plan production migration and rollout.

## Explicit non-goals for this phase

- No paid hosting or paid AI provider activation.
- No changes to FAL/OPENAI generation switches or provider credentials.
- No broad RLS policies for `anon` or `authenticated`.
- No destructive schema migration, automatic data ownership assignment, or production deployment.
- No claim of official production readiness until all release-gate blockers are evidenced.
