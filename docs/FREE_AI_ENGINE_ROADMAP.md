# NEXORA Free / Open-Source AI Engine Roadmap

## Goal
Build one integrated movie-production workflow using open-source software and openly licensed model weights where their licences permit the intended use. Avoid paid generation providers by default. An open-source licence does not guarantee free hosted inference.

## Four implementation rounds
1. **Round 1 — Foundation:** safe candidate catalogue and /engines endpoint; paid switches remain off.
2. **Round 2 — Script and image:** add Ollama script generation and ComfyUI image generation through operator-configured self-hosted endpoints. Generated scripts are stored as project drafts; completed images are validated, stored in the project asset layer, and attached to scenes.
3. **Round 3 — Video, voice, music:** add a Wan-compatible GPU workflow where hardware exists; add Kokoro only for supported languages; select music only after licence review.
4. **Round 4 — Film pipeline:** connect script → prompts → images → video → voice/music → subtitles → FFmpeg; add resumable jobs, failure recovery, and real output acceptance tests.

## Round 2 configuration (server-side only)
- NEXORA_OLLAMA_BASE_URL: operator-owned Ollama endpoint (HTTPS, or localhost HTTP for development).
- NEXORA_OLLAMA_MODEL: model already installed on that Ollama server.
- NEXORA_COMFYUI_BASE_URL: operator-owned ComfyUI endpoint (HTTPS, or localhost HTTP for development).
- NEXORA_COMFYUI_WORKFLOW_JSON: admin-curated ComfyUI API workflow JSON. Do not accept arbitrary workflows from browser requests.
- NEXORA_COMFYUI_PROMPT_NODE_ID: node ID of the approved CLIPTextEncode prompt node.

No model is automatically downloaded. No API key is requested from the user or embedded in browser code. No public endpoint is assumed free. ComfyUI workflow templates and model checkpoints must be reviewed before use.

## Zero-budget deployment reality
The current Render Free web container is not a dedicated AI GPU worker. The current Android phone is not a practical Wan 2.2 GPU host. Real image/video generation needs an existing user-controlled machine with sufficient resources or a public endpoint whose current terms explicitly permit free generation. If neither exists, NEXORA can still orchestrate editing and FFmpeg, but must not claim new AI media can be generated.

## Billing and security defaults
- Keep NEXORA_ENABLE_EXTERNAL_PROVIDERS=false.
- Keep NEXORA_ALLOW_PAID_GENERATION=false.
- Never put API keys in browser code, source control, or chat.
- Never silently fall back to paid services.
- Configured endpoints are not ready until real generation and asset-save tests pass.
