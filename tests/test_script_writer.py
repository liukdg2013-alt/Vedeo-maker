"""tests/test_script_writer.py — script_writer unit tests (all mocked)."""
import json
import unittest
import urllib.error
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


class TestCallClaude(unittest.TestCase):
    @mock.patch("tools.script_writer.urllib.request.urlopen")
    @mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
    def test_call_claude_returns_text(self, mock_urlopen):
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "content": [{"type": "text", "text": "LLM RESPONSE"}]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = script_writer._call_claude("PROMPT", "claude-haiku-4-5-20251001")
        self.assertEqual(result, "LLM RESPONSE")
        # 验证 header 含 x-api-key (urllib.Request 把 header name capitalize 了)
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.headers["X-api-key"], "test-key")

    @mock.patch.dict("os.environ", {}, clear=True)
    def test_call_claude_missing_api_key_raises(self):
        with self.assertRaises(RuntimeError) as ctx:
            script_writer._call_claude("PROMPT", "claude-haiku-4-5-20251001")
        self.assertIn("ANTHROPIC_API_KEY", str(ctx.exception))

    @mock.patch("tools.script_writer.urllib.request.urlopen")
    @mock.patch.object(script_writer.time, "sleep")  # skip wait
    @mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
    def test_call_claude_retries_on_429(self, mock_sleep, mock_urlopen):
        # 第 1 次 429, 第 2 次 200
        err = urllib.error.HTTPError(
            "https://api.anthropic.com/v1/messages", 429, "Too Many Requests",
            {}, b"",
        )
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "content": [{"type": "text", "text": "OK"}]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.side_effect = [err, mock_resp]

        result = script_writer._call_claude("PROMPT", "claude-haiku-4-5-20251001")
        self.assertEqual(result, "OK")
        self.assertEqual(mock_urlopen.call_count, 2)


if __name__ == "__main__":
    unittest.main()
