import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import app.main as main


class ProviderGenerationReadinessTests(unittest.TestCase):
    def test_generation_route_rejects_unwired_provider_before_project_lookup(self):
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


if __name__ == "__main__":
    unittest.main()
