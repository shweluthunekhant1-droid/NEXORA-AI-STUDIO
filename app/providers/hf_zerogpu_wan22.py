"""Hugging Face ZeroGPU adapter for the public Wan 2.2 I2V Space.

The token is read only from the server environment. Never pass it from a client,
log it, or expose it in API responses.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from urllib.parse import quote, urlparse

import httpx

from app.providers.open_source_adapters import OpenSourceAdapterError

_SPACE_URL = "https://zerogpu-aoti-wan2-2-fp8da-aoti-faster.hf.space"
_MAX_IMAGE_BYTES = 20 * 1024 * 1024
_MAX_VIDEO_BYTES = 100 * 1024 * 1024
_MAX_PROMPT_CHARS = 3000


def _headers() -> dict[str, str]:
    token = os.getenv("HF_TOKEN", "").strip()
    if not token or not re.fullmatch(r"hf_[A-Za-z0-9]{20,}", token):
        raise OpenSourceAdapterError("HF_TOKEN is not configured with a valid Hugging Face token.")
    return {"X-HF-Authorization": f"Bearer {token}"}


def _safe_output_path(item: dict) -> str:
    """Resolve only a Space-local Gradio file result; reject arbitrary URLs."""
    url = item.get("url")
    path = item.get("path")
    if isinstance(url, str) and url:
        parsed = urlparse(url)
        expected = urlparse(_SPACE_URL)
        if parsed.scheme != "https" or parsed.netloc != expected.netloc:
            raise OpenSourceAdapterError("Hugging Face returned an unexpected video host.")
        if not (parsed.path.startswith("/gradio_api/file=") or parsed.path.startswith("/file=")):
            raise OpenSourceAdapterError("Hugging Face returned an unsupported video route.")
        return parsed.path
    if isinstance(path, str) and path and not path.startswith(("http://", "https://")):
        return "/gradio_api/file=" + quote(path, safe="/")
    raise OpenSourceAdapterError("Hugging Face returned no valid video file reference.")


async def generate_hf_wan22_i2v(
    image_bytes: bytes,
    image_name: str,
    prompt: str,
    duration_seconds: float = 3.0,
    steps: int = 4,
    timeout_seconds: int = 900,
) -> tuple[str, bytes]:
    """Generate one short Wan 2.2 I2V clip through the Space's authenticated Gradio queue.

    This is a short-clip adapter, not a 50-second continuous-video renderer.
    Callers must supply a scene image and must not imply temporal continuity
    between separately generated clips.
    """
    if not isinstance(image_bytes, bytes) or not 16 <= len(image_bytes) <= _MAX_IMAGE_BYTES:
        raise OpenSourceAdapterError("Scene image must be between 16 bytes and 20 MB.")
    if not image_bytes.startswith(b"\\x89PNG\\r\\n\\x1a\\n"):
        raise OpenSourceAdapterError("Scene image must be a valid PNG file.")
    if not isinstance(image_name, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", image_name):
        raise OpenSourceAdapterError("Scene image filename is invalid.")
    prompt = str(prompt).strip()
    if not 3 <= len(prompt) <= _MAX_PROMPT_CHARS:
        raise OpenSourceAdapterError("Video prompt must contain 3 to 3000 characters.")
    if not 0.5 <= float(duration_seconds) <= 5.0:
        raise OpenSourceAdapterError("This free Space supports short clips up to 5 seconds.")
    if int(steps) not in (4, 6, 8):
        raise OpenSourceAdapterError("Wan 2.2 inference steps must be 4, 6, or 8.")

    headers = _headers()
    timeout = httpx.Timeout(timeout_seconds, connect=20.0)
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
            # Discover the live Gradio dependency index instead of hard-coding it.
            config_response = await client.get(f"{_SPACE_URL}/config", headers=headers)
            config_response.raise_for_status()
            config = config_response.json()
            dependencies = config.get("dependencies", []) if isinstance(config, dict) else []
            dependency = next(
                (
                    dep for dep in dependencies
                    if isinstance(dep, dict)
                    and str(dep.get("api_name", "")).lstrip("/") == "generate_video"
                ),
                None,
            )
            if not isinstance(dependency, dict) or not isinstance(dependency.get("id"), int):
                raise OpenSourceAdapterError("Wan 2.2 Space API schema is unavailable or has changed.")

            upload_response = await client.post(
                f"{_SPACE_URL}/gradio_api/upload",
                headers=headers,
                files={"files": (image_name, image_bytes, "image/png")},
            )
            upload_response.raise_for_status()
            uploaded = upload_response.json()
            if not isinstance(uploaded, list) or not uploaded or not isinstance(uploaded[0], str):
                raise OpenSourceAdapterError("Hugging Face did not accept the scene image.")

            file_data = {
                "path": uploaded[0],
                "orig_name": image_name,
                "mime_type": "image/png",
                "is_stream": False,
                "meta": {"_type": "gradio.FileData"},
            }
            session_hash = uuid.uuid4().hex
            join_response = await client.post(
                f"{_SPACE_URL}/gradio_api/queue/join",
                headers={**headers, "Content-Type": "application/json"},
                json={
                    "data": [
                        file_data,
                        prompt,
                        int(steps),
                        "low quality, blurry, distorted, flicker, artifacts, deformed",
                        float(duration_seconds),
                        1.0,
                        1.0,
                        42,
                        True,
                    ],
                    "fn_index": dependency["id"],
                    "session_hash": session_hash,
                },
            )
            join_response.raise_for_status()
            joined = join_response.json()
            if not isinstance(joined, dict) or not joined.get("event_id"):
                raise OpenSourceAdapterError("Hugging Face did not queue the Wan 2.2 job.")

            result_payload = None
            async with client.stream(
                "GET",
                f"{_SPACE_URL}/gradio_api/queue/data",
                params={"session_hash": session_hash},
                headers=headers,
            ) as stream:
                stream.raise_for_status()
                async for line in stream.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    try:
                        event = json.loads(raw)
                    except ValueError:
                        continue
                    message = event.get("msg") if isinstance(event, dict) else None
                    if message == "process_completed":
                        result_payload = event.get("output")
                        break
                    if message == "queue_full":
                        raise OpenSourceAdapterError("Hugging Face ZeroGPU queue is unavailable.")
                    if message == "process_starts":
                        continue
                    if message == "process_generating":
                        continue
                    if message == "unexpected_error":
                        raise OpenSourceAdapterError("Hugging Face Wan 2.2 generation failed.")

            data = result_payload.get("data") if isinstance(result_payload, dict) else None
            if not isinstance(data, list) or not data or not isinstance(data[0], dict):
                raise OpenSourceAdapterError("Hugging Face completed without a video output.")
            output_path = _safe_output_path(data[0])
            video_response = await client.get(f"{_SPACE_URL}{output_path}", headers=headers)
            video_response.raise_for_status()
            video = video_response.content
    except OpenSourceAdapterError:
        raise
    except (httpx.HTTPError, ValueError, KeyError, TypeError, asyncio.TimeoutError) as exc:
        raise OpenSourceAdapterError(
            "Hugging Face Wan 2.2 request failed. Check token access, Space availability, and ZeroGPU quota."
        ) from exc

    if not video or len(video) > _MAX_VIDEO_BYTES:
        raise OpenSourceAdapterError("Generated video is empty or exceeds the 100 MB limit.")
    if len(video) < 12 or video[4:8] != b"ftyp":
        raise OpenSourceAdapterError("Hugging Face did not return a valid MP4 video.")
    return "mp4", video


async def check_hf_wan22_space() -> dict:
    """Check token authentication and Space API availability without consuming GPU time."""
    headers = _headers()
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=False) as client:
            response = await client.get(f"{_SPACE_URL}/config", headers=headers)
            response.raise_for_status()
            config = response.json()
    except OpenSourceAdapterError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError(
            "Hugging Face token authentication or Wan 2.2 Space access failed."
        ) from exc

    dependencies = config.get("dependencies", []) if isinstance(config, dict) else []
    api_ready = any(
        isinstance(dep, dict) and str(dep.get("api_name", "")).lstrip("/") == "generate_video"
        and isinstance(dep.get("id"), int)
        for dep in dependencies
    )
    return {
        "status": "ready" if api_ready else "api_schema_changed",
        "authenticated": True,
        "space_api_ready": api_ready,
        "gpu_generation_tested": False,
        "space_url": _SPACE_URL,
    }
