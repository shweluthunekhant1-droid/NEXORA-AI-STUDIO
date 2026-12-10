import json
import os
import unittest
from unittest.mock import patch

from app import identity


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.payload


class IdentityAdapterTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
        }, clear=True)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    @patch("app.identity.urlopen")
    def test_sign_in_returns_user_and_session(self, mocked):
        mocked.return_value = FakeResponse({
            "access_token": "access", "refresh_token": "refresh",
            "expires_in": 3600, "user": {"id": "user-123"}
        })
        result = identity.sign_in("user@example.com", "long-password")
        self.assertEqual(result["user_id"], "user-123")
        self.assertEqual(result["session"]["refresh_token"], "refresh")
        request = mocked.call_args.args[0]
        self.assertIn("/auth/v1/token?grant_type=password", request.full_url)
        self.assertEqual(request.get_header("Apikey"), "sb_publishable_test")

    @patch("app.identity.urlopen")
    def test_signup_without_session_requires_email_verification(self, mocked):
        mocked.return_value = FakeResponse({"user": {"id": "user-123"}})
        result = identity.sign_up("user@example.com", "long-password-123")
        self.assertIsNone(result["session"])
        self.assertEqual(result["user_id"], "user-123")

    @patch("app.identity.urlopen")
    def test_access_token_validation_returns_only_user_id(self, mocked):
        mocked.return_value = FakeResponse({"id": "user-123", "email": "user@example.com"})
        self.assertEqual(identity.validate_access_token("access"), "user-123")
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Bearer access")

    def test_password_policy_rejects_short_password_before_network(self):
        with self.assertRaises(identity.IdentityError):
            identity.sign_up("user@example.com", "short")

    def test_missing_supabase_public_key_fails_closed(self):
        with patch.dict(os.environ, {"SUPABASE_PUBLISHABLE_KEY": "", "SUPABASE_ANON_KEY": ""}):
            with self.assertRaises(identity.IdentityError):
                identity.sign_in("user@example.com", "password")

    @patch("app.identity.urlopen")
    def test_password_update_validates_recovery_token_then_updates(self, mocked):
        mocked.side_effect = [
            FakeResponse({"id": "user-123"}),
            FakeResponse({"id": "user-123"})
        ]
        result = identity.update_password("recovery-access-token", "a-new-long-password")
        self.assertEqual(result["user_id"], "user-123")
        self.assertEqual(mocked.call_count, 2)
        request = mocked.call_args.args[0]
        self.assertEqual(request.get_method(), "PUT")
        self.assertIn("/auth/v1/user", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "Bearer recovery-access-token")

    @patch("app.identity.refresh_session")
    @patch("app.identity.validate_access_token", return_value="user-123")
    @patch("app.identity.update_password")
    def test_password_recovery_requires_matching_rotated_session(self, update, validate, refresh):
        refresh.return_value = {
            "user_id": "user-123",
            "session": {"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 3600}
        }
        result = identity.complete_password_recovery("old-access", "old-refresh", "new-password-long")
        self.assertEqual(result["user_id"], "user-123")
        update.assert_called_once_with("new-access", "new-password-long")

    @patch("app.identity.urlopen")
    def test_password_recovery_uses_canonical_studio_redirect_by_default(self, mocked):
        from urllib.parse import parse_qs, urlparse
        mocked.return_value = FakeResponse({})
        identity.request_password_reset("user@example.com")
        request = mocked.call_args.args[0]
        redirect = parse_qs(urlparse(request.full_url).query)["redirect_to"][0]
        self.assertEqual(redirect, "https://nexora-ai-studio.onrender.com/studio")

    def test_request_context_is_scoped(self):
        token = identity.set_current_user("user-123")
        try:
            self.assertEqual(identity.current_user_id(), "user-123")
        finally:
            identity.reset_current_user(token)
        self.assertIsNone(identity.current_user_id())


if __name__ == "__main__":
    unittest.main()
