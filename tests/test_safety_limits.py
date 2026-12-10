import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import main


class SafetyLimitTests(unittest.TestCase):
    def test_rate_limiter_blocks_requests_over_limit(self):
        key = "unit-test-rate-limit-unique"
        main.RATE_WINDOWS.pop(key, None)
        self.assertTrue(main._allow_request(key, 2, now=100.0))
        self.assertTrue(main._allow_request(key, 2, now=101.0))
        self.assertFalse(main._allow_request(key, 2, now=102.0))
        self.assertTrue(main._allow_request(key, 2, now=161.0))
        main.RATE_WINDOWS.pop(key, None)

    def test_rate_limit_buckets_separate_auth_upload_and_api(self):
        self.assertEqual(main._rate_limit_for_path("/auth/session"), (10, "auth"))
        self.assertEqual(main._rate_limit_for_path("/projects/id/scenes/1/video"), (8, "upload"))
        self.assertEqual(main._rate_limit_for_path("/projects"), (120, "api"))

    def test_project_quota_accepts_within_limit(self):
        project_id = "12345678-1234-5678-1234-567812345678"
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(main, "ASSETS", Path(temp)), patch.dict(
                "os.environ", {"NEXORA_PROJECT_STORAGE_LIMIT_BYTES": "10"}
            ):
                main.enforce_project_quota(project_id, 10)

    def test_project_quota_rejects_over_limit(self):
        project_id = "12345678-1234-5678-1234-567812345678"
        with tempfile.TemporaryDirectory() as temp:
            assets = Path(temp)
            folder = assets / project_id
            folder.mkdir()
            (folder / "existing.bin").write_bytes(b"123456")
            with patch.object(main, "ASSETS", assets), patch.dict(
                "os.environ", {"NEXORA_PROJECT_STORAGE_LIMIT_BYTES": "10"}
            ):
                with self.assertRaises(HTTPException) as caught:
                    main.enforce_project_quota(project_id, 5)
        self.assertEqual(caught.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()
