# NEXORA AI STUDIO

Android/Termux-first multi-agent media production workspace.

## Current capabilities
- FastAPI application and local JSON project storage.
- Four-agent orchestration: Director, Script, Visual/Media, and Editor & QA.
- Scene planning and scene editing APIs.
- JPG, PNG, and WebP scene-image upload with an 8 MB limit.
- Local FFmpeg MP4 rendering and render retrieval.
- Agent workflow readiness checks with persisted QA reports.
- Provider capability registry for image, video, voice, and music.
- Dashboard and API provider status without exposing credentials.
- Dashboard controls for running and viewing the workflow report.

## Run locally
```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/studio`.

## Agent workflow API
- `POST /projects/{project_id}/agents/run` validates scenes, checks FFmpeg availability, records agent readiness, and saves the workflow report.
- `GET /projects/{project_id}/workflow` returns the latest saved report.

The workflow distinguishes completed local checks from capabilities that still need providers. Script generation requires a language-model provider. AI image/video/voice/music generation requires configured media providers. These integrations are not connected by default, and no paid API is called automatically.

## Render requirements
Local MP4 rendering requires FFmpeg and a DejaVu Sans font. Scene durations must be 1–30 seconds. This renderer assembles scene visuals and text; it does not yet generate AI video, narration, music, or subtitle tracks.

## Tests
Run `python -m unittest discover -s tests -v`.

## Safety and privacy
Keep API keys in environment variables or a local `.env` file. Never commit secrets, uploaded media, project data, or exports. Paid provider usage must remain opt-in.

## External provider configuration

External generation is disabled by default. Copy `.env.example` to a local `.env` file, select only supported providers, and keep credentials in environment variables or deployment secrets. Set `NEXORA_ENABLE_EXTERNAL_PROVIDERS=true` only after reviewing provider pricing and limits.

The `GET /providers` endpoint and Dashboard show whether a capability is disabled, missing configuration, or configured but not tested. The registry never returns API keys and never sends generation requests. A `configured_not_tested` status is not a claim that generation works; model-specific generation adapters and end-to-end provider tests are still required.
