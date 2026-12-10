import json
import os
import unittest
import uuid
from unittest.mock import patch

from app import storage


class FakeResponse:
    def __init__(self, body=b""):
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, *args):
        return self.body


class PrivateStorageTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "NEXORA_STORAGE_BACKEND": "supabase",
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_SECRET_KEY": "sb_secret_test-secret",
            "SUPABASE_STORAGE_BUCKET": "nexora-private",
        })
        self.env.start()
        self.project_id = str(uuid.uuid4())
        self.filename = "a" * 32 + ".jpg"

    def tearDown(self):
        self.env.stop()

    @patch("app.storage.urlopen")
    def test_health_check_verifies_private_bucket_without_upload(self, mocked):
        mocked.return_value = FakeResponse(b'{"id":"nexora-private"}')
        self.assertTrue(storage.health_check())
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "GET")
        self.assertIn("/storage/v1/bucket/nexora-private", request.full_url)
        self.assertEqual(request.get_header("Apikey"), "sb_secret_test-secret")

    @patch("app.storage.urlopen")
    def test_upload_uses_private_bucket_and_server_secret(self, mocked):
        mocked.return_value = FakeResponse()
        result = storage.upload_object(self.project_id, self.filename, b"image-data", "image/jpeg")
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "POST")
        self.assertIn("/storage/v1/object/nexora-private/", request.full_url)
        self.assertEqual(request.get_header("Apikey"), "sb_secret_test-secret")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertEqual(result, f"{self.project_id}/{self.filename}")

    @patch("app.storage.urlopen")
    def test_download_uses_authenticated_private_endpoint(self, mocked):
        mocked.return_value = FakeResponse(b"image-data")
        result = storage.download_object(self.project_id, self.filename)
        request = mocked.call_args.args[0]
        self.assertIn("/storage/v1/object/authenticated/nexora-private/", request.full_url)
        self.assertEqual(result, b"image-data")

    def test_upload_rejects_objects_over_free_bucket_limit(self):
        with self.assertRaises(storage.StorageError):
            storage.upload_object(self.project_id, self.filename, b"x" * (storage.MAX_OBJECT_SIZE + 1), "image/jpeg")

    def test_upload_rejects_unsafe_filename(self):
        with self.assertRaises(storage.StorageError):
            storage.upload_object(self.project_id, "../secret.jpg", b"data", "image/jpeg")

    @patch("app.storage.urlopen")
    def test_delete_object_uses_private_storage_remove_api(self, mocked):
        mocked.return_value = FakeResponse()
        self.assertTrue(storage.delete_object(self.project_id, self.filename))
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "DELETE")
        self.assertIn("/storage/v1/object/nexora-private", request.full_url)
        self.assertEqual(request.get_header("Apikey"), "sb_secret_test-secret")
        self.assertEqual(json.loads(request.data.decode()), {"prefixes": [f"{self.project_id}/{self.filename}"]})

    @patch("app.storage.download_object", return_value=b"cloud-image")
    def test_materialize_downloads_only_missing_project_assets(self, mocked):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            project = {
                "id": self.project_id,
                "scenes": [{"image": f"/projects/{self.project_id}/assets/{self.filename}"}],
                "audio": {},
            }
            count = storage.materialize_project_assets(project, Path(temp))
            self.assertEqual(count, 1)
            self.assertEqual((Path(temp) / self.project_id / self.filename).read_bytes(), b"cloud-image")
            self.assertEqual(storage.materialize_project_assets(project, Path(temp)), 0)
            self.assertEqual(mocked.call_count, 1)


if __name__ == "__main__":
    unittest.main()
