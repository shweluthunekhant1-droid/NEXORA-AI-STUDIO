"""Metadata-only catalogue for self-hosted open-source AI engines."""
from __future__ import annotations
import os

ENGINE_CATALOG = {
    "script": [{"id": "ollama", "name": "Ollama + a separately licensed LLM", "license": "MIT runtime; model licences vary", "requirements": "Operator-owned Ollama server and a model installed on that server"}],
    "image": [{"id": "comfyui", "name": "ComfyUI + a separately licensed checkpoint", "license": "GPL-3.0 runtime; model licences vary", "requirements": "Operator-owned ComfyUI server, approved workflow JSON, model weights and GPU"}],
    "video": [{"id": "wan2.2", "name": "Wan 2.2 through ComfyUI", "license": "Apache-2.0", "requirements": "Operator-owned GPU worker, Wan weights, and approved ComfyUI video workflow"}, {"id": "wan2.2-hf-zerogpu", "name": "Wan 2.2 through Hugging Face ZeroGPU", "license": "Apache-2.0", "requirements": "HF_TOKEN and shared free ZeroGPU quota; short image-to-video clips up to 5 seconds"}],
    "voice": [{"id": "kokoro", "name": "Kokoro-82M", "license": "Apache-2.0", "requirements": "OpenAI-compatible local TTS endpoint and installed supported voice pack; Burmese is not a listed supported language"}],
    "music": [{"id": "ace-step-1.5", "name": "ACE-Step 1.5", "license": "MIT", "requirements": "Operator-hosted ACE-Step REST API and locally installed model weights"}],
}

CONFIG = {
    "ollama": ("NEXORA_OLLAMA_BASE_URL", ("NEXORA_OLLAMA_MODEL",)),
    "comfyui": ("NEXORA_COMFYUI_BASE_URL", ("NEXORA_COMFYUI_WORKFLOW_JSON", "NEXORA_COMFYUI_PROMPT_NODE_ID")),
    "wan2.2": ("NEXORA_WAN_BASE_URL", ("NEXORA_WAN_WORKFLOW_JSON", "NEXORA_WAN_PROMPT_NODE_ID")),
    "wan2.2-hf-zerogpu": ("HF_TOKEN", ()),
    "kokoro": ("NEXORA_KOKORO_BASE_URL", ("NEXORA_KOKORO_DEFAULT_VOICE",)),
    "ace-step-1.5": ("NEXORA_MUSIC_BASE_URL", ()),
}


def open_source_engine_status() -> dict:
    """Report presence of server configuration without revealing values or probing hosts."""
    capabilities = {}
    for capability, engines in ENGINE_CATALOG.items():
        items = []
        for engine in engines:
            endpoint_env, required_envs = CONFIG[engine["id"]]
            endpoint_configured = bool(os.getenv(endpoint_env, "").strip())
            workflow_configured = all(bool(os.getenv(name, "").strip()) for name in required_envs)
            items.append({
                **engine,
                "status": "endpoint_configured_not_tested" if endpoint_configured else "catalog_only",
                "endpoint_configured": endpoint_configured,
                "workflow_configured": workflow_configured,
                "configuration_complete": endpoint_configured and workflow_configured,
            })
        capabilities[capability] = {
            "engines": items,
            "status": "candidate" if items else "license_review_required",
        }
    return {
        "mode": "open_source_self_hosted",
        "execution_enabled": False,
        "adapter_routes_available": True,
        "paid_fallback_enabled": False,
        "provider_calls_made": False,
        "capabilities": capabilities,
        "notice": "Configured means only that required server settings exist. It does not prove the endpoint, model, language, workflow, or output has been tested.",
    }
