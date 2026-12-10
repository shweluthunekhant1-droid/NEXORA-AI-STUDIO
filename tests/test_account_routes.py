import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from fastapi import HTTPException
from fastapi.responses import Response

from app.main import app, SessionRequest, create_auth_session


class SupabaseAccountRouteTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "NEXORA_AUTH_MODE": "supabase",
            "NEXORA_STORAGE_BACKEND": "supabase",
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
            "SUPABASE_SECRET_KEY": "sb_secret_test",
            "NEXORA_COOKIE_SECURE": "false",
        })
        self.env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.env.stop()

    @patch("app.main.identity.sign_in")
    def test_login_sets_httponly_access_and_refresh_cookies(self, sign_in):
        sign_in.return_value = {
            "user_id": "user-123",
            "session": {
                "access_token": "access-token",
                "refresh_token": "refresh-token",
                "expires_in": 3600,
            },
        }
        response = self.client.post("/auth/login", json={
            "email": "user@example.com", "password": "a-long-password-123"
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["user_id"], "user-123")
        cookies = response.headers.get_list("set-cookie")
        self.assertTrue(any("nexora_access=" in item and "httponly" in item.lower() for item in cookies))
        self.assertTrue(any("nexora_refresh=" in item and "httponly" in item.lower() for item in cookies))
        self.assertTrue(all("samesite=strict" in item.lower() for item in cookies))

    @patch("app.main.identity.validate_access_token", return_value="user-123")
    def test_me_endpoint_uses_validated_cookie_identity(self, validate):
        self.client.cookies.set("nexora_access", "access-token")
        response = self.client.get("/auth/me")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"user_id": "user-123"})

    @patch("app.main.identity.validate_access_token", return_value="user-123")
    @patch("app.main.read_project", side_effect=HTTPException(status_code=404, detail="Project not found"))
    def test_render_download_checks_project_ownership(self, read_project, validate):
        import uuid
        self.client.cookies.set("nexora_access", "access-token")
        response = self.client.get(f"/renders/{uuid.uuid4()}?variant=video-only")
        self.assertEqual(response.status_code, 404)
        read_project.assert_called_once()

    @patch("app.main.identity.validate_access_token", return_value="user-123")
    @patch("app.main.read_project", side_effect=HTTPException(status_code=404, detail="Project not found"))
    def test_audio_export_download_checks_project_ownership(self, read_project, validate):
        import uuid
        self.client.cookies.set("nexora_access", "access-token")
        response = self.client.get(f"/audio-renders/{uuid.uuid4()}")
        self.assertEqual(response.status_code, 404)
        read_project.assert_called_once()

    def test_account_mode_rejects_legacy_shared_token_login(self):
        response = Response()
        with self.assertRaises(HTTPException) as caught:
            create_auth_session(SessionRequest(token="x" * 48), response)
        self.assertEqual(caught.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
