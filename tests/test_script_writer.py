"""tests/test_script_writer.py — script_writer unit tests (all mocked)."""
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from tools import script_writer


class TestBuildPrompt(unittest.TestCase):
    @mock.patch.object(script_writer, "_read_genre_enhancement")
    def test_build_prompt_uses_genre_enhancement(self, mock_read):
        mock_read.return_value = "R4_GENRE_PROMPT_CONTENT"
        result = script_writer._build_prompt(
            topic="霸总闪婚", genre="霸总",
            episodes=1, num_clips=6, clip_dur=10,
        )
        # Inline template must include topic, genre enhancement, num clips info
        self.assertIn("霸总闪婚", result)
        self.assertIn("R4_GENRE_PROMPT_CONTENT", result)
        self.assertIn("霸总", result)
        self.assertIn("6 段", result)
        self.assertIn("60 秒", result)  # 6 clips × 10s
        # Genre file lookup uses genre name
        mock_read.assert_called_once_with("霸总")

    @mock.patch.object(script_writer, "_read_genre_enhancement")
    def test_build_prompt_handles_empty_genre(self, mock_read):
        mock_read.return_value = ""  # 题材增强文件缺失
        result = script_writer._build_prompt(
            topic="x", genre="霸总",
            episodes=1, num_clips=6, clip_dur=10,
        )
        # 题材增强缺失 → 用 fallback
        self.assertIn("题材增强文件缺失", result)
        self.assertIn("x", result)


class TestCallClaude(unittest.TestCase):
    """Legacy TestCallClaude — kept as renamed-equivalent coverage of _call_gemini."""

    @mock.patch("tools.script_writer.urllib.request.urlopen")
    @mock.patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"})
    def test_call_claude_returns_text(self, mock_urlopen):
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "candidates": [{
                "content": {"parts": [{"text": "LLM RESPONSE"}]}
            }]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = script_writer._call_gemini(
            "PROMPT", model="gemini-2.0-flash-exp", api_key="test-key"
        )
        self.assertEqual(result, "LLM RESPONSE")
        # Verify URL contains model + key=API_KEY
        url = mock_urlopen.call_args[0][0].full_url
        self.assertIn("gemini-2.0-flash-exp", url)
        self.assertIn("key=test-key", url)

    @mock.patch.object(script_writer, "_get_secret", return_value=None)
    @mock.patch.dict("os.environ", {}, clear=True)
    def test_call_claude_missing_api_key_raises(self, mock_secret):
        with self.assertRaises(RuntimeError) as ctx:
            script_writer._call_gemini(
                "PROMPT", model="gemini-2.0-flash-exp", api_key=""
            )
        self.assertIn("GOOGLE_API_KEY missing", str(ctx.exception))

    @mock.patch("tools.script_writer.urllib.request.urlopen")
    @mock.patch.object(script_writer.time, "sleep")  # skip wait
    @mock.patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"})
    def test_call_claude_retries_on_429(self, mock_sleep, mock_urlopen):
        # 第 1 次 429, 第 2 次 200
        err = urllib.error.HTTPError(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash-exp:generateContent",
            429, "Too Many Requests", {}, b"",
        )
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "candidates": [{
                "content": {"parts": [{"text": "OK"}]}
            }]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.side_effect = [err, mock_resp]

        result = script_writer._call_gemini(
            "PROMPT", model="gemini-2.0-flash-exp", api_key="test-key"
        )
        self.assertEqual(result, "OK")
        self.assertEqual(mock_urlopen.call_count, 2)


class TestParseAI(unittest.TestCase):
    SAMPLE_6_SCENES = """
# 《霸总闪婚》 第 1 集

[片段 1, 0-10s]
主体: 林晚晚 165cm 长黑发披肩 白色婚纱 淡妆
场景: 豪华宫殿大门前 黄昏 金色光线
动作: 站在门前 缓缓转身
风格: 电影感写实
镜头: 远景 推镜
文字叠加: 婚礼那天, 她被家族当成弃子
配音: "婚礼那天, 她被家族当成弃子嫁给陌生男人."
音效: 婚礼进行曲渐弱
工具适配: 可灵

[片段 2, 10-20s]
主体: 霍霆渊 185cm 黑色短发 深色西装
场景: 卧室 清晨 柔和光线
动作: 侧身躺床 闭眼
风格: 电影感写实
镜头: 特写 慢镜
文字叠加: 她醒来发现身边是商界帝王
配音: "直到第二天清晨醒来, 才发现身边睡的是商界帝王."
音效: 安静 + 钟表滴答
工具适配: 即梦

[片段 3, 20-30s]
主体: 全家福站位
场景: 客厅 白天 自然光
动作: 全家鞠躬
风格: 电影感写实
镜头: 中景 平视
文字叠加: 整个家族都对她点头哈腰
配音: "更震惊的是, 整个家族都对她点头哈腰."
音效: 嘈杂人声
工具适配: 可灵

[片段 4, 30-40s]
主体: 霍霆渊西装特写
场景: 办公室 日光
动作: 手扶公文包
风格: 电影感写实
镜头: 特写
文字叠加: 他隐藏身份三年, 只为等她
配音: "原来他隐藏身份三年, 只为等她出现."
音效: 钢琴轻柔
工具适配: Sora

[片段 5, 40-50s]
主体: 霍霆渊
场景: 客厅 中央
动作: 转身 慢动作
风格: 电影感写实 慢镜 1.5x
镜头: 中景 旋转
文字叠加: 他一句话让全场哑口无言
配音: "当所有人都在嘲笑她时, 他一句话让全场哑口无言."
音效: 鼓点
工具适配: 可灵

[片段 6, 50-60s]
主体: 黑底
场景: 黑屏
动作: 无
风格: 极简
镜头: 静止
文字叠加: 第 1 集 未完待续
配音: "第 1 集 未完待续."
音效: 渐隐
工具适配: 通用

## 角色表
- 林晚晚 | female | 25 | 165cm 长黑发披肩 白色婚纱 淡妆
- 霍霆渊 | male | 32 | 185cm 黑色短发 深色西装 沉稳
"""

    def test_parse_6_scenes(self):
        result = script_writer._parse_ai_video_episode(self.SAMPLE_6_SCENES)
        self.assertEqual(len(result["scenes"]), 6)
        self.assertEqual(result["scenes"][0]["start"], 0)
        self.assertEqual(result["scenes"][0]["end"], 10)
        self.assertEqual(result["scenes"][5]["end"], 60)
        self.assertEqual(len(result["characters"]), 2)
        self.assertEqual(result["characters"][0]["name"], "林晚晚")
        self.assertEqual(result["characters"][0]["gender"], "female")
        self.assertEqual(result["characters"][0]["age"], 25)
        # voice_ref_wav 默认 None
        self.assertIsNone(result["characters"][0]["voice_ref_wav"])

    def test_parse_handles_missing_characters(self):
        md_no_chars = self.SAMPLE_6_SCENES.split("## 角色表")[0]
        with self.assertWarns(UserWarning):
            result = script_writer._parse_ai_video_episode(md_no_chars)
        self.assertEqual(result["characters"], [])
        self.assertEqual(len(result["scenes"]), 6)

    def test_parse_handles_wrong_scene_count(self):
        # 1 段不报错
        md_one = "[片段 1, 0-10s]\n主体: x\n场景: y\n动作: z\n风格: w\n镜头: v\n文字叠加: u\n配音: t\n音效: s\n工具适配: r\n"
        result = script_writer._parse_ai_video_episode(md_one)
        self.assertEqual(len(result["scenes"]), 1)


class TestEmit(unittest.TestCase):
    SAMPLE_SCENES = [
        {"index": 1, "start": 0, "end": 10,
         "subject": "s1", "scene": "sc1", "action": "a1",
         "style": "st1", "shot": "sh1", "text_overlay": "t1",
         "narration": "n1", "sfx": "sf1", "tool_hint": "th1"},
        {"index": 2, "start": 10, "end": 60,
         "subject": "s2", "scene": "sc2", "action": "a2",
         "style": "st2", "shot": "sh2", "text_overlay": "t2",
         "narration": "n2", "sfx": "sf2", "tool_hint": "th2"},
    ]
    SAMPLE_CHARS = [
        {"name": "林晚晚", "gender": "female", "age": 25,
         "look_desc": "165cm 白色婚纱", "voice_ref_wav": None},
    ]

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))

    def test_emit_script_md_uses_pai_format(self):
        out = self.tmp / "script.md"
        script_writer._emit_script_md(self.SAMPLE_SCENES, out)
        content = out.read_text(encoding="utf-8")
        self.assertIn("## 拍1 0-10s", content)
        self.assertIn("## 拍2 10-60s", content)
        self.assertIn("旁白: n1", content)
        self.assertIn("镜头: sh1", content)

    def test_emit_scenes_yaml_schema(self):
        out = self.tmp / "scenes.yaml"
        script_writer._emit_scenes_yaml(self.SAMPLE_SCENES, episode=1, out_path=out)
        content = out.read_text(encoding="utf-8")
        # 必含 scenes key + 每个 scene 必含字段
        for field in ["scenes:", "id: ep1_b1", "id: ep1_b2",
                      "asset_type: stock_video",
                      "asset_source: pexels",
                      "asset_query:", "text_overlay:",
                      "shot:", "lottie:"]:
            self.assertIn(field, content,
                          f"scenes.yaml 缺字段: {field}")

    def test_emit_voices_json_schema(self):
        out = self.tmp / "voices.json"
        script_writer._emit_voices_json(self.SAMPLE_CHARS, out)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["name"], "林晚晚")
        self.assertEqual(data[0]["gender"], "female")
        self.assertEqual(data[0]["age"], 25)
        self.assertIsNone(data[0]["voice_ref_wav"])


class TestMain(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))

    @mock.patch.object(script_writer, "_call_gemini")
    @mock.patch.object(script_writer, "_read_genre_enhancement", return_value="")
    @mock.patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"})
    def test_main_emits_3_files(self, mock_read, mock_llm):
        # Genre enhancement empty in test (no actual file read)
        # mock_llm 返的 markdown 走 _parse_ai_video_episode
        mock_llm.return_value = TestParseAI.SAMPLE_6_SCENES

        rc = script_writer.main([
            "--topic", "霸总闪婚",
            "--genre", "霸总",
            "--episodes", "1",
            "--out", str(self.tmp),
        ])
        self.assertEqual(rc, 0)
        self.assertTrue((self.tmp / "script.md").exists())
        self.assertTrue((self.tmp / "scenes.yaml").exists())
        self.assertTrue((self.tmp / "voices.json").exists())

    @mock.patch.object(script_writer, "_get_secret", return_value=None)
    @mock.patch.dict("os.environ", {}, clear=True)
    def test_main_missing_api_key_exits_1(self, mock_secret):
        with mock.patch.object(script_writer, "_read_genre_enhancement", return_value="P"):
            rc = script_writer.main([
                "--topic", "x", "--genre", "霸总",
                "--out", str(self.tmp),
            ])
        self.assertEqual(rc, 1)

    @mock.patch.object(script_writer.time, "sleep")  # skip retry wait
    @mock.patch.object(script_writer, "_read_genre_enhancement", return_value="")
    @mock.patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"})
    def test_main_llm_retry_on_429(self, mock_read, mock_sleep):
        # _call_gemini 内部已经测了 retry; 这里只验 main 走通
        with mock.patch.object(script_writer, "_call_gemini", return_value=TestParseAI.SAMPLE_6_SCENES):
            rc = script_writer.main([
                "--topic", "x", "--genre", "霸总",
                "--out", str(self.tmp),
            ])
        self.assertEqual(rc, 0)


class TestCallGemini(unittest.TestCase):
    """5 new tests for _call_gemini (Gemini API port of _call_claude)."""

    @mock.patch("tools.script_writer.urllib.request.urlopen")
    @mock.patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"})
    def test_call_gemini_uses_api_key_and_url_param(self, mock_urlopen):
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "candidates": [{
                "content": {"parts": [{"text": "GEMINI RESPONSE"}]}
            }]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = script_writer._call_gemini(
            "PROMPT", model="gemini-2.0-flash-exp", api_key="test-key"
        )
        self.assertEqual(result, "GEMINI RESPONSE")
        # Verify URL contains model + key=API_KEY
        url = mock_urlopen.call_args[0][0].full_url
        self.assertIn("gemini-2.0-flash-exp", url)
        self.assertIn("key=test-key", url)
        self.assertIn("generativelanguage.googleapis.com", url)

    @mock.patch("tools.script_writer.urllib.request.urlopen")
    @mock.patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"})
    def test_call_gemini_parses_candidate_text(self, mock_urlopen):
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "candidates": [{
                "content": {"parts": [{"text": "PARSED TEXT"}]}
            }]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = script_writer._call_gemini(
            "PROMPT", model="gemini-2.0-flash-exp", api_key="test-key"
        )
        self.assertEqual(result, "PARSED TEXT")

    @mock.patch("tools.script_writer.urllib.request.urlopen")
    @mock.patch.object(script_writer.time, "sleep")  # skip 5s wait
    @mock.patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"})
    def test_call_gemini_retries_on_429(self, mock_sleep, mock_urlopen):
        err = urllib.error.HTTPError(
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash-exp:generateContent",
            429, "Too Many Requests", {}, b"",
        )
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "candidates": [{
                "content": {"parts": [{"text": "RETRY OK"}]}
            }]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.side_effect = [err, mock_resp]

        result = script_writer._call_gemini(
            "PROMPT", model="gemini-2.0-flash-exp", api_key="test-key"
        )
        self.assertEqual(result, "RETRY OK")
        self.assertEqual(mock_urlopen.call_count, 2)

    @mock.patch.object(script_writer, "_get_secret", return_value=None)
    @mock.patch.dict("os.environ", {}, clear=True)
    def test_call_gemini_raises_on_missing_api_key(self, mock_secret):
        with self.assertRaises(RuntimeError) as ctx:
            script_writer._call_gemini(
                "PROMPT", model="gemini-2.0-flash-exp", api_key=""
            )
        self.assertIn("GOOGLE_API_KEY missing", str(ctx.exception))


class TestMainGemini(unittest.TestCase):
    """test_main_uses_google_api_key_env — main() uses _call_gemini + GOOGLE_API_KEY."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))

    @mock.patch.object(script_writer, "_call_gemini")
    @mock.patch.object(script_writer, "_read_genre_enhancement", return_value="")
    @mock.patch.dict("os.environ", {"GOOGLE_API_KEY": "test-gemini-key"})
    def test_main_uses_google_api_key_env(
        self, mock_read, mock_gemini,
    ):
        mock_gemini.return_value = TestParseAI.SAMPLE_6_SCENES

        rc = script_writer.main([
            "--topic", "霸总闪婚",
            "--genre", "霸总",
            "--episodes", "1",
            "--out", str(self.tmp),
        ])
        self.assertEqual(rc, 0)
        self.assertTrue((self.tmp / "script.md").exists())
        self.assertTrue((self.tmp / "scenes.yaml").exists())
        self.assertTrue((self.tmp / "voices.json").exists())


if __name__ == "__main__":
    unittest.main()
