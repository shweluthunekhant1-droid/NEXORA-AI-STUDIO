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

    def test_wan_workflow_replaces_scene_image_node(self):
        env = {
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps({
                "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}},
                "56": {"class_type": "LoadImage", "inputs": {"image": "placeholder.png"}},
            }),
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
            "NEXORA_WAN_IMAGE_NODE_ID": "56",
        }
        with patch.dict(os.environ, env, clear=True):
            result = _workflow(
                "NEXORA_WAN_WORKFLOW_JSON", "NEXORA_WAN_PROMPT_NODE_ID",
                "A scene prompt", image_name="nexora_scene_test.png",
            )
        self.assertEqual(result["56"]["inputs"]["image"], "nexora_scene_test.png")

    def test_wan_image_to_video_rejects_missing_scene_image(self):
        env = {
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps({
                "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}},
                "56": {"class_type": "LoadImage", "inputs": {"image": "placeholder.png"}},
            }),
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
            "NEXORA_WAN_IMAGE_NODE_ID": "56",
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                _workflow(
                    "NEXORA_WAN_WORKFLOW_JSON", "NEXORA_WAN_PROMPT_NODE_ID",
                    "A scene prompt", require_scene_image=True,
                )

    def test_wan_submit_uploads_selected_scene_image_before_queueing(self):
        class FakeResponse:
            def __init__(self, payload):
                self.payload = payload
            def raise_for_status(self):
                return None
            def json(self):
                return self.payload

        class FakeClient:
            uploaded = False
            queued_workflow = None
            def __init__(self, *args, **kwargs):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return False
            async def post(self, url, **kwargs):
                if url.endswith("/upload/image"):
                    self.__class__.uploaded = True
                    return FakeResponse({"name": "nexora_scene_test.png", "subfolder": "", "type": "input"})
                if url.endswith("/prompt"):
                    self.__class__.queued_workflow = kwargs["json"]["prompt"]
                    return FakeResponse({"prompt_id": "12345678-1234-1234-1234-123456789012"})
                raise AssertionError("Unexpected ComfyUI route: " + url)

        env = {
            "NEXORA_WAN_BASE_URL": "https://worker.example",
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps({
                "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}},
                "56": {"class_type": "LoadImage", "inputs": {"image": "placeholder.png"}},
            }),
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
            "NEXORA_WAN_IMAGE_NODE_ID": "56",
        }
        png = bytes.fromhex("89504e470d0a1a0a") + b"test-image-bytes"
        with patch.dict(os.environ, env, clear=True), patch(
            "app.providers.round3_media_adapters.httpx.AsyncClient", FakeClient
        ):
            result = asyncio.run(submit_wan_video("A real scene prompt", png, "png"))
        self.assertEqual(result, "12345678-1234-1234-1234-123456789012")
        self.assertTrue(FakeClient.uploaded)
        self.assertEqual(
            FakeClient.queued_workflow["56"]["inputs"]["image"],
            "nexora_scene_test.png",
        )

    def test_wan_workflow_rejects_custom_prompt_node(self):
        env = {
            "NEXORA_WAN_WORKFLOW_JSON": '{"6":{"class_type":"CustomNode","inputs":{"text":"old"}}}',
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                _workflow("NEXORA_WAN_WORKFLOW_JSON", "NEXORA_WAN_PROMPT_NODE_ID", "prompt")

    def test_worker_auth_requires_username_and_password_together(self):
        from app.providers.round3_media_adapters import _worker_auth
        for env in (
            {"NEXORA_WAN_API_USERNAME": "worker"},
            {"NEXORA_WAN_API_PASSWORD": "secret"},
        ):
            with patch.dict(os.environ, env, clear=True):
                with self.assertRaises(OpenSourceAdapterError):
                    _worker_auth("NEXORA_WAN")

    def test_worker_auth_returns_basic_auth_when_configured(self):
        import httpx
        from app.providers.round3_media_adapters import _worker_auth
        env = {
            "NEXORA_WAN_API_USERNAME": "nexora",
            "NEXORA_WAN_API_PASSWORD": "private-test-password",
        }
        with patch.dict(os.environ, env, clear=True):
            auth = _worker_auth("NEXORA_WAN")
        self.assertIsInstance(auth, httpx.BasicAuth)

    def test_wan_prompt_length_is_validated_before_network(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                asyncio.run(submit_wan_video("x"))


    def test_wan_success_without_video_output_fails_instead_of_polling_forever(self):
        from app.providers.round3_media_adapters import get_wan_video

        class FakeResponse:
            def raise_for_status(self):
                return None
            def json(self):
                return {
                    "12345678-1234-1234-1234-123456789012": {
                        "status": {"status_str": "success", "completed": True},
                        "outputs": {},
                    }
                }

        class FakeClient:
            def __init__(self, *args, **kwargs):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return False
            async def get(self, url, **kwargs):
                return FakeResponse()

        with patch.dict(os.environ, {"NEXORA_WAN_BASE_URL": "https://worker.example"}, clear=True), patch(
            "app.providers.round3_media_adapters.httpx.AsyncClient", FakeClient
        ):
            with self.assertRaises(OpenSourceAdapterError):
                asyncio.run(get_wan_video("12345678-1234-1234-1234-123456789012"))

    def test_wan_rejects_backslash_in_output_filename(self):
        from app.providers.round3_media_adapters import get_wan_video

        class FakeResponse:
            def __init__(self, payload):
                self.payload = payload
            def raise_for_status(self):
                return None
            def json(self):
                return self.payload

        class FakeClient:
            view_requested = False
            def __init__(self, *args, **kwargs):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *args):
                return False
            async def get(self, url, **kwargs):
                if "/history/" in url:
                    return FakeResponse({
                        "12345678-1234-1234-1234-123456789012": {
                            "outputs": {
                                "1": {"videos": [{
                                    "filename": r"..\secret.mp4",
                                    "subfolder": "",
                                    "type": "output",
                                }]}
                            }
                        }
                    })
                self.view_requested = True
                raise AssertionError("Unsafe filename must be rejected before /view.")

        env = {"NEXORA_WAN_BASE_URL": "https://worker.example"}
        with patch.dict(os.environ, env, clear=True), patch(
            "app.providers.round3_media_adapters.httpx.AsyncClient", FakeClient
        ):
            with self.assertRaises(OpenSourceAdapterError):
                asyncio.run(get_wan_video("12345678-1234-1234-1234-123456789012"))

    def test_ace_audio_path_rejects_windows_path_separators(self):
        from app.providers.round3_media_adapters import _ace_audio_path
        with self.assertRaises(OpenSourceAdapterError):
            _ace_audio_path("/v1/audio?path=%2Foutputs%5C..%5Csecret.mp3")

    def test_comfy_video_location_rejects_encoded_traversal_and_controls(self):
        from app.providers.round3_media_adapters import _validate_comfy_video_location
        unsafe = (
            ("clip%2fsecret.mp4", "renders", "output"),
            ("clip.mp4", "renders/%2e%2e/secret", "output"),
            ("clip.mp4", "renders/%252e%252e/secret", "output"),
            ("clip.mp4", "renders/scene\\x00", "output"),
        )
        for filename, subfolder, file_type in unsafe:
            with self.subTest(filename=filename, subfolder=subfolder), self.assertRaises(OpenSourceAdapterError):
                _validate_comfy_video_location(filename, subfolder, file_type)

    def test_comfy_video_location_rejects_single_backslashes_and_nul(self):
        from app.providers.round3_media_adapters import _validate_comfy_video_location
        with self.assertRaises(OpenSourceAdapterError):
            _validate_comfy_video_location("clip" + chr(92) + "secret.mp4", "renders", "output")
        with self.assertRaises(OpenSourceAdapterError):
            _validate_comfy_video_location("clip.mp4", "renders" + chr(92) + "secret", "output")
        with self.assertRaises(OpenSourceAdapterError):
            _validate_comfy_video_location("clip.mp4", "renders/scene" + chr(0), "output")

    def test_comfy_video_location_accepts_safe_nested_output(self):
        from app.providers.round3_media_adapters import _validate_comfy_video_location
        self.assertIsNone(
            _validate_comfy_video_location("clip.mp4", "renders/scene1", "output")
        )

    def test_ace_audio_path_rejects_double_encoded_traversal_and_controls(self):
        from app.providers.round3_media_adapters import _ace_audio_path
        unsafe_urls = (
            "/v1/audio?path=%2Foutputs%2F%252e%252e%2Fsecret.mp3",
            "/v1/audio?path=%2Foutputs%2F%25252e%25252e%2Fsecret.mp3",
            "/v1/audio?path=%2Foutputs%2F%2525252525252e%2525252525252e%2Fsecret.mp3",
            "/v1/audio?path=%2Foutputs%2500secret.mp3",
        )
        for url in unsafe_urls:
            with self.subTest(url=url), self.assertRaises(OpenSourceAdapterError):
                _ace_audio_path(url)

    def test_ace_audio_path_rejects_paths_outside_output_directory(self):
        from app.providers.round3_media_adapters import _ace_audio_path
        for unsafe in ("/etc/passwd", "/app/.env", "/home/worker/private.mp3"):
            with self.subTest(path=unsafe), self.assertRaises(OpenSourceAdapterError):
                _ace_audio_path("/v1/audio?path=" + unsafe)

    def test_ace_audio_path_accepts_safe_nested_output(self):
        from app.providers.round3_media_adapters import _ace_audio_path
        self.assertEqual(
            _ace_audio_path("/v1/audio?path=%2Foutputs%2Fproject%2Ftrack.mp3"),
            "/outputs/project/track.mp3",
        )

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
            def __init__(self, payload):
                self.payload = payload
                self.content = json.dumps(payload).encode()
            def raise_for_status(self): return None
            def json(self): return self.payload
        class FakeClient:
            def __init__(self, *args, **kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def get(self, url):
                if url.endswith("/system_stats"):
                    return FakeResponse({"devices": [{"type": "cuda", "vram_total": 24 * 1024 ** 3}]})
                if url.endswith("/queue"):
                    return FakeResponse({"queue_running": [["job", 1]], "queue_pending": []})
                return FakeResponse({"CLIPTextEncode": {"input": {"required": {"text": ["STRING", {"multiline": True}]}}}, "UNETLoader": {"input": {"required": {"unet_name": [["wan22.safetensors"], {}]}}}})
        env = {
            "NEXORA_WAN_BASE_URL": "https://worker.example",
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps({"6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}}, "10": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan22.safetensors"}}}),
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
            def __init__(self, payload):
                self.payload = payload
                self.content = json.dumps(payload).encode()
            def raise_for_status(self): return None
            def json(self): return self.payload
        class FakeClient:
            def __init__(self, *args, **kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def get(self, url):
                if url.endswith("/system_stats"): return FakeResponse({"devices": [{"type": "cpu", "vram_total": 0}]})
                if url.endswith("/queue"): return FakeResponse({"queue_running": [], "queue_pending": []})
                return FakeResponse({"CLIPTextEncode": {"input": {"required": {"text": ["STRING", {"multiline": True}]}}}})
        env = {
            "NEXORA_WAN_BASE_URL": "https://worker.example",
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps({"6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}}}),
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True), patch("app.providers.round3_media_adapters.httpx.AsyncClient", FakeClient):
            result = asyncio.run(check_wan_worker())
        self.assertEqual(result["status"], "worker_connected_no_gpu")
        self.assertFalse(result["gpu_detected"])

    def test_wan_preflight_blocks_when_selected_unet_is_missing(self):
        from app.providers.round3_media_adapters import check_wan_worker
        class Response:
            def __init__(self, payload):
                self.payload = payload
                self.content = json.dumps(payload).encode()
            def raise_for_status(self): pass
            def json(self): return self.payload
        class Client:
            def __init__(self, *args, **kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def get(self, url):
                if url.endswith("/system_stats"):
                    return Response({"devices": [{"type": "cuda", "vram_total": 16 * 1024 ** 3}]})
                if url.endswith("/queue"):
                    return Response({"queue_running": [], "queue_pending": []})
                return Response({
                    "CLIPTextEncode": {"input": {"required": {"text": ["STRING", {}]}}},
                    "UNETLoader": {"input": {"required": {"unet_name": [["wan22-present.safetensors"], {}]}}},
                })
        workflow = {
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}},
            "10": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan22-missing.safetensors"}},
        }
        env = {
            "NEXORA_WAN_BASE_URL": "https://worker.example",
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps(workflow),
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True), patch("app.providers.round3_media_adapters.httpx.AsyncClient", Client):
            result = asyncio.run(check_wan_worker())
        self.assertEqual(result["status"], "worker_connected_missing_models")
        self.assertEqual(result["missing_models"][0]["selected"], "wan22-missing.safetensors")
        self.assertFalse(result["video_generation_verified"])

    def test_wan_preflight_blocks_when_custom_node_is_missing(self):
        from app.providers.round3_media_adapters import check_wan_worker
        class Response:
            def __init__(self, payload):
                self.payload = payload
                self.content = json.dumps(payload).encode()
            def raise_for_status(self): pass
            def json(self): return self.payload
        class Client:
            def __init__(self, *args, **kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def get(self, url):
                if url.endswith("/system_stats"):
                    return Response({"devices": [{"type": "cuda", "vram_total": 16 * 1024 ** 3}]})
                if url.endswith("/queue"):
                    return Response({"queue_running": [], "queue_pending": []})
                return Response({"CLIPTextEncode": {"input": {"required": {"text": ["STRING", {}]}}}})
        env = {
            "NEXORA_WAN_BASE_URL": "https://worker.example",
            "NEXORA_WAN_WORKFLOW_JSON": json.dumps({
                "6": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}},
                "99": {"class_type": "WanVideoSampler", "inputs": {}},
            }),
            "NEXORA_WAN_PROMPT_NODE_ID": "6",
        }
        with patch.dict(os.environ, env, clear=True), patch("app.providers.round3_media_adapters.httpx.AsyncClient", Client):
            result = asyncio.run(check_wan_worker())
        self.assertEqual(result["status"], "worker_connected_missing_nodes")
        self.assertEqual(result["missing_nodes"], ["WanVideoSampler"])


if __name__ == "__main__":
    unittest.main()
