# NEXORA Round 3 — Video, Voice and Music Engines

## Added in this round

- **Video:** Wan 2.2 through an operator-owned ComfyUI API endpoint. The server loads an operator-curated workflow JSON and replaces its approved CLIPTextEncode prompt node. For image-to-video workflows it also uploads the selected NEXORA scene image to ComfyUI and replaces the configured LoadImage input for that job. Output polling accepts MP4/WebM signatures and caps downloads at 100 MiB.
- **Voice:** Kokoro-82M through an operator-owned OpenAI-compatible `/v1/audio/speech` endpoint. Output must be a valid WAV and is capped at 25 MiB. The published Kokoro language set does not include Burmese; do not promise Burmese speech from this engine.
- **Music:** ACE-Step 1.5 through its documented asynchronous REST API (`/release_task`, `/query_result`). The current adapter submits original text-to-music jobs and polls status only; output retrieval/asset persistence is intentionally left for Round 4.

## Server-side settings

- `NEXORA_WAN_BASE_URL`: HTTPS ComfyUI endpoint (localhost HTTP only for development).
- `NEXORA_WAN_WORKFLOW_JSON`: admin-curated Wan video API workflow.
- `NEXORA_WAN_PROMPT_NODE_ID`: approved CLIPTextEncode node in that workflow.
- `NEXORA_WAN_IMAGE_NODE_ID`: approved `LoadImage` node in an image-to-video workflow. NEXORA uploads the selected scene image to ComfyUI and replaces this node input for each job; it does not reuse a hard-coded notebook image across projects.
- `NEXORA_KOKORO_BASE_URL`: HTTPS OpenAI-compatible Kokoro server.
- `NEXORA_KOKORO_MODEL`: optional model identifier (defaults to `kokoro`).
- `NEXORA_KOKORO_DEFAULT_VOICE`: voice ID installed on the local Kokoro server.
- `NEXORA_MUSIC_BASE_URL`: HTTPS ACE-Step API endpoint.

Never put endpoint credentials or model files in the browser or source control. No arbitrary browser-supplied workflow is accepted. Redirects are disabled. Paid generation fallback remains off.

## Runtime and licensing notes

- Wan 2.2 is Apache-2.0; actual inference requires a compatible GPU and locally installed weights. A model licence does not provide free hosted compute.
- Kokoro-82M is Apache-2.0; available voice packs/language support must be checked separately. Burmese is not listed in the published supported languages.
- ACE-Step 1.5 repository is MIT-licensed; model/runtime deployment still requires an operator-controlled machine and model files. Its REST API is asynchronous.
- Render Free is not a GPU inference worker, and a phone-only setup does not provide a practical Wan/ACE-Step host.

## Verification boundary

This round adds adapters and unit tests. It does not configure any endpoint, download model weights, execute a generation request, or prove a generated video/audio asset. Catalogue status `configured_not_tested` only means required environment values exist. Real generation and storage acceptance are deferred to Round 4.


## Temporary Kaggle pull-worker mode

For zero-budget Kaggle GPU sessions, use `NEXORA_WAN_EXECUTION_MODE=kaggle_pull` (the application default in this branch) instead of configuring a public ComfyUI endpoint. The Studio queues a scene job; the Kaggle notebook polls the authenticated `/ai/video-worker/next` endpoint over outbound HTTPS, receives the selected scene image and prompt, runs the local ComfyUI workflow, and posts the MP4 to the authenticated completion endpoint. No tunnel or inbound Kaggle port is exposed. Configure Kaggle Secrets `NEXORA_BASE_URL`, `NEXORA_PROJECT_ID`, and `NEXORA_API_TOKEN`, then run notebook Section 10 after Sections 0–5. The Kaggle session must remain active while jobs are processed; it is not a persistent worker.


Worker readiness uses a per-project heartbeat written by the authenticated Kaggle claim endpoint. The Studio reports the worker online only while a heartbeat is newer than 60 seconds; this is a liveness signal, not proof of a successful render. Generated MP4s are retrieved from local project assets first and fall back to private Supabase Storage when the service filesystem does not contain the object.
