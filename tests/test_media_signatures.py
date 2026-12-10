import unittest

from app.media import AUDIO_TYPES, VIDEO_TYPES, detect_audio_extension, detect_video_extension


class MediaSignatureTests(unittest.TestCase):
    def test_detects_supported_audio_signatures(self):
        samples = {
            "mp3": b"ID3" + b"\x00" * 16,
            "wav": b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 8,
            "ogg": b"OggS" + b"\x00" * 12,
            "flac": b"fLaC" + b"\x00" * 12,
            "m4a": b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 8,
            "aac": b"\xff\xf1" + b"\x00" * 12,
        }
        for expected, sample in samples.items():
            with self.subTest(expected=expected):
                self.assertEqual(detect_audio_extension(sample), expected)
                self.assertIn(expected, AUDIO_TYPES)

    def test_detects_supported_video_container_signatures(self):
        samples = {
            "mp4": b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8,
            "mov": b"\x00\x00\x00\x18ftypqt  " + b"\x00" * 8,
            "webm": b"\x1a\x45\xdf\xa3" + b"\x00" * 8 + b"webm",
            "mkv": b"\x1a\x45\xdf\xa3" + b"\x00" * 12,
        }
        for expected, sample in samples.items():
            with self.subTest(expected=expected):
                self.assertEqual(detect_video_extension(sample), expected)
                self.assertIn(expected, VIDEO_TYPES)

    def test_rejects_unknown_or_empty_content(self):
        self.assertIsNone(detect_audio_extension(b""))
        self.assertIsNone(detect_audio_extension(b"not an audio file"))
        self.assertIsNone(detect_video_extension(b""))
        self.assertIsNone(detect_video_extension(b"not a video file"))
        self.assertIsNone(
            detect_video_extension(b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 8)
        )


if __name__ == "__main__":
    unittest.main()
