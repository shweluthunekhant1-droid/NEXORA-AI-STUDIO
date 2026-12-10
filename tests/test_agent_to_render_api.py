"""End-to-end API acceptance: create -> agents -> script -> MP4 export."""
import json
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import app.main as main
import app.rendering as rendering


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe") and shutil.which("fc-match"),
    "FFmpeg, ffprobe and fontconfig are required for the full creator workflow test",
)
class AgentToRenderAPITests(unittest.TestCase):
    def test_project_runs_agents_generates_script_and_exports_tiktok_mp4(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            projects = root / "projects"
            assets = root / "assets"
            exports = root / "exports"
            projects.mkdir()
            assets.mkdir()
            exports.mkdir()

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
                        "title": "NEXORA full workflow acceptance",
                        "idea": "A cinematic creator workflow smoke test",
                        "language": "en",
                    })
                    self.assertEqual(created.status_code, 200, created.text)
                    project = created.json()
                    project_id = project["id"]

                    scene_update = client.put(
                        f"/projects/{project_id}/scenes",
                        json={"scenes": [{
                            "scene": 1,
                            "purpose": "Opening",
                            "visual": "A cinematic sunrise over a quiet city",
                            "duration_seconds": 2,
                            "subtitle_text": "A new day begins",
                            "narration_text": "A new day begins.",
                        }]},
                    )
                    self.assertEqual(scene_update.status_code, 200, scene_update.text)

                    workflow_response = client.post(f"/projects/{project_id}/agents/run")
                    self.assertEqual(workflow_response.status_code, 200, workflow_response.text)
                    workflow = workflow_response.json()["workflow"]
                    quality = workflow["quality_check"]
                    self.assertTrue(quality["render_ready"], quality)
                    self.assertEqual(quality["valid_scene_count"], 1)
                    self.assertEqual(quality["warnings"], [])

                    pipeline = workflow["pipeline"]
                    if isinstance(pipeline, dict):
                        self.assertEqual(pipeline["director"]["status"], "completed")
                        self.assertEqual(pipeline["visual"]["status"], "provider_required")
                        self.assertEqual(pipeline["editor"]["status"], "ready")
                    else:
                        statuses = {item["agent"]: item["status"] for item in pipeline}
                        self.assertEqual(statuses["director"], "completed")
                        self.assertEqual(statuses["visual"], "provider_required")
                        self.assertEqual(statuses["editor"], "ready")

                    script_response = client.post(f"/projects/{project_id}/script/generate")
                    self.assertEqual(script_response.status_code, 200, script_response.text)
                    script = script_response.json()["script"]
                    self.assertEqual(script["generation_mode"], "scene_metadata_formatting")
                    self.assertEqual(script["total_duration_seconds"], 2)

                    subtitle_response = client.get(f"/projects/{project_id}/subtitles.srt")
                    self.assertEqual(subtitle_response.status_code, 200, subtitle_response.text)
                    self.assertIn("A new day begins", subtitle_response.text)

                    render_response = client.post(
                        f"/projects/{project_id}/render",
                        json={
                            "include_audio": False,
                            "video_style": "clean",
                            "platform_format": "tiktok_reels",
                            "burn_subtitles": True,
                        },
                    )
                    self.assertEqual(render_response.status_code, 200, render_response.text)
                    render_data = render_response.json()
                    self.assertEqual(render_data["status"], "rendered")
                    self.assertEqual(render_data["platform_format"], "tiktok_reels")
                    self.assertGreater(render_data["size_bytes"], 1000)

                    download = client.get(f"/renders/{project_id}?variant=video-only")
                    self.assertEqual(download.status_code, 200)
                    self.assertEqual(download.headers.get("content-type"), "video/mp4")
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

                    saved = client.get(f"/projects/{project_id}")
                    self.assertEqual(saved.status_code, 200)
                    self.assertEqual(saved.json()["scenes"][0]["subtitle_text"], "A new day begins")
                    self.assertTrue(saved.json().get("workflow"))
                    self.assertTrue(saved.json().get("script"))


if __name__ == "__main__":
    unittest.main()
