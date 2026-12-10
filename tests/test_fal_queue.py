import os
import unittest
from unittest.mock import patch

from app.providers import fal_queue


class FalQueueConfigurationTests(unittest.TestCase):
    def test_paid_generation_requires_both_deployment_switches(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(fal_queue.paid_generation_enabled())
        with patch.dict(os.environ, {"NEXORA_ENABLE_EXTERNAL_PROVIDERS": "true"}, clear=True):
            self.assertFalse(fal_queue.paid_generation_enabled())
        with patch.dict(os.environ, {
            "NEXORA_ENABLE_EXTERNAL_PROVIDERS": "true",
            "NEXORA_ALLOW_PAID_GENERATION": "true",
        }, clear=True):
            self.assertTrue(fal_queue.paid_generation_enabled())

    def test_default_models_are_available(self):
        expected = {
            "image": "fal-ai/flux/schnell",
            "video": "fal-ai/wan-25-preview/image-to-video",
            "voice": "fal-ai/gemini-tts",
            "music": "cassetteai/music-generator",
        }
        for capability, model in expected.items():
            self.assertEqual(fal_queue.configured_model(capability), model)

    def test_model_id_rejects_url_or_traversal(self):
        with patch.dict(os.environ, {"NEXORA_FAL_IMAGE_MODEL": "https://evil.example/model"}, clear=True):
            with self.assertRaises(fal_queue.FalProviderError):
                fal_queue.configured_model("image")
        with patch.dict(os.environ, {"NEXORA_FAL_IMAGE_MODEL": "fal-ai/../secret"}, clear=True):
            with self.assertRaises(fal_queue.FalProviderError):
                fal_queue.configured_model("image")

    def test_image_and_voice_payloads(self):
        self.assertEqual(fal_queue.build_input("image", "a quiet forest"), {"prompt": "a quiet forest"})
        self.assertEqual(fal_queue.build_input("voice", "မင်္ဂလာပါ"), {"prompt": "မင်္ဂလာပါ"})

    def test_video_requires_https_image(self):
        with self.assertRaises(fal_queue.FalProviderError):
            fal_queue.build_input("video", "animate this", "http://example.com/image.png")
        result = fal_queue.build_input("video", "animate this", "https://example.com/image.png")
        self.assertEqual(result["image_url"], "https://example.com/image.png")

    def test_music_duration_is_bounded(self):
        self.assertEqual(fal_queue.build_input("music", "ambient piano", duration_seconds=45)["duration"], 45)
        with self.assertRaises(fal_queue.FalProviderError):
            fal_queue.build_input("music", "ambient piano", duration_seconds=181)

    def test_queue_urls_must_be_fal_queue_https(self):
        self.assertEqual(
            fal_queue._trusted_queue_url("https://queue.fal.run/fal-ai/flux/requests/abc"),
            "https://queue.fal.run/fal-ai/flux/requests/abc",
        )
        for url in ("http://queue.fal.run/path", "https://evil.example/path"):
            with self.assertRaises(fal_queue.FalProviderError):
                fal_queue._trusted_queue_url(url)



class FalQueueStateValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_check_rejects_unknown_queue_status(self):
        import httpx

        def handler(request):
            return httpx.Response(200, json={"status": "FAILED"})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        request = {
            "status_url": "https://queue.fal.run/fal-ai/flux/requests/12345678/status",
            "response_url": "https://queue.fal.run/fal-ai/flux/requests/12345678",
        }
        with (
            patch.dict(os.environ, {"FAL_KEY": "test-secret"}, clear=True),
            patch("app.providers.fal_queue.httpx.AsyncClient", return_value=client),
        ):
            with self.assertRaises(fal_queue.FalProviderError):
                await fal_queue.check(request)

    async def test_submit_rejects_unknown_queue_status(self):
        import httpx

        def handler(request):
            return httpx.Response(200, json={
                "request_id": "12345678-abcd",
                "status": "FAILED",
                "status_url": "https://queue.fal.run/fal-ai/flux/requests/12345678-abcd/status",
                "response_url": "https://queue.fal.run/fal-ai/flux/requests/12345678-abcd",
            })

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with (
            patch.dict(os.environ, {"FAL_KEY": "test-secret"}, clear=True),
            patch("app.providers.fal_queue.httpx.AsyncClient", return_value=client),
        ):
            with self.assertRaises(fal_queue.FalProviderError):
                await fal_queue.submit("image", {"prompt": "test"})



    async def test_completed_failed_job_returns_error_without_fetching_result(self):
        import httpx
        calls = []

        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(200, json={
                "status": "COMPLETED",
                "error": "Model execution failed",
            })

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        request = {
            "status_url": "https://queue.fal.run/fal-ai/flux/requests/12345678/status",
            "response_url": "https://queue.fal.run/fal-ai/flux/requests/12345678",
        }
        with (
            patch.dict(os.environ, {"FAL_KEY": "test-secret"}, clear=True),
            patch("app.providers.fal_queue.httpx.AsyncClient", return_value=client),
        ):
            result = await fal_queue.check(request)
        self.assertEqual(result["status"], "COMPLETED")
        self.assertEqual(result["error"], "Model execution failed")
        self.assertIsNone(result["result"])
        self.assertEqual(len(calls), 1)



    async def test_submit_preserves_valid_queue_handle_fields(self):
        import httpx

        def handler(request):
            self.assertEqual(request.url.host, "queue.fal.run")
            self.assertEqual(request.headers["Authorization"], "Key test-secret")
            return httpx.Response(200, json={
                "request_id": "12345678-abcd",
                "status": "IN_QUEUE",
                "status_url": "https://queue.fal.run/fal-ai/flux/requests/12345678-abcd/status",
                "response_url": "https://queue.fal.run/fal-ai/flux/requests/12345678-abcd",
                "queue_position": 3,
            })

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with (
            patch.dict(os.environ, {"FAL_KEY": "test-secret"}, clear=True),
            patch("app.providers.fal_queue.httpx.AsyncClient", return_value=client),
        ):
            result = await fal_queue.submit("image", {"prompt": "test"})
        self.assertEqual(result["request_id"], "12345678-abcd")
        self.assertEqual(result["model"], fal_queue.DEFAULT_MODELS["image"])
        self.assertEqual(result["status"], "IN_QUEUE")
        self.assertEqual(result["queue_position"], 3)
        self.assertNotIn("test-secret", repr(result))


if __name__ == "__main__":
    unittest.main()
