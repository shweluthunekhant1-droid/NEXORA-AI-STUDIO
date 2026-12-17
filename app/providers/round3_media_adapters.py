"""Round 3 self-hosted video, voice and music adapters.

All endpoints are operator-owned. No public hosted inference, paid fallback,
model downloads, or client-supplied workflow JSON is used.
"""
from __future__ import annotations

import json
import os
import re
import secrets
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from app.providers.open_source_adapters import OpenSourceAdapterError, _base_url



def _worker_auth(prefix: str):
    """Optional HTTP Basic authentication for a protected worker/API-builder endpoint."""
    username = os.getenv(f"{prefix}_API_USERNAME", "").strip()
    password = os.getenv(f"{prefix}_API_PASSWORD", "")
    if bool(username) != bool(password):
        raise OpenSourceAdapterError(f"{prefix} API username and password must both be configured.")
    return httpx.BasicAuth(username, password) if username else None


def _workflow(env_name: str, node_env: str, prompt: str, *, image_name: str | None = None, require_scene_image: bool = False) -> dict:
    raw = os.getenv(env_name, "").strip()
    node_id = os.getenv(node_env, "").strip()
    if not raw or not node_id:
        raise OpenSourceAdapterError(f"{env_name} and {node_env} must be configured by the server operator.")
    try:
        graph = json.loads(raw)
    except ValueError as exc:
        raise OpenSourceAdapterError(f"{env_name} is not valid JSON.") from exc
    if not isinstance(graph, dict) or not 1 <= len(graph) <= 500:
        raise OpenSourceAdapterError("Configured workflow must contain between 1 and 500 nodes.")
    node = graph.get(node_id)
    if not isinstance(node, dict) or node.get("class_type") != "CLIPTextEncode":
        raise OpenSourceAdapterError("Workflow prompt node must be an approved CLIPTextEncode node.")
    inputs = node.get("inputs")
    if not isinstance(inputs, dict) or "text" not in inputs:
        raise OpenSourceAdapterError("Workflow prompt node has no text input.")
    node["inputs"]["text"] = prompt
    image_node_id = os.getenv("NEXORA_WAN_IMAGE_NODE_ID", "").strip()
    image_nodes = [key for key, value in graph.items() if isinstance(value, dict) and value.get("class_type") == "LoadImage"]
    if image_name is not None:
        image_node = graph.get(image_node_id)
        if not image_node_id or image_node_id not in image_nodes or not isinstance(image_node, dict) or not isinstance(image_node.get("inputs"), dict) or "image" not in image_node["inputs"]:
            raise OpenSourceAdapterError("Set NEXORA_WAN_IMAGE_NODE_ID to the workflow's LoadImage node before using scene images.")
        image_node["inputs"]["image"] = image_name
    elif require_scene_image and image_nodes:
        if not image_node_id or image_node_id not in image_nodes:
            raise OpenSourceAdapterError("The Wan image-to-video workflow needs NEXORA_WAN_IMAGE_NODE_ID mapped to a LoadImage node.")
        raise OpenSourceAdapterError("This Wan workflow requires a scene reference image. Add an image to the selected Studio scene first.")
    return graph


def _validate_wan_scene_image(data: bytes, extension: str) -> str:
    if not isinstance(data, bytes) or not data or len(data) > 8 * 1024 * 1024:
        raise OpenSourceAdapterError("Scene reference image is empty or exceeds the 8 MB limit.")
    signatures = {
        "jpg": (bytes.fromhex("ffd8ff"), "image/jpeg"),
        "png": (bytes.fromhex("89504e470d0a1a0a"), "image/png"),
        "webp": (None, "image/webp"),
    }
    if extension not in signatures:
        raise OpenSourceAdapterError("Scene reference image must be JPG, PNG, or WebP.")
    signature, content_type = signatures[extension]
    if signature is not None and not data.startswith(signature):
        raise OpenSourceAdapterError("Scene reference image extension does not match its file signature.")
    if extension == "webp" and not (len(data) >= 12 and data[:4] == "RIFF".encode() and data[8:12] == "WEBP".encode()):
        raise OpenSourceAdapterError("Scene reference image extension does not match its file signature.")
    return content_type


async def submit_wan_video(prompt: str, image_data: bytes | None = None, image_extension: str | None = None) -> str:
    """Queue Wan using the selected Studio scene image when the workflow is image-to-video."""
    if not 3 <= len(prompt.strip()) <= 3000:
        raise OpenSourceAdapterError("Video prompt must contain 3 to 3000 characters.")
    base = _base_url("NEXORA_WAN_BASE_URL")
    graph = _workflow(
        "NEXORA_WAN_WORKFLOW_JSON",
        "NEXORA_WAN_PROMPT_NODE_ID",
        prompt.strip(),
        require_scene_image=image_data is None,
    )
    image_filename = None
    content_type = None
    image_node_id = os.getenv("NEXORA_WAN_IMAGE_NODE_ID", "").strip()
    if image_data is not None:
        if not image_extension:
            raise OpenSourceAdapterError("Scene reference image extension is required.")
        content_type = _validate_wan_scene_image(image_data, image_extension)
        image_node = graph.get(image_node_id)
        if not image_node_id or not isinstance(image_node, dict) or image_node.get("class_type") != "LoadImage" or not isinstance(image_node.get("inputs"), dict) or "image" not in image_node["inputs"]:
            raise OpenSourceAdapterError("Set NEXORA_WAN_IMAGE_NODE_ID to the workflow's LoadImage node before using scene images.")
        image_filename = "nexora_scene_" + secrets.token_hex(12) + "." + image_extension
    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=False, auth=_worker_auth("NEXORA_WAN")) as client:
            if image_data is not None and image_filename and content_type:
                upload_response = await client.post(
                    f"{base}/upload/image",
                    data={"type": "input", "overwrite": "false"},
                    files={"image": (image_filename, image_data, content_type)},
                )
                upload_response.raise_for_status()
                uploaded = upload_response.json()
                uploaded_name = str(uploaded.get("name") or "")
                if not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}[.](?:jpg|png|webp)", uploaded_name) or str(uploaded.get("subfolder") or ""):
                    raise OpenSourceAdapterError("ComfyUI returned an invalid scene-image upload reference.")
                graph[image_node_id]["inputs"]["image"] = uploaded_name
            response = await client.post(f"{base}/prompt", json={"prompt": graph})
            response.raise_for_status()
            payload = response.json()
    except OpenSourceAdapterError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError("Wan video job or scene-image upload failed on ComfyUI.") from exc
    prompt_id = str(payload.get("prompt_id") or "")
    if not re.fullmatch(r"[A-Fa-f0-9-]{16,80}", prompt_id) or payload.get("node_errors"):
        raise OpenSourceAdapterError("ComfyUI did not accept the Wan video workflow.")
    return prompt_id


async def get_wan_video(prompt_id: str) -> tuple[str, bytes] | None:
    """Return the first completed MP4/WebM output, with strict size/signature checks."""
    if not re.fullmatch(r"[A-Fa-f0-9-]{16,80}", str(prompt_id)):
        raise OpenSourceAdapterError("Invalid Wan job ID.")
    base = _base_url("NEXORA_WAN_BASE_URL")
    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=False, auth=_worker_auth("NEXORA_WAN")) as client:
            response = await client.get(f"{base}/history/{prompt_id}")
            response.raise_for_status()
            record = response.json().get(prompt_id)
            if not isinstance(record, dict):
                return None
            job_status = record.get("status") or {}
            state = str(job_status.get("status_str") or "").lower()
            if state in {"error", "failed"}:
                raise OpenSourceAdapterError("Wan video workflow failed. Check the model and workflow.")
            media = None
            for output in (record.get("outputs") or {}).values():
                if not isinstance(output, dict):
                    continue
                candidates = output.get("videos") or output.get("gifs") or []
                if candidates and isinstance(candidates[0], dict):
                    media = candidates[0]
                    break
            if not media:
                if state in {"success", "completed"} or job_status.get("completed") is True:
                    raise OpenSourceAdapterError("Wan job completed without a video output.")
                return None
            filename = str(media.get("filename") or "")
            subfolder = str(media.get("subfolder") or "")
            kind = str(media.get("type") or "output")
            _validate_comfy_video_location(filename, subfolder, kind)
            file_response = await client.get(
                f"{base}/view", params={"filename": filename, "subfolder": subfolder, "type": kind}
            )
            file_response.raise_for_status()
            data = file_response.content
    except OpenSourceAdapterError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError("Could not retrieve the Wan video output.") from exc
    if not data or len(data) > 100 * 1024 * 1024:
        raise OpenSourceAdapterError("Generated video is empty or exceeds the 100 MB limit.")
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return "mp4", data
    if data.startswith(b"\x1aE\xdf\xa3"):
        return "webm", data
    raise OpenSourceAdapterError("Wan output is not a supported MP4 or WebM video.")


async def generate_kokoro_voice(text: str, voice: str | None = None) -> tuple[str, bytes]:
    """Generate speech through a self-hosted OpenAI-compatible Kokoro endpoint."""
    spoken = text.strip()
    if not 1 <= len(spoken) <= 4000:
        raise OpenSourceAdapterError("Voice text must contain 1 to 4000 characters.")
    model = os.getenv("NEXORA_KOKORO_MODEL", "kokoro").strip()
    selected_voice = (voice or os.getenv("NEXORA_KOKORO_DEFAULT_VOICE", "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", model):
        raise OpenSourceAdapterError("NEXORA_KOKORO_MODEL is invalid.")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", selected_voice):
        raise OpenSourceAdapterError("A valid Kokoro voice must be configured by the operator.")
    base = _base_url("NEXORA_KOKORO_BASE_URL")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=10.0), follow_redirects=False, auth=_worker_auth("NEXORA_KOKORO")) as client:
            response = await client.post(
                f"{base}/v1/audio/speech",
                json={"model": model, "input": spoken, "voice": selected_voice, "response_format": "wav"},
            )
            response.raise_for_status()
            data = response.content
    except httpx.HTTPError as exc:
        raise OpenSourceAdapterError("Kokoro voice generation failed. Check the private endpoint and installed voice pack.") from exc
    if not data or len(data) > 25 * 1024 * 1024:
        raise OpenSourceAdapterError("Generated voice is empty or exceeds the 25 MB limit.")
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav", data
    raise OpenSourceAdapterError("Kokoro endpoint did not return a valid WAV audio file.")


async def submit_ace_music(prompt: str, duration_seconds: int = 30) -> str:
    """Submit an original text-to-music task to an operator-hosted ACE-Step API."""
    description = prompt.strip()
    if not 3 <= len(description) <= 2000:
        raise OpenSourceAdapterError("Music prompt must contain 3 to 2000 characters.")
    if not 10 <= int(duration_seconds) <= 180:
        raise OpenSourceAdapterError("Music duration must be between 10 and 180 seconds.")
    base = _base_url("NEXORA_MUSIC_BASE_URL")
    payload = {
        "prompt": description,
        "task_type": "text2music",
        "audio_duration": int(duration_seconds),
        "thinking": False,
        "batch_size": 1,
        "use_random_seed": True,
    }
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=False, auth=_worker_auth("NEXORA_MUSIC")) as client:
            response = await client.post(f"{base}/release_task", json=payload)
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError("ACE-Step music task could not be submitted.") from exc
    data = result.get("data") if isinstance(result, dict) else None
    task_id = str((data or {}).get("task_id") or "") if isinstance(data, dict) else ""
    if not task_id or len(task_id) > 128 or not re.fullmatch(r"[A-Za-z0-9_-]+", task_id):
        raise OpenSourceAdapterError("ACE-Step did not return a valid task ID.")
    return task_id


async def get_ace_music_status(task_id: str) -> dict:
    """Poll ACE-Step task metadata without trusting or fetching arbitrary file URLs."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", str(task_id)):
        raise OpenSourceAdapterError("Invalid ACE-Step task ID.")
    base = _base_url("NEXORA_MUSIC_BASE_URL")
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=False, auth=_worker_auth("NEXORA_MUSIC")) as client:
            response = await client.post(f"{base}/query_result", json={"task_id_list": [task_id]})
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError("Could not check ACE-Step task status.") from exc
    data = result.get("data") if isinstance(result, dict) else None
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        return {"status": "queued"}
    item = data[0]
    status = item.get("status")
    if status in (1, "1", "succeeded", "success"):
        return {"status": "completed"}
    if status in (2, "2", "failed", "error"):
        return {"status": "failed"}
    return {"status": "processing"}



def _validate_comfy_video_location(filename: str, subfolder: str, file_type: str) -> None:
    """Reject traversal and encoded separators in ComfyUI video references."""
    if (
        not filename
        or len(filename) > 255
        or any(char in filename for char in ("/", "\\", "%", "?", "#"))
        or any(ord(char) < 32 or ord(char) == 127 for char in filename)
    ):
        raise OpenSourceAdapterError("ComfyUI returned an invalid video filename.")
    segments = subfolder.split("/")
    if (
        file_type not in {"output", "temp"}
        or "\\" in subfolder
        or "%" in subfolder
        or subfolder.startswith("/")
        or any(segment in {".", ".."} for segment in segments)
        or any(ord(char) < 32 or ord(char) == 127 for char in subfolder)
    ):
        raise OpenSourceAdapterError("ComfyUI returned an invalid video location.")


def _ace_audio_path(file_url: str) -> str:
    """Accept only the ACE-Step relative audio route; never follow a result URL host."""
    parsed = urlparse(str(file_url))
    query = parse_qs(parsed.query, strict_parsing=True)
    audio_paths = query.get("path", [])
    if parsed.scheme or parsed.netloc or parsed.path != "/v1/audio" or len(audio_paths) != 1:
        raise OpenSourceAdapterError("ACE-Step returned an unsupported audio reference.")
    audio_path = audio_paths[0]
    # Decode repeatedly before checking path segments. parse_qs decodes once,
    # but a worker could return a double-encoded traversal such as %252e%252e.
    for _ in range(8):
        decoded = unquote(audio_path)
        if decoded == audio_path:
            break
        audio_path = decoded
    else:
        # Refuse pathological/deeply encoded paths rather than risk a later
        # component decoding traversal after this validation has completed.
        if unquote(audio_path) != audio_path:
            raise OpenSourceAdapterError("ACE-Step returned an invalid audio file reference.")
    if (
        not audio_path.startswith("/outputs/")
        or "\\" in audio_path
        or any(ord(char) < 32 or ord(char) == 127 for char in audio_path)
        or any(part in {".", ".."} for part in audio_path.split("/"))
    ):
        raise OpenSourceAdapterError("ACE-Step returned an invalid audio file reference.")
    return audio_path


async def get_ace_music_audio(task_id: str) -> tuple[str, bytes] | None:
    """Retrieve the completed ACE-Step audio using only its fixed local API route."""

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", str(task_id)):
        raise OpenSourceAdapterError("Invalid ACE-Step task ID.")
    base = _base_url("NEXORA_MUSIC_BASE_URL")
    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=False, auth=_worker_auth("NEXORA_MUSIC")) as client:
            response = await client.post(f"{base}/query_result", json={"task_id_list": [task_id]})
            response.raise_for_status()
            payload = response.json()
            records = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(records, list) or not records or not isinstance(records[0], dict):
                return None
            record = records[0]
            if record.get("status") in (0, "0"):
                return None
            if record.get("status") in (2, "2"):
                raise OpenSourceAdapterError("ACE-Step music generation failed.")
            raw_result = record.get("result")
            try:
                result_items = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
            except ValueError as exc:
                raise OpenSourceAdapterError("ACE-Step returned invalid result metadata.") from exc
            if not isinstance(result_items, list) or not result_items or not isinstance(result_items[0], dict):
                return None
            audio_path = _ace_audio_path(result_items[0].get("file") or "")
            audio_response = await client.get(f"{base}/v1/audio", params={"path": audio_path})
            audio_response.raise_for_status()
            data = audio_response.content
    except OpenSourceAdapterError:
        raise
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        raise OpenSourceAdapterError("Could not retrieve the completed ACE-Step audio.") from exc
    if not data or len(data) > 25 * 1024 * 1024:
        raise OpenSourceAdapterError("Generated music is empty or exceeds the 25 MB limit.")
    if data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return "mp3", data
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav", data
    if data.startswith(b"OggS"):
        return "ogg", data
    if data.startswith(b"fLaC"):
        return "flac", data
    if len(data) >= 8 and data[4:8] == b"ftyp":
        return "m4a", data
    raise OpenSourceAdapterError("ACE-Step output is not a supported audio format.")


async def check_wan_worker() -> dict:
    """Probe GPU, workflow nodes, and configured model files without queueing generation."""
    base = _base_url("NEXORA_WAN_BASE_URL")
    workflow = _workflow("NEXORA_WAN_WORKFLOW_JSON", "NEXORA_WAN_PROMPT_NODE_ID", "NEXORA_WORKER_PREFLIGHT")
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=False, auth=_worker_auth("NEXORA_WAN")) as client:
            stats_response = await client.get(f"{base}/system_stats")
            stats_response.raise_for_status()
            queue_response = await client.get(f"{base}/queue")
            queue_response.raise_for_status()
            info_response = await client.get(f"{base}/object_info")
            info_response.raise_for_status()
            if len(info_response.content) > 50 * 1024 * 1024:
                raise OpenSourceAdapterError("ComfyUI object catalogue exceeds the 50 MB safety limit.")
            stats, queue, object_info = stats_response.json(), queue_response.json(), info_response.json()
    except OpenSourceAdapterError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise OpenSourceAdapterError("Wan worker preflight failed. Check the private ComfyUI endpoint and API.") from exc
    if not isinstance(stats, dict) or not isinstance(queue, dict) or not isinstance(object_info, dict):
        raise OpenSourceAdapterError("Wan worker returned an invalid preflight response.")
    devices = stats.get("devices")
    running, pending = queue.get("queue_running", []), queue.get("queue_pending", [])
    if not isinstance(devices, list) or not isinstance(running, list) or not isinstance(pending, list):
        raise OpenSourceAdapterError("Wan worker returned an incomplete system or queue status.")

    gpu_devices, total_vram = [], 0
    for device in devices:
        if not isinstance(device, dict):
            continue
        try:
            vram = max(0, int(device.get("vram_total", 0) or 0))
        except (TypeError, ValueError):
            vram = 0
        if vram > 0 or str(device.get("type", "")).lower() in {"cuda", "rocm", "mps"}:
            gpu_devices.append(device)
            total_vram += vram

    missing_nodes = sorted({
        str(node.get("class_type"))
        for node in workflow.values()
        if isinstance(node, dict) and str(node.get("class_type", "")) not in object_info
    })
    workflow_config_errors = []
    image_node_ids = [key for key, node in workflow.items() if isinstance(node, dict) and node.get("class_type") == "LoadImage"]
    configured_image_node = os.getenv("NEXORA_WAN_IMAGE_NODE_ID", "").strip()
    configured_node = workflow.get(configured_image_node)
    if image_node_ids and (
        configured_image_node not in image_node_ids
        or not isinstance(configured_node, dict)
        or not isinstance(configured_node.get("inputs"), dict)
        or "image" not in configured_node["inputs"]
    ):
        workflow_config_errors.append("Set NEXORA_WAN_IMAGE_NODE_ID to a LoadImage node with an image input.")
    missing_models = []
    unverified_models = []
    model_checks = 0
    model_input_names = {"ckpt_name", "unet_name", "vae_name", "clip_name", "model_name", "text_encoder", "lora_name"}
    for node_id, node in workflow.items():
        if not isinstance(node, dict):
            continue
        class_type = str(node.get("class_type", ""))
        metadata = object_info.get(class_type)
        if not isinstance(metadata, dict):
            continue
        input_groups = metadata.get("input") or {}
        if not isinstance(input_groups, dict):
            continue
        configured_inputs = node.get("inputs") or {}
        if not isinstance(configured_inputs, dict):
            continue
        for input_name in model_input_names:
            selected = configured_inputs.get(input_name)
            if not isinstance(selected, str) or not selected:
                continue
            model_checks += 1
            choices = None
            for group_name in ("required", "optional"):
                group = input_groups.get(group_name) or {}
                spec = group.get(input_name) if isinstance(group, dict) else None
                if isinstance(spec, list) and spec and isinstance(spec[0], list):
                    choices = spec[0]
                    break
            if isinstance(choices, list) and choices:
                if selected not in choices:
                    missing_models.append({"node_id": str(node_id), "input": input_name, "selected": selected})
            else:
                unverified_models.append({"node_id": str(node_id), "input": input_name, "selected": selected})

    if model_checks == 0:
        unverified_models.append({"reason": "workflow_has_no_recognized_model_loader"})
    missing_models.sort(key=lambda item: (item["node_id"], item["input"]))
    gpu_detected = bool(gpu_devices)
    workflow_nodes_verified = not missing_nodes and not workflow_config_errors
    model_selections_verified = not missing_models and not unverified_models
    ready = gpu_detected and workflow_nodes_verified and model_selections_verified
    if ready:
        status = "preflight_passed"
    elif not gpu_detected:
        status = "worker_connected_no_gpu"
    elif missing_nodes:
        status = "worker_connected_missing_nodes"
    elif workflow_config_errors:
        status = "worker_connected_workflow_incomplete"
    elif missing_models:
        status = "worker_connected_missing_models"
    else:
        status = "worker_connected_models_unverified"
    return {
        "status": status,
        "worker_connected": True,
        "workflow_valid": True,
        "gpu_detected": gpu_detected,
        "gpu_count": len(gpu_devices),
        "vram_total_bytes": total_vram,
        "queue_running": len(running),
        "queue_pending": len(pending),
        "workflow_nodes_verified": workflow_nodes_verified,
        "missing_nodes": missing_nodes,
        "workflow_config_errors": workflow_config_errors,
        "model_selections_verified": model_selections_verified,
        "missing_models": missing_models,
        "unverified_models": unverified_models,
        "model_checks": model_checks,
        "model_weights_verified": False,
        "video_generation_verified": False,
        "generation_test_required": True,
    }
