"""tests/test_spk_from_audio.py — spk_from_audio tests (ChatTTS mocked)."""
import unittest
import wave
from pathlib import Path
from unittest import mock

from tools import spk_from_audio


def _write_dummy_wav(path: Path, duration_sec: float = 0.1, sr: int = 24000):
    """写 16-bit mono wav 用于测试."""
    import numpy as np
    nframes = int(sr * duration_sec)
    audio = np.zeros(nframes, dtype=np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(audio.tobytes())


class TestReadWavMono(unittest.TestCase):
    def test_read_wav_mono_basic(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = Path(f.name)
        try:
            _write_dummy_wav(tmp, duration_sec=0.05, sr=24000)
            audio, sr = spk_from_audio._read_wav_mono_float32(tmp, max_sec=None)
            self.assertEqual(sr, 24000)
            self.assertEqual(len(audio), 1200)  # 0.05s * 24000
        finally:
            tmp.unlink()

    def test_read_wav_mono_max_sec_truncates(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = Path(f.name)
        try:
            _write_dummy_wav(tmp, duration_sec=0.5, sr=24000)
            audio, sr = spk_from_audio._read_wav_mono_float32(tmp, max_sec=0.1)
            self.assertEqual(len(audio), 2400)  # 0.1s * 24000
        finally:
            tmp.unlink()

    def test_read_wav_mono_32bit_raises(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = Path(f.name)
        try:
            _write_dummy_wav(tmp, duration_sec=0.05, sr=24000)
            # Re-save with 32-bit to trigger the error
            import numpy as np
            audio = np.zeros(1200, dtype=np.int32)
            with wave.open(str(tmp), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(4)
                wf.setframerate(24000)
                wf.writeframes(audio.tobytes())
            with self.assertRaises(SystemExit):
                spk_from_audio._read_wav_mono_float32(tmp, max_sec=None)
        finally:
            tmp.unlink()


class TestDistill(unittest.TestCase):
    @mock.patch.object(spk_from_audio, "_read_wav_mono_float32")
    @mock.patch("tools.spk_from_audio.ChatTTS")
    @mock.patch.object(spk_from_audio, "spk_cache")
    def test_distill_success(self, mock_cache, mock_chatts, mock_read):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = Path(f.name)
        try:
            mock_read.return_value = ([0.0] * 24000, 24000)
            mock_chat = mock_chatts.Chat.return_value
            mock_chat.sample_audio_speaker.return_value = "spk-smp-base64"
            ok = spk_from_audio.distill(tmp, "test-key")
            self.assertTrue(ok)
            mock_chat.load.assert_called_once_with(source="huggingface", compile=False)
            mock_chat.sample_audio_speaker.assert_called_once()
            mock_cache.write_entry.assert_called_once_with("test-key", "smp", "spk-smp-base64")
        finally:
            tmp.unlink()

    @mock.patch.object(spk_from_audio, "_read_wav_mono_float32")
    @mock.patch("tools.spk_from_audio.ChatTTS")
    def test_distill_chatts_import_error(self, mock_chatts, mock_read):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            tmp = Path(f.name)
        try:
            mock_read.return_value = ([0.0] * 24000, 24000)
            mock_chatts.Chat.side_effect = ImportError("no chattts")
            ok = spk_from_audio.distill(tmp, "test-key")
            self.assertFalse(ok)
        finally:
            tmp.unlink()


class TestMainCacheMgmt(unittest.TestCase):
    @mock.patch.object(spk_from_audio.spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/spk_test_cli.json"))
    @mock.patch("sys.argv", ["spk_from_audio.py", "--list"])
    def test_main_list_empty(self):
        spk_from_audio.spk_cache.SPK_CACHE_FILE.unlink(missing_ok=True)
        with self.assertRaises(SystemExit) as ctx:
            spk_from_audio.main()
        self.assertIn("0", str(ctx.exception) or "")  # 可能无 stdout, 仅 0 退出


if __name__ == "__main__":
    unittest.main()
