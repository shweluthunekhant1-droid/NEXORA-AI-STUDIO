import tempfile
import unittest
from pathlib import Path

from scripts.backup_restore import create_backup, restore_backup, verify_backup


class BackupRestoreTests(unittest.TestCase):
    def test_backup_verify_and_restore_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "data"
            (source / "projects").mkdir(parents=True)
            (source / "assets" / "demo").mkdir(parents=True)
            (source / "projects" / "one.json").write_text('{"title":"demo"}', encoding="utf-8")
            (source / "assets" / "demo" / "clip.bin").write_bytes(b"media-bytes")
            archive = root / "backup" / "nexora.tar.gz"
            destination = root / "restored"
            result = create_backup(source, archive)
            self.assertEqual(result["file_count"], 2)
            self.assertEqual(verify_backup(archive)["status"], "verified")
            restored = restore_backup(archive, destination)
            self.assertEqual(restored["status"], "restored")
            self.assertEqual(
                (destination / "projects" / "one.json").read_text(encoding="utf-8"),
                '{"title":"demo"}',
            )
            self.assertEqual(
                (destination / "assets" / "demo" / "clip.bin").read_bytes(),
                b"media-bytes",
            )

    def test_restore_refuses_nonempty_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "data"
            source.mkdir()
            (source / "one.txt").write_text("safe", encoding="utf-8")
            archive = root / "backup.tar.gz"
            create_backup(source, archive)
            destination = root / "existing"
            destination.mkdir()
            (destination / "keep.txt").write_text("keep", encoding="utf-8")
            with self.assertRaises(ValueError):
                restore_backup(archive, destination)
            self.assertEqual((destination / "keep.txt").read_text(), "keep")

    def test_verify_detects_corrupted_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "data"
            source.mkdir()
            (source / "one.txt").write_text("original", encoding="utf-8")
            archive = root / "backup.tar.gz"
            create_backup(source, archive)
            data = bytearray(archive.read_bytes())
            data[len(data) // 2] ^= 0x01
            archive.write_bytes(data)
            with self.assertRaises(Exception):
                verify_backup(archive)


if __name__ == "__main__":
    unittest.main()
