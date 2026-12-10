"""End-to-end acceptance for uploading a user video clip and rendering it."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import app.main as main
import app.rendering as rendering


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe") and shutil.which("fc-match"),
    "FFmpeg, ffprobe and fontconfig are required for video upload rendering",
)
class SceneVideoUploadAPITests(unittest.TestCase):
    def test_uploaded_scene_video_is_used_in_platform_mp4_export(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            projects = root / "projects"
            assets = root / "assets"
            exports = root / "exports"
            projects.mkdir()
            assets.mkdir()
            exports.mkdir()
            source_video = root / "source.mp4"

            subprocess.run(
                [
                    "ffmpeg", "-y", "-f", "lavfi", "-i",
                    "color=c=blue:s=320x240:r=24:d=1",
                    "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(source_video),
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )
            video_bytes = source_video.read_bytes()

            with (
                patch.object(main, "PROJECTS", projects),
                patch.object(main, "ASSETS", assets),
                patch.object(main, "EXPORTS", exports),
                patch.object(rendering, "PROJECTS", projects),
                patch.object(rendering, "ASSETS", assets),
                patch.object(rendering, "EXPORTS", exports),
            ):
                with TestClient(app) as client:
                    created = client.post("/projects", json={
                        "title": "Uploaded scene video acceptance",
                        "idea": "Upload a source clip and export a TikTok video",
                        "language": "en",
                    })
                    self.assertEqual(created.status_code, 200, created.text)
                    project_id = created.json()["id"]

                    scenes = client.put(
                        f"/projects/{project_id}/scenes",
                        json={"scenes": [{
                            "scene": 1,
                            "purpose": "Uploaded footage",
                            "visual": "A blue sample clip used to verify the video upload pipeline",
                            "duration_seconds": 2,
                            "subtitle_text": "Video upload test",
                        }]},
                    )
                    self.assertEqual(scenes.status_code, 200, scenes.text)

                    uploaded = client.post(
                        f"/projects/{project_id}/scenes/1/video",
                        files={"file": ("source.mp4", video_bytes, "video/mp4")},
                    )
                    self.assertEqual(uploaded.status_code, 200, uploaded.text)
                    self.assertEqual(uploaded.json()["status"], "uploaded")
                    video_url = uploaded.json()["video_url"]

                    stored = client.get(video_url)
                    self.assertEqual(stored.status_code, 200)
                    self.assertEqual(stored.content, video_bytes)

                    project = client.get(f"/projects/{project_id}")
                    self.assertEqual(project.status_code, 200)
                    self.assertEqual(project.json()["scenes"][0]["video"], video_url)

                    rendered = client.post(
                        f"/projects/{project_id}/render",
                        json={
                            "include_audio": False,
                            "video_style": "clean",
                            "platform_format": "tiktok_reels",
                            "burn_subtitles": True,
                        },
                    )
                    self.assertEqual(rendered.status_code, 200, rendered.text)
                    data = rendered.json()
                    self.assertEqual(data["status"], "rendered")
                    self.assertEqual(data["platform_format"], "tiktok_reels")

                    output = exports / f"{project_id}-video-only.mp4"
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
                    stream = json.loads(probe.stdout)["streams"][0]
                    self.assertEqual(stream["codec_name"], "h264")
                    self.assertEqual((stream["width"], stream["height"]), (720, 1280))


if __name__ == "__main__":
    unittest.main()
