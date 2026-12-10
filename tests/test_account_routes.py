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

    @patch("app.main.identity.sign_up", return_value={"user_id": "new-user", "session": None})
    def test_registration_is_public_before_sign_in(self, sign_up):
        response = self.client.post("/auth/register", json={
            "email": "new@example.com", "password": "a-long-password-123"
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), {"status": "verification_required"})
        sign_up.assert_called_once_with("new@example.com", "a-long-password-123")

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

    @patch("app.main.identity.complete_password_recovery", return_value={
        "user_id": "user-123",
        "session": {"access_token": "new-access-token", "refresh_token": "new-refresh-token", "expires_in": 3600}
    })
    def test_password_recovery_completion_sets_httponly_cookies(self, complete_password_recovery):
        response = self.client.post("/auth/password", json={
            "access_token": "a" * 32,
            "refresh_token": "r" * 32,
            "password": "a-new-password-long"
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "password_updated")
        complete_password_recovery.assert_called_once()
        cookies = response.headers.get_list("set-cookie")
        self.assertTrue(any("nexora_access=" in item and "httponly" in item.lower() for item in cookies))
        self.assertTrue(any("nexora_refresh=" in item and "httponly" in item.lower() for item in cookies))

    def test_cross_origin_state_change_is_rejected_in_account_mode(self):
        response = self.client.post(
            "/auth/recover",
            headers={"Origin": "https://attacker.example"},
            json={"email": "user@example.com"}
        )
        self.assertEqual(response.status_code, 403, response.text)
        self.assertIn("Cross-origin", response.text)

    @patch("app.main.identity.validate_access_token", return_value="ordinary-user")
    def test_admin_routes_reject_non_allowlisted_accounts(self, validate):
        self.client.cookies.set("nexora_access", "access-token")
        response = self.client.post("/admin/storage-smoke")
        self.assertEqual(response.status_code, 403, response.text)

    def test_account_mode_rejects_legacy_shared_token_login(self):
        response = Response()
        with self.assertRaises(HTTPException) as caught:
            create_auth_session(SessionRequest(token="x" * 48), response)
        self.assertEqual(caught.exception.status_code, 404)

    @patch("app.main.identity.validate_access_token", return_value="owner-user")
    @patch("app.main.read_project", side_effect=HTTPException(status_code=404, detail="Project not found"))
    def test_project_routes_all_require_an_owned_project(self, read_project, validate):
        import uuid
        project_id = str(uuid.uuid4())
        self.client.cookies.set("nexora_access", "access-token")
        cases = [
            ("GET", f"/projects/{project_id}", {}),
            ("PUT", f"/projects/{project_id}/scenes", {"json": {"scenes": []}}),
            ("POST", f"/projects/{project_id}/scenes/1/image", {"files": {"file": ("x.png", b"image")}}),
            ("POST", f"/projects/{project_id}/scenes/1/video", {"files": {"file": ("x.mp4", b"video")}}),
            ("GET", f"/projects/{project_id}/video-assets/" + "a" * 32 + ".mp4", {}),
            ("POST", f"/projects/{project_id}/audio/music", {"files": {"file": ("x.mp3", b"audio")}}),
            ("GET", f"/projects/{project_id}/audio-assets/" + "a" * 32 + ".mp3", {}),
            ("GET", f"/projects/{project_id}/assets/" + "a" * 32 + ".png", {}),
            ("PUT", f"/projects/{project_id}/output-settings", {"json": {}}),
            ("GET", f"/projects/{project_id}/output-settings", {}),
            ("POST", f"/projects/{project_id}/script/generate", {}),
            ("GET", f"/projects/{project_id}/script", {}),
            ("GET", f"/projects/{project_id}/subtitles.srt", {}),
            ("POST", f"/projects/{project_id}/agents/run", {}),
            ("GET", f"/projects/{project_id}/workflow", {}),
            ("POST", f"/projects/{project_id}/render", {}),
            ("POST", f"/projects/{project_id}/audio-export", {}),
            ("GET", f"/audio-renders/{project_id}", {}),
            ("GET", f"/renders/{project_id}", {}),
        ]
        with patch("app.main.fal_queue.paid_generation_enabled", return_value=True):
            cases.extend([
                ("POST", f"/projects/{project_id}/generation/image", {
                    "json": {"prompt": "test", "confirm_paid_generation": True}
                }),
                ("GET", f"/projects/{project_id}/generation/image/abcdefgh", {}),
            ])
            for method, url, kwargs in cases:
                with self.subTest(method=method, url=url):
                    read_project.reset_mock()
                    response = self.client.request(method, url, **kwargs)
                    self.assertEqual(response.status_code, 404, response.text)
                    read_project.assert_called_once()

    def test_account_mode_requires_a_session_for_all_non_auth_api_routes(self):
        for path in ("/agents", "/providers", "/system", "/projects", "/admin/storage-smoke"):
            with self.subTest(path=path):
                response = self.client.get(path) if path != "/admin/storage-smoke" else self.client.post(path)
                self.assertEqual(response.status_code, 401, response.text)

    @patch("app.main.identity.validate_access_token", return_value="owner-user")
    @patch("app.main.persistence.list_projects", return_value=[])
    def test_project_list_runs_inside_authenticated_owner_context(self, list_projects, validate):
        from app import identity
        self.client.cookies.set("nexora_access", "access-token")
        captured = []
        def inspect_owner():
            captured.append(identity.current_user_id())
            return []
        list_projects.side_effect = inspect_owner
        response = self.client.get("/projects")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(captured, ["owner-user"])


if __name__ == "__main__":
    unittest.main()
