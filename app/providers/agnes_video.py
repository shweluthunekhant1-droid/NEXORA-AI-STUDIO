"""Agnes AI video adapter with strict opt-in and zero-cost acknowledgement gates.

The provider's promotional $0 pricing is temporary and account-dependent.
This adapter never submits a request unless the operator enables it and
acknowledges the current $0 terms; each request also requires confirmation.
"""
from __future__ import annotations

import os
import re
from urllib.parse import urlparse

import httpx

API_BASE = "https://apihub.agnes-ai.com"
MODEL = "agnes-video-2.5-flash"


class AgnesVideoError(RuntimeError):
    """Safe Agnes adapter error without credentials or remote response bodies."""


def readiness() -> dict:
    enabled = os.getenv("NEXORA_AGNES_VIDEO_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    zero_cost_ack = os.getenv("NEXORA_AGNES_VIDEO_ZERO_COST_ACK", "false").strip().lower() in {"1", "true", "yes", "on"}
    key_present = bool(os.getenv("AGNES_API_KEY", "").strip())
    if not enabled:
        status = "disabled"
    elif not zero_cost_ack:
        status = "zero_cost_terms_not_acknowledged"
    elif not key_present:
        status = "credential_missing"
    else:
        status = "configured_not_tested"
    return {
        "provider": "agnes",
        "model": MODEL,
        "status": status,
        "enabled": enabled,
        "zero_cost_terms_acknowledged": zero_cost_ack,
        "credential_present": key_present,
        "automatic_requests": False,
        "per_request_zero_cost_confirmation_required": True,
        "pricing_notice": "The published $0 price is a limited-time promotion and may change. Verify the account's current price before each request.",
    }


def _api_key() -> str:
    status = readiness()
    if status["status"] != "configured_not_tested":
        raise AgnesVideoError("Agnes video is not enabled, its current zero-cost terms are not acknowledged, or the server API key is missing.")
    return os.environ["AGNES_API_KEY"].strip()


async def submit_video(prompt: str, seconds: int, aspect_ratio: str) -> dict:
    key = _api_key()
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 4000:
        raise AgnesVideoError("Prompt must contain 1 to 4000 characters.")
    if isinstance(seconds, bool) or not isinstance(seconds, int) or not 4 <= seconds <= 12:
        raise AgnesVideoError("Agnes Video 2.5 Flash supports 4 to 12 seconds per request.")
    if aspect_ratio not in {"16:9", "9:16", "1:1", "4:3", "3:4", "21:9"}:
        raise AgnesVideoError("Unsupported aspect ratio.")
    payload = {
        "model": MODEL,
        "prompt": prompt.strip(),
        "seconds": str(seconds),
        "mode": "text",
        "size": "720P",
        "aspect_ratio": aspect_ratio,
        "n": 1,
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=10.0), follow_redirects=False) as client:
            response = await client.post(
                f"{API_BASE}/v1/videos",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AgnesVideoError("Agnes video task could not be submitted. Check the provider status and server logs.") from exc
    video_id = str(data.get("video_id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,160}", video_id):
        raise AgnesVideoError("Agnes did not return a valid video_id.")
    status = str(data.get("status") or "queued").lower()
    if status not in {"queued", "in_progress", "completed", "failed"}:
        raise AgnesVideoError("Agnes returned an unknown task status.")
    return {"video_id": video_id, "model": MODEL, "status": status, "progress": data.get("progress", 0)}


async def get_video(video_id: str) -> dict:
    key = _api_key()
    if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,160}", video_id):
        raise AgnesVideoError("Invalid Agnes video ID.")
    try:
        async with httpx.AsyncClient(timeout=45.0, follow_redirects=False) as client:
            response = await client.get(
                f"{API_BASE}/agnesapi",
                params={"video_id": video_id, "model_name": MODEL},
                headers={"Authorization": f"Bearer {key}"},
            )
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AgnesVideoError("Agnes video status could not be retrieved.") from exc
    status = str(data.get("status") or "").lower()
    if status not in {"queued", "in_progress", "completed", "failed"}:
        raise AgnesVideoError("Agnes returned an unknown task status.")
    url = data.get("url")
    if url is not None and not isinstance(url, str):
        raise AgnesVideoError("Agnes returned an invalid media URL.")
    return {
        "video_id": video_id,
        "model": MODEL,
        "status": status,
        "progress": max(0, min(100, int(data.get("progress") or 0))),
        "url": url,
        "error": str(data.get("error") or "")[:500] or None,
    }


async def download_video(url: str, max_bytes: int) -> bytes:
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "platform-outputs.agnes-ai.space"
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise AgnesVideoError("Agnes returned a media URL outside the approved output host.")
    try:
        async with httpx.AsyncClient(timeout=120.0, follow_redirects=False) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
                if content_type not in {"video/mp4", "application/octet-stream"}:
                    raise AgnesVideoError("Agnes output is not an MP4 video.")
                chunks = []
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > max_bytes:
                        raise AgnesVideoError("Agnes video exceeds the NEXORA upload limit.")
                    chunks.append(chunk)
                data = b"".join(chunks)
    except AgnesVideoError:
        raise
    except httpx.HTTPError as exc:
        raise AgnesVideoError("Agnes video could not be downloaded.") from exc
    if len(data) < 12 or data[4:8] != b"ftyp":
        raise AgnesVideoError("Agnes output failed MP4 file validation.")
    return data
