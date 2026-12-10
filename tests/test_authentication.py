import asyncio
import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException, Request
from fastapi.responses import Response

from fastapi.testclient import TestClient

from app.main import (
    app,
    SessionRequest,
    create_auth_session,
    enforce_api_auth,
)


def make_request(path="/projects", headers=None):
    raw_headers = [
        (key.lower().encode("latin-1"), value.encode("latin-1"))
        for key, value in (headers or {}).items()
    ]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": raw_headers,
        "server": ("testserver", 443),
        "client": ("127.0.0.1", 12345),
    }
    return Request(scope)


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.token = "nexora-test-token-" + ("x" * 40)
        self.env = {
            "NEXORA_REQUIRE_AUTH": "true",
            "NEXORA_API_TOKEN": self.token,
            "NEXORA_COOKIE_SECURE": "false",
        }

    def test_root_supports_head_for_host_health_probes(self):
        with patch.dict(os.environ, {"NEXORA_REQUIRE_AUTH": "true"}, clear=True):
            with TestClient(app) as client:
                response = client.head("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"")
    def test_health_route_remains_public(self):
        async def run():
            request = make_request("/health")
            response = await enforce_api_auth(request, lambda _: asyncio.sleep(0, result=Response("ok")))
            self.assertEqual(response.status_code, 200)
        with patch.dict(os.environ, self.env, clear=True):
            asyncio.run(run())

    def test_protected_route_rejects_missing_token(self):
        async def run():
            request = make_request("/projects")
            response = await enforce_api_auth(request, lambda _: asyncio.sleep(0, result=Response("ok")))
            self.assertEqual(response.status_code, 401)
        with patch.dict(os.environ, self.env, clear=True):
            asyncio.run(run())

    def test_protected_route_accepts_valid_bearer_token(self):
        async def run():
            request = make_request("/projects", {"authorization": "Bearer " + self.token})
            response = await enforce_api_auth(request, lambda _: asyncio.sleep(0, result=Response("ok")))
            self.assertEqual(response.status_code, 200)
        with patch.dict(os.environ, self.env, clear=True):
            asyncio.run(run())

    def test_protected_route_accepts_session_cookie(self):
        async def run():
            request = make_request("/projects", {"cookie": "nexora_session=" + self.token})
            response = await enforce_api_auth(request, lambda _: asyncio.sleep(0, result=Response("ok")))
            self.assertEqual(response.status_code, 200)
        with patch.dict(os.environ, self.env, clear=True):
            asyncio.run(run())

    def test_session_endpoint_sets_httponly_cookie(self):
        response = Response()
        with patch.dict(os.environ, self.env, clear=True):
            result = create_auth_session(SessionRequest(token=self.token), response)
        self.assertEqual(result["status"], "authenticated")
        cookie = response.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=strict", cookie)
        self.assertIn("max-age=43200", cookie)

    def test_session_endpoint_rejects_invalid_token(self):
        response = Response()
        with patch.dict(os.environ, self.env, clear=True):
            with self.assertRaises(HTTPException) as caught:
                create_auth_session(SessionRequest(token="z" * 48), response)
        self.assertEqual(caught.exception.status_code, 401)

    def test_auth_fails_closed_when_server_token_is_missing(self):
        async def run():
            request = make_request("/projects")
            response = await enforce_api_auth(request, lambda _: asyncio.sleep(0, result=Response("ok")))
            self.assertEqual(response.status_code, 503)
        with patch.dict(os.environ, {"NEXORA_REQUIRE_AUTH": "true"}, clear=True):
            asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
