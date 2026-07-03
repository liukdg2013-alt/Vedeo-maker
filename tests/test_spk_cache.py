"""tests/test_spk_cache.py — spk_cache CRUD utility tests."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from tools import spk_cache


class TestReadCache(unittest.TestCase):
    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/nonexistent_cache.json"))
    def test_read_cache_missing_returns_empty(self):
        self.assertEqual(spk_cache.read_cache(), {})

    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/nonexistent_cache.json"))
    def test_read_cache_corrupt_returns_empty(self):
        spk_cache.SPK_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        spk_cache.SPK_CACHE_FILE.write_text("not json{")
        self.assertEqual(spk_cache.read_cache(), {})

    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/nonexistent_cache.json"))
    def test_read_cache_valid(self):
        spk_cache.SPK_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        spk_cache.SPK_CACHE_FILE.write_text(
            json.dumps({"key1": {"type": "emb", "value": "abc"}})
        )
        self.assertEqual(spk_cache.read_cache(), {"key1": {"type": "emb", "value": "abc"}})


class TestReadEntry(unittest.TestCase):
    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_read.json"))
    def test_read_entry_existing(self):
        spk_cache.write_entry("alice", "emb", "spk-abc")
        entry = spk_cache.read_entry("alice")
        self.assertEqual(entry, {"type": "emb", "value": "spk-abc"})

    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_read.json"))
    def test_read_entry_missing(self):
        self.assertIsNone(spk_cache.read_entry("nonexistent"))


class TestWriteEntry(unittest.TestCase):
    def setUp(self):
        self.cache_file = Path("/tmp/cache_test_write.json")
        if self.cache_file.exists():
            self.cache_file.unlink()

    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_write.json"))
    def test_write_entry_creates_file(self):
        spk_cache.write_entry("k1", "emb", "v1")
        self.assertTrue(spk_cache.SPK_CACHE_FILE.exists())
        data = json.loads(spk_cache.SPK_CACHE_FILE.read_text())
        self.assertEqual(data["k1"], {"type": "emb", "value": "v1"})

    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_write.json"))
    def test_write_entry_invalid_type_raises(self):
        with self.assertRaises(ValueError):
            spk_cache.write_entry("k1", "invalid", "v1")


class TestListKeys(unittest.TestCase):
    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_list.json"))
    def test_list_keys(self):
        spk_cache.write_entry("a", "emb", "x")
        spk_cache.write_entry("b", "smp", "y")
        self.assertEqual(set(spk_cache.list_keys()), {"a", "b"})


class TestRemove(unittest.TestCase):
    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_rm.json"))
    def test_remove_existing(self):
        spk_cache.write_entry("rm-me", "emb", "v")
        self.assertTrue(spk_cache.remove_entry("rm-me"))
        self.assertIsNone(spk_cache.read_entry("rm-me"))

    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_rm.json"))
    def test_remove_nonexistent(self):
        self.assertFalse(spk_cache.remove_entry("never-existed"))


class TestClear(unittest.TestCase):
    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_clear.json"))
    def test_clear_requires_confirm(self):
        spk_cache.write_entry("k", "emb", "v")
        self.assertFalse(spk_cache.clear_all(confirm=False))
        self.assertIsNotNone(spk_cache.read_entry("k"))

    @mock.patch.object(spk_cache, "SPK_CACHE_FILE", new=Path("/tmp/cache_test_clear.json"))
    def test_clear_with_confirm(self):
        spk_cache.write_entry("k", "emb", "v")
        self.assertTrue(spk_cache.clear_all(confirm=True))
        self.assertEqual(spk_cache.read_cache(), {})


if __name__ == "__main__":
    unittest.main()
