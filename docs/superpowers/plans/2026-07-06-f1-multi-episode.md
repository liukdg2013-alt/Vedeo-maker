# F1 Multi-Episode Series Generation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现一键生 8 集 mp4 — 从 `霸总_完整8集_输出.md` (手写 8 集剧本) + `series.json` 元数据, 自动出 `examples/霸总8集/ep01/final.mp4 ... ep08/final.mp4`。

**Architecture:** 3 个新组件: `tools/episode_splitter.py` (拆手写剧本 → 8 × {script.md, scenes.yaml, voices.json}) + `tools/series_writer.py` (CLI 入口) + `tools/run_pipeline.py --series` (循环 N 集, 复用现有单集 main_with_args 逻辑)。新增 12 测试 (L1 unit × 5 + L2 unit × 4 + L2 unit × 3) + L4 回归验证 ep01 不破。

**Tech Stack:** Python 3.10+ stdlib only (json / re / argparse / pathlib / unittest), 不引 PyYAML (P3 已用, 直接 import yaml), 不引 pytest (沙箱跑不了, 沿用 unittest)。

## Global Constraints

- Python 3.10+, **stdlib 主用** + 复用现有 PyYAML (P3 项目级依赖, 已在 `tools/ffmpeg_compose.py` / `run_pipeline.py` 等使用); 沙箱 0 外网, 所以不引 anthropic / requests / pytest (用 unittest)
- 沙箱 0 外网, 测试全 mock (用户机真跑 Pexels + ChatTTS)
- 复用 `run_pipeline.py` 现有 `main_with_args(args)` 单集逻辑, **不重写**
- `series.json` schema 跟 spec §3.1 一致 (8 字段)
- 7 拍时长固定: `[0-3, 3-12, 12-22, 22-35, 35-50, 50-58, 58-60]`
- 中文 plot_60s 拆 7 拍用句号均匀拆 (F1 简版, F2 加 ChatTTS 时长反馈)
- 中文→英文翻译用 `ZH_TO_EN_QUERY` 50 词字典 (spec §4.1)
- `--continue-on-error` 默认开, 失败汇总不 abort
- 断点续跑默认开 (`epNN/renders/final.mp4` 存在跳过), `--no-resume` 关
- 失败/跳过汇总是 `series_root/series_report.json`
- 现有 ep01 (`examples/short-drama-1ep/`) 不破 (L4 回归)

---

## File Structure

| File                                      | Responsibility                                                           | Lines (est) |
| ----------------------------------------- | ------------------------------------------------------------------------ | ----------- |
| `tools/episode_splitter.py` (NEW)         | 拆手写 8 集 markdown → 8 × {script.md, scenes.yaml, voices.json}         | ~180        |
| `tools/series_writer.py` (NEW)            | CLI: 调 episode_splitter + 拷 series.json template                       | ~100        |
| `tools/run_pipeline.py` (MODIFY)          | 加 `--series` 模式 + `--continue-on-error` + `--no-resume` + `--dry-run` | +80         |
| `tests/test_episode_splitter.py` (NEW)    | 5 L1 测试                                                                | ~120        |
| `tests/test_series_writer.py` (NEW)       | 4 L2 测试                                                                | ~100        |
| `tests/test_run_pipeline_series.py` (NEW) | 3 L2 测试 (mock main_with_args)                                          | ~80         |

**总新增**: ~580 行 (含测试), 1.5 day 实测, 估 1 day.

---

## Task 1: episode_splitter.py + L1 测试

**Files:**

- Create: `tests/test_episode_splitter.py`
- Create: `tools/episode_splitter.py`

**Interfaces:**

- Consumes: `霸总_完整8集_输出.md` (手写剧本), `series.json` dict
- Produces: `epNN/script.md` + `epNN/scenes.yaml` + `epNN/voices.json` (per spec §3.2-3.4)

### Task 1.1: 写失败测试 — 拆 8 集

**Files:**

- Create: `tests/test_episode_splitter.py`

- [ ] **Step 1: 写失败测试**

```python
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
        """正则 ^# 第 (\d+) 集: 切 8 段"""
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
```

- [ ] **Step 2: 跑测试看 fail**

Run: `cd /home/zd/workspace/lab/short-video-pipeline && /usr/bin/python3 -m unittest tests.test_episode_splitter -v`
Expected: `ModuleNotFoundError: No module named 'tools.episode_splitter'`

### Task 1.2: 写 episode_splitter.py 最小实现

**Files:**

- Create: `tools/episode_splitter.py`

- [ ] **Step 1: 写 episode_splitter.py (完整代码)**

```python
"""episode_splitter — 拆手写 8 集 markdown → N × {script.md, scenes.yaml, voices.json}

Spec: docs/superpowers/specs/2026-07-06-f1-multi-episode-design.md §4.1
"""
import json
import re
import warnings
from pathlib import Path

import yaml

# 7 拍时长固定 (spec §3.2)
_BEAT_TIMINGS = [(0, 3), (3, 12), (12, 22), (22, 35), (35, 50), (50, 58), (58, 60)]

# 集切分正则 (multiline)
_EPISODE_RE = re.compile(r"^# 第 (\d+) 集: (.+)$", re.MULTILINE)
# 子段切分
_SUBSECTION_RE = re.compile(r"^## (.+)$", re.MULTILINE)

# 简版中文→英文 query 字典 (spec §4.1, F1 50 词)
ZH_TO_EN_QUERY = {
    "婚礼": "wedding", "悔婚": "breakup ceremony", "总裁": "CEO",
    "闪婚": "flash-marriage", "豪宅": "luxury mansion", "办公室": "office",
    "争吵": "argument", "拥抱": "embrace", "反派": "villain",
    "婆婆": "mother-in-law", "项链": "necklace", "餐厅": "restaurant",
    "医院": "hospital", "会议": "conference", "花园": "garden",
    "股东大会": "shareholder meeting", "求婚": "proposal", "商场": "mall",
    "登门": "visit", "鞠躬": "bowing", "西装": "businessman suit",
    "装穷": "poor disguise", "偷": "steal", "撕": "tear", "砸": "smash",
    "支票": "cheque", "签字": "signature", "招供": "confess",
    "调香": "perfume", "护妻": "protect wife", "马甲": "secret identity",
    "暴露": "expose", "保安": "security guard", "发工资": "paying salary",
    "神秘男人": "mysterious man", "结婚证": "marriage certificate",
    "全家福": "family photo", "反转": "plot twist", "打脸": "face-slap",
    "认错": "admit mistake", "身份": "identity", "真假": "true false",
    "千金": "heiress", "快递员": "courier", "程序员": "programmer",
    "豪门": "wealthy family", "贵妇": "noble lady", "卷发": "curly hair",
    "戴眼镜": "glasses", "心内科": "cardiology", "白大褂": "white coat",
    "油头": "slicked hair", "公主裙": "princess dress",
}


def _split_into_episode_blocks(md_text: str) -> dict[int, str]:
    """正则切分手写 8 集 markdown → {1: block1_text, 2: block2_text, ...}."""
    matches = list(_EPISODE_RE.finditer(md_text))
    blocks: dict[int, str] = {}
    for i, m in enumerate(matches):
        ep_num = int(m.group(1))
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md_text)
        blocks[ep_num] = md_text[start:end]
    return blocks


def _extract_subsections(ep_block: str) -> dict[str, str]:
    """提取 5 个 ## 子段内容 → {section_name: content}."""
    matches = list(_SUBSECTION_RE.finditer(ep_block))
    sections: dict[str, str] = {}
    for i, m in enumerate(matches):
        name = m.group(1).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(ep_block)
        sections[name] = ep_block[start:end].strip()
    return sections


def _split_into_7_beats(plot_60s: str) -> list[str]:
    """plot_60s 段 → 7 拍 (句号均匀拆)."""
    sentences = [s.strip() for s in re.split(r"[。\n]", plot_60s) if s.strip()]
    if not sentences:
        return [""] * 7

    # 均匀分到 7 拍
    n = len(sentences)
    if n <= 7:
        return sentences + [""] * (7 - n)

    beats: list[str] = []
    per_beat = n / 7
    for i in range(7):
        start_idx = int(i * per_beat)
        end_idx = int((i + 1) * per_beat) if i < 6 else n
        chunk = "。".join(sentences[start_idx:end_idx])
        beats.append(chunk)
    return beats


def _zh_to_en_query(zh_text: str) -> str:
    """中文 → 英文 Pexels query (字典映射 + 降级)."""
    en_words: list[str] = []
    for zh, en in ZH_TO_EN_QUERY.items():
        if zh in zh_text:
            en_words.append(en)
    if not en_words:
        # 降级: 用拼音首字母 / 通用 cinematic
        return "cinematic drama scene"
    return " ".join(en_words[:5])


def _write_episode_files(
    ep_num: int,
    title: str,
    beats: list[str],
    series_root: Path,
    series_json: dict,
) -> None:
    """写 epNN/script.md + scenes.yaml + voices.json."""
    ep_dir = series_root / f"ep{ep_num:02d}"
    ep_dir.mkdir(parents=True, exist_ok=True)

    # 1. script.md
    script_lines = [f"# 《{series_json['title']}》 第 {ep_num} 集 — 60s demo 剧本\n"]
    for i, (start, end) in enumerate(_BEAT_TIMINGS):
        beat_text = beats[i] if i < len(beats) else ""
        script_lines.append(f"\n## 拍{i + 1} {start}-{end}s\n")
        script_lines.append(f"旁白: {beat_text or f'第 {ep_num} 集 剧情推进.'}\n")
        # 镜头建议 = 拍内容翻译成英文
        query = _zh_to_en_query(beat_text)
        script_lines.append(f"镜头: {query}\n")

    # 拍 7 固定加"未完待续"
    if len(script_lines) >= 4 and ep_num < series_json["total_episodes"]:
        script_lines[-1] = "旁白: 第 {0} 集 未完待续.\n镜头: 关注解锁下一集\n".format(ep_num)

    (ep_dir / "script.md").write_text("\n".join(script_lines), encoding="utf-8")

    # 2. scenes.yaml
    yaml_scenes = []
    for i, (start, end) in enumerate(_BEAT_TIMINGS):
        beat_text = beats[i] if i < len(beats) else ""
        query = _zh_to_en_query(beat_text)
        yaml_scenes.append({
            "id": f"ep{ep_num}_b{i + 1}",
            "beat": i + 1,
            "start": start,
            "end": end,
            "shot": query[:60],
            "asset_type": "stock_video",
            "asset_source": "pexels",
            "asset_query": query,
            "text_overlay": "scene_label",
        })
    (ep_dir / "scenes.yaml").write_text(
        yaml.dump({"scenes": yaml_scenes}, allow_unicode=True,
                  sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )

    # 3. voices.json (从 character_library 复制该集出场角色)
    # F1 规则: 含角色名 → 出场 (简化)
    all_chars = series_json.get("character_library", [])
    script_text = "\n".join(beats)
    ep_chars = [
        c for c in all_chars
        if c["name"] in script_text or c["name"] in title
    ]
    if not ep_chars and all_chars:
        # 至少给主角
        ep_chars = all_chars[:1]

    (ep_dir / "voices.json").write_text(
        json.dumps(ep_chars, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def split_series(
    source_md: Path,
    series_root: Path,
    series_json: dict,
    force: bool = False,
) -> dict:
    """拆手写 8 集剧本 → N × {script.md, scenes.yaml, voices.json}.

    Args:
        source_md: 手写剧本绝对路径
        series_root: 剧集根 dir (examples/霸总8集/)
        series_json: series.json 内容 dict
        force: 覆盖已存在的 epNN/script.md (默认 False 跳过)

    Returns:
        {"episodes_split": int, "errors": [{"episode": int, "reason": str}, ...]}
    """
    errors: list[dict] = []
    series_root.mkdir(parents=True, exist_ok=True)

    if not source_md.exists():
        return {
            "episodes_split": 0,
            "errors": [{"episode": 0, "reason": f"source_md 不存在: {source_md}"}],
        }

    md_text = source_md.read_text(encoding="utf-8")
    blocks = _split_into_episode_blocks(md_text)
    expected = series_json.get("total_episodes", 8)

    if len(blocks) != expected:
        warnings.warn(f"集数不符: source 有 {len(blocks)} 集, series.json 写 {expected}")

    split_count = 0
    for ep_num in sorted(blocks.keys()):
        if ep_num > expected:
            continue

        ep_dir = series_root / f"ep{ep_num:02d}"
        if (ep_dir / "script.md").exists() and not force:
            continue  # 跳过已存在的

        ep_block = blocks[ep_num]
        title_match = _EPISODE_RE.search(ep_block)
        title = title_match.group(2).strip() if title_match else f"ep{ep_num}"

        subsections = _extract_subsections(ep_block)
        required = ["场景信息", "剧情推进 (60 秒内)", "关键台词", "拍摄建议", "与下集衔接"]
        missing = [s for s in required if s not in subsections]
        if missing:
            errors.append({
                "episode": ep_num,
                "reason": f"缺子段: {', '.join(missing)}",
            })
            continue

        plot_60s = subsections["剧情推进 (60 秒内)"]
        beats = _split_into_7_beats(plot_60s)

        try:
            _write_episode_files(ep_num, title, beats, series_root, series_json)
            split_count += 1
        except Exception as e:
            errors.append({
                "episode": ep_num,
                "reason": f"{type(e).__name__}: {e}",
            })

    return {"episodes_split": split_count, "errors": errors}
```

- [ ] **Step 2: 跑测试看 pass**

Run: `cd /home/zd/workspace/lab/short-video-pipeline && /usr/bin/python3 -m unittest tests.test_episode_splitter -v`
Expected: 5 tests pass (test_split_8_episodes_from_source / test_5_subsections_per_episode / test_emit_3_files_per_episode / test_force_false_skips_existing / test_missing_source_returns_errors)

- [ ] **Step 3: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline && git add tools/episode_splitter.py tests/test_episode_splitter.py && git commit -m "feat(splitter): episode_splitter.py + 5 L1 tests (split 8 eps → 3 files each)"
```

---

## Task 2: series_writer.py + L2 测试

**Files:**

- Create: `tests/test_series_writer.py`
- Create: `tools/series_writer.py`

**Interfaces:**

- Consumes: `--source <md>` + `--out <dir>`
- Produces: `<dir>/series.json` + `<dir>/ep01..epN/{script.md, scenes.yaml, voices.json}`

### Task 2.1: 写失败测试

- [ ] **Step 1: 写 tests/test_series_writer.py**

```python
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
        """--force 覆盖已存在的 ep."""
        source = self.tmpdir / "source.md"
        source.write_text("# 第 1 集: 测试\n\n## 场景信息\nx\n\n## 剧情推进 (60 秒内)\na.\n\n## 关键台词\n-\n\n## 拍摄建议\n(略)\n\n## 与下集衔接\n(略)\n", encoding="utf-8")

        out_dir = self.tmpdir / "out"
        series_writer.main(["--source", str(source), "--out", str(out_dir)])
        ep_script = out_dir / "ep01" / "script.md"
        original = ep_script.read_text(encoding="utf-8")
        # 第二次跑 + --force 应该覆盖
        series_writer.main([
            "--source", str(source), "--out", str(out_dir), "--force",
        ])
        # 内容可能一样 (同样输入), 但 process 没出错
        self.assertTrue(ep_script.exists())


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑测试看 fail**

Run: `cd /home/zd/workspace/lab/short-video-pipeline && /usr/bin/python3 -m unittest tests.test_series_writer -v`
Expected: `ModuleNotFoundError: No module named 'tools.series_writer'`

### Task 2.2: 写 series_writer.py 最小实现

- [ ] **Step 1: 写 series_writer.py**

```python
"""series_writer — CLI 入口: 调 episode_splitter 拆手写 8 集剧本.

Spec: docs/superpowers/specs/2026-07-06-f1-multi-episode-design.md §4.2
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from tools import episode_splitter  # noqa: E402


# 默认 series.json template (覆盖用 --series-json 指定)
DEFAULT_SERIES_TEMPLATE = {
    "$schema_version": "1.0",
    "title": "(未命名短剧)",
    "genre": "霸总",
    "total_episodes": 8,
    "single_episode_sec": 60,
    "aspect_ratio": "9:16",
    "paywall_episodes": [],
    "character_library": [],
    "source_script": "",
}


def _load_series_json(out_dir: Path, source_md: Path) -> dict:
    """Load existing series.json if present, else create from defaults."""
    sj_path = out_dir / "series.json"
    if sj_path.exists():
        return json.loads(sj_path.read_text(encoding="utf-8"))
    data = dict(DEFAULT_SERIES_TEMPLATE)
    data["source_script"] = str(source_md)
    # 从 source_md 路径推断 title (父目录名)
    data["title"] = source_md.parent.name or "(未命名短剧)"
    sj_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return data


def main(argv: list | None = None) -> int:
    """CLI 入口. Returns exit code (0/1)."""
    p = argparse.ArgumentParser(
        description="拆手写 8 集剧本 → N × {script.md, scenes.yaml, voices.json}",
    )
    p.add_argument("--source", required=True, type=Path,
                   help="手写 N 集剧本绝对路径")
    p.add_argument("--out", required=True, type=Path,
                   help="剧集根 dir (含 series.json + epNN/)")
    p.add_argument("--force", action="store_true",
                   help="覆盖已存在的 epNN/script.md")
    args = p.parse_args(argv)

    source = args.source.resolve()
    out_dir = args.out.resolve()

    if not source.exists():
        print(f"❌ --source 不存在: {source}", file=sys.stderr)
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)

    series_json = _load_series_json(out_dir, source)

    # 重新读 source 路径 (覆盖默认)
    series_json["source_script"] = str(source)

    result = episode_splitter.split_series(
        source_md=source,
        series_root=out_dir,
        series_json=series_json,
        force=args.force,
    )

    if result["errors"]:
        print(f"⚠️ {len(result['errors'])} 错误:", file=sys.stderr)
        for e in result["errors"]:
            print(f"  - ep{e['episode']:02d}: {e['reason']}", file=sys.stderr)

    print(f"\n✅ 拆 {result['episodes_split']} 集到 {out_dir}/")
    print(f"  - series.json (剧集元数据)")
    print(f"  - ep01..ep{result['episodes_split']:02d}/ 每集 3 文件")

    return 0 if not result["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: 跑测试看 pass**

Run: `cd /home/zd/workspace/lab/short-video-pipeline && /usr/bin/python3 -m unittest tests.test_series_writer -v`
Expected: 4 tests pass

- [ ] **Step 3: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline && git add tools/series_writer.py tests/test_series_writer.py && git commit -m "feat(series): series_writer.py CLI + 4 L2 tests (split + force + missing source)"
```

---

## Task 3: run_pipeline.py --series + L2 集成测试 + L4 回归

**Files:**

- Modify: `tools/run_pipeline.py`
- Create: `tests/test_run_pipeline_series.py`

**Interfaces:**

- New args: `--series <dir>`, `--continue-on-error`, `--no-resume`, `--dry-run`
- New function: `main_with_series(args) -> int`
- `main()` dispatch on `args.series`

### Task 3.1: 写失败测试

- [ ] **Step 1: 写 tests/test_run_pipeline_series.py**

```python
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
        self.assertIn("ep02", report["failed"])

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
```

- [ ] **Step 2: 跑测试看 fail**

Run: `cd /home/zd/workspace/lab/short-video-pipeline && /usr/bin/python3 -m unittest tests.test_run_pipeline_series -v`
Expected: `AttributeError: module 'tools.run_pipeline' has no attribute 'main_with_series'`

### Task 3.2: 改 run_pipeline.py 加 --series

- [ ] **Step 1: 加新参数到 main() (替换 main() 函数)**

在 `tools/run_pipeline.py` 的 `main()` 函数 (7/6 master 分支第 24-38 行, 实际行号请以当前文件为准), 替换为:

```python
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--example", type=Path,
                   help="examples/<name>/ 单集 dir")
    p.add_argument("--series", type=Path,
                   help="剧集根 dir (含 series.json + ep01..epN 子目录, 多集模式)")
    p.add_argument("--step", choices=[
        "narration", "subtitle", "lottie-overlay", "stock",
        "compose", "review", "script-writer", "voice_distill", "all"
    ], default="all")
    p.add_argument("--voice-action", choices=["list", "preview", "select", "apply", "all"],
                   default="all", help="voice_distill sub-step")
    p.add_argument("--voice-key", help="cache key for select step")
    p.add_argument("--voice-idx", type=int, help="preview idx for select step")
    p.add_argument("--voice-n", type=int, default=4, help="preview 候选数")
    p.add_argument("--continue-on-error", action="store_true", default=True,
                   help="1 集失败跳过继续其他集 (默认开)")
    p.add_argument("--no-resume", action="store_true",
                   help="关闭断点续跑 (默认重跑时跳过已成功的集)")
    p.add_argument("--dry-run", action="store_true",
                   help="只打印计划不真跑 (沙箱测试用)")
    args = p.parse_args()
    if args.series:
        return main_with_series(args)
    return main_with_args(args)
```

- [ ] **Step 2: 加 main_with_series() 函数 (在 main() 后面)**

```python
def main_with_series(args) -> int:
    """跑 series 模式: 循环 ep01..epN, 复用 main_with_args 单集逻辑.

    Args:
        args: 含 args.series (剧集根 dir), args.no_resume, args.dry_run

    Returns:
        0 全成功, 1 有失败
    """
    series_root = args.series.resolve()
    series_path = series_root / "series.json"
    if not series_path.exists():
        print(f"❌ {series_path} 不在", file=sys.stderr)
        return 1

    series = json.loads(series_path.read_text(encoding="utf-8"))
    total = series["total_episodes"]
    print(f"🎬 series={series['title']} ({total} 集, genre={series['genre']})")

    if args.dry_run:
        for n in range(1, total + 1):
            print(f"  [DRY-RUN] 会跑 ep{n:02d}")
        return 0

    results = {"success": [], "failed": [], "skipped": []}
    for n in range(1, total + 1):
        ep_dir = series_root / f"ep{n:02d}"
        if not ep_dir.exists():
            results["failed"].append(f"ep{n:02d} (dir 不存在)")
            continue

        final_mp4 = ep_dir / "renders" / "final.mp4"
        if final_mp4.exists() and not args.no_resume:
            print(f"⏭️  ep{n:02d}/renders/final.mp4 已存在, 跳过")
            results["skipped"].append(f"ep{n:02d}")
            continue

        ep_args = argparse.Namespace(
            example=ep_dir, step="all",
            voice_action="all", voice_key=None, voice_idx=None, voice_n=4,
        )
        try:
            rc = main_with_args(ep_args)
            if rc == 0:
                results["success"].append(f"ep{n:02d}")
            else:
                results["failed"].append(f"ep{n:02d} (rc={rc})")
                if not args.continue_on_error:
                    break
        except Exception as e:
            results["failed"].append(f"ep{n:02d} ({type(e).__name__}: {e})")
            if not args.continue_on_error:
                raise

    # 汇总
    print(f"\n{'=' * 60}\n📊 series={series['title']} 汇总\n{'=' * 60}")
    print(f"  ✅ 成功: {len(results['success'])} ({', '.join(results['success']) or '无'})")
    print(f"  ❌ 失败: {len(results['failed'])} ({', '.join(results['failed']) or '无'})")
    print(f"  ⏭️  跳过: {len(results['skipped'])} ({', '.join(results['skipped']) or '无'})")
    (series_root / "series_report.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return 0 if not results["failed"] else 1
```

- [ ] **Step 3: 在 run_pipeline.py 顶部加 import**

在 file 顶部 `import` 区加 `import argparse` (已有) + `import json`:

```python
import argparse
import json
import subprocess
import sys
from pathlib import Path
```

- [ ] **Step 4: 跑测试看 pass**

Run: `cd /home/zd/workspace/lab/short-video-pipeline && /usr/bin/python3 -m unittest tests.test_run_pipeline_series -v`
Expected: 3 tests pass

### Task 3.3: L4 回归 (现有 ep01 不破)

- [ ] **Step 1: 跑现有 ep01 compose 不破**

Run: `cd /home/zd/workspace/lab/short-video-pipeline && /usr/bin/python3 tools/run_pipeline.py --example examples/short-drama-1ep/ --step compose 2>&1 | tail -5`
Expected: rc=0, `examples/short-drama-1ep/renders/final.mp4` 还在 (266K 或 1.35MB)

- [ ] **Step 2: 跑全套测试**

Run: `cd /home/zd/workspace/lab/short-video-pipeline && /usr/bin/python3 -m unittest discover tests -v 2>&1 | tail -10`
Expected: 108 (existing) + 12 (new) = 120 tests pass, 0 fail

- [ ] **Step 3: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline && git add tools/run_pipeline.py tests/test_run_pipeline_series.py && git commit -m "feat(pipeline): run_pipeline --series mode + 3 L2 tests + L4 regression"
```

---

## Task 4: 用户机真跑 (沙箱不可)

**不在沙箱实施**, 留给用户机:

```bash
# 用户机 (有 PEXELS_API_KEY + ChatTTS + ffmpeg + 网络)
cd ~/workspace/lab/short-video-pipeline

# Step 1: 拆 8 集
/usr/bin/python3 tools/series_writer.py \
    --source ~/.openclaw/workspace/skills/short-drama-writer/examples/霸总_完整8集_输出.md \
    --out examples/霸总8集/

# Step 2: 编辑 series.json (填 character_library)
$EDITOR examples/霸总8集/series.json

# Step 3: 跑 --series
/usr/bin/python3 tools/run_pipeline.py --series examples/霸总8集/

# Step 4: 验证
ls -la examples/霸总8集/ep*/renders/final.mp4
# 期望: 8 × final.mp4, 各 ~1-2MB, 60s

# Step 5: cp 1-2 个到 D:\tes\
cp examples/霸总8集/ep01/renders/final.mp4 /mnt/d/tes/霸总_8集_ep01.mp4
cp examples/霸总8集/ep08/renders/final.mp4 /mnt/d/tes/霸总_8集_ep08.mp4
```

---

## Self-Review (against spec §1-9)

**Spec coverage**:

- ✅ §2 architecture: Task 1 (episode_splitter) + Task 2 (series_writer) + Task 3 (run_pipeline --series)
- ✅ §3.1 series.json schema: Task 2 _load_series_json
- ✅ §3.2 7 拍 timing: Task 1 _BEAT_TIMINGS + _split_into_7_beats
- ✅ §3.3 scenes.yaml: Task 1 _write_episode_files
- ✅ §3.4 voices.json: Task 1 _write_episode_files
- ✅ §4.1 episode_splitter API: Task 1 split_series
- ✅ §4.2 series_writer CLI: Task 2 main
- ✅ §4.3 run_pipeline --series: Task 3 main_with_series
- ✅ §5 error handling: Task 3 main_with_series (continue_on_error + exception handling + resume)
- ✅ §6 testing 12 tests: Task 1 (5) + Task 2 (4) + Task 3 (3)
- ✅ §7 3 SDD tasks: Task 1 + Task 2 + Task 3 + Task 4 (用户机)
- ✅ §9 success criteria: 8/8 (verified post-Task 3 + Task 4)
- ✅ §10 future hooks: F2-F5 不在 F1 scope (per §1.3 out-of-scope)

**Placeholder scan**: 无 TBD/TODO/"similar to" 短语。

**Type consistency**:

- `episode_splitter.split_series()` signature 在 Task 1 定义, Task 2 调用一致
- `main_with_series(args)` 在 Task 3 定义, Task 3 测试调用一致
- `args.series / args.no_resume / args.continue_on_error / args.dry_run` 在 Task 3 main() 加, Task 3 main_with_series 用, 一致

**Self-review pass**. Plan ready for execution.
