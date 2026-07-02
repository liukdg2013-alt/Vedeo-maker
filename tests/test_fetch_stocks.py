"""tests/test_fetch_stocks.py — fetch_stocks orchestrator 测试."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from tools import fetch_stocks


SAMPLE_SCENES_YAML = """
scenes:
  - id: ep1_b1
    asset_type: stock_footage
    asset_source: pexels
    asset_query: "luxury bedroom"
    duration_s: 9.0
  - id: ep1_b2
    asset_type: stock_footage
    asset_source: pexels
    asset_query: "haunted palace"
    duration_s: 9.0
  - id: ep1_b3
    asset_type: black
    duration_s: 8.0
"""


class TestFetchAllFromScenes(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))
        self.scenes_yaml = self.tmp / "scenes.yaml"
        self.scenes_yaml.write_text(SAMPLE_SCENES_YAML, encoding="utf-8")
        self.cache_dir = self.tmp / "cache"

    @mock.patch.object(fetch_stocks, "fetch")
    def test_fetches_only_pexels_scenes(self, mock_fetch):
        # mock fetch 返 mock mp4
        def fake_fetch(query, cache_dir):
            p = cache_dir / f"{query.replace(' ', '_')}.mp4"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"\x00" * 100)
            return p
        mock_fetch.side_effect = fake_fetch

        result = fetch_stocks.fetch_all_from_scenes(
            self.scenes_yaml, self.cache_dir
        )
        self.assertEqual(result["fetched"], 2)
        self.assertEqual(result["fallback_black"], 0)
        # 验证 scenes.yaml 被更新
        updated = yaml.safe_load(self.scenes_yaml.read_text(encoding="utf-8"))
        self.assertEqual(updated["scenes"][0]["asset_type"], "stock_video")
        self.assertIn("cache_hash", updated["scenes"][0])

    @mock.patch.object(fetch_stocks, "fetch")
    def test_fallback_to_black_when_none(self, mock_fetch):
        mock_fetch.return_value = None

        result = fetch_stocks.fetch_all_from_scenes(
            self.scenes_yaml, self.cache_dir
        )
        self.assertEqual(result["fetched"], 0)
        self.assertEqual(result["fallback_black"], 2)
        updated = yaml.safe_load(self.scenes_yaml.read_text(encoding="utf-8"))
        self.assertEqual(updated["scenes"][0]["asset_type"], "black")


if __name__ == "__main__":
    unittest.main()
