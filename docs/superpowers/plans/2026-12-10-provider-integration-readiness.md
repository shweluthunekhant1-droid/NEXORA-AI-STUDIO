# NEXORA Provider Readiness and fal Queue Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Align NEXORA's provider registry and Studio readiness flow with the existing fal-backed Image, Video, Voice, and Music generation routes.

**Architecture:** Keep one server-side fal queue adapter for all four capabilities. Correct the registry and browser readiness contract, then add mocked queue/API tests without submitting external requests.

**Tech Stack:** Python 3.12, FastAPI, httpx, unittest, vanilla JavaScript.

**Spec:** `docs/superpowers/specs/2026-12-10-provider-integration-readiness-design.md`

## Global Constraints

- External provider calls remain disabled by default.
- Both `NEXORA_ENABLE_EXTERNAL_PROVIDERS` and `NEXORA_ALLOW_PAID_GENERATION` must be true before submission.
- Every real request requires explicit per-request confirmation.
- Credentials stay server-side and must never appear in responses, logs, or source control.
- Do not add a provider selection unless its generation adapter is actually implemented.
- No live provider requests in CI.
- Do not merge or production-deploy this branch.

## Review Focus

- A key exists but one or both switches are false: status remains disabled.
- A configured provider is selected but is unsupported: status is invalid and no request is submitted.
- fal queue returns malformed or untrusted URLs: adapter rejects the response.
- Queue returns an unknown or failed state: API does not mark media as successfully saved.
- Browser readiness contract changes: controls still remain blocked when readiness cannot be confirmed.

---

### Task 1: Make provider discovery truthful

**Files:**
- Modify: `app/providers/__init__.py`
- Modify: `.env.example`
- Test: `tests/test_providers.py`

**Interfaces:**
- Produces: `provider_status() -> dict` with fal as the only supported adapter for image/video/voice/music.
- Consumes: existing `FAL_KEY`, provider-selection env vars, and two generation safety switches.

- [x] Add tests asserting fal-only support for all four capabilities and the corrected default Voice provider.
- [x] Run `python -m unittest discover -s tests -p 'test_providers.py' -v (covered by full CI suite)`; expect the new assertions to fail against the current registry/example.
- [x] Update capability mapping and example environment defaults; add an explicit false default for `NEXORA_ALLOW_PAID_GENERATION`.
- [x] Run `python -m unittest tests.test_providers -v`; expect all provider registry tests to pass.
- [x] Run the full suite: `python -m unittest discover -s tests -v`.

### Task 2: Fix the Studio readiness contract and queue adapter regression coverage

**Files:**
- Modify: `app/static/index.html`
- Modify: `app/providers/fal_queue.py` only if tests reveal a real parsing/validation gap.
- Modify: `tests/test_fal_queue.py`
- Modify: `scripts/check_studio_ui.py` if a static contract assertion is needed.

**Interfaces:**
- Consumes: `GET /providers` returns top-level `external_generation_enabled`, `security`, and per-capability status.
- Produces: browser readiness check reads the top-level flag and remains fail-closed.

- [x] Add a successful fal submit parsing test using mocked `httpx` transport, plus invalid-state and completed-error regression tests.
- [x] Add a test rejecting malformed/untrusted queue URLs and ensure the adapter never returns credentials.
- [x] Run `python -m unittest discover -s tests -p 'test_fal_queue.py' -v (covered by full CI suite)`; expect the new tests to fail until any identified gap is fixed.
- [x] Change the browser readiness guard to read `readiness.external_generation_enabled`.
- [x] Extend the UI contract checker to require the correct readiness property and reject the old nested lookup.
- [x] Run focused provider tests and `python scripts/check_studio_ui.py`.
- [x] Run the full suite: `python -m compileall -q app tests scripts && python scripts/check_studio_ui.py && python -m unittest discover -s tests -v`.

### Task 3: Record release truth and verification

**Files:**
- Modify: `docs/PRODUCTION_RELEASE_GATE.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: tested provider registry/UI contract.
- Produces: clear status that code integration is present but live generation remains unverified without server-side credentials and a deliberate approved test.

- [x] Update provider release notes without claiming a live generation pass.
- [x] Run the complete verification command from Task 2.
- [x] Review the branch diff for secrets, misleading provider claims, and accidental paid-generation enablement.

