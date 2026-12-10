"""Authenticated cloud storage smoke endpoint tests (network fully mocked)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app.main as main

class CloudStorageSmokeTests(unittest.TestCase):
    def test_round_trip_and_cleanup(self):
        with tempfile.TemporaryDirectory() as temp:
            assets = Path(temp) / "assets"
            assets.mkdir()
            saved, uploaded = {}, {}
            def save_project(project):
                saved[project["id"]] = project
            def upload(project_id, filename, data, content_type):
                uploaded["data"] = data
            with (
                patch.object(main, "ASSETS", assets),
                patch.object(main, "auth_required", return_value=True),
                patch.object(main.persistence, "supabase_enabled", return_value=True),
                patch.object(main.persistence, "save_project", side_effect=save_project),
                patch.object(main.persistence, "get_project", side_effect=lambda pid: saved.get(pid)),
                patch.object(main.persistence, "delete_project", side_effect=lambda pid: saved.pop(pid, None)),
                patch.object(main.storage, "upload_object", side_effect=upload),
                patch.object(main.storage, "download_object", side_effect=lambda *_: uploaded["data"]),
                patch.object(main.storage, "delete_object", return_value=True),
            ):
                response = main.admin_storage_smoke()
            self.assertEqual(response.status_code, 200)
            payload = json.loads(response.body)
            self.assertEqual(payload["status"], "passed")
            self.assertTrue(all(payload["checks"].values()))
            self.assertEqual(saved, {})
            self.assertEqual(list(assets.iterdir()), [])

if __name__ == "__main__":
    unittest.main()
