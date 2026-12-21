# NEXORA AI STUDIO

Web-first multi-agent media production workspace. Repository changes and CI validation are managed through GitHub.

## Current capabilities
- FastAPI application and local JSON project storage.
- Four-agent orchestration: Director, Script, Visual/Media, and Editor & QA.
- Scene planning and scene editing APIs.
- JPG, PNG, and WebP scene-image upload (8 MB max), automatically orientation-corrected, metadata-stripped, and bounded to a 2048px longest edge when ImageMagick is installed; plus per-scene MP4, MOV, WebM, and MKV video uploads (100 MB max).
- Local FFmpeg MP4 rendering and render retrieval.
- Agent workflow readiness checks with persisted QA reports.
- Provider capability registry for image, video, voice, and music.
- Dashboard and API provider status without exposing credentials.
- Dashboard controls for running and viewing the workflow report.
- Editable scene-derived narration drafts and timed SRT subtitle export.
- Project voiceover and background-music uploads with content-signature validation, plus optional SoX-normalized WAV downloads that leave the original track unchanged.
- Optional FFmpeg voiceover/music mix in the final MP4 render.
- Separate video-only and video-with-audio exports.
- Selectable visual treatments: cinematic, documentary, clean, trailer, anime-colour treatment, and noir.
- Per-scene independent subtitle text and voiceover script fields, with user-selected language tags.

## Hugging Face Wan 2.2 short-clip adapter

The Studio's Round 4 panel includes a separate Hugging Face Wan 2.2 control. It uses the server-side `HF_TOKEN` setting and the shared ZeroGPU Space to animate a saved PNG scene image into a short MP4 clip (up to 5 seconds). The access check only validates authentication and the current Gradio API schema; it does not consume GPU time or prove generation quality.

The direct API routes are:
- `GET /ai/huggingface-wan22/status` — authenticated Space/API preflight.
- `POST /projects/{project_id}/ai/huggingface-wan22/video` — generate one short clip for a scene with a saved PNG image. JSON fields: `scene_number`, `prompt`, optional `duration_seconds` (0.5–5), and `steps` (4, 6, or 8).

This is not a continuous episode generator. Separate scene generations may not preserve character, camera, or temporal continuity. Use the existing render readiness and finalization checks before treating a composed MP4 as verified. Shared ZeroGPU availability and quota are controlled by Hugging Face.

## Authentication and private deployment

The Docker image enables authentication by default. Set `NEXORA_API_TOKEN` in the hosting platform's secret/environment settings to a randomly generated secret of at least 32 characters before starting the container. The Dashboard exchanges this token for a 12-hour `HttpOnly`, `SameSite=Strict`, `Secure` session cookie; the token is not written to browser storage. Keep HTTPS enabled and never place the token in source control, URLs, screenshots, or public issue reports. `/health`, `/`, and `/studio` remain reachable for platform checks and to load the sign-in screen; project, agent, provider, media, and render APIs require authentication. API documentation is disabled in the protected container. For local development, authentication remains off unless `NEXORA_REQUIRE_AUTH=true` is set.

Authentication is only one security layer. Before public production use, add and verify rate limits, per-user/project storage quotas, upload lifecycle cleanup, backup/restore, and a privacy/security review. Do not treat the single shared access token as multi-user account management.

## Container deployment (persistent storage required)

A Dockerfile is included for a Linux host that supports Docker and a persistent writable volume. The container installs FFmpeg and multilingual fonts, listens on the platform-provided `PORT`, and runs as a non-root user.

- Mount a persistent volume at `/data` (or set `NEXORA_DATA_DIR` to another persistent path).
- Project JSON files are stored under `$NEXORA_DATA_DIR/projects`; uploaded images, video clips, and audio under `$NEXORA_DATA_DIR/assets`; rendered exports under `$NEXORA_EXPORTS_DIR` (defaults to `$NEXORA_DATA_DIR/exports`).
- Back up the entire persistent data directory regularly. Container rebuilds must not be treated as backups.
- Do not expose this API publicly as a production service until authentication, rate limiting, upload quotas, and a privacy/security review are completed.
- Free web-hosting plans commonly use ephemeral filesystems or have resource/upload limits. If the host cannot attach persistent storage, treat it as a temporary preview only: uploaded media and projects may be lost on restart or redeploy. Do not upload important or private videos to such a preview.

Example local container run (requires Docker):
```bash
docker build -t nexora-ai-studio .
docker run --rm -p 8000:8000 -v nexora-data:/data nexora-ai-studio
```

## Run locally
```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/studio`.

## Agent workflow API
- `POST /projects/{project_id}/agents/run` validates scenes, checks FFmpeg availability, records agent readiness, and saves the workflow report.
- `GET /projects/{project_id}/workflow` returns the latest saved report.

The workflow distinguishes completed local checks from capabilities that still need providers. The local Script Agent can format existing scene purpose/visual text into an editable narration draft and timed SRT subtitles. It does not perform AI copywriting or translation. A guarded fal queue adapter is code-integrated for Image, Video, Voice, and Music. The provider registry advertises only fal because that is the adapter the generation routes actually call. The Studio readiness check and server endpoint both fail closed unless the selected capability is configured, both deployment switches are enabled, and the user explicitly confirms each request. No live generation has been validated because the preview has no configured FAL_KEY; no paid request is sent automatically. The Studio restores the most recent provider job when a project is reopened. `GET /projects/{project_id}/generation-jobs` returns only safe job metadata and saved media references (never queue URLs or credentials), allowing the dashboard to resume status checks after a page refresh. Scene attachment choices are populated from the active project's actual scene list.

## Script and subtitle API
- `POST /projects/{project_id}/script/generate` creates a draft from existing scene metadata.
- `GET /projects/{project_id}/script` returns the saved draft.
- `GET /projects/{project_id}/subtitles.srt` downloads timed SRT captions.
All draft wording is derived from the user's own scene descriptions and requires human review.

## Independent output choices
- `PUT /projects/{project_id}/output-settings` stores subtitle language, voiceover language, video style, and whether the selected render includes audio.
- `POST /projects/{project_id}/render` accepts `{"include_audio": false, "video_style": "cinematic"}` for a silent MP4 or `include_audio: true` for the uploaded voiceover/music mix.
- `GET /renders/{project_id}?variant=video-only` downloads the silent MP4; `variant=with-audio` downloads the mixed version.
- `burn_subtitles: true` on saved output settings or a render request burns each scene's subtitle text into the MP4; the separate SRT download remains available.
- `POST /projects/{project_id}/scenes/{scene_number}/video` uploads a source clip for a scene. A valid uploaded clip takes precedence over that scene's still image during MP4 rendering; clips are trimmed or looped to the scene duration and their embedded audio is muted. Upload voiceover/music separately for the final audio mix.
- `GET /projects/{project_id}/video-assets/{filename}` previews/serves the uploaded source clip.
- `POST /projects/{project_id}/audio-export` creates a standalone M4A mix; `GET /audio-renders/{project_id}` downloads it.
- Voiceover and music source files are separately downloadable from their project audio asset URLs with `?download=true`.
- Each scene has independent `subtitle_text` and `narration_text` fields. Users can write their own translations/captions and voiceover script per scene. SRT export uses the subtitle text; the voiceover script remains separate from subtitle text.
- Subtitle and voiceover language fields accept BCP-47-style tags such as `my`, `en`, `ja`, `ko`, `zh-Hans`, or `ar`.

## Render requirements and honest limitations
Local MP4 rendering requires FFmpeg, fontconfig, and an installed font. ImageMagick optimizes uploaded scene images when available; SoX can export a normalized WAV copy of an uploaded voiceover or music track from the Studio UI. These tools process supplied media and do not generate AI media. The renderer asks fontconfig for a font matching the selected subtitle language (for example, Myanmar or Japanese) and falls back to DejaVu Sans; script coverage still depends on fonts installed on the host. Scene durations must be 1–30 seconds. A scene can use an uploaded video clip or a still image/card; uploaded clips are resized/cropped and receive the selected colour/style overlays and optional burned subtitles. The cinematic/trailer presets apply camera movement to still scenes; they do not generate new AI footage or animation. Source-clip audio is muted in the render, so upload voiceover/music separately. AI translation and automatic subtitle generation still require language-model adapters. Voice generation has a guarded fal adapter but is not live-validated until credentials and a deliberate provider test are supplied; AI video generation likewise requires the guarded provider integration to be configured and tested. Choosing a language code records the desired output language; it does not claim automatic translation or voice generation. SRT captions remain downloadable separately. Optional subtitle burn-in overlays each scene's subtitle line onto the MP4; this is off by default and uses the host's selected language font.

## Tests
Run `python -m unittest discover -s tests -v`.

## Supabase access model

The four `nexora_*` tables intentionally have Row Level Security enabled with no `anon` or `authenticated` policies. This is a backend-only storage design: the FastAPI server uses `SUPABASE_SECRET_KEY` and the `service_role` grant. Never put that key in browser or mobile app code. Do not add broad authenticated-user policies until per-user ownership columns and authorization flows are implemented and tested. `nexora_projects.id` defaults to `gen_random_uuid()`; the application may still supply its own UUID when creating a project.

## Data protection operations
The upload API applies a project asset quota and per-client request limits. These in-memory request limits are a basic single-process guard, not a replacement for shared edge rate limiting. Use the backup utility above for integrity-checked archive creation, verification, and restore into a separate empty path.

## Safety and privacy
Keep API keys in environment variables or a local `.env` file. Never commit secrets, uploaded media, project data, or exports. Paid provider usage must remain opt-in.

## External provider configuration

External generation is disabled by default. Copy `.env.example` to a local `.env` file and keep `FAL_KEY` only in a server-side environment or deployment secret store. The example keeps both `NEXORA_ENABLE_EXTERNAL_PROVIDERS=false` and `NEXORA_ALLOW_PAID_GENERATION=false`. Do not enable paid generation without review and approval by the responsible adult account owner.

The `GET /providers` endpoint and Dashboard show whether a capability is disabled, missing configuration, invalidly selected, or configured but not tested. The registry never returns API keys and never sends generation requests. A `configured_not_tested` status is not a claim that generation works. The server verifies the same readiness contract again before submission; fal queue lifecycle responses are validated and failed completed jobs remain visible as failures. CI uses mocked queue responses and never calls fal.

## Audio track API
- `POST /projects/{project_id}/audio/voiceover` uploads a voiceover track.
- `POST /projects/{project_id}/audio/music` uploads a background-music track.
- `GET /projects/{project_id}/audio-assets/{filename}` serves a validated project audio asset.
Supported signatures: MP3, WAV, OGG, FLAC, M4A and AAC. Each upload is limited to 25 MB. Voiceover is mixed at normal level; background music is ducked to a lower default level when a voiceover track is present. If music is the only uploaded track, it is kept at normal level. The source files remain project assets. Only upload audio you have permission to use.

## Language, style, and separate export controls
The Dashboard lets each project save independent subtitle and voiceover language tags (BCP-47-style codes, including custom tags), select a visual treatment, and choose a silent video export or a video with uploaded audio. Each scene has separate editable subtitle and narration text fields, so users can enter their own translated lines independently. The SRT subtitle file and uploaded voiceover/music files can be downloaded separately. The two audio tracks can also be mixed into a standalone M4A without a video.

Available visual treatments:
- Cinematic: gentle Ken Burns-style movement and film colour grading on the supplied stills.
- Documentary: natural colour.
- Clean: neutral look.
- Trailer: stronger contrast and camera movement.
- Anime: vivid colour treatment only; not AI anime generation.
- Noir: monochrome contrast.

Language codes select the intended output language and label the subtitle file. They do not automatically translate text or synthesize speech. Until translation and automatic subtitle models are integrated, enter localized subtitle/narration text yourself. Voice generation is code-integrated through the guarded fal adapter but is not live-validated; you can upload your own recorded voiceover meanwhile. The local renderer creates a scene-based MP4 from uploaded source clips and/or still images, not newly generated AI cinematic footage.


## Authenticated cloud storage smoke test

The preview exposes an owner-authenticated temporary round-trip check at `POST /admin/storage-smoke`. It creates one temporary project row and a tiny test image in the private bucket, reads both back, materializes the media into the renderer cache, verifies the bytes, then removes the temporary row and object. It is disabled unless server authentication is enabled and the Supabase backend is selected. Run it from Termux with the owner token kept in a local shell variable; never paste the token into chat or commit it:

```bash
read -s NEXORA_API_TOKEN
export NEXORA_API_TOKEN
curl --fail-with-body -sS -X POST \\
  -H "Authorization: Bearer $NEXORA_API_TOKEN" \\
  https://nexora-ai-studio.onrender.com/admin/storage-smoke
unset NEXORA_API_TOKEN
```

A successful response reports project write/read, media upload/download, render-cache restore, and temporary-data cleanup. A failed cleanup is a release blocker; inspect the private bucket and project table before retrying.

## Backup and restore verification

The local data-directory archive helper has automated integrity and restore tests. It is not, by itself, a backup of the hosted Supabase database or private bucket. Production remains blocked until an encrypted off-platform backup of cloud project rows and referenced private objects, plus a restore drill into an isolated target, has been completed.


## Encrypted cloud backup and restore

The authenticated cloud backup endpoints export Supabase project records and every referenced private image/video/audio object into an AES-256-GCM encrypted archive. A user-supplied passphrase is strengthened with PBKDF2-HMAC-SHA256; it is not stored by NEXORA. The archive is integrity-checked before restore, restore refuses to overwrite matching project IDs, and newly created objects/rows are rolled back where possible after an error. Maximum archive size is 256 MiB.

From Termux, keep both the owner token and a strong backup passphrase local. Do not paste either into chat, URLs, screenshots, or source control:

```bash
read -s NEXORA_API_TOKEN
export NEXORA_API_TOKEN
read -s NEXORA_BACKUP_PASSPHRASE
export NEXORA_BACKUP_PASSPHRASE
curl --fail-with-body -sS -X POST \\
  -H "Authorization: Bearer $NEXORA_API_TOKEN" \\
  -H 'Content-Type: application/json' \\
  --data-binary "$(python -c 'import json,os; print(json.dumps({\"passphrase\":os.environ[\"NEXORA_BACKUP_PASSPHRASE\"]}))')" \\
  -o "$HOME/storage/downloads/NEXORA-cloud-backup.nxb" \\
  https://nexora-ai-studio.onrender.com/admin/cloud-backup
```

Restore only into an empty target project database. The restore endpoint is intentionally separate and refuses to overwrite existing project IDs:

```bash
curl --fail-with-body -sS -X POST \\
  -H "Authorization: Bearer $NEXORA_API_TOKEN" \\
  -F "passphrase=$NEXORA_BACKUP_PASSPHRASE" \\
  -F "file=@$HOME/storage/downloads/NEXORA-cloud-backup.nxb" \\
  https://nexora-ai-studio.onrender.com/admin/cloud-restore
unset NEXORA_API_TOKEN NEXORA_BACKUP_PASSPHRASE
```

Keep at least one encrypted copy outside the hosting provider. This manual export/restore is not an automatic scheduled backup; production needs a recurring off-platform backup and a tested isolated restore target.


## Termux hosted acceptance runner

After the authenticated storage smoke and encrypted backup endpoints are deployed, run this phone-friendly script from a clean clone. It prompts for the owner token and backup passphrase without echoing them, checks hosted health/provider readiness, runs the temporary cloud round-trip, and downloads an encrypted backup to Android Downloads (or `~/NEXORA-backups`). It does not send any image/video/voice/music generation request:

```bash
python scripts/termux_release_acceptance.py
```


## Official production release gate (2026-12-10)

The currently deployed Render service is a **preview**, not an official production release. The previous preview deployment and storage smoke test are evidence only for those earlier code revisions; the provider-readiness branch is not deployed. A green branch CI run does not establish live provider readiness or production readiness.

### Verified in the current preview
- Provider integration readiness branch `feature/provider-integration-readiness-fix` passed CI run #231 (114 unit tests; 4 skipped; UI contract and owner migration checks passed). The branch is not deployed.
- Render deployment `dep-dcd79hjm8hqs73e2ehrg` is `live`.
- The service is on Render's Free plan and its configured branch is `feature/scene-image-upload`.
- Supabase reports all four NEXORA tables with RLS enabled. They intentionally have no client policies because the app uses a server-only secret key; do not add public or broad authenticated policies without implementing per-user ownership and authorization.
- The latest Supabase issue scan completed its security, performance, and health checks. Its only finding was the informational RLS-enabled-without-policy lint notice on the four backend-only tables.

### Still blocking an official production release
1. **Production hosting and persistence:** move from the Free preview to an explicitly approved production hosting configuration with persistent/managed storage, capacity, uptime expectations, and a custom production domain. Do not treat Render Free's local filesystem as durable.
2. **Provider validation:** no `FAL_KEY` is configured on the preview and paid-generation switches are not enabled. Image, video, voice, and music generation are code-integrated only; none is certified live until an account owner reviews provider pricing/limits, configures credentials privately, and approves a deliberate test.
3. **Backup recovery:** manual encrypted cloud export exists, but scheduled off-platform backups are not implemented. The last observed archive was only 248 bytes while all four NEXORA tables were empty. A restore drill into a separate isolated target has not been completed. Never test restore against live user data.
4. **Identity and authorization:** the preview uses one shared owner token, not individual user accounts, roles, or project ownership. A production multi-user release requires per-user identity, ownership checks, and authorization tests.
5. **Abuse and resource controls:** current in-process rate limits are not a shared multi-instance rate limiter. Add shared edge/distributed rate limiting, storage quotas, concurrency limits, and operational alerts before public traffic.
6. **Privacy and legal readiness:** publish and review a privacy notice, terms, retention/deletion policy, provider/subprocessor disclosures, and an incident-response contact before accepting public users or uploads.
7. **End-to-end acceptance:** complete Android browser acceptance on the actual target device, including sign-in, project creation, scene editing, media upload, render/download, backup export, and recovery validation on an isolated environment.
8. **Operational readiness:** verify secret rotation, backup schedule/retention, restore ownership, monitoring, deployment rollback, and production support ownership.

### Release rule
Do not announce or label this service as an official production release until every blocker above has evidence recorded and reviewed. A successful build, CI run, deployment, or health endpoint alone is not sufficient. Provider billing or paid hosting must be explicitly reviewed and approved by the responsible adult account owner; keep paid generation disabled until then.


## Free / open-source AI engine foundation

The authenticated-safe `GET /engines` endpoint lists candidate self-hosted engines without downloading models, contacting public APIs, or claiming they are ready. Candidates include Ollama with individually licensed LLMs, ComfyUI with individually licensed image checkpoints, Wan 2.2 for a suitable GPU worker, and Kokoro-82M for supported voice/language packs. Music generation remains unselected pending licence review. See `docs/FREE_AI_ENGINE_ROADMAP.md` for the four-round implementation plan. Paid generation remains disabled by default.


## Round 2 self-hosted Script and Image adapters

NEXORA now has server-side Ollama script-draft and ComfyUI image-job adapters. Configure NEXORA_OLLAMA_BASE_URL / NEXORA_OLLAMA_MODEL and NEXORA_COMFYUI_BASE_URL / NEXORA_COMFYUI_WORKFLOW_JSON / NEXORA_COMFYUI_PROMPT_NODE_ID only in the deployment environment. The ComfyUI workflow must be operator-reviewed; the browser only submits a prompt and scene number. See docs/ROUND2_SCRIPT_IMAGE_SETUP.md. These adapters do not provide GPU compute, download model weights, or call paid providers.
