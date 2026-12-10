import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import app.main as main


class ProviderGenerationReadinessTests(unittest.TestCase):
    def test_generation_route_rejects_unwired_provider_after_project_lookup(self):
        env = {
            "NEXORA_ENABLE_EXTERNAL_PROVIDERS": "true",
            "NEXORA_ALLOW_PAID_GENERATION": "true",
            "NEXORA_IMAGE_PROVIDER": "openai",
            "FAL_KEY": "test-secret",
            "NEXORA_API_TOKEN": "test-token-that-is-at-least-32-characters-long",
        }
        with (
            patch.dict("os.environ", env, clear=True),
            patch.object(main, "auth_required", return_value=True),
            patch.object(main.fal_queue, "paid_generation_enabled", return_value=True),
            patch.object(main, "_allow_request", return_value=True),
            patch.object(main, "read_project", return_value={"scenes": []}),
            TestClient(app) as client,
        ):
            response = client.post(
                "/projects/00000000-0000-0000-0000-000000000001/generation/image",
                headers={"Authorization": "Bearer test-token-that-is-at-least-32-characters-long"},
                json={"prompt": "test image", "confirm_paid_generation": True},
            )
        self.assertEqual(response.status_code, 409, response.text)
        self.assertIn("provider", response.json()["detail"].lower())


class ProviderGenerationJobListingTests(unittest.TestCase):
    def test_job_listing_restores_safe_metadata_without_queue_urls(self):
        token = "test-token-that-is-at-least-32-characters-long"
        project = {
            "provider_jobs": [
                {
                    "capability": "image",
                    "request_id": "request-12345678",
                    "model": "fal-ai/flux/schnell",
                    "status": "IN_PROGRESS",
                    "queue_position": 2,
                    "scene_number": 3,
                    "status_url": "https://queue.fal.run/private-status",
                    "response_url": "https://queue.fal.run/private-result",
                    "media": None,
                },
                {
                    "capability": "voice",
                    "request_id": "request-abcdefgh",
                    "model": "fal-ai/gemini-tts",
                    "status": "COMPLETED",
                    "queue_position": None,
                    "scene_number": None,
                    "status_url": "https://queue.fal.run/private-status-2",
                    "response_url": "https://queue.fal.run/private-result-2",
                    "media": {
                        "capability": "voice",
                        "url": "/projects/00000000-0000-0000-0000-000000000001/audio-assets/voice.mp3",
                        "size_bytes": 1024,
                        "media_type": "audio/mpeg",
                    },
                },
            ]
        }
        env = {
            "NEXORA_REQUIRE_AUTH": "true",
            "NEXORA_AUTH_MODE": "shared_token",
            "NEXORA_API_TOKEN": token,
        }
        with (
            patch.dict("os.environ", env, clear=True),
            patch.object(main, "auth_required", return_value=True),
            patch.object(main, "_allow_request", return_value=True),
            patch.object(main, "read_project", return_value=project),
            TestClient(app) as client,
        ):
            response = client.get(
                "/projects/00000000-0000-0000-0000-000000000001/generation-jobs",
                headers={"Authorization": "Bearer " + token},
            )
        self.assertEqual(response.status_code, 200, response.text)
        jobs = response.json()["jobs"]
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[-1]["capability"], "voice")
        self.assertEqual(jobs[-1]["media"]["url"].split("/")[-1], "voice.mp3")
        self.assertNotIn("status_url", jobs[0])
        self.assertNotIn("response_url", jobs[0])
        self.assertNotIn("FAL_KEY", response.text)

    def test_job_listing_requires_server_authentication(self):
        with (
            patch.object(main, "auth_required", return_value=False),
            patch.object(main, "_allow_request", return_value=True),
            TestClient(app) as client,
        ):
            response = client.get(
                "/projects/00000000-0000-0000-0000-000000000001/generation-jobs"
            )
        self.assertEqual(response.status_code, 403, response.text)


if __name__ == "__main__":
    unittest.main()
