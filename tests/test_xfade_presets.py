"""tests/test_xfade_presets.py — xfade preset loader + minimal YAML loader tests.

Validates tools.ffmpeg_compose.load_xfade_preset() can read
assets/xfade_presets.yaml and return per-preset dicts with
{transition, duration, per_scene_random} keys, plus fallback to default
on miss. stdlib-only — no PyYAML.
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import ffmpeg_compose


SAMPLE_YAML = (
    "# test fixture: xfade presets\n"
    "presets:\n"
    "  default:\n"
    "    transition: fadeblack\n"
    "    duration: 0.3\n"
    "    per_scene_random: false\n"
    "  cinematic:\n"
    "    transition: slide\n"
    "    duration: 0.5\n"
    "    per_scene_random: true\n"
    "  smooth:\n"
    "    transition: wipeleft\n"
    "    duration: 0.4\n"
    "    per_scene_random: false\n"
    "  none:\n"
    "    transition: \"\"\n"
    "    duration: 0.0\n"
    "    per_scene_random: false\n"
    "\n"
    "transition_aliases:\n"
    "  fade: fadeblack\n"
    "  wipe: wipeleft\n"
    "  slide: slide\n"
    "  radial: radial\n"
)


def _write_yaml(tmp: Path, content: str = SAMPLE_YAML) -> Path:
    p = tmp / "xfade_presets.yaml"
    p.write_text(content, encoding="utf-8")
    return p


class TestLoadXfadePreset(unittest.TestCase):
    """5 tests for load_xfade_preset(): default / cinematic / none / invalid / alias."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.yaml_path = _write_yaml(self.tmp)

    def tearDown(self):
        self._tmp.cleanup()

    def _patch(self):
        """Return a mock.patch context manager pointing load_xfade_preset at our tmp yaml."""
        return mock.patch.object(ffmpeg_compose, "XPRESETS_PATH", new=self.yaml_path)

    def test_load_default_preset(self):
        with self._patch():
            preset = ffmpeg_compose.load_xfade_preset("default")
        self.assertEqual(preset.get("transition"), "fadeblack")
        self.assertEqual(preset.get("duration"), 0.3)
        self.assertEqual(preset.get("per_scene_random"), False)

    def test_load_cinematic_preset(self):
        with self._patch():
            preset = ffmpeg_compose.load_xfade_preset("cinematic")
        self.assertEqual(preset.get("transition"), "slide")
        self.assertEqual(preset.get("duration"), 0.5)
        self.assertEqual(preset.get("per_scene_random"), True)

    def test_load_none_preset(self):
        with self._patch():
            preset = ffmpeg_compose.load_xfade_preset("none")
        self.assertEqual(preset.get("transition"), "")
        self.assertEqual(preset.get("duration"), 0.0)
        self.assertEqual(preset.get("per_scene_random"), False)

    def test_load_invalid_preset_returns_default(self):
        with self._patch():
            preset = ffmpeg_compose.load_xfade_preset("nonexistent")
        # Invalid name falls back to default preset dict
        self.assertEqual(preset.get("transition"), "fadeblack")
        self.assertEqual(preset.get("duration"), 0.3)
        self.assertEqual(preset.get("per_scene_random"), False)

    def test_load_smooth_preset_or_alias(self):
        """smooth preset has wipeleft; alias `fade` → fadeblack. Either is OK."""
        with self._patch():
            smooth = ffmpeg_compose.load_xfade_preset("smooth")
        self.assertEqual(smooth.get("transition"), "wipeleft")
        self.assertEqual(smooth.get("duration"), 0.4)
        # Also verify the alias table is parsed: `fade` should map to `fadeblack`
        # (alias resolution is the loader's responsibility to expose, even if
        # load_xfade_preset() itself returns preset dicts).
        with self._patch():
            data = ffmpeg_compose._load_yaml_minimal(self.yaml_path)
        self.assertEqual(
            data.get("transition_aliases", {}).get("fade"),
            "fadeblack",
        )


if __name__ == "__main__":
    unittest.main()