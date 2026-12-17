import base64
import json
import os
import re
import secrets
import shutil
import tempfile
import uuid
import time
import mimetypes
from urllib.parse import urlparse

import httpx
from collections import deque
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, UploadFile, File, Request, Form
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from app.agents.core import AGENTS, create_plan, run_agent_workflow
from app.agents.script import build_script, to_srt
from app.dashboard import router as dashboard_router
from app.rendering import (
    render_project, render_audio_mix, build_render_readiness, verify_rendered_video,
)
from app.providers import provider_status, fal_queue
from app.providers.open_source_catalog import open_source_engine_status
from app.providers.open_source_adapters import (
    OpenSourceAdapterError, generate_script, submit_comfy_image, get_comfy_image,
)
from app.providers.round3_media_adapters import (
    submit_wan_video, get_wan_video, check_wan_worker,
    generate_kokoro_voice, submit_ace_music, get_ace_music_status, get_ace_music_audio,
)
from app.media import AUDIO_TYPES, VIDEO_TYPES, detect_audio_extension, detect_video_extension
from app.media_tools import MediaToolError, normalize_audio, optimize_image_bytes
from app import persistence, storage, cloud_backup, identity

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("NEXORA_DATA_DIR", str(ROOT / "data"))).expanduser()
PROJECTS = DATA_DIR / "projects"
ASSETS = DATA_DIR / "assets"
EXPORTS = Path(os.environ.get("NEXORA_EXPORTS_DIR", str(DATA_DIR / "exports"))).expanduser()
PROJECTS.mkdir(parents=True, exist_ok=True)
ASSETS.mkdir(parents=True, exist_ok=True)
EXPORTS.mkdir(parents=True, exist_ok=True)

MAX_IMAGE_SIZE = 8 * 1024 * 1024
MAX_AUDIO_SIZE = 25 * 1024 * 1024
MAX_VIDEO_SIZE = 100 * 1024 * 1024
DEFAULT_PROJECT_STORAGE_LIMIT = 1024 * 1024 * 1024
RATE_WINDOWS = {}
RATE_WINDOW_SECONDS = 60


def project_storage_limit() -> int:
    try:
        return max(1, int(os.environ.get(
            "NEXORA_PROJECT_STORAGE_LIMIT_BYTES",
            str(DEFAULT_PROJECT_STORAGE_LIMIT)
        )))
    except ValueError:
        return DEFAULT_PROJECT_STORAGE_LIMIT


def enforce_project_quota(project_id: str, incoming_bytes: int) -> None:
    folder = ASSETS / str(uuid.UUID(project_id))
    current = 0
    if folder.is_dir():
        for item in folder.rglob("*"):
            if item.is_file():
                try:
                    current += item.stat().st_size
                except OSError:
                    continue
    limit = project_storage_limit()
    if current + incoming_bytes > limit:
        raise HTTPException(
            status_code=413,
            detail=f"Project storage quota exceeded ({limit} bytes). Remove existing assets or raise NEXORA_PROJECT_STORAGE_LIMIT_BYTES."
        )


def _rate_limit_for_path(path: str) -> tuple[int, str]:
    if path.startswith("/auth/"):
        return 10, "auth"
    if "/ai/" in path:
        return 3, "open_source_ai"
    if path.startswith("/admin/"):
        return 3, "admin"
    if "/generation/" in path:
        return 2, "generation"
    if path.endswith(("/image", "/video")) or "/audio/" in path:
        return 8, "upload"
    return 120, "api"


def _allow_request(key: str, limit: int, now: float | None = None) -> bool:
    current = time.monotonic() if now is None else now
    events = RATE_WINDOWS.setdefault(key, deque())
    cutoff = current - RATE_WINDOW_SECONDS
    while events and events[0] <= cutoff:
        events.popleft()
    if len(events) >= limit:
        return False
    events.append(current)
    if len(RATE_WINDOWS) > 10000:
        stale_keys = [name for name, values in RATE_WINDOWS.items() if not values or values[-1] <= cutoff]
        for name in stale_keys[:5000]:
            RATE_WINDOWS.pop(name, None)
        if len(RATE_WINDOWS) > 10000:
            oldest = sorted(
                RATE_WINDOWS,
                key=lambda name: RATE_WINDOWS[name][-1] if RATE_WINDOWS[name] else float('-inf')
            )[:len(RATE_WINDOWS) - 10000]
            for name in oldest:
                RATE_WINDOWS.pop(name, None)
    return True


def auth_required() -> bool:
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() == "supabase":
        return True
    return os.environ.get("NEXORA_REQUIRE_AUTH", "false").strip().lower() in {"1", "true", "yes", "on"}


COOKIE_SECURE = os.environ.get("NEXORA_COOKIE_SECURE", "true").strip().lower() in {"1", "true", "yes", "on"}
SESSION_COOKIE = "nexora_session"

app = FastAPI(
    title="NEXORA AI STUDIO",
    description="Multi-agent AI media production studio",
    version="0.3.1",
    docs_url=None if auth_required() else "/docs",
    redoc_url=None if auth_required() else "/redoc",
    openapi_url=None if auth_required() else "/openapi.json"
)


@app.middleware("http")
async def enforce_api_auth(request: Request, call_next):
    if request.url.path in {"/", "/health", "/studio", "/openapi-chatgpt.yaml"}:
        return await call_next(request)
    client_host = request.client.host if request.client else "unknown"
    limit, bucket = _rate_limit_for_path(request.url.path)
    if not _allow_request(f"{client_host}:{bucket}", limit):
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(RATE_WINDOW_SECONDS)},
            content={"detail": "Too many requests. Please wait before trying again."}
        )
    auth_mode = os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower()
    origin = request.headers.get("origin")
    if auth_mode == "supabase" and request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"} and origin:
        parsed_origin = urlparse(origin)
        expected_host = request.headers.get("host", "").lower()
        expected_scheme = "https" if COOKIE_SECURE else request.url.scheme
        if parsed_origin.netloc.lower() != expected_host or parsed_origin.scheme.lower() != expected_scheme:
            return JSONResponse(status_code=403, content={"detail": "Cross-origin request rejected."})
    public_auth_paths = {
        "/auth/session", "/auth/signup", "/auth/register", "/auth/login",
        "/auth/logout", "/auth/refresh", "/auth/recover", "/auth/password", "/auth/config"
    }
    if request.url.path in public_auth_paths or not auth_required() and auth_mode != "supabase":
        return await call_next(request)

    if auth_mode == "supabase":
        if not persistence.supabase_enabled():
            return JSONResponse(status_code=503, content={"detail": "Account mode requires Supabase project storage."})
        authorization = request.headers.get("authorization", "")
        bearer = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
        access_token = bearer or request.cookies.get("nexora_access", "")
        if not access_token:
            return JSONResponse(status_code=401, content={"detail": "Sign in required."})
        try:
            user_id = identity.validate_access_token(access_token)
        except identity.IdentityError:
            return JSONResponse(status_code=401, content={"detail": "Session expired. Please sign in again."})
        if not user_id:
            return JSONResponse(status_code=401, content={"detail": "Sign in required."})
        context_token = identity.set_current_user(user_id)
        request.state.user_id = user_id
        try:
            return await call_next(request)
        finally:
            identity.reset_current_user(context_token)

    if auth_mode != "shared_token":
        return JSONResponse(status_code=503, content={"detail": "Unsupported authentication mode."})
    if not auth_required():
        return await call_next(request)
    configured_token = os.environ.get("NEXORA_API_TOKEN", "")
    if len(configured_token) < 32:
        return JSONResponse(
            status_code=503,
            content={"detail": "Server authentication is required but NEXORA_API_TOKEN is not configured."}
        )
    authorization = request.headers.get("authorization", "")
    bearer = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
    cookie_token = request.cookies.get(SESSION_COOKIE, "")
    if not (
        (bearer and secrets.compare_digest(bearer, configured_token))
        or (cookie_token and secrets.compare_digest(cookie_token, configured_token))
    ):
        return JSONResponse(status_code=401, content={"detail": "Authentication required."})
    return await call_next(request)


class SessionRequest(BaseModel):
    token: str = Field(min_length=32, max_length=512)


@app.post("/auth/session")
def create_auth_session(request: SessionRequest, response: Response):
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() != "shared_token":
        raise HTTPException(status_code=404, detail="Shared-token login is disabled.")
    configured_token = os.environ.get("NEXORA_API_TOKEN", "")
    if not auth_required() or len(configured_token) < 32:
        raise HTTPException(status_code=503, detail="Session authentication is not configured.")
    if not secrets.compare_digest(request.token, configured_token):
        raise HTTPException(status_code=401, detail="Invalid access token.")
    response.set_cookie(
        key=SESSION_COOKIE,
        value=configured_token,
        max_age=12 * 60 * 60,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/"
    )
    return {"status": "authenticated", "expires_in_seconds": 12 * 60 * 60}


@app.delete("/auth/session")
def delete_auth_session(response: Response):
    response.delete_cookie(key=SESSION_COOKIE, path="/", httponly=True, secure=COOKIE_SECURE, samesite="strict")
    _clear_identity_cookies(response)
    return {"status": "signed_out"}

def _set_identity_cookies(response: Response, session: dict):
    access = session.get("access_token", "")
    refresh = session.get("refresh_token", "")
    if not access or not refresh:
        raise HTTPException(status_code=502, detail="Identity provider returned an incomplete session.")
    response.set_cookie("nexora_access", access, max_age=int(session.get("expires_in", 3600)),
                        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/")
    response.set_cookie("nexora_refresh", refresh, max_age=60 * 60 * 24 * 30,
                        httponly=True, secure=COOKIE_SECURE, samesite="strict", path="/")


def _clear_identity_cookies(response: Response):
    for name in ("nexora_access", "nexora_refresh"):
        response.delete_cookie(name, path="/", httponly=True,
                               secure=COOKIE_SECURE, samesite="strict")


class AccountRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


@app.post("/auth/register")
def auth_register(request: AccountRequest, response: Response):
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() != "supabase":
        raise HTTPException(status_code=404, detail="Account registration is not enabled.")
    try:
        result = identity.sign_up(request.email, request.password)
    except identity.IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    if result["session"]:
        _set_identity_cookies(response, result["session"])
        return {"status": "authenticated", "user_id": result["user_id"]}
    return {"status": "verification_required"}


@app.post("/auth/login")
def auth_login(request: AccountRequest, response: Response):
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() != "supabase":
        raise HTTPException(status_code=404, detail="Account login is not enabled.")
    try:
        result = identity.sign_in(request.email, request.password)
    except identity.IdentityError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from None
    _set_identity_cookies(response, result["session"])
    return {"status": "authenticated", "user_id": result["user_id"]}


@app.post("/auth/refresh")
def auth_refresh(request: Request, response: Response):
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() != "supabase":
        raise HTTPException(status_code=404, detail="Account sessions are not enabled.")
    try:
        result = identity.refresh_session(request.cookies.get("nexora_refresh", ""))
    except identity.IdentityError as exc:
        _clear_identity_cookies(response)
        raise HTTPException(status_code=401, detail=str(exc)) from None
    _set_identity_cookies(response, result["session"])
    return {"status": "refreshed", "user_id": result["user_id"]}


class RecoveryRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class RecoveryCompletionRequest(BaseModel):
    access_token: str = Field(min_length=20, max_length=8192)
    refresh_token: str = Field(min_length=20, max_length=8192)
    password: str = Field(min_length=12, max_length=128)


@app.post("/auth/password")
def auth_complete_recovery(request: RecoveryCompletionRequest, response: Response):
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() != "supabase":
        raise HTTPException(status_code=404, detail="Account recovery is not enabled.")
    try:
        result = identity.complete_password_recovery(
            request.access_token, request.refresh_token, request.password
        )
    except identity.IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    _set_identity_cookies(response, result["session"])
    return {"status": "password_updated", "user_id": result["user_id"]}


@app.post("/auth/recover")
def auth_recover(request: RecoveryRequest):
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() != "supabase":
        raise HTTPException(status_code=404, detail="Account recovery is not enabled.")
    try:
        return identity.request_password_reset(request.email)
    except identity.IdentityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@app.get("/auth/config")
def auth_config():
    mode = os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower()
    return {"mode": "account" if mode == "supabase" else "shared_token"}


@app.get("/auth/me")
def auth_me(request: Request):
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=401, detail="Sign in required.")
    return {"user_id": user_id}


def project_path(project_id: str) -> Path:
    try:
        safe_id = str(uuid.UUID(project_id))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid project ID")
    return PROJECTS / f"{safe_id}.json"


def _write_project_cache(path: Path, project):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(project, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def read_project(path: Path):
    if persistence.supabase_enabled():
        try:
            project = persistence.get_project(path.stem)
        except persistence.PersistenceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")
        _write_project_cache(path, project)
        try:
            storage.materialize_project_assets(project, ASSETS)
        except storage.StorageError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None
        return project
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Project not found")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="Project data is invalid")


def save_project(path: Path, project):
    if persistence.supabase_enabled():
        try:
            persistence.save_project(project)
        except persistence.PersistenceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None
    _write_project_cache(path, project)


def _persist_export_asset(path: Path, project: dict, export_key: str, output: Path, extension: str, content_type: str):
    """Persist completed exports in the private bucket when cloud mode is active."""
    if not persistence.supabase_enabled():
        return
    size = output.stat().st_size
    if size <= 0:
        raise HTTPException(status_code=500, detail="Rendered export is empty.")
    if size > storage.MAX_OBJECT_SIZE:
        raise HTTPException(
            status_code=413,
            detail="This export exceeds the private cloud bucket's 50 MiB per-file limit. Choose a shorter or lower-resolution export.",
        )
    project_id = str(uuid.UUID(path.stem))
    filename = f"{uuid.uuid4().hex}.{extension}"
    try:
        storage.upload_object(project_id, filename, output.read_bytes(), content_type)
    except storage.StorageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None

    exports = project.setdefault("render_exports", {})
    previous = exports.get(export_key)
    exports[export_key] = f"/projects/{project_id}/export-assets/{filename}"
    try:
        save_project(path, project)
    except HTTPException:
        try:
            storage.delete_object(project_id, filename)
        except storage.StorageError:
            pass
        raise

    if isinstance(previous, str):
        match = re.fullmatch(
            rf"/projects/{re.escape(project_id)}/export-assets/([a-f0-9]{{32}}\.(?:mp4|m4a))",
            previous,
        )
        if match:
            try:
                storage.delete_object(project_id, match.group(1))
            except storage.StorageError:
                pass


def _materialize_export_asset(project: dict, project_id: str, export_key: str, output: Path) -> Path:
    """Restore a private cloud export into the ephemeral local download cache."""
    if output.is_file():
        return output
    exports = project.get("render_exports") or {}
    reference = exports.get(export_key)
    safe_id = str(uuid.UUID(project_id))
    match = re.fullmatch(
        rf"/projects/{re.escape(safe_id)}/export-assets/([a-f0-9]{{32}}\.(?:mp4|m4a))",
        reference or "",
    )
    if not match or not persistence.supabase_enabled():
        raise HTTPException(status_code=404, detail="Export not found.")
    try:
        data = storage.download_object(safe_id, match.group(1))
    except storage.StorageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".part")
    temporary.write_bytes(data)
    temporary.replace(output)
    return output


class ProjectRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    idea: str = Field(min_length=1, max_length=3000)
    language: str = "en"


@app.api_route("/", methods=["GET", "HEAD"])
def home():
    return {
        "studio": "NEXORA AI STUDIO",
        "version": "0.3.1",
        "message": "Studio Core is running",
        "docs": "/docs" if not auth_required() else None
    }


@app.get("/health")
def health():
    """Public, non-sensitive health summary for the host platform."""
    backend = persistence.backend_name()
    result = {
        "status": "ok",
        "studio": "NEXORA",
        "project_storage": backend,
    }
    if backend == "supabase":
        try:
            persistence.health_check()
            result["cloud_database"] = "connected"
        except persistence.PersistenceError:
            result["cloud_database"] = "unavailable"
        try:
            storage.health_check()
            result["private_media_bucket"] = "connected"
        except storage.StorageError:
            result["private_media_bucket"] = "unavailable"
        if result["cloud_database"] != "connected" or result["private_media_bucket"] != "connected":
            result["status"] = "degraded"
    return result

@app.get("/openapi-chatgpt.yaml")
def chatgpt_openapi_schema():
    """Expose the non-secret Action schema for import into the GPT editor."""
    schema_path = ROOT / "openapi-chatgpt.yaml"
    if not schema_path.is_file():
        raise HTTPException(status_code=404, detail="OpenAPI schema not found")
    return FileResponse(schema_path, media_type="application/yaml")


@app.get("/agents")
def agents():
    return AGENTS


@app.get("/projects")
def list_projects():
    if persistence.supabase_enabled():
        try:
            result = persistence.list_projects()
        except persistence.PersistenceError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None
        for project in result:
            if project.get("id"):
                _write_project_cache(project_path(project["id"]), project)
        return result
    result = []
    for file in PROJECTS.glob("*.json"):
        try:
            result.append(json.loads(file.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return result


@app.post("/projects")
def new_project(request: ProjectRequest):
    project_id = str(uuid.uuid4())
    plan = create_plan(request.title, request.idea, request.language)
    plan["id"] = project_id
    save_project(PROJECTS / f"{project_id}.json", plan)
    return plan


@app.get("/projects/{project_id}")
def get_project(project_id: str):
    return read_project(project_path(project_id))


@app.get("/providers")
def providers():
    """Return provider readiness without exposing credentials or making requests."""
    return provider_status()


@app.get("/engines")
def open_source_engines():
    """Return open-source engine candidates without probing or executing them."""
    return open_source_engine_status()

def _require_open_source_provider_auth() -> None:
    """Keep operator-owned GPU/AI workers behind the configured Studio authentication."""
    if not auth_required():
        raise HTTPException(
            status_code=403,
            detail="Open-source AI worker access requires server authentication.",
        )


class OpenSourceScriptRequest(BaseModel):
    idea: str = Field(min_length=8, max_length=3000)
    language: str = Field(default="English", min_length=2, max_length=35)


class OpenSourceImageRequest(BaseModel):
    scene_number: int = Field(ge=1, le=100)
    prompt: str = Field(min_length=3, max_length=3000)


@app.post("/projects/{project_id}/ai/script")
async def generate_open_source_script(project_id: str, request: OpenSourceScriptRequest):
    """Generate a script draft using an operator-owned Ollama endpoint."""
    _require_open_source_provider_auth()
    path = project_path(project_id)
    project = read_project(path)
    try:
        result = await generate_script(request.idea, request.language)
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    draft = {
        "id": uuid.uuid4().hex,
        "engine": "ollama",
        "model": result["model"],
        "language": request.language,
        "idea": request.idea,
        "text": result["text"],
        "status": "generated",
        "created_at": int(time.time()),
    }
    drafts = project.setdefault("ai_script_drafts", [])
    drafts.append(draft)
    project["ai_script_drafts"] = drafts[-10:]
    project["status"] = "edited"
    save_project(path, project)
    return {"status": "generated", "draft": draft}


@app.post("/projects/{project_id}/ai/image")
async def queue_open_source_image(project_id: str, request: OpenSourceImageRequest):
    """Queue a scene image on an operator-configured ComfyUI server."""
    _require_open_source_provider_auth()
    path = project_path(project_id)
    project = read_project(path)
    scene = next((item for item in project.get("scenes", [])
                  if int(item.get("scene", 0)) == request.scene_number), None)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found.")
    try:
        prompt_id = await submit_comfy_image(request.prompt)
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    request_id = uuid.uuid4().hex
    job = {
        "request_id": request_id,
        "provider_prompt_id": prompt_id,
        "engine": "comfyui",
        "capability": "image",
        "scene_number": request.scene_number,
        "status": "queued",
        "created_at": int(time.time()),
    }
    jobs = project.setdefault("open_source_jobs", [])
    jobs.append(job)
    project["open_source_jobs"] = jobs[-30:]
    save_project(path, project)
    return {"status": "queued", "request_id": request_id, "engine": "comfyui"}


@app.get("/projects/{project_id}/ai/image/{request_id}")
async def check_open_source_image(project_id: str, request_id: str):
    """Poll ComfyUI and save a completed image into the selected scene."""
    _require_open_source_provider_auth()
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid image job ID.")
    path = project_path(project_id)
    project = read_project(path)
    job = next((item for item in project.get("open_source_jobs", [])
                if item.get("request_id") == request_id and item.get("capability") == "image"), None)
    if not job:
        raise HTTPException(status_code=404, detail="Open-source image job not found.")
    if job.get("status") == "completed":
        return {"status": "completed", "request_id": request_id, "image_url": job.get("image_url")}
    try:
        output = await get_comfy_image(job.get("provider_prompt_id", ""))
        if output is None:
            return {"status": "queued", "request_id": request_id, "message": "ComfyUI is still processing the image."}
        extension, data = output
        data = optimize_image_bytes(data, extension, max_dimension=2048)
    except OpenSourceAdapterError as exc:
        job["status"] = "failed"
        job["error"] = str(exc)[:300]
        save_project(path, project)
        raise HTTPException(status_code=502, detail=str(exc)) from None
    except MediaToolError:
        job["status"] = "failed"
        job["error"] = "Generated image processing failed."
        save_project(path, project)
        raise HTTPException(status_code=422, detail="Generated image processing failed.") from None

    safe_id = str(uuid.UUID(project_id))
    filename = f"{uuid.uuid4().hex}.{extension}"
    folder = ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    enforce_project_quota(safe_id, len(data))
    content_type = "image/jpeg" if extension == "jpg" else f"image/{extension}"
    try:
        storage.upload_object(safe_id, filename, data, content_type)
    except storage.StorageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    (folder / filename).write_bytes(data)
    image_url = f"/projects/{safe_id}/assets/{filename}"
    scene = next((item for item in project.get("scenes", [])
                  if int(item.get("scene", 0)) == int(job.get("scene_number", 0))), None)
    if scene is None:
        raise HTTPException(status_code=404, detail="Target scene no longer exists.")
    scene["image"] = image_url
    job["status"] = "completed"
    job["image_url"] = image_url
    job["size_bytes"] = len(data)
    save_project(path, project)
    return {"status": "completed", "request_id": request_id, "scene": job["scene_number"],
            "image_url": image_url, "size_bytes": len(data)}




@app.get("/system")
def system_status():
    return {
        "api": "ready",
        "project_storage": "supabase" if persistence.supabase_enabled() else "filesystem",
        "project_assets": "supabase_private_with_local_render_cache" if persistence.supabase_enabled() else "local_filesystem",
        "agent_manager": "ready",
        "provider_hub": provider_status(),
        "video_rendering": "ffmpeg_local",
        "image_upload": "ready",
        "video_upload": "ready",
        "ai_generation": "provider_required"
    }


class SceneInput(BaseModel):
    scene: int
    purpose: str
    visual: str
    duration_seconds: int = Field(ge=1, le=30)
    image: str | None = None
    subtitle_text: str | None = Field(default=None, max_length=2000)
    narration_text: str | None = Field(default=None, max_length=4000)


class SceneUpdate(BaseModel):
    scenes: list[SceneInput]


@app.put("/projects/{project_id}/scenes")
def update_scenes(project_id: str, request: SceneUpdate):
    path = project_path(project_id)
    project = read_project(path)

    old_scenes = {
        int(s.get("scene", 0)): s
        for s in project.get("scenes", [])
    }

    updated = []
    for scene in request.scenes:
        item = scene.dict()
        old = old_scenes.get(scene.scene, {})
        for field in ("image", "video", "video_source", "subtitle_text", "narration_text"):
            if item.get(field) is None and old.get(field) is not None:
                item[field] = old[field]
        updated.append(item)

    project["scenes"] = updated
    project["status"] = "edited"
    save_project(path, project)
    return {"status": "saved", "scenes": updated}


@app.post("/projects/{project_id}/scenes/{scene_number}/image")
async def upload_scene_image(
    project_id: str,
    scene_number: int,
    file: UploadFile = File(...)
):
    path = project_path(project_id)
    project = read_project(path)

    scene = next(
        (s for s in project.get("scenes", [])
         if int(s.get("scene", 0)) == scene_number),
        None
    )
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")

    data = await file.read(MAX_IMAGE_SIZE + 1)
    await file.close()

    if len(data) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=413, detail="Image exceeds 8 MB limit")

    if data.startswith(b"\xff\xd8\xff"):
        extension = "jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = "png"
    elif (
        len(data) >= 12
        and data[:4] == b"RIFF"
        and data[8:12] == b"WEBP"
    ):
        extension = "webp"
    else:
        raise HTTPException(
            status_code=415,
            detail="Only valid JPG, PNG and WebP images are supported"
        )

    try:
        data = optimize_image_bytes(data, extension, max_dimension=2048)
    except MediaToolError as exc:
        raise HTTPException(status_code=422, detail=f"Image processing failed: {exc}") from None

    safe_id = str(uuid.UUID(project_id))
    filename = f"{uuid.uuid4().hex}.{extension}"
    folder = ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)

    enforce_project_quota(safe_id, len(data))
    try:
        storage.upload_object(safe_id, filename, data, f"image/{'jpeg' if extension == 'jpg' else extension}")
    except storage.StorageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    destination = folder / filename
    destination.write_bytes(data)

    image_url = f"/projects/{safe_id}/assets/{filename}"
    scene["image"] = image_url
    save_project(path, project)

    return {
        "status": "uploaded",
        "scene": scene_number,
        "image_url": image_url,
        "size_bytes": len(data)
    }


@app.post("/projects/{project_id}/scenes/{scene_number}/video")
async def upload_scene_video(
    project_id: str,
    scene_number: int,
    file: UploadFile = File(...)
):
    path = project_path(project_id)
    project = read_project(path)
    scene = next(
        (s for s in project.get("scenes", [])
         if int(s.get("scene", 0)) == scene_number),
        None
    )
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")

    data = await file.read(MAX_VIDEO_SIZE + 1)
    await file.close()
    if len(data) > MAX_VIDEO_SIZE:
        raise HTTPException(status_code=413, detail="Video exceeds 100 MB limit")

    extension = detect_video_extension(data)
    if not extension:
        raise HTTPException(
            status_code=415,
            detail="Unsupported video. Upload a valid MP4, MOV, WebM or MKV file."
        )

    safe_id = str(uuid.UUID(project_id))
    filename = f"{uuid.uuid4().hex}.{extension}"
    folder = ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    enforce_project_quota(safe_id, len(data))
    if persistence.supabase_enabled() and len(data) > storage.MAX_OBJECT_SIZE:
        raise HTTPException(status_code=413, detail="Supabase private Storage limit is 50 MiB per file")
    try:
        storage.upload_object(safe_id, filename, data, VIDEO_TYPES[extension])
    except storage.StorageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    (folder / filename).write_bytes(data)

    video_url = f"/projects/{safe_id}/video-assets/{filename}"
    scene["video"] = video_url
    scene["video_source"] = "uploaded"
    save_project(path, project)
    return {
        "status": "uploaded",
        "scene": scene_number,
        "video_url": video_url,
        "size_bytes": len(data),
        "media_type": VIDEO_TYPES[extension]
    }


@app.get("/projects/{project_id}/video-assets/{filename}")
def get_project_video(project_id: str, filename: str):
    path = project_path(project_id)
    read_project(path)
    if not re.fullmatch(r"[a-f0-9]{32}\.(mp4|mov|webm|mkv)", filename):
        raise HTTPException(status_code=400, detail="Invalid video filename")
    safe_id = str(uuid.UUID(project_id))
    asset = ASSETS / safe_id / filename
    extension = filename.rsplit(".", 1)[1]
    if asset.is_file():
        return FileResponse(asset, media_type=VIDEO_TYPES[extension])
    if persistence.supabase_enabled():
        try:
            data = storage.download_object(safe_id, filename)
        except storage.StorageError as exc:
            if "not found" in str(exc).lower():
                raise HTTPException(status_code=404, detail="Video file was not found in private project storage.") from None
            raise HTTPException(status_code=503, detail="Private project video storage is temporarily unavailable.") from None
        return Response(content=data, media_type=VIDEO_TYPES[extension])
    raise HTTPException(status_code=404, detail="Video file not found")


@app.post("/projects/{project_id}/audio/{track_type}")
async def upload_project_audio(
    project_id: str,
    track_type: str,
    file: UploadFile = File(...)
):
    if track_type not in {"voiceover", "music"}:
        raise HTTPException(status_code=400, detail="Track type must be voiceover or music")

    path = project_path(project_id)
    project = read_project(path)
    data = await file.read(MAX_AUDIO_SIZE + 1)
    await file.close()

    if len(data) > MAX_AUDIO_SIZE:
        raise HTTPException(status_code=413, detail="Audio exceeds 25 MB limit")

    extension = detect_audio_extension(data)
    if not extension:
        raise HTTPException(status_code=415, detail="Unsupported or invalid audio file")

    safe_id = str(uuid.UUID(project_id))
    filename = f"{uuid.uuid4().hex}.{extension}"
    folder = ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    enforce_project_quota(safe_id, len(data))
    try:
        storage.upload_object(safe_id, filename, data, AUDIO_TYPES[extension])
    except storage.StorageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    (folder / filename).write_bytes(data)

    audio_url = f"/projects/{safe_id}/audio-assets/{filename}"
    project.setdefault("audio", {})[track_type] = audio_url
    save_project(path, project)
    return {
        "status": "uploaded",
        "track": track_type,
        "audio_url": audio_url,
        "size_bytes": len(data),
        "media_type": AUDIO_TYPES[extension]
    }


@app.post("/projects/{project_id}/audio/{track_type}/normalize")
def normalize_project_audio(project_id: str, track_type: str):
    if track_type not in {"voiceover", "music"}:
        raise HTTPException(status_code=400, detail="Track type must be voiceover or music")

    path = project_path(project_id)
    project = read_project(path)
    audio_url = (project.get("audio") or {}).get(track_type)
    if not isinstance(audio_url, str):
        raise HTTPException(status_code=404, detail="Audio track not found")
    filename = audio_url.rsplit("/", 1)[-1]
    if not re.fullmatch(r"[a-f0-9]{32}\.(mp3|wav|ogg|flac|m4a|aac)", filename):
        raise HTTPException(status_code=400, detail="Invalid audio asset reference")

    source = ASSETS / str(uuid.UUID(project_id)) / filename
    if not source.is_file():
        raise HTTPException(status_code=404, detail="Audio file not found")
    with tempfile.TemporaryDirectory(prefix="nexora-audio-") as temporary:
        destination = Path(temporary) / "normalized.wav"
        try:
            normalize_audio(source, destination)
        except MediaToolError as exc:
            raise HTTPException(status_code=422, detail=f"Audio normalization failed: {exc}") from None
        normalized = destination.read_bytes()
    if not normalized or len(normalized) > MAX_AUDIO_SIZE:
        raise HTTPException(status_code=413, detail="Normalized WAV is empty or exceeds the 25 MB limit")
    return Response(
        content=normalized,
        media_type="audio/wav",
        headers={
            "Content-Disposition": f'attachment; filename="NEXORA-{track_type}-normalized.wav"',
            "Cache-Control": "no-store",
        },
    )


@app.get("/projects/{project_id}/audio-assets/{filename}")
def get_project_audio(project_id: str, filename: str, download: bool = False):
    path = project_path(project_id)
    read_project(path)
    if not re.fullmatch(r"[a-f0-9]{32}\.(mp3|wav|ogg|flac|m4a|aac)", filename):
        raise HTTPException(status_code=400, detail="Invalid audio filename")
    asset = ASSETS / str(uuid.UUID(project_id)) / filename
    if not asset.is_file():
        raise HTTPException(status_code=404, detail="Audio file not found")
    extension = filename.rsplit(".", 1)[1]
    return FileResponse(asset, media_type=AUDIO_TYPES[extension], filename=filename if download else None)


@app.get("/projects/{project_id}/assets/{filename}")
def get_scene_asset(project_id: str, filename: str):
    path = project_path(project_id)
    read_project(path)

    if not re.fullmatch(r"[a-f0-9]{32}\.(jpg|png|webp)", filename):
        raise HTTPException(status_code=400, detail="Invalid asset filename")

    asset = ASSETS / str(uuid.UUID(project_id)) / filename
    if not asset.is_file():
        raise HTTPException(status_code=404, detail="Image not found")

    media = {
        "jpg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp"
    }[filename.rsplit(".", 1)[1]]

    return FileResponse(asset, media_type=media)


class OutputSettingsRequest(BaseModel):
    subtitle_language: str = Field(default="same", min_length=2, max_length=35)
    voiceover_language: str = Field(default="same", min_length=2, max_length=35)
    video_style: Literal["cinematic", "documentary", "clean", "trailer", "anime", "noir"] = "cinematic"
    platform_format: Literal["tiktok_reels", "youtube_shorts", "youtube_standard", "facebook_reels", "facebook_feed_square", "facebook_feed_portrait"] = "youtube_standard"
    include_audio: bool = True
    burn_subtitles: bool = False


class RenderRequest(BaseModel):
    include_audio: bool = True
    video_style: Literal["cinematic", "documentary", "clean", "trailer", "anime", "noir"] = "cinematic"
    platform_format: Literal["tiktok_reels", "youtube_shorts", "youtube_standard", "facebook_reels", "facebook_feed_square", "facebook_feed_portrait"] = "youtube_standard"
    burn_subtitles: bool = False


@app.put("/projects/{project_id}/output-settings")
def update_output_settings(project_id: str, request: OutputSettingsRequest):
    path = project_path(project_id)
    project = read_project(path)
    settings = request.dict()
    for field in ("subtitle_language", "voiceover_language"):
        value = settings[field].strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{2,35}", value):
            raise HTTPException(status_code=422, detail=f"Invalid {field} language code")
        settings[field] = value
    project["output_settings"] = settings
    save_project(path, project)
    return {
        "status": "saved",
        "settings": settings,
        "language_notice": (
            "Language choices are saved as production targets. Translation and AI voice generation "
            "are not active until a compatible language provider is connected."
        )
    }


@app.get("/projects/{project_id}/output-settings")
def get_output_settings(project_id: str):
    project = read_project(project_path(project_id))
    return project.get("output_settings", {
        "subtitle_language": "same",
        "voiceover_language": "same",
        "video_style": "cinematic",
        "platform_format": "youtube_standard",
        "include_audio": True,
        "burn_subtitles": False
    })


@app.post("/projects/{project_id}/script/generate")
def generate_project_script(project_id: str):
    path = project_path(project_id)
    project = read_project(path)
    try:
        script = build_script(project)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    project["script"] = script
    save_project(path, project)
    return {"status": "draft_created", "project_id": project_id, "script": script}


@app.get("/projects/{project_id}/script")
def get_project_script(project_id: str):
    project = read_project(project_path(project_id))
    script = project.get("script")
    if not script:
        return {"status": "not_started", "project_id": project_id, "script": None}
    return {"status": "draft", "project_id": project_id, "script": script}


@app.get("/projects/{project_id}/subtitles.srt")
def download_project_subtitles(project_id: str, language: str | None = None):
    project = read_project(project_path(project_id))
    script = project.get("script")
    if not script:
        raise HTTPException(status_code=404, detail="Generate a script draft first")
    settings = project.get("output_settings") or {}
    subtitle_language = (language or settings.get("subtitle_language") or script.get("language") or "und").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,35}", subtitle_language):
        raise HTTPException(status_code=422, detail="Invalid subtitle language code")
    return Response(
        content=to_srt(script),
        media_type="application/x-subrip; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="NEXORA-{project_id}-{subtitle_language}.srt"'}
    )


@app.post("/projects/{project_id}/agents/run")
def run_project_agents(project_id: str):
    path = project_path(project_id)
    project = read_project(path)
    workflow = run_agent_workflow(project, ffmpeg_available=bool(shutil.which("ffmpeg")))
    project["workflow"] = workflow
    save_project(path, project)
    return {
        "status": "workflow_checked",
        "project_id": project_id,
        "workflow": workflow
    }


@app.get("/projects/{project_id}/workflow")
def get_project_workflow(project_id: str):
    project = read_project(project_path(project_id))
    workflow = project.get("workflow")
    if not workflow:
        return {"status": "not_started", "project_id": project_id, "workflow": None}
    return {"status": "ready", "project_id": project_id, "workflow": workflow}




class OpenSourceVideoRequest(BaseModel):
    scene_number: int = Field(ge=1, le=100)
    prompt: str = Field(min_length=3, max_length=3000)


class OpenSourceWorkerFailureRequest(BaseModel):
    error: str = Field(default="Wan worker reported a generation failure.", min_length=1, max_length=500)


def _load_wan_scene_image(project_id: str, scene: dict) -> tuple[bytes | None, str | None]:
    """Load only the selected scene's own project-scoped image for Wan image-to-video."""
    image_reference = scene.get("image")
    if not image_reference:
        return None, None
    safe_id = str(uuid.UUID(project_id))
    match = re.fullmatch(
        rf"/projects/{re.escape(safe_id)}/assets/([a-f0-9]{{32}}[.](?:jpg|png|webp))",
        str(image_reference),
    )
    if not match:
        raise HTTPException(status_code=409, detail="The selected scene image is not a valid NEXORA project asset.")
    filename = match.group(1)
    extension = filename.rsplit(".", 1)[-1]
    image_path = ASSETS / safe_id / filename
    try:
        if image_path.is_file():
            with image_path.open("rb") as handle:
                data = handle.read(MAX_IMAGE_SIZE + 1)
        elif persistence.supabase_enabled():
            data = storage.download_object(safe_id, filename)
        else:
            raise HTTPException(status_code=404, detail="The selected scene image is missing from project storage.")
    except storage.StorageError:
        raise HTTPException(status_code=503, detail="Could not retrieve the selected scene image from private storage.") from None
    if not data or len(data) > MAX_IMAGE_SIZE:
        raise HTTPException(status_code=422, detail="The selected scene image is empty or exceeds 8 MB.")
    valid_image = (
        (extension == "jpg" and data.startswith(bytes.fromhex("ffd8ff")))
        or (extension == "png" and data.startswith(bytes.fromhex("89504e470d0a1a0a")))
        or (
            extension == "webp"
            and len(data) >= 12
            and data[:4] == b"RIFF"
            and data[8:12] == b"WEBP"
        )
    )
    if not valid_image:
        raise HTTPException(status_code=422, detail="The selected scene image does not match its file signature.")
    return data, extension


def _attach_wan_video_asset(project_id: str, path: Path, project: dict, job: dict, extension: str, data: bytes) -> dict:
    """Validate and attach one generated Wan clip to its project scene."""
    if extension != "mp4" or not data or len(data) > MAX_VIDEO_SIZE:
        raise HTTPException(status_code=422, detail="Generated Wan video must be a supported MP4 file under 100 MB.")
    safe_id = str(uuid.UUID(project_id))
    scene = next((item for item in project.get("scenes", [])
                  if int(item.get("scene", 0)) == int(job.get("scene_number", 0))), None)
    if scene is None:
        raise HTTPException(status_code=404, detail="Target scene no longer exists.")
    EXPORTS.mkdir(parents=True, exist_ok=True)
    check_path = EXPORTS / (".wan-check-" + uuid.uuid4().hex + ".mp4")
    try:
        check_path.write_bytes(data)
        verification = verify_rendered_video(check_path, require_audio=False)
        if verification.get("video_codec") != "h264":
            raise RuntimeError("Wan clip must use H.264 video encoding.")
        if float(verification.get("duration_seconds", 0) or 0) < 4.8:
            raise RuntimeError("Wan clip is shorter than the 4.8-second scene acceptance threshold.")
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Wan output failed MP4/H.264/duration verification.") from None
    finally:
        try:
            check_path.unlink(missing_ok=True)
        except OSError:
            pass
    if persistence.supabase_enabled() and len(data) > storage.MAX_OBJECT_SIZE:
        raise HTTPException(status_code=413, detail="Generated video exceeds the private storage per-file limit.")
    filename = f"{uuid.uuid4().hex}.{extension}"
    folder = ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    enforce_project_quota(safe_id, len(data))
    try:
        storage.upload_object(safe_id, filename, data, VIDEO_TYPES[extension])
    except storage.StorageError as exc:
        raise HTTPException(status_code=503, detail="Generated video could not be saved to project storage.") from None
    (folder / filename).write_bytes(data)
    video_url = f"/projects/{safe_id}/video-assets/{filename}"
    scene["video"] = video_url
    scene["video_source"] = "wan2.2"
    job["status"] = "completed"
    job["video_url"] = video_url
    job["size_bytes"] = len(data)
    job["completed_at"] = int(time.time())
    save_project(path, project)
    return {
        "status": "completed",
        "request_id": job["request_id"],
        "scene": job["scene_number"],
        "video_url": video_url,
        "size_bytes": len(data),
    }


class OpenSourceVoiceRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice: str | None = Field(default=None, max_length=80)


class OpenSourceMusicRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    duration_seconds: int = Field(default=30, ge=10, le=180)


@app.post("/projects/{project_id}/ai/video")
async def queue_open_source_video(project_id: str, request: OpenSourceVideoRequest):
    """Queue a Wan 2.2 scene for the configured ComfyUI or Kaggle pull worker."""
    _require_open_source_provider_auth()
    path = project_path(project_id)
    project = read_project(path)
    scene = next((item for item in project.get("scenes", [])
                  if int(item.get("scene", 0)) == request.scene_number), None)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found.")
    execution_mode = os.getenv("NEXORA_WAN_EXECUTION_MODE", "kaggle_pull").strip().lower()
    if execution_mode not in {"comfyui", "kaggle_pull"}:
        raise HTTPException(status_code=503, detail="NEXORA_WAN_EXECUTION_MODE must be comfyui or kaggle_pull.")
    request_id = uuid.uuid4().hex
    provider_prompt_id = None
    image_data = None
    image_extension = None
    if execution_mode == "kaggle_pull":
        image_data, image_extension = _load_wan_scene_image(project_id, scene)
        if not image_data:
            raise HTTPException(status_code=409, detail="Add a scene image before queueing a Kaggle Wan image-to-video job.")
    else:
        image_data, image_extension = _load_wan_scene_image(project_id, scene)
        try:
            provider_prompt_id = await submit_wan_video(
                request.prompt,
                image_data=image_data,
                image_extension=image_extension,
            )
        except OpenSourceAdapterError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from None
    job = {
        "request_id": request_id,
        "provider_prompt_id": provider_prompt_id,
        "worker_mode": execution_mode,
        "engine": "wan2.2",
        "capability": "video",
        "scene_number": request.scene_number,
        "prompt": request.prompt,
        "status": "queued",
        "attempt_count": 1,
        "created_at": int(time.time()),
    }
    jobs = project.setdefault("open_source_jobs", [])
    jobs.append(job)
    project["open_source_jobs"] = jobs[-30:]
    save_project(path, project)
    return {"status": "queued", "request_id": request_id, "engine": "wan2.2"}


@app.get("/projects/{project_id}/ai/video/{request_id}")
async def check_open_source_video(project_id: str, request_id: str):
    """Poll Wan 2.2 and save a verified generated clip to its scene."""
    _require_open_source_provider_auth()
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid video job ID.")
    path = project_path(project_id)
    project = read_project(path)
    job = next((item for item in project.get("open_source_jobs", [])
                if item.get("request_id") == request_id and item.get("capability") == "video"), None)
    if not job:
        raise HTTPException(status_code=404, detail="Wan video job not found.")
    if job.get("status") == "completed":
        return {"status": "completed", "request_id": request_id, "video_url": job.get("video_url")}
    if job.get("worker_mode") == "kaggle_pull":
        return {
            "status": job.get("status", "queued"),
            "request_id": request_id,
            "error": job.get("error"),
            "message": "Kaggle pull worker has not completed this scene yet.",
        }
    try:
        output = await get_wan_video(job.get("provider_prompt_id", ""))
        if output is None:
            return {"status": "queued", "request_id": request_id,
                    "message": "ComfyUI is still processing the video."}
        extension, data = output
    except OpenSourceAdapterError as exc:
        job["status"] = "failed"
        job["error"] = str(exc)[:300]
        save_project(path, project)
        raise HTTPException(status_code=502, detail=str(exc)) from None

    try:
        result = _attach_wan_video_asset(project_id, path, project, job, extension, data)
        worker = project.setdefault("open_source_video_worker", {})
        worker.update({"name": "kaggle-pull", "last_seen_at": int(time.time()), "status": "idle"})
        save_project(path, project)
        return result
    except HTTPException as exc:
        job["status"] = "failed"
        job["error"] = str(exc.detail)[:300]
        save_project(path, project)
        raise


@app.post("/projects/{project_id}/ai/video/{request_id}/retry")
async def retry_open_source_video(project_id: str, request_id: str):
    """Retry a failed Wan job up to three total submissions."""
    _require_open_source_provider_auth()
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid video job ID.")
    path = project_path(project_id)
    project = read_project(path)
    job = next((item for item in project.get("open_source_jobs", [])
                if item.get("request_id") == request_id and item.get("capability") == "video"), None)
    if not job:
        raise HTTPException(status_code=404, detail="Wan video job not found.")
    if job.get("status") != "failed":
        raise HTTPException(status_code=409, detail="Only failed video jobs can be retried.")
    attempts = int(job.get("attempt_count", 1) or 1)
    if attempts >= 3:
        raise HTTPException(status_code=409, detail="The maximum of three video attempts has been reached.")
    if job.get("worker_mode") == "kaggle_pull":
        job["status"] = "queued"
        job["attempt_count"] = attempts + 1
        job.pop("error", None)
        job.pop("worker_claimed_at", None)
        job["retried_at"] = int(time.time())
        save_project(path, project)
        return {"status": "queued", "request_id": request_id,
                "attempt_count": job["attempt_count"], "engine": "wan2.2"}
    scene = next((item for item in project.get("scenes", [])
                  if int(item.get("scene", 0)) == int(job.get("scene_number", 0))), None)
    if scene is None:
        raise HTTPException(status_code=404, detail="Target scene no longer exists.")
    image_data, image_extension = _load_wan_scene_image(project_id, scene)
    try:
        provider_prompt_id = await submit_wan_video(
            str(job.get("prompt") or ""),
            image_data=image_data,
            image_extension=image_extension,
        )
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    job["provider_prompt_id"] = provider_prompt_id
    job["attempt_count"] = attempts + 1
    job["status"] = "queued"
    job.pop("error", None)
    job["retried_at"] = int(time.time())
    save_project(path, project)
    return {"status": "queued", "request_id": request_id,
            "attempt_count": job["attempt_count"], "engine": "wan2.2"}


@app.get("/projects/{project_id}/ai/video-worker/readiness")
async def get_open_source_video_worker_readiness(project_id: str):
    """Report Kaggle pull mode or run a read-only ComfyUI/GPU/model preflight."""
    _require_open_source_provider_auth()
    project = read_project(project_path(project_id))
    execution_mode = os.getenv("NEXORA_WAN_EXECUTION_MODE", "kaggle_pull").strip().lower()
    if execution_mode == "kaggle_pull":
        worker = project.get("open_source_video_worker") or {}
        now = int(time.time())
        last_seen = int(worker.get("last_seen_at", 0) or 0)
        connected = bool(last_seen and now - last_seen <= 60)
        return {
            "status": "kaggle_pull_mode",
            "worker_connected": connected,
            "worker_status": worker.get("status", "offline") if connected else "offline",
            "worker_last_seen_at": last_seen or None,
            "message": "Kaggle worker heartbeat is recent." if connected else "Start the NEXORA Kaggle pull-worker cell. The worker connects outbound over HTTPS; no public ComfyUI tunnel is required.",
            "video_generation_verified": False,
            "generation_test_required": True,
        }
    try:
        return await check_wan_worker()
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


@app.post("/projects/{project_id}/ai/video-worker/next")
def claim_kaggle_wan_job(project_id: str):
    """Claim one queued scene job for the authenticated outbound Kaggle worker."""
    _require_open_source_provider_auth()
    if os.getenv("NEXORA_WAN_EXECUTION_MODE", "kaggle_pull").strip().lower() != "kaggle_pull":
        raise HTTPException(status_code=409, detail="Kaggle pull-worker mode is not enabled.")
    path = project_path(project_id)
    project = read_project(path)
    jobs = project.get("open_source_jobs", [])
    now = int(time.time())
    worker = project.setdefault("open_source_video_worker", {})
    previous_seen = int(worker.get("last_seen_at", 0) or 0)
    heartbeat_changed = now - previous_seen >= 30 or worker.get("status") != "idle"
    worker.update({"name": "kaggle-pull", "last_seen_at": now, "status": "idle"})
    changed = heartbeat_changed
    for item in jobs:
        if not isinstance(item, dict) or item.get("worker_mode") != "kaggle_pull" or item.get("capability") != "video":
            continue
        if item.get("status") == "processing" and now - int(item.get("worker_claimed_at", now) or now) > 3600:
            item["status"] = "queued"
            item.pop("worker_claimed_at", None)
            item["worker_recovered_at"] = now
            changed = True
    for job in jobs:
        if not isinstance(job, dict) or job.get("worker_mode") != "kaggle_pull" or job.get("capability") != "video" or job.get("status") != "queued":
            continue
        scene = next((item for item in project.get("scenes", [])
                      if int(item.get("scene", 0)) == int(job.get("scene_number", 0))), None)
        if scene is None:
            job["status"] = "failed"
            job["error"] = "Target scene no longer exists."
            changed = True
            continue
        try:
            image_data, image_extension = _load_wan_scene_image(project_id, scene)
        except HTTPException as exc:
            job["status"] = "failed"
            job["error"] = str(exc.detail)[:300]
            changed = True
            continue
        if not image_data or not image_extension:
            job["status"] = "failed"
            job["error"] = "Scene image is required for the Kaggle Wan image-to-video worker."
            changed = True
            continue
        job["status"] = "processing"
        job["worker_claimed_at"] = now
        job["worker_name"] = "kaggle-pull"
        worker.update({"last_seen_at": now, "status": "processing"})
        save_project(path, project)
        return {
            "status": "job",
            "request_id": job["request_id"],
            "scene_number": job["scene_number"],
            "prompt": job["prompt"],
            "image_extension": image_extension,
            "scene_image_base64": base64.b64encode(image_data).decode("ascii"),
            "attempt_count": job.get("attempt_count", 1),
        }
    if changed:
        save_project(path, project)
    return {"status": "idle"}


@app.post("/projects/{project_id}/ai/video-worker/{request_id}/complete")
async def complete_kaggle_wan_job(project_id: str, request_id: str, file: UploadFile = File(...)):
    """Validate and attach the MP4 returned by the authenticated Kaggle pull worker."""
    _require_open_source_provider_auth()
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid video job ID.")
    path = project_path(project_id)
    project = read_project(path)
    job = next((item for item in project.get("open_source_jobs", [])
                if item.get("request_id") == request_id
                and item.get("capability") == "video"
                and item.get("worker_mode") == "kaggle_pull"), None)
    if not job:
        raise HTTPException(status_code=404, detail="Kaggle Wan job not found.")
    if job.get("status") != "processing":
        raise HTTPException(status_code=409, detail="Kaggle Wan job is not currently claimed by a worker.")
    data = await file.read(MAX_VIDEO_SIZE + 1)
    await file.close()
    if len(data) > MAX_VIDEO_SIZE:
        raise HTTPException(status_code=413, detail="Generated video exceeds 100 MB.")
    extension = detect_video_extension(data)
    if extension != "mp4":
        raise HTTPException(status_code=415, detail="Kaggle Wan worker must return an MP4 video.")
    try:
        return _attach_wan_video_asset(project_id, path, project, job, extension, data)
    except HTTPException as exc:
        job["status"] = "failed"
        job["error"] = str(exc.detail)[:300]
        save_project(path, project)
        raise


@app.post("/projects/{project_id}/ai/video-worker/{request_id}/fail")
def fail_kaggle_wan_job(project_id: str, request_id: str, request: OpenSourceWorkerFailureRequest):
    """Record a bounded, user-visible failure from the temporary Kaggle worker."""
    _require_open_source_provider_auth()
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid video job ID.")
    path = project_path(project_id)
    project = read_project(path)
    job = next((item for item in project.get("open_source_jobs", [])
                if item.get("request_id") == request_id
                and item.get("capability") == "video"
                and item.get("worker_mode") == "kaggle_pull"), None)
    if not job:
        raise HTTPException(status_code=404, detail="Kaggle Wan job not found.")
    if job.get("status") != "processing":
        raise HTTPException(status_code=409, detail="Kaggle Wan job is not currently claimed by a worker.")
    job["status"] = "failed"
    job["error"] = request.error.strip()[:500]
    job["failed_at"] = int(time.time())
    worker = project.setdefault("open_source_video_worker", {})
    worker.update({"name": "kaggle-pull", "last_seen_at": int(time.time()), "status": "idle"})
    save_project(path, project)
    return {"status": "failed", "request_id": request_id}


@app.post("/projects/{project_id}/ai/voice")
async def generate_open_source_voice(project_id: str, request: OpenSourceVoiceRequest):
    """Generate and save a Kokoro voiceover through the operator-owned endpoint."""
    _require_open_source_provider_auth()
    path = project_path(project_id)
    project = read_project(path)
    try:
        extension, data = await generate_kokoro_voice(request.text, request.voice)
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    detected = detect_audio_extension(data)
    if not detected or detected != extension or len(data) > MAX_AUDIO_SIZE:
        raise HTTPException(status_code=422, detail="Kokoro returned an unsupported or oversized audio file.")
    safe_id = str(uuid.UUID(project_id))
    filename = f"{uuid.uuid4().hex}.{extension}"
    folder = ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    enforce_project_quota(safe_id, len(data))
    try:
        storage.upload_object(safe_id, filename, data, AUDIO_TYPES[extension])
    except storage.StorageError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    (folder / filename).write_bytes(data)
    audio_url = f"/projects/{safe_id}/audio-assets/{filename}"
    project.setdefault("audio", {})["voiceover"] = audio_url
    save_project(path, project)
    return {"status": "generated", "engine": "kokoro", "audio_url": audio_url,
            "size_bytes": len(data), "media_type": AUDIO_TYPES[extension]}


@app.post("/projects/{project_id}/ai/music")
async def queue_open_source_music(project_id: str, request: OpenSourceMusicRequest):
    """Queue an ACE-Step original music task."""
    _require_open_source_provider_auth()
    path = project_path(project_id)
    project = read_project(path)
    try:
        task_id = await submit_ace_music(request.prompt, request.duration_seconds)
    except OpenSourceAdapterError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    request_id = uuid.uuid4().hex
    job = {
        "request_id": request_id,
        "provider_task_id": task_id,
        "engine": "ace-step",
        "capability": "music",
        "prompt": request.prompt,
        "duration_seconds": request.duration_seconds,
        "status": "queued",
        "created_at": int(time.time()),
    }
    jobs = project.setdefault("open_source_jobs", [])
    jobs.append(job)
    project["open_source_jobs"] = jobs[-30:]
    save_project(path, project)
    return {"status": "queued", "request_id": request_id, "engine": "ace-step"}


@app.get("/projects/{project_id}/ai/music/{request_id}")
async def check_open_source_music(project_id: str, request_id: str):
    """Poll ACE-Step and save the completed track as project music."""
    _require_open_source_provider_auth()
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise HTTPException(status_code=400, detail="Invalid music job ID.")
    path = project_path(project_id)
    project = read_project(path)
    job = next((item for item in project.get("open_source_jobs", [])
                if item.get("request_id") == request_id and item.get("capability") == "music"), None)
    if not job:
        raise HTTPException(status_code=404, detail="ACE-Step music job not found.")
    if job.get("status") == "completed":
        return {"status": "completed", "request_id": request_id, "audio_url": job.get("audio_url")}
    try:
        result = await get_ace_music_status(job.get("provider_task_id", ""))
        if result.get("status") == "failed":
            job["status"] = "failed"
            job["error"] = "ACE-Step music generation failed."
            save_project(path, project)
            raise HTTPException(status_code=502, detail=job["error"])
        if result.get("status") != "completed":
            return {"status": "processing", "request_id": request_id}
        output = await get_ace_music_audio(job.get("provider_task_id", ""))
        if output is None:
            return {"status": "processing", "request_id": request_id}
        extension, data = output
    except OpenSourceAdapterError as exc:
        job["status"] = "failed"
        job["error"] = str(exc)[:300]
        save_project(path, project)
        raise HTTPException(status_code=502, detail=str(exc)) from None

    detected = detect_audio_extension(data)
    if not detected or detected != extension or len(data) > MAX_AUDIO_SIZE:
        job["status"] = "failed"
        job["error"] = "Generated music failed the supported format or size check."
        save_project(path, project)
        raise HTTPException(status_code=422, detail=job["error"])
    safe_id = str(uuid.UUID(project_id))
    filename = f"{uuid.uuid4().hex}.{extension}"
    folder = ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    enforce_project_quota(safe_id, len(data))
    try:
        storage.upload_object(safe_id, filename, data, AUDIO_TYPES[extension])
    except storage.StorageError as exc:
        job["status"] = "failed"
        job["error"] = "Generated music could not be saved to project storage."
        save_project(path, project)
        raise HTTPException(status_code=503, detail=str(exc)) from None
    (folder / filename).write_bytes(data)
    audio_url = f"/projects/{safe_id}/audio-assets/{filename}"
    project.setdefault("audio", {})["music"] = audio_url
    job["status"] = "completed"
    job["audio_url"] = audio_url
    job["size_bytes"] = len(data)
    job["completed_at"] = int(time.time())
    save_project(path, project)
    return {"status": "completed", "request_id": request_id, "audio_url": audio_url,
            "size_bytes": len(data), "media_type": AUDIO_TYPES[extension]}


@app.get("/projects/{project_id}/ai/film/jobs")
def list_open_source_film_jobs(project_id: str):
    _require_open_source_provider_auth()
    project = read_project(project_path(project_id))
    return {"jobs": [
        item for item in project.get("open_source_jobs", [])
        if item.get("capability") in {"video", "music"}
    ]}


@app.get("/projects/{project_id}/render/readiness")
def get_render_readiness(project_id: str, include_audio: bool | None = None):
    try:
        project = read_project(project_path(project_id))
        saved = project.get("output_settings") or {}
        use_audio = bool(saved.get("include_audio", True)) if include_audio is None else include_audio
        readiness = build_render_readiness(
            project_id,
            project,
            include_audio=use_audio,
        )
        return readiness
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@app.post("/projects/{project_id}/finalize")
def finalize_project_film(project_id: str, request: RenderRequest | None = None):
    """Render the final film, then verify its actual MP4 streams with ffprobe."""
    try:
        project = read_project(project_path(project_id))
        saved = project.get("output_settings") or {}
        options = request or RenderRequest(
            include_audio=saved.get("include_audio", True),
            video_style=saved.get("video_style", "cinematic"),
            platform_format=saved.get("platform_format", "youtube_standard"),
            burn_subtitles=saved.get("burn_subtitles", False),
        )
        readiness = build_render_readiness(
            project_id, project, include_audio=options.include_audio
        )
        if not readiness["can_render"]:
            raise HTTPException(
                status_code=409,
                detail={"message": "Final film is not ready. Add valid image or video media to every scene.", "readiness": readiness},
            )
        output = render_project(
            project_id,
            include_audio=options.include_audio,
            style=options.video_style,
            burn_subtitles=options.burn_subtitles,
            platform_format=options.platform_format,
        )
        verification = verify_rendered_video(
            output,
            require_audio=bool(readiness["audio_tracks_available"]),
        )
        variant = "with-audio" if options.include_audio else "video-only"
        _persist_export_asset(
            project_path(project_id), project, variant, output, "mp4", "video/mp4"
        )
        return {
            "status": "finalized",
            "file": f"/renders/{project_id}?variant={variant}",
            "variant": variant,
            "output_mode": readiness["output_mode"],
            "readiness": readiness,
            "verification": verification,
            "video_style": options.video_style,
            "platform_format": options.platform_format,
            "burn_subtitles": options.burn_subtitles,
            "size_bytes": output.stat().st_size,
        }
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from None


@app.post("/projects/{project_id}/render")
def create_render(project_id: str, request: RenderRequest | None = None):
    try:
        project = read_project(project_path(project_id))
        saved = project.get("output_settings") or {}
        options = request or RenderRequest(
            include_audio=saved.get("include_audio", True),
            video_style=saved.get("video_style", "cinematic"),
            platform_format=saved.get("platform_format", "youtube_standard"),
            burn_subtitles=saved.get("burn_subtitles", False)
        )
        output = render_project(
            project_id,
            include_audio=options.include_audio,
            style=options.video_style,
            burn_subtitles=options.burn_subtitles,
            platform_format=options.platform_format
        )
        variant = "with-audio" if options.include_audio else "video-only"
        _persist_export_asset(
            project_path(project_id),
            project,
            variant,
            output,
            "mp4",
            "video/mp4",
        )
        return {
            "status": "rendered",
            "file": f"/renders/{project_id}?variant={variant}",
            "variant": variant,
            "video_style": options.video_style,
            "platform_format": options.platform_format,
            "burn_subtitles": options.burn_subtitles,
            "size_bytes": output.stat().st_size
        }
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/projects/{project_id}/audio-export")
def create_audio_export(project_id: str):
    project = read_project(project_path(project_id))
    try:
        output = render_audio_mix(project_id)
        _persist_export_asset(
            project_path(project_id),
            project,
            "audio-mix",
            output,
            "m4a",
            "audio/mp4",
        )
        return {
            "status": "rendered",
            "file": f"/audio-renders/{project_id}",
            "size_bytes": output.stat().st_size
        }
    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/audio-renders/{project_id}")
def get_audio_export(project_id: str):
    project = read_project(project_path(project_id))
    try:
        safe_id = str(uuid.UUID(project_id))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project ID")
    output = EXPORTS / f"{safe_id}-audio-mix.m4a"
    _materialize_export_asset(project, safe_id, "audio-mix", output)
    return FileResponse(
        output,
        media_type="audio/mp4",
        filename=f"NEXORA-{safe_id}-audio-mix.m4a"
    )


@app.get("/renders/{project_id}")
def get_render(project_id: str, variant: str = "with-audio"):
    project = read_project(project_path(project_id))
    if variant not in {"with-audio", "video-only"}:
        raise HTTPException(status_code=400, detail="Invalid render variant")
    safe_id = str(uuid.UUID(project_id))
    output = EXPORTS / f"{safe_id}-{variant}.mp4"
    _materialize_export_asset(project, safe_id, variant, output)
    return FileResponse(
        output,
        media_type="video/mp4",
        filename=f"NEXORA-{project_id}-{variant}.mp4"
    )




def _require_admin_account():
    if os.environ.get("NEXORA_AUTH_MODE", "shared_token").strip().lower() == "supabase":
        allowed = {item.strip() for item in os.environ.get("NEXORA_ADMIN_USER_IDS", "").split(",") if item.strip()}
        if not identity.current_user_id() or identity.current_user_id() not in allowed:
            raise HTTPException(status_code=403, detail="Administrator access required.")


@app.post("/admin/storage-smoke")
def admin_storage_smoke():
    """Run a tiny authenticated cloud project/media round-trip and clean it up."""
    _require_admin_account()
    if not auth_required():
        raise HTTPException(status_code=403, detail="Cloud smoke checks require server authentication.")
    if not persistence.supabase_enabled():
        raise HTTPException(status_code=409, detail="Supabase storage backend is not enabled.")

    project_id = str(uuid.uuid4())
    filename = f"{uuid.uuid4().hex}.png"
    # A tiny valid 1x1 PNG; it is test data, not user content.
    sample = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000b49444154789c636000020000050001a5f645400000000049454e44ae426082"
    )
    project = {
        "id": project_id,
        "title": "NEXORA temporary cloud smoke test",
        "idea": "Automatically deleted after verification",
        "language": "en",
        "status": "smoke_test",
        "scenes": [{"scene": 1, "purpose": "Storage check", "visual": "Temporary test asset",
                    "duration_seconds": 1,
                    "image": f"/projects/{project_id}/assets/{filename}"}],
        "audio": {},
    }
    cache_file = ASSETS / project_id / filename
    checks = {"project_write_read": False, "media_upload_download": False,
              "asset_materialize": False, "cleanup": False}
    errors = []
    try:
        persistence.save_project(project)
        saved = persistence.get_project(project_id)
        checks["project_write_read"] = bool(saved and saved.get("id") == project_id)
        if not checks["project_write_read"]:
            raise RuntimeError("Cloud project write/read verification failed.")

        storage.upload_object(project_id, filename, sample, "image/png")
        downloaded = storage.download_object(project_id, filename)
        checks["media_upload_download"] = secrets.compare_digest(downloaded, sample)
        if not checks["media_upload_download"]:
            raise RuntimeError("Cloud media upload/download checksum mismatch.")

        storage.materialize_project_assets(project, ASSETS)
        checks["asset_materialize"] = cache_file.is_file() and secrets.compare_digest(cache_file.read_bytes(), sample)
        if not checks["asset_materialize"]:
            raise RuntimeError("Cloud media restore-to-render-cache verification failed.")
    except (persistence.PersistenceError, storage.StorageError, OSError, RuntimeError) as exc:
        errors.append(str(exc))
    finally:
        cleanup_errors = []
        try:
            storage.delete_object(project_id, filename)
        except storage.StorageError as exc:
            cleanup_errors.append(str(exc))
        try:
            persistence.delete_project(project_id)
        except persistence.PersistenceError as exc:
            cleanup_errors.append(str(exc))
        try:
            cache_file.unlink(missing_ok=True)
            cache_file.parent.rmdir()
        except OSError:
            pass
        checks["cleanup"] = not cleanup_errors
        errors.extend(cleanup_errors)

    ok = all(checks.values()) and not errors
    return JSONResponse(
        status_code=200 if ok else 502,
        content={"status": "passed" if ok else "failed", "checks": checks,
                 "temporary_data_removed": checks["cleanup"], "errors": errors[:3]},
    )



class CloudBackupRequest(BaseModel):
    passphrase: str = Field(min_length=12, max_length=256)


@app.post("/admin/cloud-backup")
def download_cloud_backup(request: CloudBackupRequest):
    _require_admin_account()
    if not auth_required():
        raise HTTPException(status_code=403, detail="Cloud backup requires server authentication.")
    if not persistence.supabase_enabled():
        raise HTTPException(status_code=409, detail="Supabase storage backend is not enabled.")
    try:
        encrypted = cloud_backup.create_cloud_backup(request.passphrase)
    except (cloud_backup.CloudBackupError, persistence.PersistenceError, storage.StorageError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return Response(
        content=encrypted,
        media_type="application/octet-stream",
        headers={"Content-Disposition": 'attachment; filename="NEXORA-cloud-backup.nxb"',
                 "Cache-Control": "no-store"},
    )


@app.post("/admin/cloud-restore")
async def upload_cloud_restore(
    passphrase: str = Form(..., min_length=12, max_length=256),
    file: UploadFile = File(...),
):
    _require_admin_account()
    if not auth_required():
        raise HTTPException(status_code=403, detail="Cloud restore requires server authentication.")
    if not persistence.supabase_enabled():
        raise HTTPException(status_code=409, detail="Supabase storage backend is not enabled.")
    data = await file.read(cloud_backup.MAX_BACKUP_BYTES + 1)
    await file.close()
    if len(data) > cloud_backup.MAX_BACKUP_BYTES:
        raise HTTPException(status_code=413, detail="Backup exceeds the 256 MiB limit.")
    try:
        result = cloud_backup.restore_cloud_backup(data, passphrase)
    except (cloud_backup.CloudBackupError, persistence.PersistenceError, storage.StorageError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return result


class ProviderGenerationRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    confirm_paid_generation: bool = False
    image_url: str | None = Field(default=None, max_length=2048)
    duration_seconds: int | None = Field(default=None, ge=5, le=180)
    scene_number: int | None = Field(default=None, ge=1, le=100)


def _provider_media_url(capability: str, result: dict) -> str | None:
    if not isinstance(result, dict):
        return None
    if capability == "image":
        images = result.get("images") or []
        if images and isinstance(images[0], dict):
            return images[0].get("url")
    if capability == "video":
        video = result.get("video")
        return video.get("url") if isinstance(video, dict) else (video if isinstance(video, str) else result.get("video_url"))
    if capability in {"voice", "music"}:
        for key in ("audio", "audio_file", "audio_url"):
            value = result.get(key)
            if isinstance(value, dict) and value.get("url"):
                return value["url"]
            if isinstance(value, str) and value.startswith("https://"):
                return value
    return None


async def _save_provider_media(project_id: str, capability: str, media_url: str,
                               project: dict, scene_number: int | None) -> dict:
    parsed = urlparse(media_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (host == "fal.media" or host.endswith(".fal.media")):
        raise RuntimeError("Provider media URL is not from an approved fal media host.")
    async with httpx.AsyncClient(timeout=90.0, follow_redirects=False) as client:
        response = await client.get(media_url)
        response.raise_for_status()
        content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
        allowed = {
            "image": {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"},
            "video": {"video/mp4": "mp4", "video/webm": "webm", "video/quicktime": "mov"},
            "voice": {"audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav", "audio/ogg": "ogg", "audio/mp4": "m4a"},
            "music": {"audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav", "audio/ogg": "ogg", "audio/mp4": "m4a"},
        }
        extension = allowed[capability].get(content_type)
        if not extension:
            url_extension = Path(parsed.path).suffix.lower().lstrip(".")
            guessed = mimetypes.guess_extension(content_type) if content_type else None
            candidate = url_extension or (guessed or "").lstrip(".")
            extension = candidate if candidate in set(allowed[capability].values()) else None
            if not extension:
                raise RuntimeError("Provider returned an unsupported media type.")
            content_type = next(
                mime for mime, suffix in allowed[capability].items() if suffix == extension
            )
        limit = MAX_VIDEO_SIZE if capability == "video" else MAX_AUDIO_SIZE if capability in {"voice", "music"} else MAX_IMAGE_SIZE
        data = response.content
        if not data or len(data) > limit:
            raise RuntimeError("Generated media is empty or exceeds the Studio size limit.")

    safe_id = str(uuid.UUID(project_id))
    filename = f"{uuid.uuid4().hex}.{extension}"
    enforce_project_quota(safe_id, len(data))
    if persistence.supabase_enabled() and len(data) > storage.MAX_OBJECT_SIZE:
        raise RuntimeError("Generated media exceeds the private cloud storage per-file limit.")
    storage.upload_object(safe_id, filename, data, content_type)
    folder = ASSETS / safe_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / filename).write_bytes(data)

    if capability == "image":
        local_url = f"/projects/{safe_id}/assets/{filename}"
        if scene_number is not None:
            target = next((s for s in project.get("scenes", []) if int(s.get("scene", 0)) == scene_number), None)
            if target:
                target["image"] = local_url
    elif capability == "video":
        local_url = f"/projects/{safe_id}/video-assets/{filename}"
        if scene_number is not None:
            target = next((s for s in project.get("scenes", []) if int(s.get("scene", 0)) == scene_number), None)
            if target:
                target["video"] = local_url
    else:
        local_url = f"/projects/{safe_id}/audio-assets/{filename}"
        project.setdefault("audio", {})["voiceover" if capability == "voice" else "music"] = local_url

    item = {"capability": capability, "url": local_url, "size_bytes": len(data), "media_type": content_type}
    project.setdefault("generated_media", []).append(item)
    return item


@app.post("/projects/{project_id}/generation/{capability}")
async def start_provider_generation(project_id: str, capability: Literal["image", "video", "voice", "music"],
                                    request: ProviderGenerationRequest):
    if not auth_required():
        raise HTTPException(status_code=403, detail="Paid generation requires server authentication.")
    if not fal_queue.paid_generation_enabled():
        raise HTTPException(status_code=409, detail="External providers are disabled. Configure both provider safety switches first.")
    if not request.confirm_paid_generation:
        raise HTTPException(status_code=428, detail="Explicit per-request paid-generation confirmation is required.")
    path = project_path(project_id)
    project = read_project(path)
    if request.scene_number is not None and not any(
        int(scene.get("scene", 0)) == request.scene_number for scene in project.get("scenes", [])
    ):
        raise HTTPException(status_code=404, detail="Scene not found.")
    readiness = provider_status()
    capability_readiness = readiness.get("capabilities", {}).get(capability, {})
    if (
        readiness.get("external_generation_enabled") is not True
        or capability_readiness.get("status") != "configured_not_tested"
        or capability_readiness.get("provider") != "fal"
    ):
        raise HTTPException(
            status_code=409,
            detail="The selected generation capability is not configured with the implemented fal provider.",
        )
    try:
        payload = fal_queue.build_input(capability, request.prompt, request.image_url, request.duration_seconds)
        submitted = await fal_queue.submit(capability, payload)
    except fal_queue.FalProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    job = {
        "capability": capability,
        "request_id": submitted["request_id"],
        "model": submitted["model"],
        "status_url": submitted["status_url"],
        "response_url": submitted["response_url"],
        "status": submitted["status"],
        "queue_position": submitted.get("queue_position"),
        "scene_number": request.scene_number,
    }
    project.setdefault("provider_jobs", []).append(job)
    save_project(path, project)
    return {
        "status": job["status"],
        "capability": capability,
        "request_id": job["request_id"],
        "model": job["model"],
        "queue_position": job["queue_position"],
        "message": "Provider job queued. Check its status to retrieve and save the generated media."
    }


@app.get("/projects/{project_id}/generation/{capability}/{request_id}")
async def get_provider_generation(project_id: str, capability: Literal["image", "video", "voice", "music"],
                                  request_id: str):
    if not auth_required():
        raise HTTPException(status_code=403, detail="Provider job access requires server authentication.")
    if not re.fullmatch(r"[A-Za-z0-9-]{8,100}", request_id):
        raise HTTPException(status_code=400, detail="Invalid provider request ID.")
    path = project_path(project_id)
    project = read_project(path)
    job = next((item for item in project.get("provider_jobs", [])
                if item.get("request_id") == request_id and item.get("capability") == capability), None)
    if not job:
        raise HTTPException(status_code=404, detail="Provider job not found.")
    if job.get("status") == "COMPLETED" and job.get("result"):
        return {"status": "COMPLETED", "request_id": request_id, "media": job.get("media"), "result": job["result"]}
    try:
        checked = await fal_queue.check(job)
    except fal_queue.FalProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
    job["status"] = checked["status"]
    job["queue_position"] = checked.get("queue_position")
    if checked.get("error"):
        job["error"] = checked["error"]
    media_url = _provider_media_url(capability, checked.get("result") or {})
    if checked["status"] == "COMPLETED" and media_url:
        try:
            job["media"] = await _save_provider_media(project_id, capability, media_url, project, job.get("scene_number"))
        except (httpx.HTTPError, OSError, RuntimeError, storage.StorageError) as exc:
            job["media_save_error"] = str(exc)[:300]
            job["external_media_url"] = media_url
    if checked.get("result") is not None:
        job["result"] = checked["result"]
    save_project(path, project)
    return {
        "status": job["status"],
        "request_id": request_id,
        "queue_position": job.get("queue_position"),
        "media": job.get("media"),
        "media_save_error": job.get("media_save_error"),
        "external_media_url": job.get("external_media_url"),
        "error": job.get("error"),
    }


@app.get("/projects/{project_id}/generation-jobs")
def list_provider_generation_jobs(project_id: str):
    """Return resumable provider-job metadata without queue URLs or credentials."""
    if not auth_required():
        raise HTTPException(status_code=403, detail="Provider job access requires server authentication.")
    project = read_project(project_path(project_id))
    jobs = []
    for item in project.get("provider_jobs", []):
        if not isinstance(item, dict):
            continue
        capability = item.get("capability")
        request_id = item.get("request_id")
        if capability not in {"image", "video", "voice", "music"}:
            continue
        if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9-]{8,100}", request_id):
            continue
        media = item.get("media")
        safe_media = None
        if isinstance(media, dict) and isinstance(media.get("url"), str):
            safe_media = {
                "capability": capability,
                "url": media["url"],
                "size_bytes": media.get("size_bytes"),
                "media_type": media.get("media_type"),
            }
        jobs.append({
            "capability": capability,
            "request_id": request_id,
            "model": str(item.get("model") or ""),
            "status": str(item.get("status") or "UNKNOWN"),
            "queue_position": item.get("queue_position"),
            "scene_number": item.get("scene_number"),
            "media": safe_media,
            "media_save_error": str(item.get("media_save_error") or "")[:300] or None,
            "error": str(item.get("error") or "")[:500] or None,
        })
    return {"project_id": project_id, "jobs": jobs[-20:]}


app.include_router(dashboard_router)
