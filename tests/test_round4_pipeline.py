import unittest

from app.dashboard import router
from app.main import app as main_app
from app.providers.open_source_adapters import OpenSourceAdapterError
from app.providers.round3_media_adapters import _ace_audio_path


class Round4PipelineTests(unittest.TestCase):
    def test_ace_step_accepts_only_relative_audio_endpoint(self):
        self.assertEqual(
            _ace_audio_path("/v1/audio?path=%2Foutputs%2Ftrack.mp3"),
            "/outputs/track.mp3",
        )

    def test_ace_step_rejects_external_host(self):
        with self.assertRaises(OpenSourceAdapterError):
            _ace_audio_path("https://evil.example/v1/audio?path=%2Ftmp%2Ftrack.mp3")

    def test_ace_step_rejects_traversal(self):
        with self.assertRaises(OpenSourceAdapterError):
            _ace_audio_path("/v1/audio?path=%2Foutputs%2F..%2Fsecret")

    def test_round4_routes_are_registered(self):
        routes = {(route.path, tuple(sorted(route.methods or []))) for route in main_app.routes}
        self.assertIn(("/projects/{project_id}/ai/video", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/video/{request_id}", ("GET",)), routes)
        self.assertIn(("/projects/{project_id}/ai/video/{request_id}/retry", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/video-worker/readiness", ("GET",)), routes)
        self.assertIn(("/projects/{project_id}/ai/video-worker/next", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/video-worker/{request_id}/complete", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/video-worker/{request_id}/fail", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/voice", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/music", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/music/{request_id}", ("GET",)), routes)
        self.assertIn(("/projects/{project_id}/render/readiness", ("GET",)), routes)
        self.assertIn(("/projects/{project_id}/finalize", ("POST",)), routes)

    def test_kaggle_pull_mode_queues_without_direct_comfyui_submission(self):
        import asyncio
        import os
        import uuid
        from pathlib import Path
        from unittest.mock import patch
        from app.main import OpenSourceVideoRequest, queue_open_source_video

        project_id = str(uuid.uuid4())
        project = {"scenes": [{"scene": 1, "image": "/projects/" + project_id + "/assets/" + ("a" * 32) + ".png"}]}
        with patch.dict(os.environ, {"NEXORA_WAN_EXECUTION_MODE": "kaggle_pull"}, clear=True), \
             patch("app.main.auth_required", return_value=True), \
             patch("app.main.project_path", return_value=Path("/tmp/nexora-test-project.json")), \
             patch("app.main.read_project", return_value=project), \
             patch("app.main._load_wan_scene_image", return_value=(bytes.fromhex("89504e470d0a1a0a") + b"image", "png")), \
             patch("app.main.save_project"), \
             patch("app.main.submit_wan_video") as submit:
            result = asyncio.run(queue_open_source_video(
                project_id, OpenSourceVideoRequest(scene_number=1, prompt="A cinematic test scene")
            ))
        self.assertEqual(result["status"], "queued")
        self.assertEqual(project["open_source_jobs"][-1]["worker_mode"], "kaggle_pull")
        self.assertIsNone(project["open_source_jobs"][-1]["provider_prompt_id"])
        submit.assert_not_called()

    def test_kaggle_worker_claim_returns_selected_scene_image(self):
        import base64
        import os
        import uuid
        from pathlib import Path
        from unittest.mock import patch
        from app.main import claim_kaggle_wan_job

        project_id = str(uuid.uuid4())
        image_data = bytes.fromhex("89504e470d0a1a0a") + b"selected-scene"
        project = {
            "scenes": [{"scene": 2, "image": "/projects/" + project_id + "/assets/" + ("b" * 32) + ".png"}],
            "open_source_jobs": [{
                "request_id": "a" * 32,
                "worker_mode": "kaggle_pull",
                "capability": "video",
                "scene_number": 2,
                "prompt": "A test scene",
                "status": "queued",
                "attempt_count": 1,
            }],
        }
        with patch.dict(os.environ, {"NEXORA_WAN_EXECUTION_MODE": "kaggle_pull"}, clear=True), \
             patch("app.main.auth_required", return_value=True), \
             patch("app.main.project_path", return_value=Path("/tmp/nexora-test-project.json")), \
             patch("app.main.read_project", return_value=project), \
             patch("app.main._load_wan_scene_image", return_value=(image_data, "png")), \
             patch("app.main.save_project"):
            result = claim_kaggle_wan_job(project_id)
        self.assertEqual(result["status"], "job")
        self.assertEqual(base64.b64decode(result["scene_image_base64"]), image_data)
        self.assertEqual(project["open_source_jobs"][0]["status"], "processing")

    def test_wan_clip_is_attached_only_after_h264_and_duration_verification(self):
        import tempfile
        import uuid
        from pathlib import Path
        from unittest.mock import patch
        from app.main import _attach_wan_video_asset

        project_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = {"scenes": [{"scene": 1}]}
            job = {"request_id": "a" * 32, "scene_number": 1, "status": "processing"}
            with patch("app.main.ASSETS", root / "assets"), \
                 patch("app.main.EXPORTS", root / "exports"), \
                 patch("app.main.persistence.supabase_enabled", return_value=False), \
                 patch("app.main.enforce_project_quota"), \
                 patch("app.main.storage.upload_object"), \
                 patch("app.main.verify_rendered_video", return_value={
                     "verified": True, "video_codec": "h264", "duration_seconds": 5.04
                 }), \
                 patch("app.main.save_project"):
                result = _attach_wan_video_asset(project_id, root / "project.json", project, job, "mp4", b"\x00\x00\x00\x18ftypisomvideo")
            self.assertEqual(result["status"], "completed")
            self.assertEqual(job["status"], "completed")
            self.assertEqual(project["scenes"][0]["video_source"], "wan2.2")

    def test_wan_clip_shorter_than_acceptance_duration_is_rejected(self):
        import tempfile
        import uuid
        from pathlib import Path
        from unittest.mock import patch
        from fastapi import HTTPException
        from app.main import _attach_wan_video_asset

        project_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = {"scenes": [{"scene": 1}]}
            job = {"request_id": "b" * 32, "scene_number": 1, "status": "processing"}
            with patch("app.main.ASSETS", root / "assets"), \
                 patch("app.main.EXPORTS", root / "exports"), \
                 patch("app.main.persistence.supabase_enabled", return_value=False), \
                 patch("app.main.verify_rendered_video", return_value={
                     "verified": True, "video_codec": "h264", "duration_seconds": 2.04
                 }):
                with self.assertRaises(HTTPException) as raised:
                    _attach_wan_video_asset(project_id, root / "project.json", project, job, "mp4", b"\x00\x00\x00\x18ftypisomvideo")
            self.assertEqual(raised.exception.status_code, 422)
            self.assertNotIn("video", project["scenes"][0])

    def test_kaggle_worker_readiness_uses_recent_project_heartbeat(self):
        import os
        from pathlib import Path
        from unittest.mock import patch
        from app.main import get_open_source_video_worker_readiness

        project = {"open_source_video_worker": {"name": "kaggle-pull", "last_seen_at": 150, "status": "idle"}}
        with patch.dict(os.environ, {"NEXORA_WAN_EXECUTION_MODE": "kaggle_pull"}, clear=True), \
             patch("app.main.auth_required", return_value=True), \
             patch("app.main.project_path", return_value=Path("/tmp/nexora-test-project.json")), \
             patch("app.main.read_project", return_value=project), \
             patch("app.main.time.time", return_value=200):
            result = get_open_source_video_worker_readiness("12345678-1234-1234-1234-123456789012")
        self.assertTrue(result["worker_connected"])
        self.assertEqual(result["worker_status"], "idle")
        self.assertFalse(result["video_generation_verified"])

    def test_generated_video_asset_can_be_read_from_private_storage(self):
        import uuid
        from pathlib import Path
        from unittest.mock import patch
        from app.main import get_project_video

        project_id = str(uuid.uuid4())
        video_bytes = b"\x00\x00\x00\x18ftypisom" + b"video-data"
        with patch("app.main.project_path", return_value=Path("/tmp/nexora-test-project.json")), \
             patch("app.main.read_project", return_value={"id": project_id}), \
             patch("app.main.ASSETS", Path("/tmp/nexora-empty-assets")), \
             patch("app.main.persistence.supabase_enabled", return_value=True), \
             patch("app.main.storage.download_object", return_value=video_bytes) as download:
            response = get_project_video(project_id, "c" * 32 + ".mp4")
        self.assertEqual(response.body, video_bytes)
        self.assertEqual(response.media_type, "video/mp4")
        download.assert_called_once_with(project_id, "c" * 32 + ".mp4")

    def test_wan_scene_image_loader_is_part_of_the_video_route(self):
        import inspect
        from app.main import queue_open_source_video, _load_wan_scene_image
        self.assertIn("image_data, image_extension = _load_wan_scene_image", inspect.getsource(queue_open_source_video))
        self.assertIn("storage.download_object", inspect.getsource(_load_wan_scene_image))
        from app.providers.round3_media_adapters import _workflow
        self.assertIn("NEXORA_WAN_IMAGE_NODE_ID", inspect.getsource(_workflow))

    def test_round4_ui_restores_wan_jobs_and_uses_actual_retry_count(self):
        from pathlib import Path
        script = Path(__file__).resolve().parents[1] / "app" / "static" / "round4.js"
        source = script.read_text(encoding="utf-8")
        self.assertIn("restoreRecentVideoJob", source)
        self.assertIn("Resume Recent Video Job", source)
        self.assertIn("/ai/film/jobs", source)
        self.assertIn("result.attempt_count", source)
        self.assertIn("workflow_config_errors", source)

    def test_studio_round4_script_is_served(self):
        routes = {route.path for route in router.routes}
        self.assertIn("/studio-round4.js", routes)


if __name__ == "__main__":
    unittest.main()
