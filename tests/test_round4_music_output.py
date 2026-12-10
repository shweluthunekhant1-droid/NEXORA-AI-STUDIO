import asyncio
import json
import os
import unittest
from unittest.mock import patch

from app.providers.open_source_adapters import OpenSourceAdapterError
from app.providers.round3_media_adapters import get_ace_music_audio


class FakeResponse:
    def __init__(self, payload=None, content=b""):
        self.payload = payload
        self.content = content

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeAsyncClient:
    file_reference = "/v1/audio?path=%2Ftmp%2Fapi_audio%2Fsample.mp3"

    def __init__(self, *args, **kwargs):
        self.requested_audio = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, json=None):
        return FakeResponse({
            "data": [{
                "task_id": "task_123",
                "status": 1,
                "result": json_module.dumps([{"file": self.file_reference}]),
            }]
        })

    async def get(self, url, params=None):
        self.requested_audio = (url, params)
        return FakeResponse(content=b"ID3" + b"\x00" * 32)


json_module = json


class Round4MusicOutputTests(unittest.TestCase):
    def test_rejects_invalid_task_id_before_network(self):
        with patch.dict(os.environ, {"NEXORA_MUSIC_BASE_URL": "https://music.example"}, clear=True):
            with self.assertRaises(OpenSourceAdapterError):
                asyncio.run(get_ace_music_audio("../private"))

    def test_downloads_only_relative_ace_audio_endpoint(self):
        FakeAsyncClient.file_reference = "/v1/audio?path=%2Ftmp%2Fapi_audio%2Fsample.mp3"
        with patch.dict(os.environ, {"NEXORA_MUSIC_BASE_URL": "https://music.example"}, clear=True):
            with patch("app.providers.round3_media_adapters.httpx.AsyncClient", FakeAsyncClient):
                result = asyncio.run(get_ace_music_audio("task_123"))
        self.assertIsNotNone(result)
        extension, data = result
        self.assertEqual(extension, "mp3")
        self.assertTrue(data.startswith(b"ID3"))

    def test_rejects_absolute_worker_audio_url(self):
        FakeAsyncClient.file_reference = "https://attacker.example/steal"
        with patch.dict(os.environ, {"NEXORA_MUSIC_BASE_URL": "https://music.example"}, clear=True):
            with patch("app.providers.round3_media_adapters.httpx.AsyncClient", FakeAsyncClient):
                with self.assertRaises(OpenSourceAdapterError):
                    asyncio.run(get_ace_music_audio("task_123"))


if __name__ == "__main__":
    unittest.main()
