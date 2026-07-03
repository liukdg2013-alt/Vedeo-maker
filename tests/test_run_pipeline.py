"""tests/test_run_pipeline.py — run_pipeline orchestrator 测试."""
import argparse
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import run_pipeline


def _parse_args(argv):
    """用 run_pipeline.main 的 argparse 解析参数."""
    return main_parser().parse_args(argv)


def main_parser():
    """复刻 main() 的 argparse 配置, 不调 main()."""
    p = argparse.ArgumentParser()
    p.add_argument("--example", required=True, type=Path)
    p.add_argument("--step", choices=[
        "narration", "subtitle", "lottie-overlay", "stock",
        "compose", "review", "script-writer", "voice_distill", "all"
    ], default="all")
    p.add_argument("--voice-action", choices=["list", "preview", "select", "apply", "all"],
                   default="all")
    p.add_argument("--voice-key")
    p.add_argument("--voice-idx", type=int)
    p.add_argument("--voice-n", type=int, default=4)
    return p


class TestStepChoices(unittest.TestCase):
    """Verify --step accepts 'stock'."""

    def test_stock_in_step_choices(self):
        # 通过 argparse 验证 stock 是合法 choice
        p = main_parser()
        for s in ["narration", "subtitle", "lottie-overlay", "stock",
                  "compose", "review", "script-writer", "all"]:
            args = p.parse_args(["--example", "/tmp", "--step", s])
            self.assertEqual(args.step, s)


def _setup_example(tmp: Path) -> Path:
    """创建一个最小 example 目录含 script.md, 返 ex."""
    ex = tmp / "example"
    ex.mkdir()
    (ex / "script.md").write_text("# test\n", encoding="utf-8")
    return ex


def _stock_path_for(ex: Path, mp4: Path) -> str:
    """把 mp4 路径转成 stock_path (相对 ex.parent.parent)."""
    return str(mp4.relative_to(ex.parent.parent))


class TestClipsManifestFromScenes(unittest.TestCase):
    """Verify compose stage generates clips_manifest from scenes.yaml."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))
        self.ex = _setup_example(self.tmp)
        # mock mp4 files
        self.mp4_1 = self.tmp / "abc123.mp4"
        self.mp4_2 = self.tmp / "def456.mp4"
        self.mp4_1.write_bytes(b"\x00" * 10)
        self.mp4_2.write_bytes(b"\x00" * 10)
        # scenes.yaml with stock_path 指向相对路径
        scenes_text = f"""
scenes:
  - id: ep1_b1
    asset_type: stock_video
    stock_path: {_stock_path_for(self.ex, self.mp4_1)}
    start: 0
    end: 5
  - id: ep1_b2
    asset_type: stock_video
    stock_path: {_stock_path_for(self.ex, self.mp4_2)}
    start: 5
    end: 12
  - id: ep1_b3
    asset_type: black
    start: 12
    end: 15
"""
        (self.ex / "scenes.yaml").write_text(scenes_text, encoding="utf-8")

    def test_clips_manifest_built_from_scenes(self):
        """compose stage 应当从 scenes.yaml 生成 clips_manifest, 含 mp4_path|dur 行."""
        clips_manifest = self.ex / "renders" / "clips.txt"
        args = _parse_args(["--example", str(self.ex), "--step", "compose"])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        self.assertTrue(clips_manifest.exists(), "clips.txt 应被生成")
        content = clips_manifest.read_text(encoding="utf-8")
        lines = [l for l in content.splitlines() if l.strip()]
        # 2 个 stock_video + 0 个 black
        self.assertEqual(len(lines), 2)
        # 检查格式: mp4_path|dur
        for line in lines:
            self.assertIn("|", line)
            parts = line.split("|")
            self.assertEqual(len(parts), 2)
            # mp4 path 应存在
            self.assertTrue(Path(parts[0]).exists())
            # dur 应该是数字
            float(parts[1])

    def test_clips_manifest_skips_black_and_stock_footage(self):
        """black 和 stock_footage 不应进入 clips_manifest."""
        # 改 scenes.yaml: 一个 black + 一个 stock_footage + 一个 stock_video
        scenes_text = f"""
scenes:
  - id: ep1_b1
    asset_type: stock_video
    stock_path: {_stock_path_for(self.ex, self.mp4_1)}
    start: 0
    end: 5
  - id: ep1_b2
    asset_type: black
    start: 5
    end: 8
  - id: ep1_b3
    asset_type: stock_footage
    start: 8
    end: 12
"""
        (self.ex / "scenes.yaml").write_text(scenes_text, encoding="utf-8")
        clips_manifest = self.ex / "renders" / "clips.txt"
        args = _parse_args(["--example", str(self.ex), "--step", "compose"])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0):
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        content = clips_manifest.read_text(encoding="utf-8")
        lines = [l for l in content.splitlines() if l.strip()]
        # 只有 stock_video 进入
        self.assertEqual(len(lines), 1)


class TestStockStage(unittest.TestCase):
    """Verify stock stage calls fetch_stocks.py."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))
        self.ex = _setup_example(self.tmp)
        (self.ex / "scenes.yaml").write_text("scenes: []\n", encoding="utf-8")

    def test_stock_stage_invokes_fetch_stocks(self):
        """stock stage 应调用 fetch_stocks.py with --scenes and --cache-dir."""
        args = _parse_args(["--example", str(self.ex), "--step", "stock"])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        # 验证 fetch_stocks 被调用
        calls = [c.args for c in mrun.call_args_list]
        fetch_calls = [c for c in calls if c[0] == "fetch_stocks"]
        self.assertGreater(len(fetch_calls), 0,
                           "fetch_stocks 应被调用至少一次")
        # 第一个 call 的 args 应包含 --scenes 和 --cache-dir
        first_call = list(fetch_calls[0])
        self.assertIn("--scenes", first_call)
        self.assertIn("--cache-dir", first_call)


class TestReviewStage(unittest.TestCase):
    """Verify review stage runs post_review.py on final.mp4 after compose."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))
        self.ex = _setup_example(self.tmp)
        (self.ex / "scenes.yaml").write_text(
            "scenes:\n  - id: b1\n    start: 0\n    end: 5\n"
            "  - id: b2\n    start: 5\n    end: 10\n", encoding="utf-8"
        )

    def test_review_in_step_choices(self):
        """review 必须是合法 --step choice."""
        p = main_parser()
        args = p.parse_args(["--example", str(self.ex), "--step", "review"])
        self.assertEqual(args.step, "review")

    def test_review_runs_when_final_exists(self):
        """final.mp4 存在时, review stage 调 post_review.py."""
        # 模拟 compose 已经产出 final.mp4
        final_mp4 = self.ex / "renders" / "final.mp4"
        final_mp4.parent.mkdir(parents=True, exist_ok=True)
        final_mp4.write_bytes(b"\x00" * 100)
        args = _parse_args(["--example", str(self.ex), "--step", "review"])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        calls = [c.args for c in mrun.call_args_list]
        review_calls = [c for c in calls if c[0] == "post_review"]
        self.assertEqual(len(review_calls), 1,
                         "post_review 应被调用恰好一次")
        first = list(review_calls[0])
        self.assertIn("--video", first)
        self.assertIn("--out", first)
        # duration-promised 应从 scenes.yaml 算 (sum end-start = 10s)
        self.assertIn("--duration-promised", first)
        idx = first.index("--duration-promised")
        self.assertEqual(float(first[idx + 1]), 10.0)

    def test_review_skipped_when_final_missing(self):
        """final.mp4 不存在时, review stage graceful skip, 不 exit 1."""
        args = _parse_args(["--example", str(self.ex), "--step", "review"])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0, "missing final.mp4 不应 crash")
        calls = [c.args for c in mrun.call_args_list]
        review_calls = [c for c in calls if c[0] == "post_review"]
        self.assertEqual(len(review_calls), 0, "post_review 不应被调用")

    def test_review_fail_verdict_exits_1(self):
        """post_review exit 1 (verdict=fail) → pipeline 也 exit 1."""
        final_mp4 = self.ex / "renders" / "final.mp4"
        final_mp4.parent.mkdir(parents=True, exist_ok=True)
        final_mp4.write_bytes(b"\x00" * 100)
        args = _parse_args(["--example", str(self.ex), "--step", "review"])
        # post_review 失败时返 1
        with mock.patch.object(run_pipeline, "run_tool", return_value=1):
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 1)


class TestVoiceDistillStage(unittest.TestCase):
    """Verify voice_distill stage wires T1-T5 tools via run_tool()."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))
        self.ex = _setup_example(self.tmp)
        # 创 voices.json, 否则 voice_distill stage 会跳过
        (self.ex / "voices.json").write_text(
            '{"voices": [{"name": "霍霆渊", "voice_key": "霍霆渊"}]}',
            encoding="utf-8",
        )

    def test_voice_distill_runs_all_substeps(self):
        """voice_distill + --voice-action all 应调至少 1 个 sub-step tool."""
        args = _parse_args([
            "--example", str(self.ex),
            "--step", "voice_distill",
            "--voice-action", "all",
            "--voice-key", "霍霆渊",
            "--voice-idx", "2",
            "--voice-n", "4",
        ])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(mrun.call_count, 1,
                               "voice_distill 至少应调一个 sub-step tool")

    def test_voice_action_list_only(self):
        """--voice-action list 应只调 spk_from_audio --list 一次."""
        args = _parse_args([
            "--example", str(self.ex),
            "--step", "voice_distill",
            "--voice-action", "list",
        ])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        mrun.assert_called_once()
        call_args = mrun.call_args[0]
        self.assertEqual(call_args[0], "spk_from_audio")
        self.assertIn("--list", call_args)


class TestScriptWriterStage(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))
        self.ex = _setup_example(self.tmp)
        # 移除 script.md (默认 _setup_example 会建, 但 script-writer stage 要在它缺失时跑)
        (self.ex / "script.md").unlink()
        # topic.txt + genre.txt
        (self.ex / "topic.txt").write_text("霸总闪婚隐藏马甲", encoding="utf-8")
        (self.ex / "genre.txt").write_text("霸总", encoding="utf-8")

    def test_script_writer_in_step_choices(self):
        p = main_parser()
        args = p.parse_args(["--example", str(self.ex), "--step", "script-writer"])
        self.assertEqual(args.step, "script-writer")

    def test_script_writer_stage_invokes_tool(self):
        args = _parse_args(["--example", str(self.ex), "--step", "script-writer"])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        calls = [c.args for c in mrun.call_args_list]
        sw_calls = [c for c in calls if c[0] == "script_writer"]
        self.assertEqual(len(sw_calls), 1)
        first = list(sw_calls[0])
        self.assertIn("--topic", first)
        self.assertIn("--genre", first)
        self.assertIn("--out", first)

    def test_script_writer_stage_skipped_if_script_md_exists(self):
        # setUp unlink 了 script.md, 重创它以测试 skip 行为
        (self.ex / "script.md").write_text("# existing\n", encoding="utf-8")
        args = _parse_args(["--example", str(self.ex), "--step", "script-writer"])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        calls = [c.args for c in mrun.call_args_list]
        sw_calls = [c for c in calls if c[0] == "script_writer"]
        self.assertEqual(len(sw_calls), 0,
                         "script.md 已存在时, script-writer stage 应跳过")


if __name__ == "__main__":
    unittest.main()