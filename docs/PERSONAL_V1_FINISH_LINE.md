# NEXORA Personal Creator Studio — Finish Line

This document is the release contract for the owner's private TikTok, YouTube and Facebook content workflow. It exists to prevent the project from becoming an indefinitely unfinished prototype.

## Product outcome

From an Android phone, the owner can create a content project, prepare a script/storyboard, add or generate permitted media, edit and render platform-ready videos, review them, and export the correct files for TikTok, YouTube and Facebook. The first release is private and single-owner. Public SaaS, billing, multi-user accounts and automatic social publishing are explicitly out of scope until separately approved.

## Non-negotiable working rules

- Work in small reviewable commits on feature branches; do not rewrite working subsystems wholesale.
- Every claimed feature needs automated tests plus a real end-to-end acceptance check where practical.
- Keep local/offline mode working while cloud adapters are added.
- No paid API, hosting, storage upgrade, or other billable action without explicit owner approval.
- No secret keys in Git, browser JavaScript, logs, screenshots or API responses.
- Do not mark a phase complete because a placeholder, provider status, mock response or configuration field exists.
- Preserve a working release candidate and maintain a changelog / known-limitations list.
- Do not merge the existing draft PR or publish a public deployment without a separate explicit approval.

## Phase 1 — Reliable private foundation

- [x] Private Supabase project provisioned in the Singapore region on the quoted Free tier.
- [x] Private bucket provisioned with a 50 MiB object ceiling.
- [x] PostgreSQL tables defined for projects, assets, render jobs and settings.
- [x] RLS enabled and direct anon/authenticated table access revoked.
- [x] Implement a tested backend-only Supabase persistence adapter (project metadata CRUD; live project smoke test still required).
- [ ] Implement a private Storage adapter and upload/download/delete lifecycle. Upload/download and render-time materialization code plus unit tests are present; delete/cleanup and live private-bucket smoke tests remain.
- [x] Enforce the Free-tier 50 MiB object cap before cloud media upload.
- [ ] Add a local filesystem adapter fallback; verify both adapters against the same contract tests.
- [ ] Add project migration/import/export and backup/restore drills.
- [ ] Add ownership boundary tests: no public access, no cross-project asset access, no secret leakage.
- [ ] Verify Supabase advisors and document free-tier pause, quota and backup limitations.

## Phase 2 — Creator workflow

- [ ] Project creation and recovery on mobile (API tests exist; Android browser acceptance remains).
- [ ] Director agent creates editable concepts, scenes and shot plans from the owner's brief.
- [ ] Script agent creates editable hooks, voiceover scripts, captions, descriptions and calls to action; supports Burmese and English, with explicit language selection.
- [ ] Visual/media agent can use uploaded media and clearly identified optional provider adapters; never pretend a provider is connected when it is not.
- [ ] Editor/QA agent validates aspect ratio, duration, resolution, audio levels, subtitle timing, missing assets and export integrity.
- [ ] Project autosave, visible save status, retryable failures and resumable uploads.
- [ ] Every agent run saves inputs, outputs, model/provider metadata (without secrets), status and errors for reproducibility.

## Phase 3 — Social content output

- [ ] TikTok vertical 9:16 presets with configurable duration and safe-area guides.
- [ ] YouTube Shorts 9:16 and standard YouTube 16:9 presets.
- [ ] Facebook Reels 9:16 and feed 1:1 / 4:5 presets.
- [ ] Platform-specific titles, captions, hashtags, descriptions and thumbnail exports.
- [ ] Burmese and English subtitle tracks; SRT download and optional burned-in captions.
- [ ] Voiceover/music mix with clipping checks and separate audio export.
- [ ] MP4 H.264/AAC export with ffprobe verification; clear output naming and downloadable files.
- [ ] Real sample projects rendered and visually reviewed on an Android phone.
- [ ] No automatic posting until official platform API access, account permissions and policies are separately reviewed and approved. Manual export is the first release.

## Phase 4 — AI capabilities

- [ ] Provider-neutral adapters with capability discovery, timeouts, retries, cost guards and explicit opt-in.
- [ ] Text assistance must work in local/basic mode without pretending it is a large language model.
- [ ] Image generation/editing, video generation, TTS/voice, music/SFX each have independent adapters and tests.
- [ ] Free/local capability must be labelled accurately; no unlimited-free claims.
- [ ] Provider disabled by default; estimate cost and require explicit user enablement before any billable call.
- [ ] Graceful fallback to uploaded assets and manual editing if a provider is unavailable.

## Phase 5 — Private deployment and reliability

- [ ] Private HTTPS deployment only after persistent storage, authentication, rate limits and secret handling are verified.
- [ ] Single-owner authentication and recovery; rotate token/session secrets safely.
- [ ] Shared rate limiting if deployment has multiple workers; upload quotas and cleanup jobs.
- [ ] Off-host backup procedure and restore drill; verify actual restored projects and media.
- [ ] Health checks, error logs without secrets, storage usage display and graceful failure UI.
- [ ] Android browser acceptance test on the owner's phone and documented startup/login/export steps.
- [x] CI passes the current unit/integration suite, real-render API acceptance, and Docker container build on commit 30035951d584defa3debc4754f3fdc5db079d381 (GitHub Actions run 48480155135). The new API test covers project → agents → script/SRT → TikTok MP4 → download/ffprobe. Supabase live smoke tests and Android browser acceptance remain separate open gates.
- [ ] Complete the physical Android browser acceptance in docs/ANDROID_ACCEPTANCE.md.


## Definition of done — Private v1

A clean install can be configured without editing source code; the owner can sign in from Android, create/save/reopen a project, add media, create/edit a script and captions, render and download valid TikTok/YouTube/Facebook exports, and restore a backup. The cloud adapter and local adapter both pass tests. All critical features work without paid providers; provider-dependent buttons are hidden or clearly disabled until configured. No critical security issue, no lost project data in the restore drill, and CI is green.

## Current known truth

The FastAPI app defaults to filesystem storage. Opt-in Supabase adapters now exist for project metadata and private image/video/audio upload/download, with render-time materialization and unit tests; live Supabase verification, deletion/cleanup, and cloud export synchronization remain outstanding. The existing agent workflow is a readiness/validation pipeline, not four autonomous AI agents. Script/SRT drafting formats existing scene text and does not perform AI copywriting or translation. TTS, music generation and social publishing are not connected. The FFmpeg renderer is real; automated API-to-MP4 acceptance and the Docker build passed in GitHub Actions run 48480155135. Android visual/browser acceptance and live Supabase smoke tests are still outstanding.
