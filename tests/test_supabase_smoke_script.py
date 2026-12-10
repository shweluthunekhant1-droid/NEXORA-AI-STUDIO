import os
import unittest
from unittest.mock import patch

from scripts.supabase_smoke import main


class SupabaseSmokeScriptTests(unittest.TestCase):
    @patch.dict(os.environ, {"NEXORA_STORAGE_BACKEND": "filesystem"})
    def test_live_smoke_test_refuses_to_run_in_filesystem_mode(self):
        with self.assertRaises(SystemExit):
            main()


if __name__ == "__main__":
    unittest.main()
