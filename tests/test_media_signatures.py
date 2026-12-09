import unittest

from app.media import AUDIO_TYPES, detect_audio_extension


class AudioSignatureTests(unittest.TestCase):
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

    def test_rejects_unknown_or_empty_content(self):
        self.assertIsNone(detect_audio_extension(b""))
        self.assertIsNone(detect_audio_extension(b"not an audio file"))


if __name__ == "__main__":
    unittest.main()
