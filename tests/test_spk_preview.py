"""tests/test_spk_preview.py — spk_preview tests (ChatTTS mocked)."""
import unittest
import wave
from pathlib import Path
from unittest import mock

from tools import spk_preview


def _read_wav_float32(path: Path):
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    import numpy as np
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0, sr


class TestWriteWav(unittest.TestCase):
    def test_write_wav_24k_mono(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = Path(f.name)
        try:
            import numpy as np
            audio = np.array([0.1, 0.2, -0.3, 0.5], dtype=np.float32)
            spk_preview._write_wav_24k_mono(tmp, audio)
            self.assertTrue(tmp.exists())
            loaded, sr = _read_wav_float32(tmp)
            self.assertEqual(sr, 24000)
            self.assertEqual(len(loaded), 4)
        finally:
            tmp.unlink()


class TestMain(unittest.TestCase):
    @mock.patch("tools.spk_preview.ChatTTS")
    @mock.patch.object(spk_preview, "_write_wav_24k_mono")
    def test_main_generates_n_previews(self, mock_write, mock_chatts):
        import tempfile
        out_dir = Path(tempfile.mkdtemp())
        try:
            # mock _write_wav_24k_mono 必须真实创建文件 — main() 后面要 stat
            def fake_write(path, audio):
                path.write_bytes(b"\x00" * 16)
            mock_write.side_effect = fake_write

            mock_chat = mock_chatts.Chat.return_value
            mock_chat.sample_random_speaker.side_effect = ["spk-1", "spk-2"]
            import numpy as np
            mock_chat.infer.side_effect = [
                [[np.zeros(100, dtype=np.float32)]],
                [[np.zeros(100, dtype=np.float32)]],
            ]
            with mock.patch("sys.argv", ["spk_preview.py", "--n", "2", "--out_dir", str(out_dir)]):
                spk_preview.main()

            self.assertEqual(mock_write.call_count, 2)
            meta_path = out_dir / "preview_meta.json"
            self.assertTrue(meta_path.exists())
            import json
            meta = json.loads(meta_path.read_text())
            self.assertEqual(set(meta.keys()), {"1", "2"})
        finally:
            import shutil
            shutil.rmtree(out_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()