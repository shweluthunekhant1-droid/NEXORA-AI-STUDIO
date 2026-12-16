"""Self-hosted open-source text and image adapters.

Only administrator-configured endpoints are contacted. No public hosted API,
paid fallback, model download, or arbitrary client-supplied workflow is used.
"""
from __future__ import annotations

import json
import os
import re
from urllib.parse import urlparse

import httpx


class OpenSourceAdapterError(RuntimeError):
    """Safe adapter error without credentials or remote response bodies."""


def _base_url(env_name: str) -> str:
    value = os.getenv(env_name, "").strip()
    if not value:
        raise OpenSourceAdapterError(f"{env_name} is not configured.")
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if (
        parsed.scheme not in {"https", "http"}
        or not host
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or (parsed.scheme == "http" and host not in local_hosts)
    ):
        raise OpenSourceAdapterError(f"{env_name} must be an HTTPS URL (HTTP is allowed only for localhost).")
    return value.rstrip("/")


async def generate_script(idea: str, language: str) -> dict:
    base = _base_url("NEXORA_OLLAMA_BASE_URL")
    model = os.getenv("NEXORA_OLLAMA_MODEL", "").strip()
    if not model or len(model) > 120 or not re.fullmatch(r"[A-Za-z0-9._:/-]+", model):
        raise OpenSourceAdapterError("NEXORA_OLLAMA_MODEL must name a model already installed on the Ollama server.")
    system = (
        "You are the screenwriter inside NEXORA AI Studio. Create an original, "
        "coherent short-film script in the requested language. Return plain text "
        "with a title, logline, and numbered scenes. For each scene include "
        "purpose, visual description, dialogue/narration, and suggested duration. "
        "Do not claim to have generated images or video."
    )
    user = f"Language: {language}\nStory idea: {idea}\nCreate 4 to 8 production-ready scenes."
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=10.0), follow_redirects=False) as client:
            response = await client.post(
                f"{base}/api/chat",
                json={
                    "model": model,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "stream": False,
                },
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError("Ollama script generation failed. Check the private endpoint, model, and server logs.") from exc
    content = payload.get("message", {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise OpenSourceAdapterError("Ollama returned an empty script.")
    return {"model": model, "text": content.strip()[:24000]}


def _validate_comfy_image_location(filename: str, subfolder: str, file_type: str) -> None:
    """Reject traversal, encoded separators, and control characters in image references."""
    if (
        not filename
        or len(filename) > 255
        or any(char in filename for char in ("/", "\\", "%", "?", "#"))
        or any(ord(char) < 32 or ord(char) == 127 for char in filename)
    ):
        raise OpenSourceAdapterError("ComfyUI returned an invalid image filename.")
    segments = subfolder.split("/")
    if (
        file_type not in {"output", "temp", "input"}
        or "\\" in subfolder
        or "%" in subfolder
        or subfolder.startswith("/")
        or any(segment in {".", ".."} for segment in segments)
        or any(ord(char) < 32 or ord(char) == 127 for char in subfolder)
    ):
        raise OpenSourceAdapterError("ComfyUI returned an invalid image location.")


def _comfy_workflow(prompt: str) -> dict:
    raw = os.getenv("NEXORA_COMFYUI_WORKFLOW_JSON", "").strip()
    node_id = os.getenv("NEXORA_COMFYUI_PROMPT_NODE_ID", "").strip()
    if not raw or not node_id:
        raise OpenSourceAdapterError("ComfyUI workflow JSON and prompt node ID must be configured by the server operator.")
    try:
        workflow = json.loads(raw)
    except ValueError as exc:
        raise OpenSourceAdapterError("Configured ComfyUI workflow is not valid JSON.") from exc
    if not isinstance(workflow, dict) or not 1 <= len(workflow) <= 500:
        raise OpenSourceAdapterError("Configured ComfyUI workflow must contain between 1 and 500 nodes.")
    node = workflow.get(node_id)
    if not isinstance(node, dict) or node.get("class_type") != "CLIPTextEncode":
        raise OpenSourceAdapterError("Configured ComfyUI prompt node must be a CLIPTextEncode node.")
    inputs = node.get("inputs")
    if not isinstance(inputs, dict) or "text" not in inputs:
        raise OpenSourceAdapterError("Configured ComfyUI prompt node has no text input.")
    node["inputs"]["text"] = prompt
    return workflow


async def submit_comfy_image(prompt: str) -> str:
    base = _base_url("NEXORA_COMFYUI_BASE_URL")
    workflow = _comfy_workflow(prompt)
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
            response = await client.post(f"{base}/prompt", json={"prompt": workflow})
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError("ComfyUI rejected the image workflow or is unreachable.") from exc
    prompt_id = str(payload.get("prompt_id") or "")
    if not re.fullmatch(r"[A-Fa-f0-9-]{16,80}", prompt_id):
        raise OpenSourceAdapterError("ComfyUI did not return a valid prompt ID.")
    if payload.get("node_errors"):
        raise OpenSourceAdapterError("ComfyUI reported workflow node errors.")
    return prompt_id


async def get_comfy_image(prompt_id: str) -> tuple[str, bytes] | None:
    if not re.fullmatch(r"[A-Fa-f0-9-]{16,80}", str(prompt_id)):
        raise OpenSourceAdapterError("Invalid ComfyUI prompt ID.")
    base = _base_url("NEXORA_COMFYUI_BASE_URL")
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=False) as client:
            history_response = await client.get(f"{base}/history/{prompt_id}")
            history_response.raise_for_status()
            history = history_response.json()
            record = history.get(prompt_id)
            if not isinstance(record, dict):
                return None
            status = record.get("status") or {}
            if status.get("status_str") == "error":
                raise OpenSourceAdapterError("ComfyUI image workflow failed. Check the workflow and model installation.")
            outputs = record.get("outputs") or {}
            image_info = None
            for output in outputs.values():
                images = output.get("images") if isinstance(output, dict) else None
                if isinstance(images, list) and images:
                    image_info = images[0]
                    break
            if not isinstance(image_info, dict):
                return None
            filename = str(image_info.get("filename") or "")
            subfolder = str(image_info.get("subfolder") or "")
            file_type = str(image_info.get("type") or "output")
            _validate_comfy_image_location(filename, subfolder, file_type)
            image_response = await client.get(
                f"{base}/view",
                params={"filename": filename, "subfolder": subfolder, "type": file_type},
            )
            image_response.raise_for_status()
            data = image_response.content
    except OpenSourceAdapterError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError("Could not retrieve the generated image from ComfyUI.") from exc
    if not data or len(data) > 8 * 1024 * 1024:
        raise OpenSourceAdapterError("Generated image is empty or exceeds the 8 MB image limit.")
    if data.startswith(b"\xff\xd8\xff"):
        extension = "jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        extension = "png"
    elif len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        extension = "webp"
    else:
        raise OpenSourceAdapterError("ComfyUI output is not a supported JPG, PNG, or WebP image.")
    return extension, data
