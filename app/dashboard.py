from datetime import datetime, timezone
from pathlib import Path
import re
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse

router = APIRouter()
PAGE = Path(__file__).parent / "static" / "index.html"
ROUND4_JS = Path(__file__).parent / "static" / "round4.js"


@router.get("/studio")
def studio():
    page = PAGE.read_text(encoding="utf-8")
    page = page.replace("</body>", '<script src="/studio-round4.js" defer></script>\n</body>')
    return HTMLResponse(page)


@router.get("/studio-round4.js")
def studio_round4_js():
    return FileResponse(ROUND4_JS, media_type="application/javascript")


def _project_context(project_id: str):
    from app import main
    path = main.project_path(project_id)
    project = main.read_project(path)
    return main, path, project


def _request_id():
    return uuid.uuid4().hex


def _save_generated_asset(main, project_id: str, extension: str, data: bytes, kind: str) -> str:
    safe_id = str(uuid.UUID(project_id))
    if kind == "video":
        types = main.VIDEO_TYPES
        max_size = main.MAX_VIDEO_SIZE
        route = "video-assets"
    else:
        types = main.AUDIO_TYPES
        max_size = main.MAX_AUDIO_SIZE
        route = "audio-assets"
    if extension not in types or not data or len(data) > max_size:
        raise HTTPException(status_code=413, detail="Generated media is empty, unsupported, or exceeds the project limit.")
    if main.persistence.supabase_enabled() and len(data) > main.storage.MAX_OBJECT_SIZE:
        raise HTTPException(status_code=413, detail="Generated media exceeds the private cloud storage per-file limit.")
    main.enforce_project_quota(safe_id, len(data))
    filename = f"{uuid.uuid4().hex}.{extension}"
    folder = main.ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    try:
        main.storage.upload_object(safe_id, filename, data, types[extension])
    except main.storage.StorageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    destination = folder / filename
    temporary = destination.with_suffix(destination.suffix + ".part")
    temporary.write_bytes(data)
    temporary.replace(destination)
    return f"/projects/{safe_id}/{route}/{filename}"


async def _json_body(request: Request) -> dict:
    try:
        value = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="A valid JSON request body is required.") from None
    if not isinstance(value, dict):
        raise HTTPException(status_code=400, detail="A JSON object is required.")
    return value


@router.get("/projects/{project_id}/ai/film/jobs")
def list_film_jobs(project_id: str):
    _, _, project = _project_context(project_id)
    return {"jobs": project.get("open_source_jobs", [])}


@router.get("/projects/{project_id}/ai/video-worker/readiness")
async def wan_worker_readiness(project_id: str):
    """Check the private worker without starting a video generation."""
    from app.providers.round3_media_adapters import check_wan_worker
    from app.providers.open_source_adapters import OpenSourceAdapterError
    _project_context(project_id)
    try:
        return await check_wan_worker()
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None

@router.post("/projects/{project_id}/ai/video")
async def queue_film_video(project_id: str, request: Request):
    from app.providers.round3_media_adapters import submit_wan_video
    from app.providers.open_source_adapters import OpenSourceAdapterError

    main, path, project = _project_context(project_id)
    body = await _json_body(request)
    scene_number = body.get("scene_number")
    prompt = body.get("prompt")
    if isinstance(scene_number, bool) or not isinstance(scene_number, int):
        raise HTTPException(status_code=422, detail="A valid scene_number is required.")
    if not isinstance(prompt, str) or not 3 <= len(prompt.strip()) <= 3000:
        raise HTTPException(status_code=422, detail="Video prompt must contain 3 to 3000 characters.")
    scene = next((item for item in project.get("scenes", []) if int(item.get("scene", 0)) == scene_number), None)
    if scene is None:
        raise HTTPException(status_code=404, detail="Target scene was not found.")
    try:
        provider_id = await submit_wan_video(prompt.strip())
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    request_id = _request_id()
    job = {
        "request_id": request_id, "capability": "video", "engine": "wan2.2",
        "provider_prompt_id": provider_id, "scene_number": scene_number,
        "prompt": prompt.strip(), "attempt": 1, "max_attempts": 3,
        "poll_count": 0, "status": "queued", "created_at": datetime.now(timezone.utc).isoformat(),
    }
    jobs = project.setdefault("open_source_jobs", [])
    jobs.append(job)
    project["open_source_jobs"] = jobs[-30:]
    main.save_project(path, project)
    return {"status": "queued", "request_id": request_id, "engine": "wan2.2", "scene": scene_number}


@router.get("/projects/{project_id}/ai/video/{request_id}")
async def poll_film_video(project_id: str, request_id: str):
    from app.providers.round3_media_adapters import get_wan_video
    from app.providers.open_source_adapters import OpenSourceAdapterError

    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid video job ID.")
    main, path, project = _project_context(project_id)
    job = next((item for item in project.get("open_source_jobs", [])
                if item.get("request_id") == request_id and item.get("capability") == "video"), None)
    if not job:
        raise HTTPException(status_code=404, detail="Video job was not found.")
    if job.get("status") == "completed":
        return {"status": "completed", "request_id": request_id, "scene": job.get("scene_number"), "video_url": job.get("video_url")}
    try:
        output = await get_wan_video(job.get("provider_prompt_id", ""))
        if output is None:
            job.update({"status": "processing", "poll_count": int(job.get("poll_count", 0)) + 1,
                        "last_checked_at": datetime.now(timezone.utc).isoformat()})
            main.save_project(path, project)
            return {"status": "processing", "request_id": request_id, "poll_count": job["poll_count"]}
        extension, data = output
        video_url = _save_generated_asset(main, project_id, extension, data, "video")
        scene = next((item for item in project.get("scenes", [])
                      if int(item.get("scene", 0)) == int(job.get("scene_number", 0))), None)
        if scene is None:
            raise HTTPException(status_code=404, detail="Target scene no longer exists.")
        scene["video"] = video_url
        scene["video_source"] = "wan2.2"
        job.update({"status": "completed", "video_url": video_url, "size_bytes": len(data),
                    "completed_at": datetime.now(timezone.utc).isoformat()})
        main.save_project(path, project)
        return {"status": "completed", "request_id": request_id, "scene": job["scene_number"], "video_url": video_url, "size_bytes": len(data)}
    except OpenSourceAdapterError as exc:
        job.update({"status": "failed", "error": str(exc)[:300],
                    "failed_at": datetime.now(timezone.utc).isoformat()})
        main.save_project(path, project)
        return {"status": "failed", "request_id": request_id, "error": str(exc)[:300],
                "attempt": int(job.get("attempt", 1))}


@router.post("/projects/{project_id}/ai/video/{request_id}/retry")
async def retry_film_video(project_id: str, request_id: str):
    """Retry a failed Wan job up to three total provider submissions."""
    from app.providers.round3_media_adapters import submit_wan_video
    from app.providers.open_source_adapters import OpenSourceAdapterError
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid video job ID.")
    main, path, project = _project_context(project_id)
    job = next((item for item in project.get("open_source_jobs", []) if item.get("request_id") == request_id and item.get("capability") == "video"), None)
    if not job:
        raise HTTPException(status_code=404, detail="Video job was not found.")
    if job.get("status") != "failed":
        raise HTTPException(status_code=409, detail="Only failed video jobs can be retried.")
    attempt = int(job.get("attempt", 1))
    max_attempts = min(3, max(1, int(job.get("max_attempts", 3))))
    prompt = job.get("prompt")
    if attempt >= max_attempts:
        raise HTTPException(status_code=409, detail="The video job reached its retry limit.")
    if not isinstance(prompt, str) or not 3 <= len(prompt.strip()) <= 3000:
        raise HTTPException(status_code=409, detail="The saved video prompt is unavailable; start a new job.")
    try:
        provider_id = await submit_wan_video(prompt.strip())
    except OpenSourceAdapterError as exc:
        job["retry_error"] = str(exc)[:300]
        job["last_retry_at"] = datetime.now(timezone.utc).isoformat()
        main.save_project(path, project)
        raise HTTPException(status_code=503, detail=str(exc)) from None
    job.update({
        "provider_prompt_id": provider_id, "status": "queued", "attempt": attempt + 1,
        "poll_count": 0, "error": None, "retry_error": None,
        "last_retry_at": datetime.now(timezone.utc).isoformat(),
    })
    main.save_project(path, project)
    return {"status": "queued", "request_id": request_id, "engine": "wan2.2", "attempt": attempt + 1, "max_attempts": max_attempts}

@router.post("/projects/{project_id}/ai/voice")
async def generate_film_voice(project_id: str, request: Request):
    from app.providers.round3_media_adapters import generate_kokoro_voice
    from app.providers.open_source_adapters import OpenSourceAdapterError

    main, path, project = _project_context(project_id)
    body = await _json_body(request)
    text = body.get("text")
    voice = body.get("voice")
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000:
        raise HTTPException(status_code=422, detail="Voice text must contain 1 to 4000 characters.")
    if voice is not None and not isinstance(voice, str):
        raise HTTPException(status_code=422, detail="Voice must be a string.")
    try:
        extension, data = await generate_kokoro_voice(text, voice)
        audio_url = _save_generated_asset(main, project_id, extension, data, "audio")
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    project.setdefault("audio", {})["voiceover"] = audio_url
    main.save_project(path, project)
    return {"status": "completed", "engine": "kokoro", "audio_url": audio_url, "size_bytes": len(data)}


@router.post("/projects/{project_id}/ai/music")
async def queue_film_music(project_id: str, request: Request):
    from app.providers.round3_media_adapters import submit_ace_music
    from app.providers.open_source_adapters import OpenSourceAdapterError

    main, path, project = _project_context(project_id)
    body = await _json_body(request)
    prompt = body.get("prompt")
    duration = body.get("duration_seconds", 30)
    if not isinstance(prompt, str) or not 3 <= len(prompt.strip()) <= 2000:
        raise HTTPException(status_code=422, detail="Music prompt must contain 3 to 2000 characters.")
    if isinstance(duration, bool) or not isinstance(duration, int) or not 10 <= duration <= 180:
        raise HTTPException(status_code=422, detail="Music duration must be between 10 and 180 seconds.")
    try:
        provider_id = await submit_ace_music(prompt.strip(), duration)
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    request_id = _request_id()
    job = {
        "request_id": request_id, "capability": "music", "engine": "ace-step-1.5",
        "provider_task_id": provider_id, "status": "queued",
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    jobs = project.setdefault("open_source_jobs", [])
    jobs.append(job)
    project["open_source_jobs"] = jobs[-30:]
    main.save_project(path, project)
    return {"status": "queued", "request_id": request_id, "engine": "ace-step-1.5"}


@router.get("/projects/{project_id}/ai/music/{request_id}")
async def poll_film_music(project_id: str, request_id: str):
    from app.providers.round3_media_adapters import get_ace_music_status, get_ace_music_audio
    from app.providers.open_source_adapters import OpenSourceAdapterError

    if not __import__("re").fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid music job ID.")
    main, path, project = _project_context(project_id)
    job = next((item for item in project.get("open_source_jobs", [])
                if item.get("request_id") == request_id and item.get("capability") == "music"), None)
    if not job:
        raise HTTPException(status_code=404, detail="Music job was not found.")
    if job.get("status") == "completed":
        return {"status": "completed", "request_id": request_id, "audio_url": job.get("audio_url")}
    try:
        result = await get_ace_music_status(job.get("provider_task_id", ""))
        if result.get("status") == "failed":
            job.update({"status": "failed", "error": "ACE-Step music task failed."})
            main.save_project(path, project)
            return {"status": "failed", "request_id": request_id}
        if result.get("status") != "completed":
            return {"status": "processing", "request_id": request_id}
        output = await get_ace_music_audio(job.get("provider_task_id", ""))
        if output is None:
            return {"status": "processing", "request_id": request_id}
        extension, data = output
        audio_url = _save_generated_asset(main, project_id, extension, data, "audio")
        project.setdefault("audio", {})["music"] = audio_url
        job.update({"status": "completed", "audio_url": audio_url, "size_bytes": len(data)})
        main.save_project(path, project)
        return {"status": "completed", "request_id": request_id, "audio_url": audio_url, "size_bytes": len(data)}
    except OpenSourceAdapterError as exc:
        job.update({"status": "failed", "error": str(exc)[:300]})
        main.save_project(path, project)
        raise HTTPException(status_code=502, detail=str(exc)) from None
