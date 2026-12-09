import unittest

from pydantic import ValidationError

from app.main import OutputSettingsRequest, RenderRequest


class OutputChoiceTests(unittest.TestCase):
    def test_accepts_any_language_tags_and_independent_export_choices(self):
        settings = OutputSettingsRequest(
            subtitle_language="my-MM",
            voiceover_language="ja",
            video_style="cinematic",
            include_audio=False,
        )
        self.assertEqual(settings.subtitle_language, "my-MM")
        self.assertEqual(settings.voiceover_language, "ja")
        self.assertFalse(settings.include_audio)

    def test_supports_video_style_presets(self):
        for style in ("cinematic", "documentary", "clean", "trailer", "anime", "noir"):
            with self.subTest(style=style):
                self.assertEqual(RenderRequest(video_style=style).video_style, style)

    def test_rejects_unknown_video_style(self):
        with self.assertRaises(ValidationError):
            RenderRequest(video_style="unlisted-style")


if __name__ == "__main__":
    unittest.main()
