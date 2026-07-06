"""L2 integration tests for run_pipeline.py --series (mock main_with_args)."""
import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import run_pipeline


class TestRunPipelineSeries(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.series_root = self.tmpdir / "test_series"
        self.series_root.mkdir()
        # series.json
        import json
        (self.series_root / "series.json").write_text(
            json.dumps({
                "title": "测试剧",
                "genre": "霸总",
                "total_episodes": 3,
                "single_episode_sec": 60,
            }, ensure_ascii=False),
            encoding="utf-8",
        )
        # 3 个 ep dir
        for n in range(1, 4):
            ep = self.series_root / f"ep{n:02d}"
            ep.mkdir()
            (ep / "script.md").write_text("# ep", encoding="utf-8")

    def test_series_runs_all_episodes_in_order(self):
        """ep01..ep03 全跑, 顺序对."""
        calls = []

        def fake_main_with_args(args):
            calls.append(args.example.name)
            return 0

        args = MagicMock()
        args.series = self.series_root
        args.continue_on_error = True
        args.no_resume = True  # 强制重跑避免跳过
        args.dry_run = False

        with patch.object(run_pipeline, "main_with_args", fake_main_with_args):
            rc = run_pipeline.main_with_series(args)

        self.assertEqual(rc, 0)
        self.assertEqual(calls, ["ep01", "ep02", "ep03"])

    def test_series_with_partial_failure_continues(self):
        """ep02 失败, ep01/ep03 仍跑."""
        def fake_main_with_args(args):
            if args.example.name == "ep02":
                return 1  # 失败
            return 0

        args = MagicMock()
        args.series = self.series_root
        args.continue_on_error = True
        args.no_resume = True
        args.dry_run = False

        with patch.object(run_pipeline, "main_with_args", fake_main_with_args):
            rc = run_pipeline.main_with_series(args)

        self.assertEqual(rc, 1)  # 有失败 → exit 1

        # series_report.json 应该记录失败
        report_path = self.series_root / "series_report.json"
        self.assertTrue(report_path.exists())
        import json
        report = json.loads(report_path.read_text(encoding="utf-8"))
        # 失败条目可能含 rc/类型等后缀, 用前缀匹配更稳
        self.assertTrue(any(f.startswith("ep02") for f in report["failed"]),
                        f"ep02 应在 failed 列表里, 实际: {report['failed']}")

    def test_resume_skips_existing_final_mp4(self):
        """断点续跑: ep01/renders/final.mp4 存在跳过."""
        # ep01 已经有 final.mp4, ep02/ep03 没有
        (self.series_root / "ep01" / "renders").mkdir()
        (self.series_root / "ep01" / "renders" / "final.mp4").write_bytes(b"fake")

        calls = []

        def fake_main_with_args(args):
            calls.append(args.example.name)
            return 0

        args = MagicMock()
        args.series = self.series_root
        args.continue_on_error = True
        args.no_resume = False  # 默认开断点续跑
        args.dry_run = False

        with patch.object(run_pipeline, "main_with_args", fake_main_with_args):
            rc = run_pipeline.main_with_series(args)

        self.assertEqual(rc, 0)
        self.assertEqual(calls, ["ep02", "ep03"])  # ep01 跳过


if __name__ == "__main__":
    unittest.main()
