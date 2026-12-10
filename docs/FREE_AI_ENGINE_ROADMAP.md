# NEXORA Free / Open-Source AI Engine Roadmap

## Goal
Build one integrated movie-production workflow using open-source software and openly licensed model weights where their licences permit the intended use. Avoid paid generation providers by default. An open-source licence does not guarantee free hosted inference.

## Four implementation rounds
1. **Round 1 — Foundation:** preserve the existing Studio; add a safe candidate catalogue and /engines endpoint; keep paid switches off; record hardware and licence constraints.
2. **Round 2 — Script and image:** add a self-hosted text adapter and ComfyUI image workflow; validate, save, and reopen generated assets.
3. **Round 3 — Video, voice, music:** add a Wan-compatible GPU workflow where hardware exists; add Kokoro only for supported languages; select music only after licence review.
4. **Round 4 — Film pipeline:** connect script → prompts → images → video → voice/music → subtitles → FFmpeg; add resumable jobs, failure recovery, and real output acceptance tests.

## Candidate inventory (not connected or tested)
| Capability | Candidate | Constraint |
|---|---|---|
| Script | Ollama + individually licensed LLM | Runtime MIT; model licences vary; local compute required. |
| Image | ComfyUI + individually licensed checkpoint | ComfyUI GPL-3.0; checkpoint licences vary; GPU required. |
| Video | Wan 2.2 | Apache-2.0 model; documented 5B 720p path needs around 24 GB VRAM. |
| Voice | Kokoro-82M | Apache-2.0 weights; language/voice coverage must be checked. |
| Music | Not selected | Model and training-data commercial-use terms need review. |

## Zero-budget deployment reality
The current Render Free web container is not a dedicated AI GPU worker. The current Android phone is not a practical Wan 2.2 GPU host. Actual AI video generation needs an existing user-controlled GPU machine or a public endpoint whose current terms explicitly permit free generation. If neither exists, NEXORA can still orchestrate editing and FFmpeg, but must not claim that new AI footage can be generated.

## Billing and security defaults
- Keep NEXORA_ENABLE_EXTERNAL_PROVIDERS=false.
- Keep NEXORA_ALLOW_PAID_GENERATION=false.
- Never put API keys in browser code, source control, or chat.
- Never silently fall back to paid services.
- A configured endpoint is not ready until a real generation and asset-save test succeeds.
