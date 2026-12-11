import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.main import _require_open_source_provider_auth


class OpenSourceProviderAuthTests(unittest.TestCase):
    def test_worker_routes_are_blocked_when_server_auth_is_disabled(self):
        with patch("app.main.auth_required", return_value=False):
            with self.assertRaises(HTTPException) as caught:
                _require_open_source_provider_auth()
        self.assertEqual(caught.exception.status_code, 403)

    def test_worker_routes_allow_configured_authenticated_sessions(self):
        with patch("app.main.auth_required", return_value=True):
            self.assertIsNone(_require_open_source_provider_auth())


if __name__ == "__main__":
    unittest.main()
