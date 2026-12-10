# Provider Integration Readiness — Design

**Date:** 2026-12-10
**Status:** Approved to proceed by the user's direct instruction to continue the previously proposed provider-integration work.

## Intent

Make NEXORA's Image, Video, Voice, and Music provider status accurately describe the engine that the generation API actually calls, and make the Studio's readiness check agree with the server response. The goal is to prevent a false-ready UI or a provider-selection mismatch before any external request can be made.

## Current findings

- The server generation routes submit all four capabilities through the fal queue adapter.
- The provider registry currently advertises OpenAI as a possible Image/Voice provider even though the generation route does not call an OpenAI adapter.
- The example environment selects OpenAI for Voice while the generation route still submits to fal.
- The Studio checks `readiness.security.external_generation_enabled`, but the API currently returns that flag at the top level. This makes the browser reject an otherwise configured capability.
- fal requests are guarded by server authentication, two deployment switches, and a per-request confirmation. Those guards must remain in place.
- No fal credential is configured in the preview environment, so live provider execution cannot be validated in this code-only pass.

## Goals

- Advertise only the provider actually wired to the generation route: fal, independently for all four capabilities.
- Keep external generation disabled by default and paid generation opt-in only.
- Make UI readiness use the same response contract as `GET /providers`.
- Add regression tests for provider mapping, readiness state, and queue response handling.
- Document that `configured_not_tested` is not proof of successful generation.

## Non-goals

- Do not enable paid generation or send provider requests.
- Do not add or request API keys, alter hosting secrets, rotate Supabase secrets, merge PRs, or deploy production.
- Do not claim free or unlimited provider use.
- Do not add a second provider until its own real adapter, model-specific schemas, media retrieval, and tests exist.

## Approaches

1. **Single wired provider (selected):** make fal the only advertised provider for all four currently routed capabilities. This aligns the UI and API with existing server behavior and avoids misleading configuration.
2. **Add parallel OpenAI adapters now:** broader capability, but requires separate model schemas, result parsing, media handling, credentials, and tests; it is not a safe small correction.
3. **Disable all generation controls:** safest but discards the existing guarded fal adapter and does not advance the requested integration.

The single wired provider is selected because it preserves the current implementation while eliminating false readiness and keeping all billing safeguards.

## Constraints and security

- Keep `NEXORA_ENABLE_EXTERNAL_PROVIDERS=false` and `NEXORA_ALLOW_PAID_GENERATION=false` by default.
- Keep `FAL_KEY` server-side only; never expose credentials in UI, logs, repository, or API responses.
- Require authenticated server access, both server-side switches, and explicit per-request confirmation.
- Treat provider status as configuration-only; no network request is made by the status endpoint.
- Keep current local upload and FFmpeg workflows working if fal is unavailable.
- No provider generation test may call the real external service in CI.

## Acceptance

- Registry reports fal as the sole supported provider for image, video, voice, and music.
- Selecting an unsupported provider yields `invalid_provider`.
- A key alone does not enable generation.
- UI and API agree on the external-generation-enabled flag.
- fal queue submit/status parsing is covered with mocked HTTP transport and does not leak the key.
- Full Python CI and Studio UI contract checks pass.
- Live generation remains explicitly unverified until a key and owner-approved test are available.
