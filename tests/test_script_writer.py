"""tests/test_script_writer.py — script_writer unit tests (all mocked)."""
import unittest
from unittest import mock

from tools import script_writer


class TestBuildPrompt(unittest.TestCase):
    @mock.patch.object(script_writer, "build_ai_video_episode_prompt")
    def test_build_prompt_calls_writer_with_args(self, mock_builder):
        mock_builder.return_value = "PROMPT_TEXT"
        result = script_writer._build_prompt(
            topic="霸总闪婚", genre="霸总",
            episodes=1, num_clips=6, clip_dur=10,
        )
        self.assertEqual(result, "PROMPT_TEXT")
        mock_builder.assert_called_once_with(
            topic="霸总闪婚", genre="霸总",
            num_episodes=1, num_clips=6, clip_dur=10,
        )

    @mock.patch.object(script_writer, "build_ai_video_episode_prompt")
    def test_build_prompt_propagates_writer_error(self, mock_builder):
        mock_builder.side_effect = ImportError("writer.py not found")
        with self.assertRaises(ImportError):
            script_writer._build_prompt("x", "霸总", 1)


if __name__ == "__main__":
    unittest.main()
