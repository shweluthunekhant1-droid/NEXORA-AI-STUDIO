# Android / Termux Acceptance — Personal v1

This is the manual device check for the private creator studio. It complements (does not replace) CI.

## Current preview target

The current Render preview URL is:

`https://nexora-provider-readiness-preview.onrender.com`

The hosted acceptance runner uses this URL by default. If intentionally testing a different reviewed deployment, set `NEXORA_BASE_URL` in the local Termux environment. Never put credentials in that variable or in a URL.

## Safety before updating

Use the existing clone. Do not run reset, clean, or overwrite local files.

```bash
cd ~/NEXORA-AI-STUDIO || exit 1
git status --short --branch
```

If the status shows local modifications or untracked work you need, stop and back it up before pulling. If it is clean:

```bash
git fetch origin
git checkout feature/provider-integration-readiness-fix
git pull --ff-only origin feature/provider-integration-readiness-fix
git log -1 --oneline
```

## Install local runtime

```bash
pkg update -y
pkg install -y python ffmpeg fontconfig
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The API-to-render integration test uses Starlette's TestClient transport package as well:

```bash
python -m pip install httpx2
python -m unittest discover -s tests -p 'test_agent_to_render_api.py' -v
```

Expected automated result: one test passes. The test creates an isolated temporary project, runs agent readiness checks, formats scene metadata into a script/SRT, renders a 720×1280 H.264 TikTok MP4, downloads it through the API, and verifies the saved project. It does not call an AI provider and does not generate original AI footage.

## Start the local studio

In a Termux session:

```bash
cd ~/NEXORA-AI-STUDIO || exit 1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Keep this session running. Open Android Chrome and visit http://127.0.0.1:8000/studio.

Local development authentication is off by default. Do not expose this development server to the public internet.

## Phone browser acceptance checklist

1. The page loads and shows SYSTEM ONLINE.
2. Create a test project with a short title, a simple idea, and language code en or my.
3. Open the project from My Projects. Confirm the scene editor appears and the project remains after refreshing the page.
4. Change the scene's visual description and subtitle. Use Save Scene Changes, refresh, reopen, and confirm the edits persist.
5. Select TikTok Reels 9:16 vertical, choose Video only, enable burned subtitles, and tap Save Output Choices. Close and reopen the project to confirm the platform selection is restored.
6. In a scene, choose a short MP4 clip (under 100 MB) with the Scene Video picker. Wait for the upload confirmation and verify the inline preview plays. The renderer uses that uploaded clip instead of the scene image; the source clip's embedded audio is muted.
7. Use Generate Script Draft and confirm the SRT download link appears. The draft formats the text already entered; it is not AI copywriting or translation.
8. Use Run Agent Workflow. Confirm the QA report appears. A Visual/Media status of provider_required is expected while no generation provider is connected.
9. Use Export Selected Video. Wait for the export-ready message, then tap Download selected MP4.
10. Open the downloaded MP4 in the phone's video player. Confirm it plays, is portrait, and the subtitle is readable. Also verify the file appears in Android Downloads.
11. Return to the project, select YouTube Standard 16:9 or Facebook Feed 1:1, export a second sample, and check the orientation/crop.

## Record the result

Record the Android model, Android version, browser, selected format, whether project changes survived refresh, whether MP4 downloaded, whether it played, and any error text. Never share the access token, .env, Supabase secret, or private media publicly.

## Known limitations during this acceptance

- CI has an automated temporary-project → agents → script/SRT → TikTok MP4 → download/ffprobe test. CI does not prove the UI behaves correctly on a physical phone.
- The default Script Agent formats the user's scene metadata; it does not produce original AI copywriting or translations.
- The Visual/Media agent reports provider_required until a compatible provider is configured and separately tested.
- The renderer creates a designed scene card from text when no image/video is uploaded. It does not create AI video footage.
- Local filesystem mode is the default. Supabase mode still needs live private-project and private-media smoke tests before it is used as the primary store.
- Do not use this local development server as a public production deployment.

## Hosted cloud storage acceptance

Run the authenticated cloud smoke request from Termux. Keep the token in a shell variable and never share it:

```bash
read -s NEXORA_API_TOKEN
export NEXORA_API_TOKEN
curl --fail-with-body -sS -X POST \\
  -H "Authorization: Bearer $NEXORA_API_TOKEN" \\
  https://nexora-provider-readiness-preview.onrender.com/admin/storage-smoke
unset NEXORA_API_TOKEN
```

Expected response: `status=passed`; every check true, including `temporary_data_removed=true`. A 401 means sign in or verify the token locally in Render's environment settings; do not paste the token into chat. A 403 means the service is not running with authentication enabled. A 502 means inspect the non-secret error and confirm no temporary object remains in the private bucket.

This hosted check validates one temporary database row and one tiny media object. It does not replace the full large-video transfer or off-platform backup/restore drills.

## One-command hosted cloud acceptance from Termux

Once the latest deployment is live, run:

```bash
python scripts/termux_release_acceptance.py
```

The script prompts privately for the owner token and backup passphrase. It verifies the cloud health response, reads provider readiness without generating media, runs the temporary project/media write-read-restore-cleanup test, and downloads an encrypted cloud backup to Android Downloads. It does not overwrite or restore production data. Keep the backup passphrase separately; without it, the encrypted backup cannot be recovered.
```
