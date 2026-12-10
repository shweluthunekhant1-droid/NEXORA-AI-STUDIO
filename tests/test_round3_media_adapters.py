import asyncio
import json
import os
import unittest
from unittest.mock import patch

from app.providers.open_source_adapters import OpenSourceAdapterError
from app.providers.round3_media_adapters import (
    _workflow, get_ace_music_status, submit_wan_video,
)
from app.providers.open_source_catalog import open_source_engine_status


class Round3MediaAdapterTests(unittest.TestCase):
    def test_wan_workflow_uses_operator_template_and_only_prompt_node(self):
        env = {
            "NEXORA_WAN_WORKFLOW_JSON": '{"6":{"class_type":"CLIPTextEncode","inputs":{"text":"old","clip":["1",0]}}}',
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True):
            result = _workflow("NEXORA_WAN_WORKFLOW_JSON", "NEXORA_WAN_PROMPT_NODE_ID", "A new scene")
        self.assertEqual(result["6"]["inputs"]["text"], "A new scene")
        self.assertEqual(result["6"]["inputs"]["clip"], ["1", 0])

    def test_wan_workflow_rejects_custom_prompt_node(self):
        env = {
            "NEXORA_WAN_WORKFLOW_JSON": '{"6":{"class_type":"CustomNode","inputs":{"text":"old"}}}',
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                _workflow("NEXORA_WAN_WORKFLOW_JSON", "NEXORA_WAN_PROMPT_NODE_ID", "prompt")

    def test_wan_prompt_length_is_validated_before_network(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                asyncio.run(submit_wan_video("x"))

    def test_music_task_id_rejects_path_like_input(self):
        with self.assertRaises(OpenSourceAdapterError):
            asyncio.run(get_ace_music_status("../secret"))

    def test_catalog_lists_all_round3_candidates_without_claiming_ready(self):
        with patch.dict(os.environ, {}, clear=True):
            catalog = open_source_engine_status()
        for capability in ("video", "voice", "music"):
            self.assertEqual(catalog["capabilities"][capability]["engines"][0]["status"], "catalog_only")
        self.assertFalse(catalog["paid_fallback_enabled"])
        self.assertFalse(catalog["provider_calls_made"])

    def test_kokoro_requires_operator_voice_pack(self):
        from app.providers.round3_media_adapters import generate_kokoro_voice
        env = {"NEXORA_KOKORO_BASE_URL": "https://tts.example"}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                asyncio.run(generate_kokoro_voice("Hello from NEXORA"))


    def test_wan_worker_preflight_reports_gpu_and_queue_without_generation(self):
        from app.providers.round3_media_adapters import check_wan_worker
        class FakeResponse:
            def __init__(self, payload): self.payload = payload
            def raise_for_status(self): return None
            def json(self): return self.payload
        class FakeClient:
            def __init__(self, *args, **kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def get(self, url):
                if url.endswith("/system_stats"):
                    return FakeResponse({"devices": [{"type": "cuda", "vram_total": 24 * 1024 ** 3}]})
                return FakeResponse({"queue_running": [["job", 1]], "queue_pending": []})
        env = {
            "NEXORA_WAN_BASE_URL": "https://worker.example",
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps({"6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}}}),
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True), patch("app.providers.round3_media_adapters.httpx.AsyncClient", FakeClient):
            result = asyncio.run(check_wan_worker())
        self.assertEqual(result["status"], "preflight_passed")
        self.assertTrue(result["gpu_detected"])
        self.assertEqual(result["queue_running"], 1)
        self.assertFalse(result["model_weights_verified"])
        self.assertFalse(result["video_generation_verified"])

    def test_wan_worker_preflight_does_not_mark_cpu_only_worker_ready(self):
        from app.providers.round3_media_adapters import check_wan_worker
        class FakeResponse:
            def __init__(self, payload): self.payload = payload
            def raise_for_status(self): return None
            def json(self): return self.payload
        class FakeClient:
            def __init__(self, *args, **kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def get(self, url):
                if url.endswith("/system_stats"): return FakeResponse({"devices": [{"type": "cpu", "vram_total": 0}]})
                return FakeResponse({"queue_running": [], "queue_pending": []})
        env = {
            "NEXORA_WAN_BASE_URL": "https://worker.example",
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps({"6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}}}),
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True), patch("app.providers.round3_media_adapters.httpx.AsyncClient", FakeClient):
            result = asyncio.run(check_wan_worker())
        self.assertEqual(result["status"], "worker_connected_no_gpu")
        self.assertFalse(result["gpu_detected"])

if __name__ == "__main__":
    unittest.main()
