# Connect NEXORA AI STUDIO to ChatGPT

This integration lets a **private ChatGPT custom GPT call the NEXORA Studio API**. It does not add OpenAI API billing to NEXORA and does not make NEXORA itself an AI model. ChatGPT supplies the reasoning and writing; NEXORA stores projects, scene plans, uploaded media, and renders MP4 files with FFmpeg.

## Current endpoint

`https://nexora-ai-studio-preview-lfm4.onrender.com`

OpenAPI schema:

`https://nexora-ai-studio-preview-lfm4.onrender.com/openapi-chatgpt.yaml`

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
- Use `createScriptDraft` to make an editable draft from saved scene metadata; do not claim this is model-generated text.
- Use `runProductionReadinessCheck` and `getProductionWorkflow` to inspect readiness.
- Before calling `renderProjectMP4`, tell the user it renders existing uploaded media with FFmpeg and ask for confirmation.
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
