"""tests/test_spk_select.py — spk_select tests."""
import json
import unittest
from pathlib import Path
from unittest import mock

from tools import spk_select


class TestSelectFromMeta(unittest.TestCase):
    @mock.patch.object(spk_select.spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/spk_select_test.json"))
    def test_select_writes_emb_entry(self):
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"1": "spk-emb-1", "2": "spk-emb-2"}, f)
            meta_path = Path(f.name)
        try:
            ok = spk_select.select_from_meta(meta_path, idx=2, key="霍霆渊")
            self.assertTrue(ok)
            entry = spk_select.spk_cache.read_entry("霍霆渊")
            self.assertEqual(entry, {"type": "emb", "value": "spk-emb-2"})
        finally:
            meta_path.unlink()

    def test_select_idx_out_of_range(self):
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"1": "a"}, f)
            meta_path = Path(f.name)
        try:
            ok = spk_select.select_from_meta(meta_path, idx=5, key="k")
            self.assertFalse(ok)
        finally:
            meta_path.unlink()

    def test_select_meta_missing(self):
        ok = spk_select.select_from_meta(Path("/tmp/nonexistent_xyz.json"), idx=1, key="k")
        self.assertFalse(ok)


class TestMain(unittest.TestCase):
    @mock.patch("sys.argv", ["spk_select.py", "/tmp/nonexistent.json", "2", "--key", "k"])
    @mock.patch.object(spk_select, "select_from_meta")
    def test_main_propagates_rc(self, mock_select):
        mock_select.return_value = False
        with self.assertRaises(SystemExit) as ctx:
            spk_select.main()
        self.assertEqual(ctx.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
