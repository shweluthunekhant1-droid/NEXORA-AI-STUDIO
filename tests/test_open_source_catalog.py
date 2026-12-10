import os
import unittest
from unittest.mock import patch

from app.providers.open_source_catalog import open_source_engine_status


class OpenSourceCatalogTests(unittest.TestCase):
    def test_catalog_is_metadata_only(self):
        with patch.dict(os.environ, {}, clear=True):
            result = open_source_engine_status()
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["provider_calls_made"])
        self.assertEqual(result["capabilities"]["script"]["engines"][0]["status"], "catalog_only")

    def test_configured_endpoint_is_not_reported_as_tested(self):
        with patch.dict(os.environ, {"NEXORA_OLLAMA_BASE_URL":"http://127.0.0.1:11434"}, clear=True):
            result = open_source_engine_status()
        engine = result["capabilities"]["script"]["engines"][0]
        self.assertTrue(engine["endpoint_configured"])
        self.assertEqual(engine["status"], "endpoint_configured_not_tested")
        self.assertFalse(engine["configuration_complete"])
        self.assertNotIn("127.0.0.1", repr(result))

    def test_ace_step_is_listed_as_a_license_reviewed_candidate(self):
        with patch.dict(os.environ, {}, clear=True):
            result = open_source_engine_status()
        music = result["capabilities"]["music"]
        self.assertEqual(music["status"], "candidate")
        self.assertEqual(music["engines"][0]["id"], "ace-step-1.5")
        self.assertEqual(music["engines"][0]["license"], "MIT")
        self.assertEqual(music["engines"][0]["status"], "catalog_only")


if __name__ == "__main__":
    unittest.main()
