# NEXORA Free / Open-Source AI Engine Roadmap

## Goal
Build one integrated film-production workflow using open-source software and model weights whose licences permit the intended use. Avoid paid generation providers by default. An open-source licence does not guarantee free hosted inference.

## Four implementation rounds
1. **Round 1 — Foundation:** safe candidate catalogue and `/engines` endpoint; paid switches remain off.
2. **Round 2 — Script and image:** Ollama script generation and ComfyUI image generation through operator-configured self-hosted endpoints. Generated scripts are stored as project drafts; completed images are validated, stored in the project asset layer, and attached to scenes.
3. **Round 3 — Video, voice, music:** Wan 2.2 ComfyUI workflow adapter; Kokoro OpenAI-compatible speech adapter; ACE-Step asynchronous music task adapter. See `docs/ROUND3_VIDEO_VOICE_MUSIC_SETUP.md`.
4. **Round 4 — Film pipeline:** add project APIs and Studio controls to assemble scene-based script/SRT drafts, queue ComfyUI images, queue Wan clips after images complete, generate Kokoro narration, retrieve ACE-Step music, save media, and render a subtitled MP4 with FFmpeg. See `docs/ROUND4_INTEGRATED_FILM_PIPELINE.md`.

## Round 2 configuration (server-side only)
- `NEXORA_OLLAMA_BASE_URL`: operator-owned Ollama endpoint (HTTPS, or localhost HTTP for development).
- `NEXORA_OLLAMA_MODEL`: model already installed on that Ollama server.
- `NEXORA_COMFYUI_BASE_URL`: operator-owned ComfyUI endpoint (HTTPS, or localhost HTTP for development).
- `NEXORA_COMFYUI_WORKFLOW_JSON`: admin-curated ComfyUI API workflow JSON. Do not accept arbitrary workflows from browser requests.
- `NEXORA_COMFYUI_PROMPT_NODE_ID`: node ID of the approved CLIPTextEncode prompt node.

## Zero-budget deployment reality
The Render Free web container is not a dedicated AI GPU worker. The current Android phone is not a practical Wan 2.2 / ACE-Step GPU host. Real generation needs an existing user-controlled machine with sufficient resources or a public endpoint whose current terms explicitly permit free generation. If neither exists, NEXORA must report the engine as unavailable rather than imply media was generated.

## Billing and security defaults
- Keep `NEXORA_ENABLE_EXTERNAL_PROVIDERS=false`.
- Keep `NEXORA_ALLOW_PAID_GENERATION=false`.
- Never put API keys in browser code, source control, or chat.
- Never silently fall back to paid services.
- Configured endpoints are not ready until real generation and asset-save tests pass.
