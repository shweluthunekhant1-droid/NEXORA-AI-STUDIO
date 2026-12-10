import asyncio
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


if __name__ == "__main__":
    unittest.main()
