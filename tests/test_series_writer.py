"""L2 unit tests for tools/series_writer.py (CLI)."""
import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import series_writer


class TestSeriesWriter(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())

    def test_cli_split_invokes_splitter(self):
        """CLI --source + --out 调 episode_splitter.split_series."""
        # 创建 mock source.md
        source = self.tmpdir / "fake_source.md"
        source.write_text("# 第 1 集: 测试\n\n## 场景信息\nx\n\n## 剧情推进 (60 秒内)\na. b. c. d. e. f. g.\n\n## 关键台词\n- hi\n\n## 拍摄建议\n(略)\n\n## 与下集衔接\n(略)\n", encoding="utf-8")

        out_dir = self.tmpdir / "out"
        rc = series_writer.main([
            "--source", str(source),
            "--out", str(out_dir),
        ])
        self.assertEqual(rc, 0)
        # ep01 应存在
        self.assertTrue((out_dir / "ep01" / "script.md").exists())

    def test_cli_split_missing_source_returns_error(self):
        """--source 不存在返 rc=1."""
        rc = series_writer.main([
            "--source", "/nonexistent/source.md",
            "--out", str(self.tmpdir / "out"),
        ])
        self.assertEqual(rc, 1)

    def test_cli_split_creates_series_json(self):
        """CLI 创建 series.json (从 source 推 metadata)."""
        source = self.tmpdir / "source.md"
        source.write_text("# 第 1 集: 测试\n\n## 场景信息\nx\n\n## 剧情推进 (60 秒内)\na.\n\n## 关键台词\n-\n\n## 拍摄建议\n(略)\n\n## 与下集衔接\n(略)\n", encoding="utf-8")

        out_dir = self.tmpdir / "out"
        series_writer.main([
            "--source", str(source),
            "--out", str(out_dir),
        ])
        series_json = out_dir / "series.json"
        self.assertTrue(series_json.exists())
        import json
        data = json.loads(series_json.read_text(encoding="utf-8"))
        self.assertIn("title", data)
        self.assertIn("total_episodes", data)

    def test_cli_force_overwrites(self):
        """--force 覆盖已存在的 ep (load-bearing test)."""
        source = self.tmpdir / "source.md"
        source.write_text("# 第 1 集: 测试\n\n## 场景信息\nx\n\n## 剧情推进 (60 秒内)\na.\n\n## 关键台词\n-\n\n## 拍摄建议\n(略)\n\n## 与下集衔接\n(略)\n", encoding="utf-8")

        out_dir = self.tmpdir / "out"
        series_writer.main(["--source", str(source), "--out", str(out_dir)])
        ep_script = out_dir / "ep01" / "script.md"
        original = ep_script.read_text(encoding="utf-8")
        # 用户手动改了 script.md (模拟外部编辑)
        ep_script.write_text("MANUAL_EDIT", encoding="utf-8")
        # 第二次跑 + --force 应该覆盖
        series_writer.main([
            "--source", str(source), "--out", str(out_dir), "--force",
        ])
        # 文件应被覆盖回 splitter 输出, 不是 MANUAL_EDIT
        self.assertNotEqual(ep_script.read_text(encoding="utf-8"), "MANUAL_EDIT")
        self.assertEqual(ep_script.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
