"""Encrypted Supabase project/media backup tests; all network calls are mocked."""
import uuid
import unittest
from unittest.mock import patch

from app import cloud_backup


class CloudBackupTests(unittest.TestCase):
    def setUp(self):
        self.project_id = str(uuid.uuid4())
        self.filename = "a" * 32 + ".png"
        self.media = b"fake-png-bytes-for-backup"
        self.project = {
            "id": self.project_id,
            "title": "Backup test",
            "scenes": [{"scene": 1, "image": f"/projects/{self.project_id}/assets/{self.filename}"}],
            "audio": {},
        }

    def _create(self):
        with (
            patch.object(cloud_backup.persistence, "list_projects", return_value=[self.project]),
            patch.object(cloud_backup.storage, "download_object", return_value=self.media),
        ):
            return cloud_backup.create_cloud_backup("correct horse battery staple")

    def test_encrypted_cloud_backup_round_trip_restores_projects_and_media(self):
        encrypted = self._create()
        self.assertTrue(encrypted.startswith(cloud_backup.MAGIC))
        saved, uploaded = [], []
        with (
            patch.object(cloud_backup.persistence, "get_project", return_value=None),
            patch.object(cloud_backup.persistence, "save_project", side_effect=lambda p: saved.append(p)),
            patch.object(cloud_backup.storage, "upload_object", side_effect=lambda *args: uploaded.append(args)),
        ):
            result = cloud_backup.restore_cloud_backup(encrypted, "correct horse battery staple")
        self.assertEqual(result, {"status": "restored", "projects": 1, "media_files": 1})
        self.assertEqual(saved[0]["id"], self.project_id)
        self.assertEqual(uploaded[0][0:3], (self.project_id, self.filename, self.media))

    def test_wrong_passphrase_is_rejected(self):
        encrypted = self._create()
        with self.assertRaises(cloud_backup.CloudBackupError):
            cloud_backup.restore_cloud_backup(encrypted, "incorrect passphrase")

    def test_restore_refuses_to_overwrite_existing_project(self):
        encrypted = self._create()
        with patch.object(cloud_backup.persistence, "get_project", return_value={"id": self.project_id}):
            with self.assertRaisesRegex(cloud_backup.CloudBackupError, "already contains"):
                cloud_backup.restore_cloud_backup(encrypted, "correct horse battery staple")

    def test_short_passphrase_is_rejected(self):
        with self.assertRaises(cloud_backup.CloudBackupError):
            cloud_backup.encrypt_archive(b"data", "short")


if __name__ == "__main__":
    unittest.main()
