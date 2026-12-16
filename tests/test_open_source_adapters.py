import os
import unittest
from unittest.mock import patch

from app.providers.open_source_adapters import OpenSourceAdapterError, _base_url, _comfy_workflow
from app.providers.open_source_catalog import open_source_engine_status


class OpenSourceAdapterTests(unittest.TestCase):
    def test_rejects_public_plain_http_endpoint(self):
        with patch.dict(os.environ, {"NEXORA_OLLAMA_BASE_URL": "http://example.com:11434"}, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                _base_url("NEXORA_OLLAMA_BASE_URL")

    def test_allows_local_http_for_development(self):
        with patch.dict(os.environ, {"NEXORA_OLLAMA_BASE_URL": "http://127.0.0.1:11434"}, clear=True):
            self.assertEqual(_base_url("NEXORA_OLLAMA_BASE_URL"), "http://127.0.0.1:11434")

    def test_rejects_credentials_and_query_strings(self):
        for value in ("https://user:pass@example.com", "https://example.com?token=secret"):
            with patch.dict(os.environ, {"NEXORA_OLLAMA_BASE_URL": value}, clear=True):
                with self.assertRaises(OpenSourceAdapterError):
                    _base_url("NEXORA_OLLAMA_BASE_URL")

    def test_comfy_workflow_uses_operator_owned_template(self):
        raw = '{"6":{"class_type":"CLIPTextEncode","inputs":{"text":"old","clip":["1",0]}}}'
        env = {"NEXORA_COMFYUI_WORKFLOW_JSON": raw, "NEXORA_COMFYUI_PROMPT_NODE_ID": "6"}
        with patch.dict(os.environ, env, clear=True):
            workflow = _comfy_workflow("A new cinematic scene")
        self.assertEqual(workflow["6"]["inputs"]["text"], "A new cinematic scene")
        self.assertEqual(workflow["6"]["inputs"]["clip"], ["1", 0])

    def test_rejects_unapproved_workflow_node(self):
        env = {
            "NEXORA_COMFYUI_WORKFLOW_JSON": '{"6":{"class_type":"DangerousCustomNode","inputs":{"text":"old"}}}',
            "NEXORA_COMFYUI_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                _comfy_workflow("prompt")

    def test_comfy_image_location_rejects_windows_path_traversal(self):
        from app.providers.open_source_adapters import _validate_comfy_image_location
        for subfolder in (r"..\\secret", r"outputs\\..\\secret"):
            with self.assertRaises(OpenSourceAdapterError):
                _validate_comfy_image_location("image.png", subfolder, "output")

    def test_comfy_image_location_accepts_safe_output(self):
        from app.providers.open_source_adapters import _validate_comfy_image_location
        self.assertIsNone(_validate_comfy_image_location("image.png", "renders/scene1", "output"))

    def test_comfy_image_location_rejects_encoded_traversal_and_controls(self):
        from app.providers.open_source_adapters import _validate_comfy_image_location
        unsafe = (
            ("image%2fsecret.png", "renders", "output"),
            ("image.png", "renders/%2e%2e/secret", "output"),
            ("image.png", "renders/%252e%252e/secret", "output"),
            ("image.png", "renders/scene\x00", "output"),
        )
        for filename, subfolder, file_type in unsafe:
            with self.subTest(filename=filename, subfolder=subfolder), self.assertRaises(OpenSourceAdapterError):
                _validate_comfy_image_location(filename, subfolder, file_type)

    def test_comfy_image_location_rejects_single_backslashes(self):
        from app.providers.open_source_adapters import _validate_comfy_image_location
        with self.assertRaises(OpenSourceAdapterError):
            _validate_comfy_image_location("image" + chr(92) + "secret.png", "renders", "output")
        with self.assertRaises(OpenSourceAdapterError):
            _validate_comfy_image_location("image.png", "renders" + chr(92) + "secret", "output")

    def test_catalog_reports_configured_but_not_tested(self):
        env = {"NEXORA_OLLAMA_BASE_URL": "https://ollama.example", "NEXORA_OLLAMA_MODEL": "qwen2.5:3b"}
        with patch.dict(os.environ, env, clear=True):
            engine = open_source_engine_status()["capabilities"]["script"]["engines"][0]
        self.assertEqual(engine["status"], "endpoint_configured_not_tested")
        self.assertTrue(engine["configuration_complete"])
        self.assertTrue(engine["endpoint_configured"])


if __name__ == "__main__":
    unittest.main()
