import unittest

from app.agents.script import build_script, to_srt


class ScriptDraftTests(unittest.TestCase):
    def test_builds_scene_narration_and_timed_subtitles(self):
        project = {
            "title": "Demo",
            "language": "en",
            "scenes": [
                {"scene": 1, "purpose": "Opening", "visual": "A quiet sunrise", "duration_seconds": 5},
                {"scene": 2, "purpose": "Journey", "visual": "A train crosses the valley", "duration_seconds": 8},
            ],
        }
        result = build_script(project)
        self.assertEqual(result["status"], "draft")
        self.assertTrue(result["requires_human_review"])
        self.assertEqual(result["total_duration_seconds"], 13)
        self.assertEqual(result["narration"][1]["start_seconds"], 5)
        self.assertEqual(result["subtitles"][1]["end_seconds"], 13)
        self.assertEqual(result["generation_mode"], "scene_metadata_formatting")

    def test_preserves_user_language_text_without_claiming_translation(self):
        project = {
            "title": "မြန်မာ",
            "language": "my",
            "scenes": [
                {"scene": 1, "purpose": "အစ", "visual": "နေထွက်ချိန်", "duration_seconds": 4},
            ],
        }
        result = build_script(project)
        self.assertIn("နေထွက်ချိန်", result["subtitles"][0]["text"])
        self.assertIn("No automatic translation", result["notice"])

    def test_uses_separate_user_authored_subtitle_and_voiceover_text(self):
        project = {
            "language": "en",
            "scenes": [{
                "scene": 1,
                "purpose": "Opening",
                "visual": "A sunrise",
                "subtitle_text": "မင်္ဂလာနံနက်ခင်းပါ",
                "narration_text": "Good morning, everyone.",
                "duration_seconds": 6,
            }],
        }
        result = build_script(project)
        self.assertEqual(result["subtitles"][0]["text"], "မင်္ဂလာနံနက်ခင်းပါ")
        self.assertEqual(result["narration"][0]["text"], "Good morning, everyone.")
        self.assertEqual(result["subtitles"][0]["source"], "user_authored")
        self.assertEqual(result["narration"][0]["source"], "user_authored")

    def test_rejects_invalid_scene(self):
        with self.assertRaises(ValueError):
            build_script({
                "scenes": [{"scene": 1, "purpose": "Opening", "visual": "", "duration_seconds": 5}]
            })

    def test_srt_has_correct_sequence_and_timecodes(self):
        script = {
            "subtitles": [
                {"start_seconds": 0, "end_seconds": 5, "text": "First line"},
                {"start_seconds": 5, "end_seconds": 13, "text": "Second line"},
            ]
        }
        result = to_srt(script)
        self.assertIn("1\n00:00:00,000 --> 00:00:05,000\nFirst line", result)
        self.assertIn("2\n00:00:05,000 --> 00:00:13,000\nSecond line", result)


if __name__ == "__main__":
    unittest.main()
