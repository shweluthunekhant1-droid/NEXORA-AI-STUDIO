"""Metadata-only catalogue for self-hosted open-source AI engines."""
from __future__ import annotations
import os

ENGINE_CATALOG = {
    "script": [{"id":"ollama","name":"Ollama + a separately licensed LLM","license":"MIT runtime; model licences vary","requirements":"Reachable local server and installed model"}],
    "image": [{"id":"comfyui","name":"ComfyUI + a separately licensed checkpoint","license":"GPL-3.0 runtime; model licences vary","requirements":"ComfyUI API, workflow, weights and GPU"}],
    "video": [{"id":"wan2.2","name":"Wan 2.2","license":"Apache-2.0","requirements":"GPU worker; 5B 720p path documented around 24 GB VRAM"}],
    "voice": [{"id":"kokoro","name":"Kokoro-82M","license":"Apache-2.0","requirements":"Local inference runtime and supported voice/language pack"}],
    "music": [],
}

ENDPOINT_ENV = {"ollama":"NEXORA_OLLAMA_BASE_URL","comfyui":"NEXORA_COMFYUI_BASE_URL","wan2.2":"NEXORA_WAN_BASE_URL","kokoro":"NEXORA_KOKORO_BASE_URL"}

def open_source_engine_status() -> dict:
    """Return safe, non-probing engine status; never expose configured endpoint values."""
    capabilities = {}
    for capability, engines in ENGINE_CATALOG.items():
        items = []
        for engine in engines:
            configured = bool(os.getenv(ENDPOINT_ENV[engine["id"]], "").strip())
            items.append({**engine, "status":"endpoint_configured_not_tested" if configured else "catalog_only", "endpoint_configured":configured})
        capabilities[capability] = {"engines":items,"status":"candidate" if items else "license_review_required"}
    return {"mode":"open_source_self_hosted","execution_enabled":False,"provider_calls_made":False,"capabilities":capabilities,"notice":"Catalogue only. No model is downloaded or executed. Configured endpoints remain untested until real output is validated."}
