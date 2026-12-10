"""Regression tests for persisting the selected social platform export format."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main
from app.main import app


class PlatformOutputSettingsTests(unittest.TestCase):
    def test_selected_platform_format_survives_save_and_reload(self):
        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(main, "PROJECTS", Path(temporary) / "projects"):
                main.PROJECTS.mkdir(parents=True, exist_ok=True)
                with TestClient(app) as client:
                    created = client.post("/projects", json={
                        "title": "Platform settings regression",
                        "idea": "Verify selected export target persists",
                        "language": "en",
                    })
                    self.assertEqual(created.status_code, 200, created.text)
                    project_id = created.json()["id"]

                    saved = client.put(
                        f"/projects/{project_id}/output-settings",
                        json={"platform_format": "facebook_feed_square"},
                    )
                    self.assertEqual(saved.status_code, 200, saved.text)
                    self.assertEqual(
                        saved.json()["settings"]["platform_format"],
                        "facebook_feed_square",
                    )

                    loaded = client.get(f"/projects/{project_id}/output-settings")
                    self.assertEqual(loaded.status_code, 200, loaded.text)
                    self.assertEqual(
                        loaded.json()["platform_format"],
                        "facebook_feed_square",
                    )


if __name__ == "__main__":
    unittest.main()
