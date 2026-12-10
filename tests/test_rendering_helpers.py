import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.rendering import (
    _resolve_font, _subtitle_drawtext_filter, _track_volume, output_dimensions,
)


class RenderingHelperTests(unittest.TestCase):
    def test_platform_formats_have_expected_dimensions(self):
        self.assertEqual(output_dimensions("tiktok_reels"), (720, 1280))
        self.assertEqual(output_dimensions("youtube_shorts"), (720, 1280))
        self.assertEqual(output_dimensions("youtube_standard"), (1280, 720))
        self.assertEqual(output_dimensions("facebook_reels"), (720, 1280))
        self.assertEqual(output_dimensions("facebook_feed_square"), (720, 720))
        self.assertEqual(output_dimensions("facebook_feed_portrait"), (864, 1080))

    def test_unknown_platform_format_is_rejected(self):
        with self.assertRaises(ValueError):
            output_dimensions("unknown")

    def test_subtitle_overlay_uses_textfile_and_bottom_safe_area(self):
        result = _subtitle_drawtext_filter(
            "/fonts/myanmar.ttf", "/tmp/subtitle_01.txt"
        )
        self.assertIn("textfile=/tmp/subtitle_01.txt", result)
        self.assertIn("expansion=none", result)
        self.assertIn("y=h-text_h-64", result)
        self.assertIn("box=1", result)

    def test_music_is_not_attenuated_when_it_is_the_only_track(self):
        self.assertEqual(_track_volume("music", has_voiceover=False), "1.0")

    def test_music_is_ducked_when_voiceover_is_present(self):
        self.assertEqual(_track_volume("music", has_voiceover=True), "0.18")

    def test_voiceover_keeps_normal_level(self):
        self.assertEqual(_track_volume("voiceover", has_voiceover=True), "1.0")

    @patch("app.rendering.Path.is_file", return_value=True)
    @patch("app.rendering.subprocess.run")
    def test_font_lookup_uses_requested_language_script(self, run, _is_file):
        run.return_value = SimpleNamespace(
            stdout="/usr/share/fonts/myanmar.ttf",
            returncode=0,
        )
        self.assertEqual(_resolve_font("my-MM"), "/usr/share/fonts/myanmar.ttf")
        self.assertEqual(run.call_args.args[0], [
            "fc-match", "-f", "%{file}", ":lang=my"
        ])

    @patch("app.rendering.Path.is_file", return_value=True)
    @patch("app.rendering.subprocess.run")
    def test_font_lookup_falls_back_to_dejavu(self, run, _is_file):
        run.side_effect = [
            SimpleNamespace(stdout="", returncode=1),
            SimpleNamespace(stdout="/usr/share/fonts/DejaVuSans.ttf", returncode=0),
        ]
        self.assertEqual(_resolve_font("my"), "/usr/share/fonts/DejaVuSans.ttf")
        self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
