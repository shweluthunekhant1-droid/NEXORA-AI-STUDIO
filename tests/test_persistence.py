import json
import os
import unittest
from unittest.mock import patch

from app import persistence


class FakeResponse:
    def __init__(self, body=b""):
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.body


class SupabasePersistenceTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "NEXORA_STORAGE_BACKEND": "supabase",
            "SUPABASE_URL": "https://example.supabase.co",
            "SUPABASE_SECRET_KEY": "sb_secret_test-secret",
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()

    @patch("app.persistence.urlopen")
    def test_health_check_reads_database_without_mutation(self, mocked):
        mocked.return_value = FakeResponse(b"[]")
        self.assertTrue(persistence.health_check())
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "GET")
        self.assertIn("select=id", request.full_url)
        self.assertEqual(request.get_header("Apikey"), "sb_secret_test-secret")

    @patch("app.persistence.urlopen")
    def test_upsert_uses_server_secret_and_conflict_resolution(self, mocked):
        mocked.return_value = FakeResponse()
        persistence.save_project({"id": "project-1", "title": "Test", "idea": "Idea"})
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "POST")
        self.assertIn("on_conflict=id", request.full_url)
        self.assertEqual(request.get_header("Apikey"), "sb_secret_test-secret")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertEqual(json.loads(request.data.decode())["project_data"]["title"], "Test")

    @patch("app.persistence.urlopen")
    def test_account_mode_filters_project_reads_by_owner(self, mocked):
        import uuid
        from app import identity
        owner_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        token = identity.set_current_user(owner_id)
        mocked.return_value = FakeResponse(json.dumps([
            {"project_data": {"id": project_id, "owner_id": owner_id, "title": "Owned"}}
        ]).encode())
        try:
            with patch.dict(os.environ, {"NEXORA_AUTH_MODE": "supabase"}):
                result = persistence.get_project(project_id)
        finally:
            identity.reset_current_user(token)
        self.assertEqual(result["owner_id"], owner_id)
        request = mocked.call_args.args[0]
        self.assertIn("owner_id=eq.", request.full_url)

    def test_account_mode_fails_closed_without_request_owner(self):
        with patch.dict(os.environ, {"NEXORA_AUTH_MODE": "supabase"}):
            with self.assertRaises(persistence.PersistenceError):
                persistence.list_projects()

    @patch("app.persistence.urlopen")
    def test_account_mode_does_not_take_over_another_users_conflicting_project_id(self, mocked):
        import uuid
        from app import identity
        owner_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        token = identity.set_current_user(owner_id)
        mocked.side_effect = [
            FakeResponse(b"[]"),  # No project visible to this owner.
            FakeResponse(b""),    # INSERT ignored because the global ID already exists.
            FakeResponse(b"[]"),  # Still not visible to this owner.
        ]
        try:
            with patch.dict(os.environ, {"NEXORA_AUTH_MODE": "supabase"}):
                with self.assertRaisesRegex(persistence.PersistenceError, "already owned"):
                    persistence.save_project({"id": project_id, "title": "Attempted takeover"})
        finally:
            identity.reset_current_user(token)
        insert_request = mocked.call_args_list[1].args[0]
        self.assertEqual(insert_request.method, "POST")
        self.assertIn("resolution=ignore-duplicates", insert_request.get_header("Prefer"))
        self.assertIn(f"owner_id=eq.{owner_id}", mocked.call_args_list[0].args[0].full_url)

    @patch("app.persistence.urlopen")
    def test_account_mode_updates_only_a_row_owned_by_current_user(self, mocked):
        import uuid
        from app import identity
        owner_id = str(uuid.uuid4())
        project_id = str(uuid.uuid4())
        token = identity.set_current_user(owner_id)
        owned = json.dumps([{"project_data": {"id": project_id, "owner_id": owner_id}}]).encode()
        mocked.side_effect = [FakeResponse(owned), FakeResponse(b""), FakeResponse(owned)]
        try:
            with patch.dict(os.environ, {"NEXORA_AUTH_MODE": "supabase"}):
                persistence.save_project({"id": project_id, "title": "Updated"})
        finally:
            identity.reset_current_user(token)
        update_request = mocked.call_args_list[1].args[0]
        self.assertEqual(update_request.method, "PATCH")
        self.assertIn(f"id=eq.{project_id}", update_request.full_url)
        self.assertIn(f"owner_id=eq.{owner_id}", update_request.full_url)

    @patch("app.persistence.urlopen")
    def test_get_project_returns_json_project(self, mocked):
        mocked.return_value = FakeResponse(json.dumps([
            {"project_data": {"id": "project-1", "title": "Cloud"}}
        ]).encode())
        self.assertEqual(persistence.get_project("project-1")["title"], "Cloud")

    @patch("app.persistence.urlopen")
    def test_missing_project_returns_none(self, mocked):
        mocked.return_value = FakeResponse(b"[]")
        self.assertIsNone(persistence.get_project("missing"))

    def test_missing_secret_fails_closed(self):
        with patch.dict(os.environ, {"SUPABASE_SECRET_KEY": ""}):
            with self.assertRaises(persistence.PersistenceError):
                persistence.get_project("project-1")

    @patch("app.persistence.urlopen")
    def test_delete_project_uses_uuid_filter_and_delete_method(self, mocked):
        mocked.return_value = FakeResponse()
        import uuid
        project_id = str(uuid.uuid4())
        self.assertTrue(persistence.delete_project(project_id))
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "DELETE")
        self.assertIn(f"id=eq.{project_id}", request.full_url)

    def test_invalid_backend_is_rejected(self):
        with patch.dict(os.environ, {"NEXORA_STORAGE_BACKEND": "other"}):
            with self.assertRaises(persistence.PersistenceError):
                persistence.backend_name()


if __name__ == "__main__":
    unittest.main()
