import json
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.rendering import build_render_readiness, verify_rendered_video


class FinalFilmPipelineTests(unittest.TestCase):
    def test_readiness_accepts_all_video_scenes_and_reports_ai_video_mode(self):
        project_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets_dir = root / project_id
            assets_dir.mkdir(parents=True, exist_ok=True)
            project = {
                "scenes": [
                    {"scene": 1, "duration_seconds": 8, "video": f"/projects/{project_id}/video-assets/{'a' * 32}.mp4", "subtitle_text": "One", "video_source": "wan2.2"},
                    {"scene": 2, "duration_seconds": 6, "video": f"/projects/{project_id}/video-assets/{'b' * 32}.mp4", "subtitle_text": "Two", "video_source": "wan2.2"},
                ]
            }
            (assets_dir / f"{'a' * 32}.mp4").write_bytes(b"video")
            (assets_dir / f"{'b' * 32}.mp4").write_bytes(b"video")
            with patch("app.rendering.ASSETS", root):
                result = build_render_readiness(project_id, project, include_audio=False)
        self.assertTrue(result["can_render"])
        self.assertEqual(result["output_mode"], "ai_video_film")
        self.assertEqual(result["video_scene_count"], 2)
        self.assertEqual(result["ai_video_scene_count"], 2)
        self.assertEqual(result["duration_seconds"], 14)

    def test_uploaded_video_is_not_mislabelled_as_wan_ai_video(self):
        project_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets_dir = root / project_id
            assets_dir.mkdir(parents=True, exist_ok=True)
            (assets_dir / f"{'d' * 32}.mp4").write_bytes(b"video")
            project = {
                "scenes": [{
                    "scene": 1,
                    "video": f"/projects/{project_id}/video-assets/{'d' * 32}.mp4",
                    "video_source": "uploaded",
                }]
            }
            with patch("app.rendering.ASSETS", root):
                result = build_render_readiness(project_id, project, include_audio=False)
        self.assertTrue(result["can_render"])
        self.assertEqual(result["output_mode"], "video_film")
        self.assertEqual(result["ai_video_scene_count"], 0)
        self.assertTrue(any("uploaded or have unknown origin" in item for item in result["warnings"]))

    def test_readiness_reports_still_image_slideshow_without_claiming_ai_video(self):
        project_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            assets_dir = root / project_id
            assets_dir.mkdir(parents=True, exist_ok=True)
            (assets_dir / f"{'c' * 32}.png").write_bytes(b"png")
            project = {
                "scenes": [
                    {"scene": 1, "image": f"/projects/{project_id}/assets/{'c' * 32}.png", "visual": "Scene text"}
                ]
            }
            with patch("app.rendering.ASSETS", root):
                result = build_render_readiness(project_id, project, include_audio=False)
        self.assertTrue(result["can_render"])
        self.assertEqual(result["output_mode"], "image_slideshow")
        self.assertEqual(result["video_scene_count"], 0)
        self.assertTrue(any("still images" in item for item in result["warnings"]))

    def test_readiness_blocks_scene_without_a_valid_local_visual(self):
        project_id = str(uuid.uuid4())
        project = {"scenes": [{"scene": 1, "video": "https://example.invalid/video.mp4"}]}
        with tempfile.TemporaryDirectory() as folder, patch("app.rendering.ASSETS", Path(folder)):
            result = build_render_readiness(project_id, project, include_audio=False)
        self.assertFalse(result["can_render"])
        self.assertEqual(result["status"], "blocked_missing_scene_visuals")
        self.assertEqual(result["missing_scene_numbers"], [1])

    def test_probe_accepts_video_and_audio_streams(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "final.mp4"
            output.write_bytes(b"mp4")
            payload = {
                "format": {"duration": "12.5", "size": "2048"},
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720},
                    {"codec_type": "audio", "codec_name": "aac"},
                ],
            }
            completed = SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")
            with patch("app.rendering.shutil.which", return_value="/usr/bin/ffprobe"), patch(
                "app.rendering.subprocess.run", return_value=completed
            ):
                result = verify_rendered_video(output, require_audio=True)
        self.assertTrue(result["verified"])
        self.assertEqual(result["container"], "mp4")
        self.assertTrue(result["has_audio"])
        self.assertEqual(result["duration_seconds"], 12.5)

    def test_probe_rejects_missing_required_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "final.mp4"
            output.write_bytes(b"mp4")
            payload = {
                "format": {"duration": "2.0", "size": "128"},
                "streams": [{"codec_type": "video", "codec_name": "h264", "width": 720, "height": 1280}],
            }
            completed = SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr="")
            with patch("app.rendering.shutil.which", return_value="/usr/bin/ffprobe"), patch(
                "app.rendering.subprocess.run", return_value=completed
            ):
                with self.assertRaisesRegex(RuntimeError, "no audio stream"):
                    verify_rendered_video(output, require_audio=True)


if __name__ == "__main__":
    unittest.main()
