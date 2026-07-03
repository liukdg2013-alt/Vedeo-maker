"""tests/test_ffmpeg_compose_srt.py — srt_to_karaoke_ass tests."""
import unittest
from pathlib import Path

from tools import ffmpeg_compose


def _write_srt(tmp: Path) -> Path:
    srt = tmp / "in.srt"
    srt.write_text(
        "1\n"
        "00:00:01,000 --> 00:00:04,500\n"
        "Hello world test\n"
        "\n"
        "2\n"
        "00:00:05,000 --> 00:00:07,000\n"
        "Second line\n",
        encoding="utf-8",
    )
    return srt


class TestSrtToKaraokeAss(unittest.TestCase):
    def test_srt_to_ass_default_font(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            srt = _write_srt(tmp)
            ass = tmp / "out.ass"
            ffmpeg_compose.srt_to_karaoke_ass(srt, ass)
            self.assertTrue(ass.exists())
            txt = ass.read_text(encoding="utf-8")
            self.assertIn("Noto Sans CJK SC", txt)

    def test_srt_to_ass_custom_font(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            srt = _write_srt(tmp)
            ass = tmp / "out.ass"
            ffmpeg_compose.srt_to_karaoke_ass(srt, ass, font="PingFang SC")
            txt = ass.read_text(encoding="utf-8")
            self.assertIn("PingFang SC", txt)

    def test_srt_to_ass_word_level(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            srt = _write_srt(tmp)
            ass = tmp / "out.ass"
            ffmpeg_compose.srt_to_karaoke_ass(srt, ass, word_level_karaoke=True)
            txt = ass.read_text(encoding="utf-8")
            # word-level: re.findall(r"\S+|\s+", sub) tokens, only non-ws get \k.
            # Entry 1 "Hello world test" → 3 tokens (Hello, world, test)
            # Entry 2 "Second line" → 2 tokens (Second, line)
            # Total \k tags = 3 + 2 = 5
            self.assertEqual(txt.count("\\k"), 5)

    def test_srt_to_ass_no_word_level(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            srt = _write_srt(tmp)
            ass = tmp / "out.ass"
            ffmpeg_compose.srt_to_karaoke_ass(srt, ass, word_level_karaoke=False)
            txt = ass.read_text(encoding="utf-8")
            # char-level: every non-whitespace char gets \k.
            # Entry 1 "Hello world test" → 5+5+4 = 14 non-ws chars
            # Entry 2 "Second line" → 6+4 = 10 non-ws chars
            # Total \k tags = 14 + 10 = 24
            self.assertEqual(txt.count("\\k"), 24)


if __name__ == "__main__":
    unittest.main()