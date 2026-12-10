# NEXORA Round 4 — Integrated AI Film Pipeline

## What this round connects

The new project endpoint sequence is:

1. `POST /projects/{project_id}/ai/film` — preflight checks, assembles a deterministic script/subtitle draft from the project's saved scene text, queues one ComfyUI image job per scene, requests Kokoro narration, and queues one ACE-Step instrumental music job.
2. `GET /projects/{project_id}/ai/film` — restore the latest pipeline summary after reopening the project.
3. `GET /projects/{project_id}/ai/film/{pipeline_id}` — poll ComfyUI image jobs, save completed images, queue Wan video jobs, save completed videos, retrieve ACE-Step audio, and render the final MP4 when every required stage completes.

The Studio UI includes a Full AI Film Pipeline panel with start, progress, and final MP4 preview/download controls.

## Server-side settings

Round 2:
- `NEXORA_OLLAMA_BASE_URL`, `NEXORA_OLLAMA_MODEL`
- `NEXORA_COMFYUI_BASE_URL`, `NEXORA_COMFYUI_WORKFLOW_JSON`, `NEXORA_COMFYUI_PROMPT_NODE_ID`

Round 3:
- `NEXORA_WAN_BASE_URL`, `NEXORA_WAN_WORKFLOW_JSON`, `NEXORA_WAN_PROMPT_NODE_ID`
- `NEXORA_KOKORO_BASE_URL`, `NEXORA_KOKORO_DEFAULT_VOICE` (and optionally `NEXORA_KOKORO_MODEL`)
- `NEXORA_MUSIC_BASE_URL`

All endpoints must be operator-controlled HTTPS endpoints (localhost HTTP is allowed only for development). Model weights and approved workflow templates must already be installed on the worker. Do not commit secrets, keys, or model files.

## Important language and generation limitations

- The script and SRT assembled by the film pipeline are formatted from the project's existing scene descriptions and narration/subtitle fields. This formatting step does not itself call an LLM or translate text. Use the Round 2 Ollama script tool separately when a generated script draft is needed, then review and place the desired text into the scenes.
- Kokoro language support is limited. The current pipeline preflight blocks voice generation unless the project's `voiceover_language` (or project language fallback) is one of the supported language codes configured in the code. Burmese narration is not supported by this Kokoro path; do not select English unless the narration text is actually English.
- Scene images and Wan clips are generated as separate jobs from the same scene description. The current Wan workflow adapter sets a prompt node; it does not pass the generated image as an image-conditioned input. This is not a true image-to-video conditioning path.
- ACE-Step output is downloaded only through its configured local API's relative `/v1/audio` route. Arbitrary absolute URLs from worker responses are rejected.
- Final MP4 rendering uses the existing FFmpeg renderer and saved project assets. Subtitles are burned in when rendering the integrated pipeline.

## Status and failure behavior

The pipeline stores per-stage job IDs and statuses in the project record so the user can reopen the project and resume polling. Missing engine settings cause preflight to stop before any generation request is submitted. A failed stage marks the pipeline failed; it does not silently switch to a paid provider. The final MP4 is marked complete only after render output is created and saved.

## Deployment reality

This is an orchestration layer, not a free GPU host. Render Free does not provide a dedicated Wan / ComfyUI / ACE-Step GPU worker. The Android phone is not a practical host for these models. A configured endpoint must be a real, operator-controlled worker with the required models, workflow files, memory, and GPU. If no such worker exists, the Studio will show a preflight blocker instead of pretending to generate media.

## Verification boundary

Unit tests cover ACE-Step output URL validation. This PR has not yet been run in CI or on the live Render service. No actual AI generation or final MP4 has been produced by this code change. The live end-to-end acceptance test remains pending until all four private endpoints are configured on a capable worker.
