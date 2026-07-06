"""L1 unit tests for tools/episode_splitter.py (TDD, no external deps)."""
import sys, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import episode_splitter


SOURCE_MD = """# 测试 8 集剧本

## Step 1: 调研

(略)

# 第 1 集: 标题一

## 场景信息
Wedding hall

## 剧情推进 (60 秒内)
婚礼那天, 林家悔婚. 神秘男人递结婚证. 男主西装特写. 林家鞠躬. 装穷露馅.

## 关键台词
- "我自己能行!"
- "你被开除了"

## 拍摄建议
(略)

## 与下集衔接
(略)

# 第 2 集: 标题二

## 场景信息
Office

## 剧情推进 (60 秒内)
第二天. 男主办公室. 林可儿登门. 全家福. 第一次反转.

## 关键台词
- "我姓顾"

## 拍摄建议
(略)

## 与下集衔接
(略)

# 第 3 集: 标题三

## 场景信息
Mall

## 剧情推进 (60 秒内)
商场. 项链事件. 偷项链风波. 反转.

## 关键台词
- "我没偷"

## 拍摄建议
(略)

## 与下集衔接
(略)

# 第 4 集: 标题四

## 场景信息
Restaurant

## 剧情推进 (60 秒内)
餐厅. 恶婆婆砸钱. 撕支票.

## 关键台词
- "您没资格"

## 拍摄建议
(略)

## 与下集衔接
(略)

# 第 5 集: 标题五

## 场景信息
Hospital

## 剧情推进 (60 秒内)
医院. 离婚签字. 付费节点.

## 关键台词
- "我暗恋你 7 年"

## 拍摄建议
(略)

## 与下集衔接
(略)

# 第 6 集: 标题六

## 场景信息
Stock hall

## 剧情推进 (60 秒内)
股东大会. 马甲曝光. 保安发工资.

## 关键台词
- "保安是我发工资的"

## 拍摄建议
(略)

## 与下集衔接
(略)

# 第 7 集: 标题七

## 场景信息
Conference

## 剧情推进 (60 秒内)
会议. 周医生招供. 求婚.

## 关键台词
- "嫁给我"

## 拍摄建议
(略)

## 与下集衔接
(略)

# 第 8 集: 标题八

## 场景信息
Garden

## 剧情推进 (60 秒内)
花园. 调香大赛. 第二季钩子.

## 关键台词
- "我会等你"

## 拍摄建议
(略)

## 与下集衔接
(略)
"""


SERIES_JSON = {
    "title": "测试剧",
    "genre": "霸总",
    "total_episodes": 8,
    "single_episode_sec": 60,
    "aspect_ratio": "9:16",
    "paywall_episodes": [6],
    "character_library": [
        {"name": "林念安", "gender": "female", "age": 22,
         "look_desc": "黑色马尾辫", "voice_key": "female-02"},
        {"name": "顾司琛", "gender": "male", "age": 28,
         "look_desc": "深色西装", "voice_key": "male-01"},
    ],
    "source_script": "/fake/path/霸总_完整8集_输出.md",
}


class TestSplitEpisodes(unittest.TestCase):
    def setUp(self):
        self.tmpdir = Path(tempfile.mkdtemp())
        self.source = self.tmpdir / "source.md"
        self.source.write_text(SOURCE_MD, encoding="utf-8")
        self.series_root = self.tmpdir / "test_series"
        self.series_root.mkdir()

    def test_split_8_episodes_from_source(self):
        r"""正则 ^# 第 (\d+) 集: 切 8 段"""
        result = episode_splitter.split_series(
            source_md=self.source,
            series_root=self.series_root,
            series_json=SERIES_JSON,
        )
        self.assertEqual(result["episodes_split"], 8)
        self.assertEqual(result["errors"], [])

    def test_5_subsections_per_episode(self):
        """每集 5 个 ## 段都提取"""
        # ep01 应该能从 SOURCE_MD 切出来 5 个 ## 子段
        blocks = episode_splitter._split_into_episode_blocks(SOURCE_MD)
        self.assertEqual(len(blocks), 8)
        ep1 = blocks[1]
        # 5 个 ## 段: 场景信息/剧情推进 (60 秒内)/关键台词/拍摄建议/与下集衔接
        self.assertIn("## 场景信息", ep1)
        self.assertIn("## 剧情推进 (60 秒内)", ep1)
        self.assertIn("## 关键台词", ep1)
        self.assertIn("## 拍摄建议", ep1)
        self.assertIn("## 与下集衔接", ep1)

    def test_emit_3_files_per_episode(self):
        """ep01/script.md + scenes.yaml + voices.json 都存在"""
        episode_splitter.split_series(
            source_md=self.source,
            series_root=self.series_root,
            series_json=SERIES_JSON,
        )
        ep01 = self.series_root / "ep01"
        self.assertTrue((ep01 / "script.md").exists())
        self.assertTrue((ep01 / "scenes.yaml").exists())
        self.assertTrue((ep01 / "voices.json").exists())

    def test_force_false_skips_existing(self):
        """已存在的 ep 不覆盖 (force=False)"""
        # 第一次跑
        episode_splitter.split_series(
            source_md=self.source,
            series_root=self.series_root,
            series_json=SERIES_JSON,
        )
        ep01_script = self.series_root / "ep01" / "script.md"
        original = ep01_script.read_text(encoding="utf-8")

        # 修改源文件 (加新内容), 再跑 force=False
        new_source = SOURCE_MD + "\n# 第 9 集: 新增\n\n## 场景信息\nx\n"
        self.source.write_text(new_source, encoding="utf-8")
        result = episode_splitter.split_series(
            source_md=self.source,
            series_root=self.series_root,
            series_json=SERIES_JSON,
            force=False,
        )
        # ep01 不被覆盖
        self.assertEqual(ep01_script.read_text(encoding="utf-8"), original)

    def test_missing_source_returns_errors(self):
        """源文件不存在返回 errors"""
        result = episode_splitter.split_series(
            source_md=Path("/nonexistent/source.md"),
            series_root=self.series_root,
            series_json=SERIES_JSON,
        )
        self.assertEqual(result["episodes_split"], 0)
        self.assertGreater(len(result["errors"]), 0)


if __name__ == "__main__":
    unittest.main()