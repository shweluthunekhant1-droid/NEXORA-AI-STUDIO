"""Studio API tests for SoX normalization download."""
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import app.main as main


class AudioNormalizationAPITests(unittest.TestCase):
    def test_normalize_download_keeps_original_track_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            projects, assets, exports = root / "projects", root / "assets", root / "exports"
            projects.mkdir()
            assets.mkdir()
            exports.mkdir()
            with (
                patch.object(main, "PROJECTS", projects),
                patch.object(main, "ASSETS", assets),
                patch.object(main, "EXPORTS", exports),
                patch.object(main.storage, "upload_object", return_value=None),
            ):
                with TestClient(app) as client:
                    created = client.post("/projects", json={
                        "title": "Audio normalization test",
                        "idea": "Verify a safe WAV download",
                        "language": "en",
                    })
                    self.assertEqual(created.status_code, 200, created.text)
                    project_id = created.json()["id"]

                    source = root / "source.wav"
                    with wave.open(str(source), "wb") as audio:
                        audio.setnchannels(1)
                        audio.setsampwidth(2)
                        audio.setframerate(8000)
                        audio.writeframes(b"\\x00\\x10" * 800)
                    original = source.read_bytes()
                    uploaded = client.post(
                        f"/projects/{project_id}/audio/voiceover",
                        files={"file": ("voice.wav", original, "audio/wav")},
                    )
                    self.assertEqual(uploaded.status_code, 200, uploaded.text)
                    audio_url = uploaded.json()["audio_url"]

                    def fake_normalize(src, dst):
                        Path(dst).write_bytes(Path(src).read_bytes())

                    with patch.object(main, "normalize_audio", side_effect=fake_normalize):
                        normalized = client.post(
                            f"/projects/{project_id}/audio/voiceover/normalize"
                        )
                    self.assertEqual(normalized.status_code, 200, normalized.text)
                    self.assertEqual(normalized.headers["content-type"], "audio/wav")
                    self.assertEqual(normalized.content, original)

                    stored = client.get(audio_url)
                    self.assertEqual(stored.status_code, 200)
                    self.assertEqual(stored.content, original)

    def test_rejects_unknown_track_type(self):
        with TestClient(app) as client:
            response = client.post(
                "/projects/00000000-0000-0000-0000-000000000000/audio/unknown/normalize"
            )
            self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
