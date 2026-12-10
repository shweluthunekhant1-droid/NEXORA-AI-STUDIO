import os
import unittest
from unittest.mock import patch

from app.providers import provider_status


class ProviderStatusTests(unittest.TestCase):
    def test_external_providers_are_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            result = provider_status()
        self.assertFalse(result["external_generation_enabled"])
        self.assertEqual(result["capabilities"]["image"]["status"], "disabled")
        self.assertFalse(result["security"]["credentials_returned"])
        self.assertFalse(result["security"]["automatic_paid_requests"])

    def test_key_does_not_enable_external_requests_by_itself(self):
        with patch.dict(os.environ, {"FAL_KEY": "test-secret"}, clear=True):
            result = provider_status()
        self.assertEqual(result["capabilities"]["image"]["status"], "disabled")
        self.assertNotIn("test-secret", repr(result))

    def test_enabled_provider_is_reported_as_configured_not_tested(self):
        env = {
            "NEXORA_ENABLE_EXTERNAL_PROVIDERS": "true",
            "NEXORA_IMAGE_PROVIDER": "fal",
            "FAL_KEY": "test-secret",
            "NEXORA_ALLOW_PAID_GENERATION": "true",
        }
        with patch.dict(os.environ, env, clear=True):
            result = provider_status()
        self.assertEqual(result["capabilities"]["image"]["status"], "configured_not_tested")
        self.assertEqual(result["capabilities"]["image"]["provider"], "fal")
        self.assertNotIn("test-secret", repr(result))

    def test_unsupported_provider_is_rejected(self):
        env = {
            "NEXORA_ENABLE_EXTERNAL_PROVIDERS": "true",
            "NEXORA_ALLOW_PAID_GENERATION": "true",
            "NEXORA_VIDEO_PROVIDER": "openai",
            "OPENAI_API_KEY": "test-secret",
        }
        with patch.dict(os.environ, env, clear=True):
            result = provider_status()
        self.assertEqual(result["capabilities"]["video"]["status"], "invalid_provider")

    def test_all_generation_capabilities_advertise_only_the_wired_fal_adapter(self):
        with patch.dict(os.environ, {}, clear=True):
            result = provider_status()
        for capability in ("image", "video", "voice", "music"):
            self.assertEqual(result["capabilities"][capability]["supported"], ["fal"])

    def test_example_environment_keeps_paid_generation_disabled_and_voice_on_fal(self):
        from pathlib import Path
        example = (Path(__file__).resolve().parents[1] / ".env.example").read_text()
        self.assertIn("NEXORA_ALLOW_PAID_GENERATION=false", example)
        self.assertIn("NEXORA_VOICE_PROVIDER=fal", example)
        self.assertNotIn("NEXORA_VOICE_PROVIDER=openai", example)

    def test_studio_readiness_guard_reads_the_top_level_api_flag(self):
        from pathlib import Path
        html = (Path(__file__).resolve().parents[1] / "app" / "static" / "index.html").read_text()
        self.assertIn("readiness.external_generation_enabled !== true", html)
        self.assertNotIn("readiness.security.external_generation_enabled", html)


if __name__ == "__main__":
    unittest.main()
