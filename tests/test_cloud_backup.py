"""Encrypted Supabase project/media backup tests; all network calls are mocked."""
import uuid
import unittest
from unittest.mock import patch

from app import cloud_backup


class CloudBackupTests(unittest.TestCase):
    def setUp(self):
        self.project_id = str(uuid.uuid4())
        self.filename = "a" * 32 + ".png"
        self.export_filename = "b" * 32 + ".mp4"
        self.media = b"fake-png-bytes-for-backup"
        self.export_media = b"fake-mp4-bytes-for-backup"
        self.project = {
            "id": self.project_id,
            "title": "Backup test",
            "scenes": [{"scene": 1, "image": f"/projects/{self.project_id}/assets/{self.filename}"}],
            "audio": {},
            "render_exports": {"video-only": f"/projects/{self.project_id}/export-assets/{self.export_filename}"},
        }

    def _create(self):
        with (
            patch.object(cloud_backup.persistence, "list_projects", return_value=[self.project]),
            patch.object(cloud_backup.storage, "download_object", side_effect=[self.media, self.export_media]),
        ):
            return cloud_backup.create_cloud_backup("correct horse battery staple")

    def test_project_asset_refs_include_generated_exports(self):
        refs = cloud_backup._project_asset_refs(self.project)
        self.assertIn((self.project_id, self.filename), refs)
        self.assertIn((self.project_id, self.export_filename), refs)
        self.assertEqual(len(refs), 2)

    def test_encrypted_cloud_backup_round_trip_restores_projects_and_media(self):
        encrypted = self._create()
        self.assertTrue(encrypted.startswith(cloud_backup.MAGIC))
        saved, uploaded = [], []
        with (
            patch.object(cloud_backup.persistence, "project_id_exists", return_value=False),
            patch.object(cloud_backup.persistence, "save_project", side_effect=lambda p: saved.append(p)),
            patch.object(cloud_backup.storage, "upload_object", side_effect=lambda *args: uploaded.append(args)),
        ):
            result = cloud_backup.restore_cloud_backup(encrypted, "correct horse battery staple")
        self.assertEqual(result, {"status": "restored", "projects": 1, "media_files": 2})
        self.assertEqual(saved[0]["id"], self.project_id)
        self.assertIn((self.project_id, self.filename, self.media), [item[0:3] for item in uploaded])
        self.assertIn((self.project_id, self.export_filename, self.export_media), [item[0:3] for item in uploaded])

    def test_wrong_passphrase_is_rejected(self):
        encrypted = self._create()
        with self.assertRaises(cloud_backup.CloudBackupError):
            cloud_backup.restore_cloud_backup(encrypted, "incorrect passphrase")

    def test_restore_refuses_to_overwrite_existing_project(self):
        encrypted = self._create()
        with patch.object(cloud_backup.persistence, "project_id_exists", return_value=True):
            with self.assertRaisesRegex(cloud_backup.CloudBackupError, "already contains"):
                cloud_backup.restore_cloud_backup(encrypted, "correct horse battery staple")

    def test_short_passphrase_is_rejected(self):
        with self.assertRaises(cloud_backup.CloudBackupError):
            cloud_backup.encrypt_archive(b"data", "short")


if __name__ == "__main__":
    unittest.main()
