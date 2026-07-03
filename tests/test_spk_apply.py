"""tests/test_spk_apply.py — spk_apply tests."""
import json
import unittest
from pathlib import Path
from unittest import mock

from tools import spk_apply


def _write_voices(tmp: Path, data: list[dict]) -> Path:
    f = tmp / "voices.json"
    f.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    return f


class TestApplyKeymap(unittest.TestCase):
    def test_apply_keymap_modifies_matched_roles(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            voices = _write_voices(tmp, [
                {"name": "林晚晚", "gender": "female", "age": 25,
                 "look_desc": "...", "voice_ref_wav": None},
                {"name": "霍霆渊", "gender": "male", "age": 32,
                 "look_desc": "...", "voice_ref_wav": None},
            ])
            n = spk_apply.apply_keymap(voices, {"林晚晚": "female-02", "霍霆渊": "user-cloned"})
            self.assertEqual(n, 2)
            data = json.loads(voices.read_text())
            self.assertEqual(data[0]["voice_key"], "female-02")
            self.assertEqual(data[1]["voice_key"], "user-cloned")

    def test_apply_keymap_unknown_role_is_noop(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            voices = _write_voices(tmp, [
                {"name": "A", "gender": "female", "age": 20,
                 "look_desc": "x", "voice_ref_wav": None},
            ])
            n = spk_apply.apply_keymap(voices, {"nonexistent": "k"})
            self.assertEqual(n, 0)
            data = json.loads(voices.read_text())
            self.assertNotIn("voice_key", data[0])


class TestAutoFromWav(unittest.TestCase):
    @mock.patch("tools.spk_apply.subprocess.run")
    def test_auto_from_wav_calls_distill_per_role(self, mock_run):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            voices = _write_voices(tmp, [
                {"name": "A", "gender": "female", "age": 20,
                 "look_desc": "x", "voice_ref_wav": "/tmp/ref-a.wav"},
                {"name": "B", "gender": "male", "age": 30,
                 "look_desc": "y", "voice_ref_wav": None},
            ])
            mock_run.return_value = mock.Mock(returncode=0)
            n = spk_apply.auto_from_wav(voices, dry_run=True)
            # dry_run 不调 subprocess, 应返 1 (A 有 ref)
            self.assertEqual(n, 1)


if __name__ == "__main__":
    unittest.main()