# NEXORA provider connection map

This document records the server-side settings used by the provider adapters. Values are secrets or operator-specific configuration and must never be committed.

## fal.ai (paid external provider)

Required:
- `FAL_KEY`
- `NEXORA_ENABLE_EXTERNAL_PROVIDERS=true`
- `NEXORA_ALLOW_PAID_GENERATION=true`

The two safety switches are intentionally independent. The Studio also requires explicit per-request confirmation. Do not enable either switch until the owner has supplied a valid fal key and approved possible charges.

Optional model overrides:
- `NEXORA_FAL_IMAGE_MODEL`
- `NEXORA_FAL_VIDEO_MODEL`
- `NEXORA_FAL_VOICE_MODEL`
- `NEXORA_FAL_MUSIC_MODEL`

## Wan 2.2 through ComfyUI

Required:
- `NEXORA_WAN_BASE_URL` — HTTPS URL of an operator-controlled ComfyUI API or authenticated gateway.
- `NEXORA_WAN_WORKFLOW_JSON` — approved ComfyUI API-format workflow JSON.
- `NEXORA_WAN_PROMPT_NODE_ID` — node whose text input receives the prompt.

Optional Basic Auth:
- `NEXORA_WAN_API_USERNAME`
- `NEXORA_WAN_API_PASSWORD`

The username and password must be set together. The readiness route checks GPU visibility, queue state, workflow node availability, and selected model names. It does not prove model weights or a successful video render; a real generation test remains required.

## Kokoro voice

Required:
- `NEXORA_KOKORO_BASE_URL` — HTTPS OpenAI-compatible speech endpoint.
- `NEXORA_KOKORO_DEFAULT_VOICE` — installed voice name.
- `NEXORA_KOKORO_MODEL` — optional; defaults to `kokoro`.

Optional Basic Auth:
- `NEXORA_KOKORO_API_USERNAME`
- `NEXORA_KOKORO_API_PASSWORD`

Kokoro's supported-language and voice-pack limits must be checked before presenting it as a Burmese voice solution.

## ACE-Step music

Required:
- `NEXORA_MUSIC_BASE_URL` — HTTPS ACE-Step REST API base URL.

Optional Basic Auth:
- `NEXORA_MUSIC_API_USERNAME`
- `NEXORA_MUSIC_API_PASSWORD`

## Kaggle GPU boundary

`notebooks/NEXORA_Kaggle_Wan22.ipynb` is a one-shot notebook. It runs ComfyUI on localhost, generates a clip, and saves the MP4 to Kaggle output. It does not create a public API, persistent worker, or automatic Render connection. A temporary authenticated gateway and a live Kaggle session are required before Render can call that GPU. Never expose raw ComfyUI without authentication.

## Security

All open-source AI worker routes require Studio server authentication. Worker credentials are read only from server environment variables. Provider readiness never returns credential values. No provider is reported as live-tested until a real endpoint and media output have been verified.
