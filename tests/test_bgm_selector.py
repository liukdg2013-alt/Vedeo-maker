"""tests/test_bgm_selector.py — bgm_selector tests."""
import json
import unittest
from pathlib import Path
from unittest import mock

from tools import bgm_selector


class TestSelectMoodDucking(unittest.TestCase):
    def test_select_returns_ducking_db_from_manifest(self):
        """New manifest schema (dict with ducking_db) → select returns ducking_db."""
        with mock.patch.object(bgm_selector, "load_manifest") as mock_lm:
            mock_lm.return_value = {
                "opening": {"tracks": ["a.mp3"], "ducking_db": -10},
                "sweet": {"tracks": ["b.mp3"], "ducking_db": -12},
            }
            with mock.patch.object(bgm_selector, "MANIFEST_PATH", new=Path("/tmp/x.json")):
                with mock.patch.object(bgm_selector, "BGM_DIR", new=Path("/tmp/bgm_dir")):
                    with mock.patch("pathlib.Path.exists", return_value=True):
                        with mock.patch("random.choice", return_value="a.mp3"):
                            result = bgm_selector.select("opening")
                            self.assertEqual(result["ducking_db"], -10)

    def test_select_ducking_db_uses_default_when_missing_in_manifest(self):
        """New schema without ducking_db → falls back to DEFAULT_DUCK_DB."""
        with mock.patch.object(bgm_selector, "load_manifest") as mock_lm:
            mock_lm.return_value = {
                "opening": {"tracks": ["a.mp3"]},
            }
            with mock.patch.object(bgm_selector, "MANIFEST_PATH", new=Path("/tmp/x.json")):
                with mock.patch.object(bgm_selector, "BGM_DIR", new=Path("/tmp/bgm_dir")):
                    with mock.patch("pathlib.Path.exists", return_value=True):
                        with mock.patch("random.choice", return_value="a.mp3"):
                            result = bgm_selector.select("opening")
                            self.assertEqual(result["ducking_db"], bgm_selector.DEFAULT_DUCK_DB)

    def test_select_backward_compat_string_list_manifest(self):
        """Old string list format → still works, uses DEFAULT_DUCK_DB."""
        with mock.patch.object(bgm_selector, "load_manifest") as mock_lm:
            mock_lm.return_value = {
                "opening": ["a.mp3", "b.mp3"],
                "suspenseful": ["t.mp3"],
            }
            with mock.patch.object(bgm_selector, "MANIFEST_PATH", new=Path("/tmp/x.json")):
                with mock.patch.object(bgm_selector, "BGM_DIR", new=Path("/tmp/bgm_dir")):
                    with mock.patch("pathlib.Path.exists", return_value=True):
                        with mock.patch("random.choice", return_value="a.mp3"):
                            result = bgm_selector.select("opening")
                            # old format: must still work, ducking_db = default
                            self.assertEqual(result["ducking_db"], bgm_selector.DEFAULT_DUCK_DB)
                            # must still return a track
                            self.assertIn("track", result)

    def test_default_duck_db_constant(self):
        """DEFAULT_DUCK_DB constant exists with -12.0."""
        self.assertEqual(bgm_selector.DEFAULT_DUCK_DB, -12.0)


class TestSidechainDuck(unittest.TestCase):
    @mock.patch("tools.bgm_selector.subprocess.run")
    def test_sidechain_duck_normal(self, mock_run):
        mock_run.return_value = mock.Mock(returncode=0)
        rc = bgm_selector.sidechain_duck(
            bgm=Path("/tmp/a.mp3"),
            narration=Path("/tmp/n.wav"),
            out=Path("/tmp/out.wav"),
            duck_db=-12.0,
        )
        self.assertEqual(rc, 0)
        call_args = mock_run.call_args[0][0]
        self.assertEqual(call_args[0], "ffmpeg")
        self.assertIn("sidechaincompress", " ".join(call_args))

    @mock.patch("tools.bgm_selector.subprocess.run")
    def test_sidechain_duck_narration_missing(self, mock_run):
        mock_run.return_value = mock.Mock(returncode=1, stderr="Err")
        rc = bgm_selector.sidechain_duck(
            bgm=Path("/tmp/a.mp3"),
            narration=Path("/tmp/missing.wav"),
            out=Path("/tmp/out.wav"),
            duck_db=-12.0,
        )
        self.assertEqual(rc, 1)

    @mock.patch("tools.bgm_selector.subprocess.run")
    def test_sidechain_duck_ffmpeg_unavailable(self, mock_run):
        mock_run.side_effect = FileNotFoundError("ffmpeg not found")
        rc = bgm_selector.sidechain_duck(
            bgm=Path("/tmp/a.mp3"),
            narration=Path("/tmp/n.wav"),
            out=Path("/tmp/out.wav"),
            duck_db=-12.0,
        )
        self.assertNotEqual(rc, 0)


class TestProbeDuration(unittest.TestCase):
    @mock.patch("tools.bgm_selector.subprocess.run")
    def test_probe_duration_parses_ffprobe(self, mock_run):
        mock_run.return_value = mock.Mock(stdout="65.42\n")
        dur = bgm_selector.probe_duration(Path("/tmp/track.mp3"))
        self.assertAlmostEqual(dur, 65.42, places=2)


if __name__ == "__main__":
    unittest.main()
