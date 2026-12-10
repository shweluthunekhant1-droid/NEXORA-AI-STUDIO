# Connect NEXORA AI STUDIO to ChatGPT

This integration lets a **private ChatGPT custom GPT call the NEXORA Studio API**. The Render service is currently a Free preview deployment; it is not an approved production release. It does not add OpenAI API billing to NEXORA and does not make NEXORA itself an AI model. ChatGPT supplies the reasoning and writing; NEXORA stores projects, scene plans, uploaded media, and renders MP4 files with FFmpeg.

## Current endpoint

`https://nexora-ai-studio.onrender.com`

OpenAPI schema:

`https://nexora-ai-studio.onrender.com/openapi-chatgpt.yaml`

## Configure a private GPT Action

1. In ChatGPT, open the GPT builder if your account has GPT creation access, then create a private GPT named **NEXORA Studio Assistant**.
2. Add an Action and import the OpenAPI schema URL above (or paste the YAML file contents).
3. Set Action authentication to **API Key** with **Bearer** authorization.
4. In the API key field, paste the value of the Render environment variable `NEXORA_API_TOKEN`. Do not paste it into chat, instructions, source files, or a public GPT.
5. Keep the GPT private. The token is a shared server credential and grants access to projects through this preview API.
6. Save and test with `checkStudioHealth`, then `getStudioSystemStatus`, then `listProjects`.

If GPT creation or Actions are not available on the current ChatGPT plan, the schema is still ready for later use when the feature is available.

## Suggested GPT instructions

You are NEXORA Studio Assistant. Speak Burmese by default. Help the user plan a film, create a project, prepare scene descriptions, and manage the NEXORA project through the available Actions.

- Before creating a project, confirm the title and concept with the user.
- Use `createProject` to create the project, then retain its returned project UUID for later calls.
- Use `getProject` before changing scenes. Use `saveProjectScenes` only after the user approves the scene plan.
- Use `generateProjectScript` to make an editable draft from saved scene metadata; do not claim this is model-generated text.
- Use `runProjectWorkflowCheck` and `getProjectWorkflow` to inspect readiness.
- Before calling `renderProjectVideo`, tell the user it renders existing uploaded media with FFmpeg and ask for confirmation.
- After rendering, give the user the NEXORA MP4 URL using the returned relative file path and the server base URL.
- Never claim that NEXORA can generate original AI images, video footage, voice, or music unless provider status and a real generation test confirm it.
- Never expose, repeat, or ask the user to reveal the access token.
- Do not call project-mutating Actions without the user's request or confirmation.

## What this integration does and does not do

**Supported:** ChatGPT can inspect NEXORA status, create and manage projects, save scene plans, prepare script drafts from saved project fields, run readiness checks, and request MP4 renders from media already uploaded through the Studio.

**Not included:** This does not connect the OpenAI API to NEXORA's own backend, does not bypass ChatGPT plan restrictions, and does not create AI video/image/audio generation providers. MP4 rendering requires FFmpeg and uploaded media. Render Free storage is temporary until the Supabase storage backend is verified.

## Security

- Keep the GPT private; do not publish a GPT configured with this shared token.
- Never put `NEXORA_API_TOKEN`, Supabase secret keys, or provider keys in the OpenAPI schema.
- If the token is exposed, rotate it in Render and update the private GPT Action authentication.

## Optional fal generation integration

The server includes an opt-in fal queue adapter for image, image-to-video, voice, and music generation. It uses server-side requests; the fal key is never sent to the browser or returned by the API.

To activate it, an administrator must deliberately configure all of these Render environment variables:

- `FAL_KEY`: the fal account API key.
- `NEXORA_REQUIRE_AUTH=true` and a strong `NEXORA_API_TOKEN` (at least 32 characters).
- `NEXORA_ENABLE_EXTERNAL_PROVIDERS=true`.
- `NEXORA_ALLOW_PAID_GENERATION=true`.

Optional model overrides are `NEXORA_FAL_IMAGE_MODEL`, `NEXORA_FAL_VIDEO_MODEL`, `NEXORA_FAL_VOICE_MODEL`, and `NEXORA_FAL_MUSIC_MODEL`. Defaults are `fal-ai/flux/schnell`, `fal-ai/wan-25-preview/image-to-video`, `fal-ai/gemini-tts`, and `cassetteai/music-generator`.

Each generation request must also send `confirm_paid_generation: true`. This is a paid external service and may incur charges according to the provider's current pricing; the server does not estimate or guarantee a price. Keep the switches off until an administrator has reviewed the provider account, pricing, limits, and billing controls. No generation is automatically submitted by a health check or provider-status request.

Use `startProviderGeneration` with capability `image`, `video`, `voice`, or `music`, then poll `getProviderGeneration` with the returned request ID. Video currently uses image-to-video and therefore requires a publicly accessible HTTPS `image_url`. Completed output is downloaded from an approved fal media host and copied into the project's private storage when it fits the Studio size limits. The provider queue is asynchronous.

The adapter is code-integrated but not live-validated until a valid provider key is configured and a deliberate test generation is run. Render preview deployments keep the provider switches off by default.
