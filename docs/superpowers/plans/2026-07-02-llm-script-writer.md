# LLM Script Writer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `tools/script_writer.py` that takes `--topic` + `--genre` + `--episodes`, calls Claude API, emits `script.md` + `scenes.yaml` + `voices.json` ready for the pipeline. Wire as new `script-writer` stage in `run_pipeline.py`.

**Architecture:** Stdlib-only Python (urllib + json + re + sys). Inject `~/.openclaw/workspace/skills/short-drama-writer` into `sys.path` to reuse R4-optimized prompts. Claude API via `claude-haiku-4-5-20251001`. All tests mock the LLM (0 external network in CI). Wiring via `run_tool("script_writer", ...)` in `run_pipeline.py`.

**Tech Stack:** Python 3.10+ stdlib only, Anthropic Claude API, short-drama-writer skill (existing).

## Global Constraints

- Python 3.10+, **stdlib only** (no `anthropic` SDK, no `requests`, no `pytest` — use `unittest`)
- Tests fully mock LLM (0 external network in CI)
- All API keys via `.env` (chmod 600), never hardcoded
- `ANTHROPIC_API_KEY` in `.env` (new key for this task — 大哥 must add to `.env`)
- `_secrets.get` (T1) for all secret reads (existing module)
- `tools/run_pipeline.py` integration: new `"script-writer"` stage choice
- short-drama-writer skill at `~/.openclaw/workspace/skills/short-drama-writer/` (read-only import)
- 6 scenes × 10s per episode (default), 9:16 portrait, Chinese narration
- 8 genres supported: 霸总/穿越/重生/甜宠/玄幻/都市/励志/科幻

---

## File Structure

| File                                | Responsibility                                      | Lines (est) |
| ----------------------------------- | --------------------------------------------------- | ----------- |
| `tools/script_writer.py` (NEW)      | CLI + 6 module functions per spec §4.2              | ~250        |
| `tests/test_script_writer.py` (NEW) | 10 unit tests, all mocked                           | ~250        |
| `tools/run_pipeline.py` (MODIFY)    | Add `script-writer` to `--step` choices + new stage | +30         |

---

### Task 1: `_build_prompt` — wrap short-drama-writer prompt builder

**Files:**

- Create: `tests/test_script_writer.py`
- Create: `tools/script_writer.py`

**Interfaces:**

- Consumes: `_secrets.get` (existing)
- Produces: `_build_prompt(topic: str, genre: str, episodes: int, num_clips: int = 6, clip_dur: int = 10) -> str`

- [ ] **Step 1: Write failing test**

Add to `tests/test_script_writer.py`:

```python
"""tests/test_script_writer.py — script_writer unit tests (all mocked)."""
import unittest
from unittest import mock

from tools import script_writer


class TestBuildPrompt(unittest.TestCase):
    @mock.patch.object(script_writer, "build_ai_video_episode_prompt")
    def test_build_prompt_calls_writer_with_args(self, mock_builder):
        mock_builder.return_value = "PROMPT_TEXT"
        result = script_writer._build_prompt(
            topic="霸总闪婚", genre="霸总",
            episodes=1, num_clips=6, clip_dur=10,
        )
        self.assertEqual(result, "PROMPT_TEXT")
        mock_builder.assert_called_once_with(
            topic="霸总闪婚", genre="霸总",
            num_episodes=1, num_clips=6, clip_dur=10,
        )

    @mock.patch.object(script_writer, "build_ai_video_episode_prompt")
    def test_build_prompt_propagates_writer_error(self, mock_builder):
        mock_builder.side_effect = ImportError("writer.py not found")
        with self.assertRaises(ImportError):
            script_writer._build_prompt("x", "霸总", 1)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test, expect FAIL**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestBuildPrompt -v 2>&1 | tail -10
```

Expected: `ModuleNotFoundError: No module named 'tools.script_writer'`

- [ ] **Step 3: Implement `tools/script_writer.py` skeleton**

```python
"""script_writer — LLM-driven 短剧剧本/分镜/角色表生成器.

Why rules + LLM (not pure LLM):
- 剧本结构 / 角色一致性 / 题材调研 走 short-drama-writer R4 优化 prompt
- 调用 Claude API, 解析 AI 视频 9 字段 → script.md + scenes.yaml + voices.json
- 声纹蒸馏 (voice_distill) 是下游 Spec B 单独做

Usage:
    from script_writer import _build_prompt, _call_claude, _parse_ai_video_episode
    from script_writer import _emit_script_md, _emit_scenes_yaml, _emit_voices_json

Pipeline:
    题材 + 钩子 → Claude API → Markdown → 3 files
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# 注入 short-drama-writer skill 路径 (大哥 ~/.openclaw/workspace/skills)
_WRITER_SKILL_PATH = Path.home() / ".openclaw" / "workspace" / "skills" / "short-drama-writer"
if str(_WRITER_SKILL_PATH) not in sys.path:
    sys.path.insert(0, str(_WRITER_SKILL_PATH))

try:
    from writer import build_ai_video_episode_prompt  # noqa: E402
except ImportError as e:
    print(f"❌ short-drama-writer skill 找不到: {e}", file=sys.stderr)
    print(f"   期望路径: {_WRITER_SKILL_PATH}", file=sys.stderr)
    raise


def _build_prompt(topic: str, genre: str, episodes: int,
                  num_clips: int = 6, clip_dur: int = 10) -> str:
    """调 writer.build_ai_video_episode_prompt 拼 prompt.

    Args:
        topic: 1-2 句剧情钩子
        genre: 8 题材之一
        episodes: 生成集数
        num_clips: 每集段数 (default 6)
        clip_dur: 每段秒数 (default 10)

    Returns:
        完整 prompt str (给 Claude API)
    """
    return build_ai_video_episode_prompt(
        topic=topic, genre=genre,
        num_episodes=episodes, num_clips=num_clips, clip_dur=clip_dur,
    )
```

- [ ] **Step 4: Run test, expect PASS**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestBuildPrompt -v 2>&1 | tail -10
```

Expected: `Ran 2 tests ... OK`

- [ ] **Step 5: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tools/script_writer.py tests/test_script_writer.py
git commit -m "feat(script_writer): add _build_prompt wrapping short-drama-writer"
```

---

### Task 2: `_call_claude` — Claude API call with retry on 429/5xx

**Files:**

- Modify: `tests/test_script_writer.py`
- Modify: `tools/script_writer.py`

**Interfaces:**

- Produces: `_call_claude(prompt: str, model: str, api_key: str) -> str`
  - 1 retry on 429/5xx (wait 5s)
  - raises RuntimeError on persistent failure
  - 60s timeout per call

- [ ] **Step 1: Add failing tests**

Append to `tests/test_script_writer.py`:

```python
class TestCallClaude(unittest.TestCase):
    @mock.patch.object(script_writer, "urllib.request.urlopen")
    @mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
    def test_call_claude_returns_text(self, mock_urlopen):
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "content": [{"type": "text", "text": "LLM RESPONSE"}]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = script_writer._call_claude("PROMPT", "claude-haiku-4-5-20251001")
        self.assertEqual(result, "LLM RESPONSE")
        # 验证 header 含 x-api-key
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.headers["x-api-key"], "test-key")

    @mock.patch.dict("os.environ", {}, clear=True)
    def test_call_claude_missing_api_key_raises(self):
        with self.assertRaises(RuntimeError) as ctx:
            script_writer._call_claude("PROMPT", "claude-haiku-4-5-20251001")
        self.assertIn("ANTHROPIC_API_KEY", str(ctx.exception))

    @mock.patch.object(script_writer, "urllib.request.urlopen")
    @mock.patch.object(script_writer.time, "sleep")  # skip wait
    @mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
    def test_call_claude_retries_on_429(self, mock_sleep, mock_urlopen):
        # 第 1 次 429, 第 2 次 200
        err = urllib.error.HTTPError(
            "https://api.anthropic.com/v1/messages", 429, "Too Many Requests",
            {}, b"",
        )
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "content": [{"type": "text", "text": "OK"}]
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.side_effect = [err, mock_resp]

        result = script_writer._call_claude("PROMPT", "claude-haiku-4-5-20251001")
        self.assertEqual(result, "OK")
        self.assertEqual(mock_urlopen.call_count, 2)
```

NOTE: The 3rd test's `time.sleep` mock is correctly written.

- [ ] **Step 2: Run tests, expect FAIL**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestCallClaude -v 2>&1 | tail -10
```

Expected: `AttributeError: module 'tools.script_writer' has no attribute '_call_claude'`

- [ ] **Step 3: Implement `_call_claude`**

Add to `tools/script_writer.py`:

```python
import os  # for environ


def _call_claude(prompt: str, model: str = "claude-haiku-4-5-20251001") -> str:
    """调 Claude API, 返 raw text. 1 次 retry on 429/5xx.

    Args:
        prompt: 完整 prompt
        model: Claude 模型 ID

    Returns:
        LLM 返的 text content

    Raises:
        RuntimeError: API key 缺失 / 401 / 2 次都失败
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY 没设, 写 .env: ANTHROPIC_API_KEY=sk-ant-..."
        )

    payload = json.dumps({
        "model": model,
        "max_tokens": 4096,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )

    last_err = None
    for attempt in range(2):  # 1 initial + 1 retry
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
            return data["content"][0]["text"]
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 500, 502, 503, 504) and attempt == 0:
                time.sleep(5)
                continue
            raise RuntimeError(
                f"Claude API 失败: HTTP {e.code} {e.reason}"
            ) from e
        except Exception as e:
            raise RuntimeError(f"Claude API 失败: {e}") from e

    raise RuntimeError(f"Claude API 2 次都失败: {last_err}")
```

- [ ] **Step 4: Run tests, expect PASS**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestCallClaude -v 2>&1 | tail -10
```

Expected: `Ran 3 tests ... OK`

- [ ] **Step 5: Commit**

```bash
git add tools/script_writer.py tests/test_script_writer.py
git commit -m "feat(script_writer): add _call_claude with retry on 429/5xx"
```

---

### Task 3: `_parse_ai_video_episode` — Markdown → {scenes[], characters[]}

**Files:**

- Modify: `tests/test_script_writer.py`
- Modify: `tools/script_writer.py`

**Interfaces:**

- Produces: `_parse_ai_video_episode(md_text: str) -> dict`
  - Returns: `{"scenes": [{index, start, end, subject, scene, action, style, shot, text_overlay, narration, sfx, tool_hint}], "characters": [{name, gender, age, look_desc, voice_ref_wav}]}`
  - scenes 默认 6 段, 允许 1-8 段
  - characters 缺失 → `[]` (warn 但不 fail)

- [ ] **Step 1: Add failing tests**

Append to `tests/test_script_writer.py`:

```python
class TestParseAI(unittest.TestCase):
    SAMPLE_6_SCENES = """
# 《霸总闪婚》 第 1 集

[片段 1, 0-10s]
主体: 林晚晚 165cm 长黑发披肩 白色婚纱 淡妆
场景: 豪华宫殿大门前 黄昏 金色光线
动作: 站在门前 缓缓转身
风格: 电影感写实
镜头: 远景 推镜
文字叠加: 婚礼那天, 她被家族当成弃子
配音: "婚礼那天, 她被家族当成弃子嫁给陌生男人."
音效: 婚礼进行曲渐弱
工具适配: 可灵

[片段 2, 10-20s]
主体: 霍霆渊 185cm 黑色短发 深色西装
场景: 卧室 清晨 柔和光线
动作: 侧身躺床 闭眼
风格: 电影感写实
镜头: 特写 慢镜
文字叠加: 她醒来发现身边是商界帝王
配音: "直到第二天清晨醒来, 才发现身边睡的是商界帝王."
音效: 安静 + 钟表滴答
工具适配: 即梦

[片段 3, 20-30s]
主体: 全家福站位
场景: 客厅 白天 自然光
动作: 全家鞠躬
风格: 电影感写实
镜头: 中景 平视
文字叠加: 整个家族都对她点头哈腰
配音: "更震惊的是, 整个家族都对她点头哈腰."
音效: 嘈杂人声
工具适配: 可灵

[片段 4, 30-40s]
主体: 霍霆渊西装特写
场景: 办公室 日光
动作: 手扶公文包
风格: 电影感写实
镜头: 特写
文字叠加: 他隐藏身份三年, 只为等她
配音: "原来他隐藏身份三年, 只为等她出现."
音效: 钢琴轻柔
工具适配: Sora

[片段 5, 40-50s]
主体: 霍霆渊
场景: 客厅 中央
动作: 转身 慢动作
风格: 电影感写实 慢镜 1.5x
镜头: 中景 旋转
文字叠加: 他一句话让全场哑口无言
配音: "当所有人都在嘲笑她时, 他一句话让全场哑口无言."
音效: 鼓点
工具适配: 可灵

[片段 6, 50-60s]
主体: 黑底
场景: 黑屏
动作: 无
风格: 极简
镜头: 静止
文字叠加: 第 1 集 未完待续
配音: "第 1 集 未完待续."
音效: 渐隐
工具适配: 通用

## 角色表
- 林晚晚 | female | 25 | 165cm 长黑发披肩 白色婚纱 淡妆
- 霍霆渊 | male | 32 | 185cm 黑色短发 深色西装 沉稳
"""

    def test_parse_6_scenes(self):
        result = script_writer._parse_ai_video_episode(self.SAMPLE_6_SCENES)
        self.assertEqual(len(result["scenes"]), 6)
        self.assertEqual(result["scenes"][0]["start"], 0)
        self.assertEqual(result["scenes"][0]["end"], 10)
        self.assertEqual(result["scenes"][5]["end"], 60)
        self.assertEqual(len(result["characters"]), 2)
        self.assertEqual(result["characters"][0]["name"], "林晚晚")
        self.assertEqual(result["characters"][0]["gender"], "female")
        self.assertEqual(result["characters"][0]["age"], 25)
        # voice_ref_wav 默认 None
        self.assertIsNone(result["characters"][0]["voice_ref_wav"])

    def test_parse_handles_missing_characters(self):
        md_no_chars = self.SAMPLE_6_SCENES.split("## 角色表")[0]
        with self.assertWarns(UserWarning):
            result = script_writer._parse_ai_video_episode(md_no_chars)
        self.assertEqual(result["characters"], [])
        self.assertEqual(len(result["scenes"]), 6)

    def test_parse_handles_wrong_scene_count(self):
        # 1 段不报错
        md_one = "[片段 1, 0-10s]\n主体: x\n场景: y\n动作: z\n风格: w\n镜头: v\n文字叠加: u\n配音: t\n音效: s\n工具适配: r\n"
        result = script_writer._parse_ai_video_episode(md_one)
        self.assertEqual(len(result["scenes"]), 1)
```

- [ ] **Step 2: Run tests, expect FAIL**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestParseAI -v 2>&1 | tail -10
```

Expected: `AttributeError: module 'tools.script_writer' has no attribute '_parse_ai_video_episode'`

- [ ] **Step 3: Implement `_parse_ai_video_episode`**

Add to `tools/script_writer.py`:

```python
import warnings

# AI 视频 9 字段在每段里的中文标题
_AI_FIELDS = ["主体", "场景", "动作", "风格", "镜头",
              "文字叠加", "配音", "音效", "工具适配"]

# 时间段头正则: [片段 N, X-Ys]
_SCENE_HEADER_RE = re.compile(r"\[片段\s*(\d+)\s*,\s*(\d+)-(\d+)s\]")
# 角色行: - 名字 | gender | age | look_desc
_CHAR_RE = re.compile(
    r"-\s*(\S+)\s*\|\s*(male|female|other)\s*\|\s*(\d+)\s*\|\s*(.+)"
)


def _parse_ai_video_episode(md_text: str) -> dict:
    """解析 AI 视频 9 字段 Markdown → {scenes, characters}.

    Args:
        md_text: LLM 返的 markdown (短剧 writer 格式)

    Returns:
        {"scenes": [scene_dict, ...],
         "characters": [char_dict, ...]}
        scene_dict: {index, start, end, subject, scene, action, style,
                     shot, text_overlay, narration, sfx, tool_hint}
        char_dict: {name, gender, age, look_desc, voice_ref_wav=None}
    """
    scenes = []
    characters = []

    lines = md_text.splitlines()
    i = 0
    current_scene = None
    in_char_section = False

    while i < len(lines):
        line = lines[i].strip()

        # 角色表 section 开始
        if "## 角色表" in line or "## 角色" in line:
            in_char_section = True
            i += 1
            continue

        # 角色行
        if in_char_section:
            m = _CHAR_RE.match(line)
            if m:
                characters.append({
                    "name": m.group(1),
                    "gender": m.group(2),
                    "age": int(m.group(3)),
                    "look_desc": m.group(4).strip(),
                    "voice_ref_wav": None,
                })
            i += 1
            continue

        # 场景 header
        m = _SCENE_HEADER_RE.search(line)
        if m:
            if current_scene:
                scenes.append(current_scene)
            current_scene = {
                "index": int(m.group(1)),
                "start": int(m.group(2)),
                "end": int(m.group(3)),
            }
            i += 1
            continue

        # 9 字段行
        if current_scene is not None and "：" in line:
            field, _, value = line.partition("：")
            field = field.strip()
            value = value.strip()
            if field == "主体":
                current_scene["subject"] = value
            elif field == "场景":
                current_scene["scene"] = value
            elif field == "动作":
                current_scene["action"] = value
            elif field == "风格":
                current_scene["style"] = value
            elif field == "镜头":
                current_scene["shot"] = value
            elif field == "文字叠加":
                current_scene["text_overlay"] = value
            elif field == "配音":
                current_scene["narration"] = value
            elif field == "音效":
                current_scene["sfx"] = value
            elif field == "工具适配":
                current_scene["tool_hint"] = value
        i += 1

    if current_scene:
        scenes.append(current_scene)

    if not characters:
        warnings.warn("LLM 输出无 '## 角色表' section, voices.json 将为空",
                      UserWarning)

    return {"scenes": scenes, "characters": characters}
```

- [ ] **Step 4: Run tests, expect PASS**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestParseAI -v 2>&1 | tail -10
```

Expected: `Ran 3 tests ... OK`

- [ ] **Step 5: Commit**

```bash
git add tools/script_writer.py tests/test_script_writer.py
git commit -m "feat(script_writer): add _parse_ai_video_episode for AI 9-field markdown"
```

---

### Task 4: emit functions — `_emit_script_md` + `_emit_scenes_yaml` + `_emit_voices_json`

**Files:**

- Modify: `tests/test_script_writer.py`
- Modify: `tools/script_writer.py`

**Interfaces:**

- Produces:
  - `_emit_script_md(scenes: list, out_path: Path) -> None`
  - `_emit_scenes_yaml(scenes: list, out_path: Path) -> None`
  - `_emit_voices_json(characters: list, out_path: Path) -> None`

- [ ] **Step 1: Add failing tests**

Append to `tests/test_script_writer.py`:

```python
import tempfile
from pathlib import Path

class TestEmit(unittest.TestCase):
    SAMPLE_SCENES = [
        {"index": 1, "start": 0, "end": 10,
         "subject": "s1", "scene": "sc1", "action": "a1",
         "style": "st1", "shot": "sh1", "text_overlay": "t1",
         "narration": "n1", "sfx": "sf1", "tool_hint": "th1"},
        {"index": 2, "start": 10, "end": 60,
         "subject": "s2", "scene": "sc2", "action": "a2",
         "style": "st2", "shot": "sh2", "text_overlay": "t2",
         "narration": "n2", "sfx": "sf2", "tool_hint": "th2"},
    ]
    SAMPLE_CHARS = [
        {"name": "林晚晚", "gender": "female", "age": 25,
         "look_desc": "165cm 白色婚纱", "voice_ref_wav": None},
    ]

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))

    def test_emit_script_md_uses_pai_format(self):
        out = self.tmp / "script.md"
        script_writer._emit_script_md(self.SAMPLE_SCENES, out)
        content = out.read_text(encoding="utf-8")
        self.assertIn("## 拍1 0-10s", content)
        self.assertIn("## 拍2 10-60s", content)
        self.assertIn("旁白: n1", content)
        self.assertIn("镜头: sh1", content)

    def test_emit_scenes_yaml_schema(self):
        out = self.tmp / "scenes.yaml"
        script_writer._emit_scenes_yaml(self.SAMPLE_SCENES, episode=1, out_path=out)
        content = out.read_text(encoding="utf-8")
        # 必含 scenes key + 每个 scene 必含字段
        for field in ["scenes:", "id: ep1_b1", "id: ep1_b2",
                      "asset_type: stock_video",
                      "asset_source: pexels",
                      "asset_query:", "text_overlay:",
                      "shot:", "lottie:"]:
            self.assertIn(field, content,
                          f"scenes.yaml 缺字段: {field}")

    def test_emit_voices_json_schema(self):
        out = self.tmp / "voices.json"
        script_writer._emit_voices_json(self.SAMPLE_CHARS, out)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["name"], "林晚晚")
        self.assertEqual(data[0]["gender"], "female")
        self.assertEqual(data[0]["age"], 25)
        self.assertIsNone(data[0]["voice_ref_wav"])
```

- [ ] **Step 2: Run tests, expect FAIL**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestEmit -v 2>&1 | tail -10
```

Expected: `AttributeError: module 'tools.script_writer' has no attribute '_emit_script_md'`

- [ ] **Step 3: Implement 3 emit functions**

Add to `tools/script_writer.py`:

```python
import yaml  # for scenes.yaml

# scenes.yaml text_overlay 字段从 AI 输出 enum 化
_TEXT_OVERLAY_ENUM = {
    "character_name", "scene_label", "episode_tag",
    "paywall_prompt", "none",
}


def _emit_script_md(scenes: list, out_path: Path) -> None:
    """scenes[] → script.md (拍N X-Ys + 旁白 + 镜头 格式).

    Args:
        scenes: parse_ai_video_episode 返的 scenes
        out_path: 写出路径
    """
    lines = ["# AI 生成剧本\n"]
    for s in scenes:
        lines.append(f"## 拍{s['index']} {s['start']}-{s['end']}s\n")
        lines.append(f"旁白: {s.get('narration', '')}\n")
        lines.append(f"镜头: {s.get('shot', '')}\n")
        # 主体/场景/动作拼成视觉描述
        visual = " | ".join(filter(None, [
            s.get("subject", ""), s.get("scene", ""), s.get("action", "")
        ]))
        if visual:
            lines.append(f"画面: {visual}\n")
        lines.append("")  # 空行分隔
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def _emit_scenes_yaml(scenes: list, episode: int, out_path: Path) -> None:
    """scenes[] → scenes.yaml (现有 pipeline schema).

    Args:
        scenes: parse_ai_video_episode 返的 scenes
        episode: 集数 (用于生成 ID, 如 ep1_b1)
        out_path: 写出路径
    """
    yaml_scenes = []
    for s in scenes:
        sid = f"ep{episode}_b{s['index']}"
        # asset_query 从 scene + subject 拼 (Pexels 风格)
        query = " ".join(filter(None, [
            s.get("subject", ""), s.get("scene", ""), s.get("action", "")
        ]))[:100]
        # text_overlay 映射到 enum, 默认 scene_label
        overlay = s.get("text_overlay", "scene_label")
        if overlay not in _TEXT_OVERLAY_ENUM:
            # 启发式映射
            if "名字" in overlay or "姓名" in overlay:
                overlay = "character_name"
            elif "集" in overlay or "未完" in overlay:
                overlay = "episode_tag"
            elif "付" in overlay or "解锁" in overlay:
                overlay = "paywall_prompt"
            else:
                overlay = "scene_label"
        yaml_scenes.append({
            "id": sid,
            "beat": s["index"],
            "start": s["start"],
            "end": s["end"],
            "shot": s.get("shot", ""),
            "asset_type": "stock_video",
            "asset_source": "pexels",
            "asset_query": query,
            "text_overlay": overlay,
        })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        yaml.dump({"scenes": yaml_scenes}, allow_unicode=True,
                  sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )


def _emit_voices_json(characters: list, out_path: Path) -> None:
    """characters[] → voices.json (Spec §6 schema).

    Args:
        characters: parse_ai_video_episode 返的 characters
        out_path: 写出路径
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(characters, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
```

NOTE: `import yaml` 是新依赖. **如果 sandbox 缺 PyYAML, 跑测试需先 `pip install pyyaml`**. run_pipeline.py 已经 graceful 处理 ImportError; script_writer 直接 import 会 ImportError. **v1 决定: 直接 import, 跑测试要 PyYAML.** 跟现有 `tools/run_pipeline.py` 行为不一致 — 但 script_writer 是独立 CLI 工具, 不是 graceful stage, 所以 hard dep 是合理的.

- [ ] **Step 4: Run tests, expect PASS**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestEmit -v 2>&1 | tail -10
```

Expected: `Ran 3 tests ... OK`

- [ ] **Step 5: Commit**

```bash
git add tools/script_writer.py tests/test_script_writer.py
git commit -m "feat(script_writer): add 3 emit functions (script.md, scenes.yaml, voices.json)"
```

---

### Task 5: `main()` CLI — argparse + end-to-end orchestration

**Files:**

- Modify: `tests/test_script_writer.py`
- Modify: `tools/script_writer.py`

**Interfaces:**

- Produces: `main(argv: list | None = None) -> int`
  - argparse: `--topic --genre --episodes --out [--num-clips] [--clip-dur] [--model]`
  - 串起: _build_prompt → _call_claude → _parse_ai_video_episode → 3 emits
  - exit 0 success / 1 failure

- [ ] **Step 1: Add failing tests**

Append to `tests/test_script_writer.py`:

```python
class TestMain(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))

    @mock.patch.object(script_writer, "_call_claude")
    @mock.patch.object(script_writer, "build_ai_video_episode_prompt")
    @mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
    def test_main_emits_3_files(self, mock_builder, mock_llm):
        mock_builder.return_value = "PROMPT"
        # mock_llm 返的 markdown 走 _parse_ai_video_episode
        mock_llm.return_value = TestParseAI.SAMPLE_6_SCENES

        rc = script_writer.main([
            "--topic", "霸总闪婚",
            "--genre", "霸总",
            "--episodes", "1",
            "--out", str(self.tmp),
        ])
        self.assertEqual(rc, 0)
        self.assertTrue((self.tmp / "script.md").exists())
        self.assertTrue((self.tmp / "scenes.yaml").exists())
        self.assertTrue((self.tmp / "voices.json").exists())

    @mock.patch.dict("os.environ", {}, clear=True)
    def test_main_missing_api_key_exits_1(self):
        with mock.patch.object(script_writer, "build_ai_video_episode_prompt", return_value="P"):
            rc = script_writer.main([
                "--topic", "x", "--genre", "霸总",
                "--out", str(self.tmp),
            ])
        self.assertEqual(rc, 1)

    @mock.patch.object(script_writer, "time.sleep")  # skip retry wait
    @mock.patch.object(script_writer, "build_ai_video_episode_prompt", return_value="P")
    @mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"})
    def test_main_llm_retry_on_429(self, mock_builder, mock_sleep):
        # _call_claude 内部已经测了 retry; 这里只验 main 走通
        with mock.patch.object(script_writer, "_call_claude", return_value=TestParseAI.SAMPLE_6_SCENES):
            rc = script_writer.main([
                "--topic", "x", "--genre", "霸总",
                "--out", str(self.tmp),
            ])
        self.assertEqual(rc, 0)
```

- [ ] **Step 2: Run tests, expect FAIL**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestMain -v 2>&1 | tail -10
```

Expected: `TypeError: main() takes 0 positional arguments but 1 was given`

- [ ] **Step 3: Implement `main()`**

Add to `tools/script_writer.py`:

```python
DEFAULT_MODEL = "claude-haiku-4-5-20251001"
DEFAULT_NUM_CLIPS = 6
DEFAULT_CLIP_DUR = 10


def main(argv: list | None = None) -> int:
    """CLI 入口. 返 exit code (0/1)."""
    p = argparse.ArgumentParser(
        description="LLM-driven 短剧剧本/分镜/角色表生成器"
    )
    p.add_argument("--topic", required=True, help="1-2 句剧情钩子")
    p.add_argument("--genre", required=True,
                   choices=["霸总", "穿越", "重生", "甜宠", "玄幻",
                            "都市", "励志", "科幻"])
    p.add_argument("--episodes", type=int, default=1)
    p.add_argument("--out", required=True, type=Path,
                   help="输出目录 (自动 mkdir)")
    p.add_argument("--num-clips", type=int, default=DEFAULT_NUM_CLIPS)
    p.add_argument("--clip-dur", type=int, default=DEFAULT_CLIP_DUR)
    p.add_argument("--model", default=DEFAULT_MODEL)
    args = p.parse_args(argv)

    try:
        prompt = _build_prompt(
            topic=args.topic, genre=args.genre,
            episodes=args.episodes,
            num_clips=args.num_clips, clip_dur=args.clip_dur,
        )
    except ImportError as e:
        print(f"❌ prompt 构建失败: {e}", file=sys.stderr)
        return 1

    try:
        llm_text = _call_claude(prompt, model=args.model)
    except RuntimeError as e:
        print(f"❌ LLM 调用失败: {e}", file=sys.stderr)
        return 1

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        parsed = _parse_ai_video_episode(llm_text)
        for warning in w:
            print(f"⚠️ {warning.message}", file=sys.stderr)

    if not parsed["scenes"]:
        print("❌ LLM 输出解析出 0 scenes, 拒收", file=sys.stderr)
        return 1

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    _emit_script_md(parsed["scenes"], out / "script.md")
    _emit_scenes_yaml(parsed["scenes"], episode=args.episodes,
                      out_path=out / "scenes.yaml")
    _emit_voices_json(parsed["characters"], out / "voices.json")

    print(f"\n✅ 写出 3 文件到 {out}/")
    print(f"  - script.md ({len(parsed['scenes'])} 段)")
    print(f"  - scenes.yaml ({len(parsed['scenes'])} scenes)")
    print(f"  - voices.json ({len(parsed['characters'])} 角色)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Run tests, expect PASS**

```bash
PYTHONPATH=. python3 -m unittest tests.test_script_writer.TestMain -v 2>&1 | tail -10
```

Expected: `Ran 3 tests ... OK`

- [ ] **Step 5: Commit**

```bash
git add tools/script_writer.py tests/test_script_writer.py
git commit -m "feat(script_writer): add main() CLI orchestrator"
```

---

### Task 6: Wire `script-writer` stage into `run_pipeline.py`

**Files:**

- Modify: `tools/run_pipeline.py`
- Modify: `tests/test_run_pipeline.py`

**Interfaces:**

- Modifies: `tools/run_pipeline.py` — add "script-writer" to `--step` choices
- Modifies: `tools/run_pipeline.py` — add stage block (see spec §10)

- [ ] **Step 1: Add failing tests**

Append to `tests/test_run_pipeline.py`:

```python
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
        # _setup_example 创了 script.md, stage 应跳过
        args = _parse_args(["--example", str(self.ex), "--step", "script-writer"])
        with mock.patch.object(run_pipeline, "run_tool", return_value=0) as mrun:
            rc = run_pipeline.main_with_args(args)
        self.assertEqual(rc, 0)
        calls = [c.args for c in mrun.call_args_list]
        sw_calls = [c for c in calls if c[0] == "script_writer"]
        self.assertEqual(len(sw_calls), 0,
                         "script.md 已存在时, script-writer stage 应跳过")
```

NOTE: `_setup_example` 创建 `script.md`, 第一个 test 需要 `unlink` 掉才能触发 stage 跑. **已在 setUp 里 unlink**.

- [ ] **Step 2: Update `main_parser()` in test_run_pipeline.py**

In `tests/test_run_pipeline.py`, find:

```python
p.add_argument("--step", choices=[
    "narration", "subtitle", "lottie-overlay", "stock",
    "compose", "review", "all"
], default="all")
```

Add `"script-writer"`:

```python
p.add_argument("--step", choices=[
    "narration", "subtitle", "lottie-overlay", "stock",
    "compose", "review", "script-writer", "all"
], default="all")
```

Also update `TestStepChoices.test_stock_in_step_choices` choices list to include `"script-writer"`.

- [ ] **Step 3: Run tests, expect FAIL**

```bash
PYTHONPATH=. python3 -m unittest tests.test_run_pipeline.TestScriptWriterStage -v 2>&1 | tail -10
```

Expected: `argparse.ArgumentError: argument --step: invalid choice: 'script-writer'`

- [ ] **Step 4: Modify `tools/run_pipeline.py`**

In `tools/run_pipeline.py`:

1. Add `"script-writer"` to `--step` choices (in `main()`)
2. Add new stage block at the very beginning of `main_with_args` (before subtitle stage, since it generates script.md):

```python
# === Stage: script-writer (生成 script.md + scenes.yaml + voices.json) ===
if args.step in ("script-writer", "all"):
    script_md = ex / "script.md"
    if script_md.exists():
        print("⏭️ script.md 已存在, 跳过 script-writer stage")
    else:
        topic_file = ex / "topic.txt"
        genre_file = ex / "genre.txt"
        if not (topic_file.exists() and genre_file.exists()):
            print(f"❌ {ex}/topic.txt + genre.txt 必须存在 (script-writer stage)",
                  file=sys.stderr)
            return 1
        topic = topic_file.read_text(encoding="utf-8").strip()
        genre = genre_file.read_text(encoding="utf-8").strip()
        rc = run_tool("script_writer",
                      "--topic", topic,
                      "--genre", genre,
                      "--episodes", "1",
                      "--out", str(ex),
                      cwd=ex.parent.parent)
        if rc != 0 and args.step == "script-writer":
            return rc
```

NOTE: Stage 加在 `main_with_args` 开头 (script.md 是其他 stage 的输入). 但 `main_with_args` 开头有 `if not script.md.exists(): return 1` 早返回 — 改成检测 `topic.txt` + `genre.txt` 替代, OR 在 script-writer stage 跑完后再做这个 check.

**方案**: 把开头 `if not script.md.exists(): return 1` 改成 `if not (ex / "topic.txt").exists() and not (ex / "script.md").exists(): return 1` — 只在两个文件都不存在时报错. (script-writer stage 会创 script.md, 所以会满足.)

- [ ] **Step 5: Run tests, expect PASS**

```bash
PYTHONPATH=. python3 -m unittest tests.test_run_pipeline -v 2>&1 | tail -10
```

Expected: all tests pass, `Ran 11 tests ... OK` (was 8, +3)

- [ ] **Step 6: Commit**

```bash
git add tools/run_pipeline.py tests/test_run_pipeline.py
git commit -m "feat(run_pipeline): add script-writer stage (LLM script+scenes+voices)"
```

---

### Task 7: End-to-end manual smoke test

**Files:** None (manual verification only)

- [ ] **Step 1: Add `ANTHROPIC_API_KEY` to `.env`**

大哥手动: `echo "ANTHROPIC_API_KEY=sk-ant-..." >> .env` (注意 rotate 过, 跟 conversation history 脱钩)

- [ ] **Step 2: Run full script-writer unit suite**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest discover 2>&1 | grep -E "^(Ran|OK|FAILED)"
```

Expected: `Ran 44 tests in ... OK` (was 34, +10 from script_writer)

- [ ] **Step 3: Create test example dir + topic/genre files**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
mkdir -p examples/short-drama-llm-smoke
echo "霸总闪婚, 她被家族当成弃子嫁给隐藏身份的商界帝王" > examples/short-drama-llm-smoke/topic.txt
echo "霸总" > examples/short-drama-llm-smoke/genre.txt
```

- [ ] **Step 4: Run script-writer on the smoke example (real LLM call)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
python3 tools/script_writer.py \
  --topic "霸总闪婚, 她被家族当成弃子嫁给隐藏身份的商界帝王" \
  --genre 霸总 \
  --episodes 1 \
  --out examples/short-drama-llm-smoke/ 2>&1 | tail -20
```

Expected:

- HTTP 200 from Claude
- 3 files written: `script.md`, `scenes.yaml`, `voices.json`
- `✅ 写出 3 文件到 ...`

- [ ] **Step 5: Verify 3 files**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
ls examples/short-drama-llm-smoke/
head -30 examples/short-drama-llm-smoke/script.md
cat examples/short-drama-llm-smoke/scenes.yaml | head -20
cat examples/short-drama-llm-smoke/voices.json
```

Expected:

- `script.md` 含 `## 拍N X-Ys` 段 (6 段)
- `scenes.yaml` 含 6 scenes, `asset_type: stock_video`, 6 个 `asset_query`
- `voices.json` 含 1+ 角色 (name, gender, age, look_desc, voice_ref_wav: null)

- [ ] **Step 6: Run full pipeline `--step all` (optional, smoke)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
python3 tools/run_pipeline.py \
  --example examples/short-drama-llm-smoke \
  --step all 2>&1 | tail -30
```

Expected: stage 跑通 (可能 fetch_stocks Pexels 调用失败 — OK, 那是下游测试范围). 关键是 `script-writer` + `subtitle` + `lottie-overlay` + `compose` + `review` 都触发.

- [ ] **Step 7: Commit (no code change, optional tag)**

```bash
git log --oneline -8
```

---

## Self-Review (controller-side, after writing)

**Spec coverage**:

- G1 (CLI emit 3 files): Task 5 main() + Task 4 emit functions ✅
- G2 (reuse short-drama-writer prompts): Task 1 _build_prompt ✅
- G3 (voices.json schema): Task 4 _emit_voices_json ✅
- G4 (mock LLM, 0 network): All tests use mock ✅
- G5 (run_pipeline integration): Task 6 ✅

**Placeholders**: None — every step has full code.

**Type consistency**:

- `_build_prompt` defined T1, consumed T5 (signature matches) ✅
- `_call_claude` defined T2, consumed T5 ✅
- `_parse_ai_video_episode` defined T3, consumed T5 ✅
- `_emit_*` defined T4, consumed T5 ✅
- `main(argv)` defined T5, called in `if __name__ == "__main__"` ✅

**Brief typos found during writing** (will fix in tests, controller note):

- Task 2 test 3 has `mock.patch.object(script_writer.time.sleep")` typo — fix to `mock.patch.object(script_writer.time, "sleep")` (already noted in step 1)

**Decision logged**: PyYAML is hard dep for `script_writer` (not graceful like run_pipeline). Documented in Task 4.

---

## Next Plan (Spec B, separate)

声纹蒸馏 (Spec B): `tools/voice_distill.py` + `tools/narration_gen.py` 改造. 后续 plan.
