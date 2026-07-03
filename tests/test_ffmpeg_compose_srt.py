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
            # word-level 应包含多个 \k (per-word timing)
            self.assertGreaterEqual(txt.count("\\k"), 5)

    def test_srt_to_ass_no_word_level(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            srt = _write_srt(tmp)
            ass = tmp / "out.ass"
            ffmpeg_compose.srt_to_karaoke_ass(srt, ass, word_level_karaoke=False)
            txt = ass.read_text(encoding="utf-8")
            # 现有 char-level 渐变: 每非空白字 1 个 \k, "Hello world test" = 14 \k
            self.assertGreaterEqual(txt.count("\\k"), 5)


if __name__ == "__main__":
    unittest.main()