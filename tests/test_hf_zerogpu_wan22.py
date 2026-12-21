import os
import unittest
from pydantic import ValidationError
from unittest.mock import patch

from app.providers.open_source_adapters import OpenSourceAdapterError
from app.providers.hf_zerogpu_wan22 import (
    _headers,
    _safe_output_path,
    check_hf_wan22_space,
    generate_hf_wan22_i2v,
)


class HuggingFaceWan22AdapterTests(unittest.TestCase):
    def test_token_is_read_only_from_server_environment(self):
        with patch.dict(os.environ, {"HF_TOKEN": "hf_" + "a" * 30}, clear=True):
            headers = _headers()
        self.assertEqual(headers["X-HF-Authorization"], "Bearer hf_" + "a" * 30)

    def test_missing_or_malformed_token_is_rejected(self):
        for token in ("", "not-a-token", "hf_short"):
            with patch.dict(os.environ, {"HF_TOKEN": token}, clear=True):
                with self.assertRaises(OpenSourceAdapterError):
                    _headers()

    def test_output_path_rejects_external_host(self):
        with self.assertRaises(OpenSourceAdapterError):
            _safe_output_path({"url": "https://attacker.example/gradio_api/file=video.mp4"})

    def test_output_path_accepts_space_local_gradio_file(self):
        self.assertEqual(
            _safe_output_path({"url": "https://zerogpu-aoti-wan2-2-fp8da-aoti-faster.hf.space/gradio_api/file=tmp/video.mp4"}),
            "/gradio_api/file=tmp/video.mp4",
        )

    def test_output_path_rejects_unexpected_route(self):
        with self.assertRaises(OpenSourceAdapterError):
            _safe_output_path({"url": "https://zerogpu-aoti-wan2-2-fp8da-aoti-faster.hf.space/redirect?to=evil"})

    def test_duration_and_step_limits_are_checked_before_network(self):
        with patch.dict(os.environ, {"HF_TOKEN": "hf_" + "a" * 30}, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                import asyncio
                asyncio.run(generate_hf_wan22_i2v(b"\x89PNG\r\n\x1a\n" + b"x" * 20, "scene.png", "A scene", duration_seconds=9))
            with self.assertRaises(OpenSourceAdapterError):
                import asyncio
                asyncio.run(generate_hf_wan22_i2v(b"\x89PNG\r\n\x1a\n" + b"x" * 20, "scene.png", "A scene", steps=5))

    def test_preflight_requires_token(self):
        with patch.dict(os.environ, {}, clear=True):
            import asyncio
            with self.assertRaises(OpenSourceAdapterError):
                asyncio.run(check_hf_wan22_space())


    def test_scene_request_rejects_unsupported_inference_steps(self):
        from app.main import HuggingFaceVideoRequest
        for steps in (5, 7, 9):
            with self.subTest(steps=steps):
                with self.assertRaises(ValidationError):
                    HuggingFaceVideoRequest(scene_number=1, prompt="A cinematic scene", steps=steps)

    def test_scene_request_accepts_supported_inference_steps(self):
        from app.main import HuggingFaceVideoRequest
        for steps in (4, 6, 8):
            with self.subTest(steps=steps):
                request = HuggingFaceVideoRequest(
                    scene_number=1, prompt="A cinematic scene", steps=steps
                )
                self.assertEqual(request.steps, steps)


    def test_wan22_route_does_not_shadow_existing_studio_video_job_route(self):
        from app.main import app
        paths = [route.path for route in app.routes]
        self.assertIn("/projects/{project_id}/ai/huggingface-wan22/video", paths)
        self.assertIn("/projects/{project_id}/ai/video", paths)


if __name__ == "__main__":
    unittest.main()
