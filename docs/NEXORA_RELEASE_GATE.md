# NEXORA production release gate

This is the operator checklist for moving the open-source worker integration from preview to a real release. A checked box means evidence exists; configuration alone is not evidence.

## Release policy

- Do not merge or deploy while required CI workflows are failing or have no runner steps.
- Do not call a provider connected until its authenticated health check and a real media output have both passed.
- Do not enable paid generation, external providers, or paid infrastructure without explicit owner approval.
- Do not put provider credentials, Supabase secrets, API tokens, or private project data in Git, notebooks, browser JavaScript, issue comments, or screenshots.
- The Kaggle notebook is a user-started, one-shot GPU job. It is not an always-on worker.
- Render Free is a preview host, not a production guarantee for persistent media or background GPU workloads.

## Gate 0 — source and CI

- [ ] PR #31 head is the intended release candidate and is based on current `main`.
- [ ] All required GitHub Actions workflows start on a runner and expose their step list.
- [ ] Compile check passes.
- [ ] Studio UI/JavaScript contract check passes.
- [ ] Full unit-test suite passes.
- [ ] PostgreSQL migration test passes against a disposable database.
- [ ] Docker image builds from the same commit.
- [ ] Media toolchain smoke test passes inside the built image.
- [ ] No unresolved security review comments or known critical vulnerabilities remain.

A workflow rejected before runner allocation is an infrastructure/account restriction, not evidence that the Python tests failed. It remains a release blocker until the required checks can be executed by a permitted, reliable method.

## Gate 1 — identity, secrets and storage

- [ ] Production authentication is enabled; no public shared-token bypass is left enabled.
- [ ] Admin/operator identity and recovery process are documented.
- [ ] Supabase owner migration is applied and verified on a backup copy first.
- [ ] Two separate accounts cannot read or mutate each other's projects or media.
- [ ] Supabase Storage bucket is private; object access uses authenticated server-side authorization or short-lived signed URLs.
- [ ] Database backups and media backups are configured independently.
- [ ] A restore drill has recreated a project and its media from backup.
- [ ] Render persistent disk or external object storage is selected and verified. Container-local files are not accepted as the only production copy.
- [ ] Retention, deletion, export, and account-closure behavior are tested.

Do not switch `NEXORA_STORAGE_BACKEND`, `NEXORA_AUTH_MODE`, or Supabase secrets in production until the relevant migration and isolation tests have passed.

## Gate 2 — GPU worker and model evidence

### Wan 2.2 / ComfyUI

- [ ] A live GPU worker is running under an operator-controlled account.
- [ ] The worker is reachable only through an authenticated HTTPS gateway.
- [ ] `NEXORA_WAN_BASE_URL`, approved workflow JSON, and prompt node ID are configured server-side.
- [ ] Readiness reports a visible GPU, expected workflow nodes, and selected model names.
- [ ] The exact model files are present and their hashes/sizes are recorded.
- [ ] A real prompt has produced an MP4/WebM output.
- [ ] The output was downloaded, decoded/probed, uploaded to the intended project, and played back from NEXORA.
- [ ] Worker restart and expired-session behavior return a clear unavailable state without losing project data.

The readiness endpoint deliberately reports `model_weights_verified=false` and `video_generation_verified=false`. Do not override that status manually. A model filename appearing in ComfyUI's dropdown is not a weight-integrity check.

### Kokoro voice

- [ ] A private HTTPS Kokoro endpoint is running and authenticated.
- [ ] The selected model and voice pack are installed.
- [ ] Supported languages are verified for the exact voice pack.
- [ ] A real WAV has passed format, size, playback, and project-storage checks.
- [ ] Burmese output is not advertised unless a compatible Burmese voice has actually been tested.

### ACE-Step music

- [ ] A private HTTPS ACE-Step endpoint is running and authenticated.
- [ ] A real original music task reaches success.
- [ ] The returned audio file is fetched only from the configured worker host.
- [ ] Audio format, size, playback, and project-storage checks pass.

### Image worker

- [ ] A private HTTPS ComfyUI image endpoint and approved workflow are configured.
- [ ] Model files, custom nodes, and output location are verified.
- [ ] A real image has passed format, size, and project-storage checks.

## Gate 3 — job lifecycle and reliability

- [ ] Jobs survive application restarts; queue state is stored in durable storage, not only a bounded project JSON list.
- [ ] Each job has an owner/project scope, provider ID, timestamps, attempt count, and terminal state.
- [ ] Duplicate submissions are prevented with an idempotency key.
- [ ] Polling is rate-limited and bounded; stale jobs expire and can be retried safely.
- [ ] Retry limits and cancellation behavior are tested.
- [ ] Worker timeouts, GPU session termination, provider errors, and storage failures produce recoverable states.
- [ ] A scheduled cleanup removes expired temporary files without deleting referenced media.
- [ ] Logs contain request/job IDs and safe error codes, never prompts containing private data or credentials by default.
- [ ] Health checks distinguish application health from provider readiness.

## Gate 4 — end-to-end release test

For each capability (script, image, video, voice, music):

1. Sign in as a normal test user.
2. Create a disposable project and scene.
3. Submit one generation request.
4. Confirm the UI shows queued/processing/completed or a useful failure.
5. Confirm the resulting media is stored privately and associated with the correct project/scene.
6. Open the media through the normal authenticated Studio UI.
7. Restart the web service and verify project/job/media state remains correct.
8. Repeat as a second user and verify isolation.
9. Delete the disposable project and verify its media follows the documented deletion policy.

Also verify export/render, mobile layout, session expiry, logout, and recovery from an interrupted worker.

## Gate 5 — controlled deployment

- [ ] Choose the exact release commit and record its SHA.
- [ ] Confirm all required CI checks are green on that SHA, or document an approved equivalent verification method if Actions remain unavailable.
- [ ] Back up the production database and media before migration.
- [ ] Deploy to a preview/staging service first.
- [ ] Run health, authentication, storage, and end-to-end smoke tests.
- [ ] Confirm rollback to the previous image/commit is available.
- [ ] Only then update the production deploy branch/service.
- [ ] Re-run health and smoke checks after deployment.
- [ ] Publish release notes with tested capabilities and known limitations.

## Zero-budget operating profile

The zero-budget profile is suitable for development and manual demonstrations only:

- Kaggle GPU: user-started, temporary Wan 2.2 test runs; download and upload outputs manually.
- Render Free: preview web app only; do not rely on local disk or sleeping-instance availability for production.
- Kokoro, ACE-Step, and image generation: remain unavailable until an operator-owned compatible worker is running.
- Persistent production database/object storage, always-on queue workers, monitoring, and reliable backups require a durable service. If no free service meets the requirements, keep the product in preview rather than silently substituting ephemeral storage.

## Current evidence snapshot

Update this section only when new evidence is collected.

- PR #31: open; not merged. Its current branch includes the release-gate billing clarification and ACE-Step output-path hardening.
- GitHub Actions: latest inspected run annotations explicitly state that the job was not started because recent account payments failed or the spending limit needs to be increased. This is an account billing/spending restriction before runner steps, not a reported Python, UI, Docker, or migration test failure.
- Zero-budget decision: do not add a payment method, upgrade, increase spending limits, or repeatedly rerun blocked workflows. Use local/offline checks and other genuinely free verification routes; do not describe Actions as green.
- Historical runner probes also failed before allocation. Those earlier observations were inconclusive about the underlying cause; the later billing annotation supplies the specific reason for the current block.
- Kaggle: notebook workflow exists; no live worker endpoint is established by this repository change.
- Render: preview service remains on its existing deployment branch; do not switch it based on this PR alone.
- Wan/Kokoro/ACE-Step: adapters and UI controls exist; live endpoints and end-to-end generation are not verified.
- Production release: blocked pending the required source, security, storage, GPU, lifecycle, and end-to-end gates above.
