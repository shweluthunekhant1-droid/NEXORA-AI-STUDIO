import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

import app.main as main


class CloudRenderExportTests(unittest.TestCase):
    def setUp(self):
        self.project_id = str(uuid.uuid4())
        self.project_path = Path(tempfile.gettempdir()) / f"{self.project_id}.json"
        self.project = {"id": self.project_id, "scenes": []}

    def test_render_export_is_uploaded_and_reference_is_saved(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "render.mp4"
            output.write_bytes(b"valid-mp4-test-payload")
            with (
                patch.object(main.persistence, "supabase_enabled", return_value=True),
                patch.object(main.storage, "upload_object", return_value="stored"),
                patch.object(main, "save_project") as save,
            ):
                main._persist_export_asset(
                    self.project_path, self.project, "video-only", output, "mp4", "video/mp4"
                )
            reference = self.project["render_exports"]["video-only"]
            self.assertRegex(
                reference,
                rf"^/projects/{self.project_id}/export-assets/[a-f0-9]{{32}}\.mp4$",
            )
            save.assert_called_once_with(self.project_path, self.project)

    def test_render_export_can_be_recovered_after_local_cache_is_lost(self):
        reference = f"/projects/{self.project_id}/export-assets/{'a' * 32}.mp4"
        self.project["render_exports"] = {"video-only": reference}
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "recovered.mp4"
            with (
                patch.object(main.persistence, "supabase_enabled", return_value=True),
                patch.object(main.storage, "download_object", return_value=b"cloud-mp4") as download,
            ):
                result = main._materialize_export_asset(
                    self.project, self.project_id, "video-only", output
                )
            self.assertEqual(result, output)
            self.assertEqual(output.read_bytes(), b"cloud-mp4")
            download.assert_called_once_with(self.project_id, "a" * 32 + ".mp4")

    def test_cloud_export_over_bucket_limit_is_rejected_before_upload(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "large.mp4"
            output.write_bytes(b"x" * 11)
            with (
                patch.object(main.persistence, "supabase_enabled", return_value=True),
                patch.object(main.storage, "MAX_OBJECT_SIZE", 10),
                patch.object(main.storage, "upload_object") as upload,
            ):
                with self.assertRaises(HTTPException) as caught:
                    main._persist_export_asset(
                        self.project_path, self.project, "video-only", output, "mp4", "video/mp4"
                    )
            self.assertEqual(caught.exception.status_code, 413)
            upload.assert_not_called()

    def test_invalid_export_reference_is_not_downloaded(self):
        self.project["render_exports"] = {"video-only": "https://example.com/private.mp4"}
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "recovered.mp4"
            with (
                patch.object(main.persistence, "supabase_enabled", return_value=True),
                patch.object(main.storage, "download_object") as download,
            ):
                with self.assertRaises(HTTPException) as caught:
                    main._materialize_export_asset(
                        self.project, self.project_id, "video-only", output
                    )
            self.assertEqual(caught.exception.status_code, 404)
            download.assert_not_called()


    def test_render_download_route_recovers_export_after_server_cache_loss(self):
        from fastapi.testclient import TestClient

        reference = f"/projects/{self.project_id}/export-assets/{'c' * 32}.mp4"
        project = {
            "id": self.project_id,
            "title": "Cloud export route test",
            "scenes": [],
            "render_exports": {"video-only": reference},
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            projects = root / "projects"
            exports = root / "exports"
            projects.mkdir()
            exports.mkdir()
            with (
                patch.dict("os.environ", {
                    "NEXORA_AUTH_MODE": "shared_token",
                    "NEXORA_REQUIRE_AUTH": "false",
                }, clear=True),
                patch.object(main, "PROJECTS", projects),
                patch.object(main, "EXPORTS", exports),
                patch.object(main.persistence, "supabase_enabled", return_value=True),
                patch.object(main.persistence, "get_project", return_value=project),
                patch.object(main.storage, "materialize_project_assets"),
                patch.object(main.storage, "download_object", return_value=b"recovered-mp4") as download,
                TestClient(main.app) as client,
            ):
                response = client.get(f"/renders/{self.project_id}?variant=video-only")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.content, b"recovered-mp4")
            download.assert_called_once_with(self.project_id, "c" * 32 + ".mp4")


if __name__ == "__main__":
    unittest.main()
