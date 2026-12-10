"""Metadata-only catalogue for self-hosted open-source AI engines."""
from __future__ import annotations
import os

ENGINE_CATALOG = {
    "script": [{"id":"ollama","name":"Ollama + a separately licensed LLM","license":"MIT runtime; model licences vary","requirements":"Operator-owned Ollama server and a model installed on that server"}],
    "image": [{"id":"comfyui","name":"ComfyUI + a separately licensed checkpoint","license":"GPL-3.0 runtime; model licences vary","requirements":"Operator-owned ComfyUI server, approved workflow JSON, model weights and GPU"}],
    "video": [{"id":"wan2.2","name":"Wan 2.2","license":"Apache-2.0","requirements":"GPU worker; 5B 720p path documented around 24 GB VRAM"}],
    "voice": [{"id":"kokoro","name":"Kokoro-82M","license":"Apache-2.0","requirements":"Local inference runtime and supported voice/language pack"}],
    "music": [],
}

CONFIG = {
    "ollama": ("NEXORA_OLLAMA_BASE_URL", ("NEXORA_OLLAMA_MODEL",)),
    "comfyui": ("NEXORA_COMFYUI_BASE_URL", ("NEXORA_COMFYUI_WORKFLOW_JSON", "NEXORA_COMFYUI_PROMPT_NODE_ID")),
    "wan2.2": ("NEXORA_WAN_BASE_URL", ()),
    "kokoro": ("NEXORA_KOKORO_BASE_URL", ()),
}

def open_source_engine_status() -> dict:
    """Report presence of server configuration without revealing values or probing hosts."""
    capabilities = {}
    for capability, engines in ENGINE_CATALOG.items():
        items = []
        for engine in engines:
            endpoint_env, required_envs = CONFIG[engine["id"]]
            configured = bool(os.getenv(endpoint_env, "").strip()) and all(
                bool(os.getenv(name, "").strip()) for name in required_envs
            )
            items.append({
                **engine,
                "status": "configured_not_tested" if configured else "catalog_only",
                "endpoint_configured": bool(os.getenv(endpoint_env, "").strip()),
                "workflow_configured": all(bool(os.getenv(name, "").strip()) for name in required_envs),
            })
        capabilities[capability] = {
            "engines": items,
            "status": "candidate" if items else "license_review_required",
        }
    return {
        "mode": "open_source_self_hosted",
        "execution_enabled": True,
        "paid_fallback_enabled": False,
        "provider_calls_made": False,
        "capabilities": capabilities,
        "notice": "Self-hosted adapters are available. They require operator-owned endpoints and installed model/workflow files. Configured does not mean tested.",
    }
