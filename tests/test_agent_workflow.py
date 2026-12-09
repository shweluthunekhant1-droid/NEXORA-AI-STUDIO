import unittest

from app.agents.core import run_agent_workflow


class AgentWorkflowTests(unittest.TestCase):
    def test_valid_project_marks_local_render_ready(self):
        project = {
            "scenes": [
                {"scene": 1, "duration_seconds": 5, "visual": "A sunrise over a city"},
                {"scene": 2, "duration_seconds": 8, "visual": "A person walks through the market"},
            ]
        }
        result = run_agent_workflow(project, ffmpeg_available=True)
        self.assertTrue(result["quality_check"]["render_ready"])
        self.assertEqual(result["quality_check"]["valid_scene_count"], 2)
        self.assertEqual(result["pipeline"]["director"]["status"], "completed")
        self.assertEqual(result["pipeline"]["visual"]["status"], "provider_required")
        self.assertEqual(result["quality_check"]["warnings"], [])

    def test_missing_scenes_blocks_render(self):
        result = run_agent_workflow({"scenes": []}, ffmpeg_available=True)
        self.assertFalse(result["quality_check"]["render_ready"])
        self.assertEqual(result["pipeline"]["director"]["status"], "blocked")
        self.assertTrue(result["quality_check"]["warnings"])

    def test_invalid_duration_and_empty_visual_are_reported(self):
        project = {
            "scenes": [
                {"scene": 1, "duration_seconds": 99, "visual": " "},
            ]
        }
        result = run_agent_workflow(project, ffmpeg_available=True)
        self.assertFalse(result["quality_check"]["render_ready"])
        self.assertEqual(result["quality_check"]["valid_scene_count"], 0)
        self.assertEqual(len(result["quality_check"]["warnings"]), 2)

    def test_missing_ffmpeg_blocks_render(self):
        project = {"scenes": [{"scene": 1, "duration_seconds": 5, "visual": "A clear scene"}]}
        result = run_agent_workflow(project, ffmpeg_available=False)
        self.assertFalse(result["quality_check"]["render_ready"])
        self.assertIn("FFmpeg is not available on this server.", result["quality_check"]["warnings"])


if __name__ == "__main__":
    unittest.main()
