# NEXORA Round 4 — AI Film Pipeline

## What this round connects

The Studio already has project script drafts, scene image generation, scene asset storage, subtitle SRT export, and FFmpeg MP4 rendering. Round 4 connects the Round 3 self-hosted video, voice, and music adapters to those existing project assets.

### Workflow
1. Create/edit the project and scenes.
2. Generate or review the script draft with the existing Ollama endpoint; check scene narration and subtitle text before production.
3. Generate scene images through the existing ComfyUI image endpoint.
4. Generate a Wan 2.2 clip per selected scene. The job is stored in the project and the completed MP4/WebM is validated and attached to that scene.
5. Generate the Kokoro voiceover from reviewed narration text; the WAV is validated and saved as the project's voiceover track.
6. Queue ACE-Step original music. Poll until completed, retrieve its returned audio file through the fixed ACE-Step /v1/audio endpoint, validate the audio signature, and save it as the project's music track.
7. Generate/download the SRT subtitle draft and review it. Burn subtitles into the final render when selected.
8. Use the existing Export Video action (POST /projects/{project_id}/render). The existing renderer prefers a scene's generated video clip over its still image, mixes voiceover/music, and can burn subtitles into the MP4.

## New API routes

- POST /projects/{project_id}/ai/video — body: {"scene_number": 1, "prompt": "..."}; queues Wan video generation.
- GET /projects/{project_id}/ai/video/{request_id} — polls, validates, stores and attaches the completed clip.
- POST /projects/{project_id}/ai/voice — body: {"text": "...", "voice": "..."}; creates and saves the voiceover track.
- POST /projects/{project_id}/ai/music — body: {"prompt": "...", "duration_seconds": 30}; queues ACE-Step music.
- GET /projects/{project_id}/ai/music/{request_id} — polls, retrieves, validates and saves the completed music track.
- GET /projects/{project_id}/ai/film/jobs — lists the recent project media jobs.
- GET /studio-round4.js — serves the added Studio controls.

The Round 4 panel is inserted into the Studio page. The previous paid-provider panel is hidden in the UI; external/paid provider switches remain off. Existing manual upload controls remain available.

## Output and storage limits

- Generated video: MP4/WebM only, maximum 100 MiB in local storage; Supabase private bucket currently caps each object at 50 MiB.
- Generated voice/music: supported audio signatures only, maximum 25 MiB.
- All assets are stored under the project's existing private/local asset system and referenced from the project document.
- ACE-Step result URLs are never opened as arbitrary external URLs. NEXORA accepts only the relative /v1/audio?path=... route and downloads from the already configured operator endpoint.

## Runtime prerequisites and honest status

- Ollama, ComfyUI with approved image and Wan workflows, Kokoro with an installed supported voice, and ACE-Step must be installed on operator-controlled endpoints.
- Each configured endpoint must use HTTPS, except localhost HTTP during development.
- Wan and ACE-Step require substantial inference compute. Render Free and an Android phone are not treated as GPU workers.
- Kokoro's published language set does not list Burmese. Do not select it for Burmese narration unless a separately validated compatible voice engine is added.
- No models are downloaded by this app. No public inference service is presumed free. No paid provider fallback is enabled.
- This PR adds the integration path and tests. It does not configure a GPU worker or prove live inference; final acceptance requires running the CI suite and a real end-to-end generation test against operator-owned endpoints.


## Round 5 — Generation Engine hardening

- Wan worker preflight checks the private ComfyUI endpoint, system statistics, queue response, and server-side workflow structure without submitting a generation job.
- A GPU device must be visible before the preflight reports preflight_passed. A reachable CPU-only worker is reported as worker_connected_no_gpu.
- The preflight explicitly reports model_weights_verified=false and video_generation_verified=false; only a real generated and saved clip can verify those stages.
- Video jobs persist the original prompt, attempt count, poll count, and timestamps. Failed jobs can be retried up to three total submissions.
- Retry creates a new provider-side ComfyUI job while retaining the project job ID, so the Studio can continue polling the same job record.
- This round does not install model weights or provision GPU compute. A private, compatible GPU worker remains required for actual Wan generation.

## Challenge 2 — Worker capability preflight

The Wan preflight now calls ComfyUI's read-only `/object_info` catalogue in addition to `/system_stats` and `/queue`. It checks that every configured workflow node class exists and that selected checkpoint/UNet/VAE/CLIP/LoRA model names appear in the worker's advertised choices. Missing nodes, missing model selections, or workflows whose model selections cannot be verified block the preflight and are shown in the Studio UI. This check does not load model weights or execute inference; `video_generation_verified` remains false until a real clip is generated, validated, and saved.


## Challenge 3 — Final film production and acceptance

The Studio now has a final-film readiness check and a separate verified-finalize action:

- `GET /projects/{project_id}/render/readiness` checks every scene for an existing, project-owned video or image asset, reports available audio tracks, subtitle coverage, expected duration, and the output mode.
- `POST /projects/{project_id}/finalize` refuses to finalize while a scene has no valid local visual asset, renders through FFmpeg, and runs ffprobe against the resulting MP4 before returning success.
- The verification response includes container, video codec, dimensions, duration, file size, and whether an audio stream exists. If a project has valid audio tracks, finalization requires an audio stream in the MP4.
- The UI exposes “Check Final Film Readiness” and “Render & Verify Final MP4”, and provides the verified MP4 link only after ffprobe succeeds.
- Output mode is explicit: `ai_video_film` only when every scene has a completed Wan 2.2 clip with recorded Wan provenance; uploaded/unknown-origin clips are not labelled AI-generated. Image-only and mixed projects are labelled as slideshows/mixed media. Still images are never described as AI motion video.
- Missing visual assets block the finalizer. The older preview export remains available separately.

This is a real MP4 assembly and file-integrity gate, not proof that external AI engines are configured. Wan 2.2, Kokoro, and ACE-Step still require compatible private workers, installed model weights/voice packs, and successful live inference. CI can test mocked orchestration and FFmpeg/ffprobe tooling, but it cannot certify those remote workers without operator-provided endpoints and real output.


## Scene-aware Wan image-to-video input

The Studio's Wan job uses the selected scene's own image asset when the configured ComfyUI workflow contains a `LoadImage` node. Configure `NEXORA_WAN_IMAGE_NODE_ID` to that node's ID. NEXORA validates the project-scoped asset reference, loads it from the private storage backend, uploads the bytes to ComfyUI's `/upload/image` endpoint, and sets the workflow's image input to the newly uploaded filename before queuing inference. This prevents a shared placeholder image from silently being used across unrelated scenes. A text-to-video workflow without a `LoadImage` node can still run without a scene image.

Worker preflight reports `worker_connected_workflow_incomplete` when an image-to-video workflow has no valid configured image node. Preflight remains a configuration check only; a successful real job and saved clip are still required to prove video generation.


## Kaggle pull-worker execution mode

The application defaults to `NEXORA_WAN_EXECUTION_MODE=kaggle_pull` in this branch; keep this setting when the Studio should enqueue video jobs for a temporary Kaggle GPU worker. The Studio API exposes authenticated claim, completion, and failure endpoints under `/projects/{project_id}/ai/video-worker/`. The Kaggle notebook initiates outbound HTTPS requests only; ComfyUI remains bound to localhost and is never publicly exposed. Jobs carry the selected scene's validated image asset and prompt, and the worker returns an MP4 that is checked with ffprobe before it is attached to the scene. A worker claim expires after one hour if a Kaggle session disappears. This is suitable for user-started generation, not unattended production hosting.

Kaggle setup: configure the three notebook secrets `NEXORA_BASE_URL`, `NEXORA_PROJECT_ID`, and `NEXORA_API_TOKEN`; run notebook Sections 0–5; then run Section 10 and keep it active while generating from the Studio. Do not run the independent 50-second Section 6 pipeline when using the Studio pull-worker path. The app must be deployed with `NEXORA_WAN_EXECUTION_MODE=kaggle_pull` and server authentication enabled. Persistent project storage is still required before production release.


Worker readiness uses a per-project heartbeat written by the authenticated Kaggle claim endpoint. The Studio reports the worker online only while a heartbeat is newer than 60 seconds; this is a liveness signal, not proof of a successful render. Generated MP4s are retrieved from local project assets first and fall back to private Supabase Storage when the service filesystem does not contain the object.
