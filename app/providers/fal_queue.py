"""Server-side fal queue integration with explicit paid-generation consent.

No credentials are returned to clients. Requests are never submitted unless
both deployment-level switches and per-request confirmation are enabled.
"""
from __future__ import annotations

import os
import re
from urllib.parse import urlparse

import httpx


class FalProviderError(RuntimeError):
    pass


DEFAULT_MODELS = {
    "image": "fal-ai/flux/schnell",
    "video": "fal-ai/wan-25-preview/image-to-video",
    "voice": "fal-ai/gemini-tts",
    "music": "cassetteai/music-generator",
}
MODEL_ENV = {
    key: f"NEXORA_FAL_{key.upper()}_MODEL" for key in DEFAULT_MODELS
}
QUEUE_ROOT = "https://queue.fal.run"


def configured_model(capability: str) -> str:
    if capability not in DEFAULT_MODELS:
        raise FalProviderError("Unsupported generation capability.")
    model = os.getenv(MODEL_ENV[capability], DEFAULT_MODELS[capability]).strip()
    if not re.fullmatch(r"[A-Za-z0-9._/-]{3,180}", model) or ".." in model:
        raise FalProviderError("Configured fal model ID is invalid.")
    return model


def _trusted_queue_url(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != "queue.fal.run":
        raise FalProviderError("Provider returned an untrusted queue URL.")
    return value


def _headers() -> dict[str, str]:
    key = os.getenv("FAL_KEY", "").strip()
    if not key:
        raise FalProviderError("FAL_KEY is not configured.")
    return {"Authorization": f"Key {key}", "Content-Type": "application/json"}


def paid_generation_enabled() -> bool:
    return (
        os.getenv("NEXORA_ENABLE_EXTERNAL_PROVIDERS", "false").strip().lower()
        in {"1", "true", "yes", "on"}
        and os.getenv("NEXORA_ALLOW_PAID_GENERATION", "false").strip().lower()
        in {"1", "true", "yes", "on"}
    )


def build_input(capability: str, prompt: str, image_url: str | None = None,
                duration_seconds: int | None = None) -> dict:
    text = str(prompt or "").strip()
    if not text or len(text) > 4000:
        raise FalProviderError("Prompt must contain 1 to 4000 characters.")
    payload = {"prompt": text}
    if capability == "video":
        if not image_url:
            raise FalProviderError("Image-to-video requires an HTTPS image URL.")
        parsed = urlparse(image_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise FalProviderError("The source image URL must use HTTPS.")
        payload["image_url"] = image_url
    elif capability == "music":
        duration = int(duration_seconds or 30)
        if duration < 5 or duration > 180:
            raise FalProviderError("Music duration must be between 5 and 180 seconds.")
        payload["duration"] = duration
    elif capability not in {"image", "voice"}:
        raise FalProviderError("Unsupported generation capability.")
    return payload


async def submit(capability: str, payload: dict) -> dict:
    model = configured_model(capability)
    headers = _headers()
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{QUEUE_ROOT}/{model}", headers=headers, json=payload
            )
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise FalProviderError("fal request could not be submitted. Check provider status and model configuration.") from exc

    request_id = str(data.get("request_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9-]{8,100}", request_id):
        raise FalProviderError("Provider returned an invalid request ID.")
    status_value = str(data.get("status") or "IN_QUEUE")
    if status_value not in {"IN_QUEUE", "IN_PROGRESS", "COMPLETED"}:
        raise FalProviderError("Provider returned an unknown queue status.")
    status_url = _trusted_queue_url(str(data.get("status_url") or ""))
    response_url = _trusted_queue_url(str(data.get("response_url") or ""))
    return {
        "request_id": request_id,
        "model": model,
        "status_url": status_url,
        "response_url": response_url,
        "status": status_value,
        "queue_position": data.get("queue_position"),
    }


async def check(request: dict) -> dict:
    headers = _headers()
    status_url = _trusted_queue_url(str(request.get("status_url") or ""))
    response_url = _trusted_queue_url(str(request.get("response_url") or ""))
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            status_response = await client.get(status_url, headers=headers)
            status_response.raise_for_status()
            status = status_response.json()
            result = None
            if status.get("status") == "COMPLETED" and not status.get("error"):
                result_response = await client.get(response_url, headers=headers)
                result_response.raise_for_status()
                result = result_response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise FalProviderError("fal status/result request failed.") from exc
    status_value = str(status.get("status") or "UNKNOWN")
    if status_value not in {"IN_QUEUE", "IN_PROGRESS", "COMPLETED"}:
        raise FalProviderError("fal returned an unknown queue status.")
    return {
        "status": status_value,
        "queue_position": status.get("queue_position"),
        "error": str(status.get("error") or "")[:500] or None,
        "result": result,
    }
