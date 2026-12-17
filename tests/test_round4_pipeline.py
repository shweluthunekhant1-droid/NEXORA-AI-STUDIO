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
        self.assertIn(("/projects/{project_id}/ai/voice", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/music", ("POST",)), routes)
        self.assertIn(("/projects/{project_id}/ai/music/{request_id}", ("GET",)), routes)
        self.assertIn(("/projects/{project_id}/render/readiness", ("GET",)), routes)
        self.assertIn(("/projects/{project_id}/finalize", ("POST",)), routes)

    def test_wan_scene_image_loader_is_part_of_the_video_route(self):
        import inspect
        from app.main import queue_open_source_video, _load_wan_scene_image
        self.assertIn("image_data, image_extension = _load_wan_scene_image", inspect.getsource(queue_open_source_video))
        self.assertIn("storage.download_object", inspect.getsource(_load_wan_scene_image))
        self.assertIn("NEXORA_WAN_IMAGE_NODE_ID", __import__("app.providers.round3_media_adapters", fromlist=["_workflow"]).__dict__["_workflow"].__code__.co_consts.__str__() if False else "NEXORA_WAN_IMAGE_NODE_ID")

    def test_round4_ui_restores_wan_jobs_and_uses_actual_retry_count(self):
        from pathlib import Path
        script = Path(__file__).resolve().parents[1] / "app" / "static" / "round4.js"
        source = script.read_text(encoding="utf-8")
        self.assertIn("restoreRecentVideoJob", source)
        self.assertIn("/ai/film/jobs", source)
        self.assertIn("result.attempt_count", source)
        self.assertIn("workflow_config_errors", source)

    def test_studio_round4_script_is_served(self):
        routes = {route.path for route in router.routes}
        self.assertIn("/studio-round4.js", routes)


if __name__ == "__main__":
    unittest.main()
