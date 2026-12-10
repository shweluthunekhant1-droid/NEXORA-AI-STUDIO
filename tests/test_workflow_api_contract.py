"""Lock down the workflow API response envelope used by the dashboard."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
import app.main as main


class WorkflowAPIContractTests(unittest.TestCase):
    def test_workflow_endpoint_returns_nested_workflow_envelope(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            projects = root / "projects"
            assets = root / "assets"
            projects.mkdir()
            assets.mkdir()

            with (
                patch.object(main, "PROJECTS", projects),
                patch.object(main, "ASSETS", assets),
                patch.object(main.shutil, "which", return_value="/usr/bin/ffmpeg"),
            ):
                with TestClient(app) as client:
                    created = client.post(
                        "/projects",
                        json={
                            "title": "Workflow response contract",
                            "idea": "Verify the dashboard API response shape",
                            "language": "en",
                        },
                    )
                    self.assertEqual(created.status_code, 200, created.text)
                    project_id = created.json()["id"]

                    not_started = client.get(f"/projects/{project_id}/workflow")
                    self.assertEqual(not_started.status_code, 200, not_started.text)
                    self.assertEqual(not_started.json()["status"], "not_started")
                    self.assertIsNone(not_started.json()["workflow"])

                    run = client.post(f"/projects/{project_id}/agents/run")
                    self.assertEqual(run.status_code, 200, run.text)
                    self.assertIn("pipeline", run.json()["workflow"])

                    response = client.get(f"/projects/{project_id}/workflow")
                    self.assertEqual(response.status_code, 200, response.text)
                    payload = response.json()

                    self.assertEqual(payload["status"], "ready")
                    self.assertEqual(payload["project_id"], project_id)
                    self.assertIn("workflow", payload)
                    self.assertIn("pipeline", payload["workflow"])
                    self.assertIn("quality_check", payload["workflow"])
                    self.assertNotIn("pipeline", payload)


if __name__ == "__main__":
    unittest.main()
