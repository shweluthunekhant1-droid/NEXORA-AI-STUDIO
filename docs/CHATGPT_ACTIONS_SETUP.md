# Connect NEXORA to ChatGPT with Actions

## What this integration does

ChatGPT acts as NEXORA's conversational director: it can create a project, turn the user's brief into editable scene descriptions, save scenes, inspect provider readiness, recover generation-job metadata, and request a render. NEXORA stores project state and performs its own media workflows.

This is a ChatGPT Actions connection, not an embedded ChatGPT model inside the NEXORA server. It does not require an OpenAI API key. OpenAI API calls are separately billed and are not activated by this setup.

## Current schema

Import this OpenAPI schema into a ChatGPT Action:

`https://nexora-provider-readiness-preview.onrender.com/openapi-chatgpt.yaml`

The schema's server is currently the NEXORA free preview:
`https://nexora-provider-readiness-preview.onrender.com`

## Authentication

The Action uses HTTP Bearer authentication. In the GPT Action's authentication settings, choose API Key and Bearer.

Use the NEXORA server's `NEXORA_API_TOKEN` value as the secret. Do not paste it into chat, prompts, source control, screenshots, or public issues. If the token is not available to the account owner, rotate it in the hosting provider's private environment settings and then update the Action secret. Never retrieve or expose a deployed secret through an API response.

The API schema and health endpoint are public. Project and media operations require the bearer token.

## Recommended GPT instructions

Use these operating rules in the GPT's instructions:

- Speak Burmese by default when the user speaks Burmese; preserve technical terms with short Burmese explanations.
- Before creating a project, collect the title, story idea, and preferred language if any are missing.
- Use NEXORA project and scene APIs for actual saved work; do not claim that a draft is saved unless the API confirms it.
- Preserve the user's story and style. Treat generated scripts and scene plans as editable drafts requiring user review.
- Check `/providers` before offering external media generation. A provider marked configured-but-not-tested is not live-verified.
- Never start a potentially chargeable generation request without the user's explicit approval for that particular request. Only then set `confirm_paid_generation=true`.
- Do not claim AI video footage was generated when NEXORA only rendered uploaded media with FFmpeg.
- After a render request, use the returned file path and status; do not claim a downloadable MP4 exists unless the render endpoint confirms success.
- Never expose API tokens, provider credentials, private queue URLs, or hidden deployment secrets.

## What works without enabling paid providers

Project creation, scene editing, script formatting from saved scene data, provider readiness checks, job metadata recovery, and local FFmpeg rendering of user-supplied media are separate from external generation. Actual AI image/video/voice/music generation remains unavailable until a provider is configured and the required server-side safety switches are explicitly enabled.

## Preview limitations

This schema currently points to a free preview service. Its local filesystem is temporary and may be cleared on restart or redeploy. Do not store important or private work there. Before public release, move the Action server URL to a production domain backed by persistent storage, then update the schema and re-import it in the GPT Action.

## Troubleshooting

- **401**: The Action bearer token does not match the server's configured `NEXORA_API_TOKEN`.
- **403**: The endpoint requires authentication or the server's auth mode is not configured for the requested operation.
- **409**: The selected provider capability is disabled, unsupported, or not configured.
- **428**: Per-request confirmation for potentially chargeable generation was not supplied.
- **503**: A required server secret or backend service is missing; check the hosting environment privately.
