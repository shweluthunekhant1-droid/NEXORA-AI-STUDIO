import json
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import app.rendering as rendering


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("fc-match"),
    "FFmpeg and fontconfig are required for the real render smoke test",
)
class RenderIntegrationTests(unittest.TestCase):

    def test_renders_uploaded_scene_video_clip(self):
        project_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            projects = root / "projects"
            assets = root / "assets"
            exports = root / "exports"
            project_assets = assets / project_id
            projects.mkdir()
            project_assets.mkdir(parents=True)
            source_clip = project_assets / ("a" * 32 + ".mp4")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i",
                    "color=c=blue:s=320x240:r=24:d=1",
                    "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(source_clip),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )

            project = {
                "id": project_id,
                "title": "Uploaded clip render smoke test",
                "language": "en",
                "output_settings": {"subtitle_language": "en"},
                "scenes": [{
                    "scene": 1,
                    "purpose": "Uploaded clip",
                    "visual": "Source video test",
                    "duration_seconds": 2,
                    "video": f"/projects/{project_id}/video-assets/{source_clip.name}",
                }],
            }
            (projects / f"{project_id}.json").write_text(
                json.dumps(project), encoding="utf-8"
            )

            with (
                patch.object(rendering, "PROJECTS", projects),
                patch.object(rendering, "ASSETS", assets),
                patch.object(rendering, "EXPORTS", exports),
            ):
                output = rendering.render_project(
                    project_id,
                    include_audio=False,
                    style="documentary",
                    burn_subtitles=False,
                    platform_format="tiktok_reels",
                )

            self.assertTrue(output.is_file())
            probe = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-select_streams", "v:0",
                    "-show_entries", "stream=codec_name,width,height",
                    "-of", "json", str(output),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=True,
            )
            stream_data = json.loads(probe.stdout)
            self.assertEqual(len(stream_data["streams"]), 1)
            self.assertEqual(stream_data["streams"][0]["codec_name"], "h264")
            self.assertEqual(stream_data["streams"][0]["width"], 720)
            self.assertEqual(stream_data["streams"][0]["height"], 1280)

    def test_creates_mp4_with_burned_subtitle(self):
        project_id = str(uuid.uuid4())
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            projects = root / "projects"
            assets = root / "assets"
            exports = root / "exports"
            projects.mkdir()
            assets.mkdir()

            project = {
                "id": project_id,
                "title": "Subtitle integration smoke test",
                "language": "my",
                "output_settings": {"subtitle_language": "my"},
                "scenes": [{
                    "scene": 1,
                    "purpose": "Opening",
                    "visual": "A quiet sunrise",
                    "subtitle_text": "မင်္ဂလာပါ",
                    "duration_seconds": 2,
                }],
            }
            (projects / f"{project_id}.json").write_text(
                json.dumps(project, ensure_ascii=False), encoding="utf-8"
            )

            with (
                patch.object(rendering, "PROJECTS", projects),
                patch.object(rendering, "ASSETS", assets),
                patch.object(rendering, "EXPORTS", exports),
            ):
                output = rendering.render_project(
                    project_id,
                    include_audio=False,
                    style="clean",
                    burn_subtitles=True,
                )

            self.assertTrue(output.is_file())
            self.assertGreater(output.stat().st_size, 1000)
            probe = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-select_streams", "v:0",
                    "-show_entries", "stream=codec_name,width,height",
                    "-of", "json", str(output),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=True,
            )
            stream_data = json.loads(probe.stdout)
            self.assertEqual(len(stream_data["streams"]), 1)
            self.assertEqual(stream_data["streams"][0]["codec_name"], "h264")
            self.assertEqual(stream_data["streams"][0]["width"], 1280)
            self.assertEqual(stream_data["streams"][0]["height"], 720)


if __name__ == "__main__":
    unittest.main()
