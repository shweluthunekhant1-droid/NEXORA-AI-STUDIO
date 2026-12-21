import os
import unittest
from unittest.mock import patch

from app.providers import agnes_video


class AgnesReadinessTests(unittest.TestCase):
    def test_disabled_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(agnes_video.readiness()["status"], "disabled")

    def test_requires_operator_zero_cost_ack_and_secret(self):
        base = {"NEXORA_AGNES_VIDEO_ENABLED": "true"}
        with patch.dict(os.environ, base, clear=True):
            self.assertEqual(agnes_video.readiness()["status"], "zero_cost_terms_not_acknowledged")
        with patch.dict(os.environ, {**base, "NEXORA_AGNES_VIDEO_ZERO_COST_ACK": "true"}, clear=True):
            self.assertEqual(agnes_video.readiness()["status"], "credential_missing")
        with patch.dict(os.environ, {**base, "NEXORA_AGNES_VIDEO_ZERO_COST_ACK": "true", "AGNES_API_KEY": "test-secret"}, clear=True):
            self.assertEqual(agnes_video.readiness()["status"], "configured_not_tested")

    def test_rejects_unapproved_media_host(self):
        with self.assertRaises(agnes_video.AgnesVideoError):
            import asyncio
            asyncio.run(agnes_video.download_video("https://example.com/video.mp4", 1024))

    def test_video_id_validation(self):
        with self.assertRaises(agnes_video.AgnesVideoError):
            import asyncio
            with patch.dict(os.environ, {
                "NEXORA_AGNES_VIDEO_ENABLED": "true",
                "NEXORA_AGNES_VIDEO_ZERO_COST_ACK": "true",
                "AGNES_API_KEY": "test-secret",
            }, clear=True):
                asyncio.run(agnes_video.get_video("../invalid"))


if __name__ == "__main__":
    unittest.main()
