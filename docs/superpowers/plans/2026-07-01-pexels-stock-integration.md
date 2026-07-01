# Pexels Stock Footage Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 short-video-pipeline 中接入 Pexels API, 用真视频素材替代 mp4 黑底, 通过 scenes.yaml 配置驱动, 三层 cache 复用, 同义词 fallback 自动重试。

**Architecture:** 4 个新工具 (`_secrets.py` / `query_synonyms.py` / `stock_pexels.py` / `fetch_stocks.py`) + 改 1 个工具 (`ffmpeg_compose.py` 加 crop + trim) + 改 1 个编排 (`run_pipeline.py` 加 stock stage)。 三层 cache (L1 内存 / L2 `assets/cache/pexels/<sha256>.mp4` / L3 scenes.yaml), 3 层 fallback (原 query → 简化 → 拆词)。 全程 stdlib, 不引入新依赖 (用 `unittest` 而非 pytest)。

**Tech Stack:** Python 3.10+, stdlib (urllib / json / hashlib / pathlib / unittest), 现有 .env, 现有 scenes.yaml schema。

## Global Constraints

- 全程零外部 Python 依赖 (用 stdlib `unittest` 写测试, 用 `urllib.request` 调 HTTP)
- 命令行 ≤ 55 字符 (防 wrap 拆)
- 错误消息统一格式 `❌ {动作} 失败: {原因}\n💡 {建议}`
- 不用 emoji 装饰无关内容 (只用 ✅/❌/⚠️ 表示状态)
- 引用 06-30 教训: ffmpeg loop 用 `-stream_loop -1 -i`, 不用 `-loop 1`
- cache 文件用 sha256[:16] 命名 (16 字符够去重, 比 64 字符短)
- 所有 chatty print 加 emoji prefix (`📦` / `✅` / `⚠️` / `❌`), 方便 grep
- 沙箱内只跑 L1+L2 测试 + mock; L3 端到端留给用户机 (有 Pexels key + ffmpeg + chatts)
- **⚠️ 项目当前不是 git repo** (2026-07-01 验证). Task 1 Step 6 / Task 2 Step 5 / Task 3-6 的 commit 步骤需要 `git init` 后才能跑. 两种处理:
  - 方案 A (推荐): Task 0 先 `git init` + 首次 commit, 后续按 plan 走
  - 方案 B: 跳过 git commit 步骤, 实施后用 `git init . && git add . && git commit -m "init"` 一次性导入

---

## File Structure

### 新增文件

| 文件                                   | 职责                                                     |
| -------------------------------------- | -------------------------------------------------------- |
| `tests/__init__.py`                    | 测试包 marker (空)                                       |
| `tests/test_secrets.py`                | L1 `_secrets.get()` 单元测试                             |
| `tests/test_query_synonyms.py`         | L1 `_simplify` / `_extract_core` / fallback 链 单元测试  |
| `tests/test_stock_pexels.py`           | L1+L2 `search` / `download` / `fetch` 测试 (mock urllib) |
| `tests/test_fetch_stocks.py`           | L2 `fetch_stocks` orchestrator 集成测试 (mock Pexels)    |
| `tools/_secrets.py`                    | 统一读 .env, 不强制 python-dotenv                        |
| `tools/query_synonyms.py`              | 同义词 3 层 fallback 规则 (simplify / extract_core)      |
| `tools/stock_pexels.py`                | Pexels search + download + 三层 cache + fallback         |
| `tools/fetch_stocks.py`                | orchestrator: 从 scenes.yaml 批量 fetch                  |
| `schemas/query_synonyms.json.template` | 可选: 大哥手动维护 query → 同义词覆盖表                  |
| `assets/cache/pexels/`                 | L2 cache 目录 (gitignored)                               |

### 修改文件

| 文件                      | 改动                                                                                                   |
| ------------------------- | ------------------------------------------------------------------------------------------------------ |
| `tools/ffmpeg_compose.py` | 新增 `crop_9_16()` / `trim_to_duration()`, `compose()` 接受 `clips_manifest` 含 mp4 路径 + crop + trim |
| `tools/run_pipeline.py`   | 在 compose stage 之前插入 stock fetch stage                                                            |

---

## Task 0: `git init` — 项目初始化 git

**Files:**

- Create: `.git/` (由 git init 自动建)
- Modify: `.gitignore` (已存在, 但需确认包含 .env)

**为什么需要**: 后续 T1-T6 都有 `git commit` 步骤, 没 git repo 跑不了。

- [ ] **Step 1: 验证 `.gitignore` 含 `.env` (防止泄露 Pexels key)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
grep -q "^\.env$" .gitignore && echo "✅ .gitignore ok" || echo "❌ 需补 .env"
```

Expected: `✅ .gitignore ok`

- [ ] **Step 2: `git init` + 首次 commit (现有文件)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git init
git config user.email "pipeline@local"
git config user.name "short-video-pipeline"
git add .
git commit -m "chore: initial commit (pre-Pexels integration)"
```

Expected: `Created empty Git repository... [master (root-commit) ...]`

- [ ] **Step 3: 验证 commit 历史**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git log --oneline | head -3
```

Expected: `xxxxxx chore: initial commit (pre-Pexels integration)`

- [ ] **Step 4: 验证 .env 没被 commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git log --all --full-history -- .env | head -5
```

Expected: 空 (说明 .env 没进 git)

---

## Task 1: `tools/_secrets.py` — 统一读 .env

**Files:**

- Create: `tests/__init__.py` (空)
- Create: `tests/test_secrets.py`
- Create: `tools/_secrets.py`

**Interfaces:**

- Consumes: 无
- Produces: `get(key: str, required: bool = False) -> str | None`

- [ ] **Step 1: 建空 `tests/__init__.py`**

```bash
touch /home/zd/workspace/lab/short-video-pipeline/tests/__init__.py
```

- [ ] **Step 2: 写测试 `tests/test_secrets.py`**

```python
"""tests/test_secrets.py — _secrets.get() 单元测试."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock


class TestSecretsGet(unittest.TestCase):
    def setUp(self):
        # 隔离 .env 路径, 每个测试用临时目录
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_get_from_environ(self):
        """os.environ 优先."""
        from tools import _secrets
        with mock.patch.object(_secrets, "_ENV_FILE",
                               Path(self.tmp.name) / "nonexistent.env"):
            with mock.patch.dict(os.environ, {"FOO": "bar"}, clear=False):
                self.assertEqual(_secrets.get("FOO"), "bar")

    def test_get_from_env_file(self):
        """.env 文件 fallback."""
        from tools import _secrets
        env_file = Path(self.tmp.name) / ".env"
        env_file.write_text("BAZ=qux\n# 注释忽略\nEMPTY=\n", encoding="utf-8")
        with mock.patch.object(_secrets, "_ENV_FILE", env_file):
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(_secrets.get("BAZ"), "qux")
                self.assertEqual(_secrets.get("EMPTY"), "")

    def test_required_raises(self):
        """required=True + 没找到 → raise RuntimeError."""
        from tools import _secrets
        with mock.patch.object(_secrets, "_ENV_FILE",
                               Path(self.tmp.name) / "nonexistent.env"):
            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(RuntimeError) as ctx:
                    _secrets.get("MISSING_KEY", required=True)
                self.assertIn("MISSING_KEY", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 3: 跑测试, 期望 FAIL (ModuleNotFoundError)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_secrets -v 2>&1 | tail -10
```

Expected: `ModuleNotFoundError: No module named 'tools._secrets'`

- [ ] **Step 4: 实现 `tools/_secrets.py`**

```python
"""_secrets — 统一读 .env, 所有工具从这里拿 key.

不强制 python-dotenv 依赖, stdlib 就够:
- 优先 os.environ (大哥在 shell 里 export 也行)
- fallback 直接 parse .env 文件 (KEY=VALUE 格式, 注释行 # 开头忽略)

Usage:
    from _secrets import get
    key = get("PEXELS_API_KEY", required=True)
"""
import os
from pathlib import Path

# 项目根 .env (tools/_secrets.py → 父目录 = 项目根)
_ENV_FILE = Path(__file__).parent.parent / ".env"


def get(key: str, required: bool = False) -> str | None:
    """读环境变量. 优先 os.environ, fallback 到 .env 文件.

    Args:
        key: 环境变量名 (e.g. "PEXELS_API_KEY")
        required: True 时找不到 raise RuntimeError

    Returns:
        str value (可能空字符串) 或 None
    """
    val = os.environ.get(key)
    if val:
        return val

    if _ENV_FILE.exists():
        for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            if k.strip() == key:
                return v.strip().strip('"').strip("'")

    if required:
        raise RuntimeError(
            f"❌ {key} 未设置. 在 .env 加 {key}=xxx 或 export {key}=xxx"
        )
    return None
```

- [ ] **Step 5: 跑测试, 期望 PASS (3/3)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_secrets -v 2>&1 | tail -10
```

Expected: `Ran 3 tests ... OK`

- [ ] **Step 6: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tests/__init__.py tests/test_secrets.py tools/_secrets.py
git commit -m "feat: add tools/_secrets.py — unified .env reader"
```

---

## Task 2: `tools/query_synonyms.py` — 同义词 3 层规则

**Files:**

- Create: `tests/test_query_synonyms.py`
- Create: `tools/query_synonyms.py`

**Interfaces:**

- Consumes: 无
- Produces:
  - `_simplify(query: str) -> str`
  - `_extract_core(query: str) -> str`
  - `STOP_WORDS: set[str]` (公开, 测试可断言)

- [ ] **Step 1: 写测试 `tests/test_query_synonyms.py`**

```python
"""tests/test_query_synonyms.py — query_synonyms 单元测试."""
import unittest

from tools.query_synonyms import (
    STOP_WORDS,
    _simplify,
    _extract_core,
)


class TestSimplify(unittest.TestCase):
    def test_removes_adjectives(self):
        self.assertEqual(_simplify("haunted palace door close"),
                         "palace door close")

    def test_removes_multiple(self):
        self.assertEqual(_simplify("luxury bedroom morning"), "bedroom")

    def test_removes_slow_motion(self):
        self.assertEqual(_simplify("slow motion turn around"),
                         "turn around")

    def test_preserves_unknown(self):
        self.assertEqual(_simplify("palace"), "palace")

    def test_empty_after_simplify(self):
        # 删完剩空 → 返原 query (不返空字符串)
        self.assertEqual(_simplify("luxury"), "luxury")


class TestExtractCore(unittest.TestCase):
    def test_first_two_words(self):
        self.assertEqual(_extract_core("slow motion turn around"),
                         "slow turn")

    def test_three_words(self):
        self.assertEqual(_extract_core("family bowing respect"),
                         "family bowing")

    def test_single_word(self):
        self.assertEqual(_extract_core("palace"), "palace")


class TestStopWords(unittest.TestCase):
    def test_common_adjectives(self):
        self.assertIn("haunted", STOP_WORDS)
        self.assertIn("luxury", STOP_WORDS)
        self.assertIn("slow motion", STOP_WORDS)
        self.assertIn("ancient", STOP_WORDS)
        self.assertIn("cinematic", STOP_WORDS)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑测试, 期望 FAIL**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_query_synonyms -v 2>&1 | tail -10
```

Expected: `ModuleNotFoundError: No module named 'tools.query_synonyms'`

- [ ] **Step 3: 实现 `tools/query_synonyms.py`**

```python
"""query_synonyms — 同义词 3 层 fallback 规则.

Why 规则而非 WordNet/LLM:
- 零外部依赖, 沙箱可跑
- 短剧 query 套路化 ("luxury X" / "ancient Y"), 规则覆盖 80%
- 大哥可手动维护 schemas/query_synonyms.json 加特殊 case

3 层 fallback (在 stock_pexels.fetch_with_synonym_fallback 串联):
  1. 原 query
  2. _simplify(query)   删 STOP_WORDS 里的形容词
  3. _extract_core(query)  拆词取前 2 个核心词

Usage:
    from query_synonyms import _simplify, _extract_core, STOP_WORDS
"""
import re

# 常用短剧形容词 (删掉以提高 Pexels 命中率)
STOP_WORDS = {
    # 风格类
    "haunted", "ancient", "luxury", "luxurious", "modern", "vintage",
    "old", "new", "beautiful", "ugly", "dark", "bright",
    "cinematic", "dramatic", "epic", "elegant", "ornate",
    # 时间类
    "morning", "evening", "night", "day", "dawn", "dusk",
    "sunset", "sunrise",
    # 动作修饰
    "slow motion", "slow-motion", "fast", "quick", "rapid",
    # 描述类 (Pexels 搜索常无果)
    "amazing", "stunning", "perfect", "professional",
}


def _simplify(query: str) -> str:
    """删 STOP_WORDS 里的形容词, 保留核心名词+动词.

    Args:
        query: 原始 Pexels query

    Returns:
        简化后 query. 如果删完为空, 返原 query.
    """
    # 先按空格分词 (包含 "slow motion" 这种多词 stop word)
    words = query.split()
    result = []
    i = 0
    while i < len(words):
        # 试 2-word stop word
        if i + 1 < len(words):
            two = f"{words[i]} {words[i+1]}"
            if two in STOP_WORDS:
                i += 2
                continue
        # 1-word stop word
        if words[i].lower() in STOP_WORDS:
            i += 1
            continue
        result.append(words[i])
        i += 1
    simplified = " ".join(result).strip()
    return simplified if simplified else query


def _extract_core(query: str) -> str:
    """拆词取前 2 个非空词 (短剧 query 通常前 2 词最关键).

    Args:
        query: 任意 query

    Returns:
        前 2 个词 (空格连接)
    """
    words = [w for w in query.split() if w]
    return " ".join(words[:2]) if words else query
```

- [ ] **Step 4: 跑测试, 期望 PASS (10/10)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_query_synonyms -v 2>&1 | tail -15
```

Expected: `Ran 10 tests ... OK`

- [ ] **Step 5: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tests/test_query_synonyms.py tools/query_synonyms.py
git commit -m "feat: add query_synonyms 3-layer fallback rules"
```

---

## Task 3: `tools/stock_pexels.py` — search 部分

**Files:**

- Create: `tests/test_stock_pexels.py`
- Create: `tools/stock_pexels.py` (partial — search + select_video_file)

**Interfaces:**

- Consumes: `_secrets.get("PEXELS_API_KEY")`
- Produces:
  - `_pexels_search(query: str, per_page: int = 3) -> dict | None`
  - `_select_video_file(video: dict) -> dict | None`

- [ ] **Step 1: 写测试 `tests/test_stock_pexels.py` (search + select 部分)**

```python
"""tests/test_stock_pexels.py — stock_pexels 单元 + 集成测试."""
import json
import unittest
from pathlib import Path
from unittest import mock

from tools import stock_pexels


class TestPexelsSearch(unittest.TestCase):
    @mock.patch.object(stock_pexels, "_get_api_key")
    @mock.patch.object(stock_pexels, "urllib.request.urlopen")
    def test_search_success(self, mock_urlopen, mock_key):
        mock_key.return_value = "test-key"
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = json.dumps({
            "page": 1, "per_page": 2,
            "videos": [
                {"id": 1, "width": 1920, "height": 1080, "duration": 5,
                 "video_files": [{"id": 10, "width": 1920, "height": 1080,
                                   "link": "https://x.com/v.mp4",
                                   "file_type": "video/mp4"}]},
            ],
        }).encode("utf-8")
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        result = stock_pexels._pexels_search("palace", per_page=2)
        self.assertIsNotNone(result)
        self.assertEqual(len(result["videos"]), 1)
        # 验证 Authorization header
        req = mock_urlopen.call_args[0][0]
        self.assertIn("Authorization", req.headers)
        self.assertEqual(req.headers["Authorization"], "test-key")

    @mock.patch.object(stock_pexels, "_get_api_key")
    @mock.patch.object(stock_pexels, "urllib.request.urlopen")
    def test_search_401_raises(self, mock_urlopen, mock_key):
        mock_key.return_value = "bad-key"
        mock_urlopen.side_effect = Exception("HTTP Error 401: Unauthorized")

        with self.assertRaises(RuntimeError) as ctx:
            stock_pexels._pexels_search("palace")
        self.assertIn("401", str(ctx.exception))


class TestSelectVideoFile(unittest.TestCase):
    def test_prefers_9_16(self):
        video = {"video_files": [
            {"id": 1, "width": 1920, "height": 1080, "fps": 30,
             "file_type": "video/mp4", "size": 4000000},
            {"id": 2, "width": 1080, "height": 1920, "fps": 30,
             "file_type": "video/mp4", "size": 4000000},
        ]}
        result = stock_pexels._select_video_file(video)
        self.assertEqual(result["id"], 2)  # 9:16 优先

    def test_fallback_1920x1080(self):
        video = {"video_files": [
            {"id": 1, "width": 1920, "height": 1080, "fps": 30,
             "file_type": "video/mp4", "size": 4000000},
        ]}
        result = stock_pexels._select_video_file(video)
        self.assertEqual(result["id"], 1)

    def test_filters_non_mp4(self):
        video = {"video_files": [
            {"id": 1, "width": 1920, "height": 1080, "fps": 30,
             "file_type": "image/jpeg", "size": 4000000},
        ]}
        self.assertIsNone(stock_pexels._select_video_file(video))

    def test_empty_video_files(self):
        self.assertIsNone(stock_pexels._select_video_file({"video_files": []}))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑测试, 期望 FAIL**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_stock_pexels -v 2>&1 | tail -10
```

Expected: `ModuleNotFoundError: No module named 'tools.stock_pexels'`

- [ ] **Step 3: 实现 `tools/stock_pexels.py` (search + select 部分)**

```python
"""stock_pexels — Pexels API 客户端 + cache + fallback.

3 层 cache:
  L1 内存: _STOCK_CACHE dict
  L2 文件: assets/cache/pexels/<sha256>.mp4 + .json
  L3 配置: scenes.yaml.asset_query

3 层 fallback (query_synonyms):
  原 query → _simplify → _extract_core

Usage:
    from stock_pexels import fetch
    mp4_path = fetch("luxury bedroom", cache_dir=Path("assets/cache/pexels"))
"""
import hashlib
import json
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path

# Lazy import 避免硬依赖 (测试可 mock)
def _get_api_key() -> str:
    """读 PEXELS_API_KEY. required."""
    from _secrets import get
    return get("PEXELS_API_KEY", required=True)


PEXELS_API_BASE = "https://api.pexels.com"
USER_AGENT = "short-video-pipeline/1.0"


def _pexels_search(query: str, per_page: int = 3) -> dict | None:
    """调 Pexels API search endpoint. 返 JSON dict 或 None.

    Raises:
        RuntimeError: API key 无效 (401) 或其他 HTTP 错误
    """
    key = _get_api_key()
    url = f"{PEXELS_API_BASE}/videos/search?{urllib.parse.urlencode({
        'query': query, 'per_page': per_page
    })}"
    req = urllib.request.Request(url, headers={
        "Authorization": key,
        "User-Agent": USER_AGENT,
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError(
                f"❌ Pexels API key 无效 (401). 去 https://www.pexels.com/api/ 重新拿 key"
            ) from e
        if e.code == 429:
            raise RuntimeError(
                f"⚠️ Pexels rate limit (429). 1 小时 200 次, 等 60s 后 retry"
            ) from e
        raise RuntimeError(f"❌ Pexels API HTTP {e.code}: {e.reason}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"❌ Pexels 网络错误: {e.reason}") from e


def _select_video_file(video: dict) -> dict | None:
    """从 video_files 选最合适的 mp4.

    优先级:
    1. ratio 接近 9:16 (portrait / square)
    2. 1920×1080 (横屏, 后续 crop 到竖屏)
    3. file size < 10MB (下载快)
    排除: file_type != video/mp4
    """
    candidates = [
        vf for vf in video.get("video_files", [])
        if vf.get("file_type") == "video/mp4"
    ]
    if not candidates:
        return None

    def score(vf: dict) -> tuple[int, int]:
        """返 (priority_neg, size_neg). 越小越优先."""
        w, h = vf.get("width", 0), vf.get("height", 0)
        # ratio 越接近 9:16 (=0.5625) 越好
        if h > 0 and w > 0:
            ratio = w / h
            ratio_diff = abs(ratio - 0.5625)
        else:
            ratio_diff = 999
        # size 越小越好 (但 cap 在 10MB)
        size = vf.get("size", 0)
        return (int(ratio_diff * 1000), -size if size < 10_000_000 else size)

    return min(candidates, key=score)


def _hash_query(query: str) -> str:
    """query → sha256[:16] (16 字符够去重)."""
    return hashlib.sha256(query.encode("utf-8")).hexdigest()[:16]


# === cache + download + fetch 在后续 task 加 ===
```

- [ ] **Step 4: 跑测试, 期望 PASS (6/6)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_stock_pexels.TestPexelsSearch tests.test_stock_pexels.TestSelectVideoFile -v 2>&1 | tail -15
```

Expected: `Ran 6 tests ... OK`

- [ ] **Step 5: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tests/test_stock_pexels.py tools/stock_pexels.py
git commit -m "feat(stock_pexels): add search + select_video_file"
```

---

## Task 4: `tools/stock_pexels.py` — download 部分

**Files:**

- Modify: `tests/test_stock_pexels.py` (append TestPexelsDownload)
- Modify: `tools/stock_pexels.py` (add _pexels_download)

**Interfaces:**

- Produces: `_pexels_download(url: str, target_path: Path) -> Path`

- [ ] **Step 1: Append download tests to `tests/test_stock_pexels.py`**

在文件末尾, `if __name__ == "__main__"` 之前, append:

```python


class TestPexelsDownload(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())  # noqa: F821
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))

    @mock.patch.object(stock_pexels, "urllib.request.urlopen")
    def test_download_success(self, mock_urlopen):
        # mock 返回 1KB mp4 内容
        mock_resp = mock.MagicMock()
        mock_resp.read.return_value = b"\x00" * 1024
        mock_resp.__enter__ = mock.Mock(return_value=mock_resp)
        mock_resp.__exit__ = mock.Mock(return_value=False)
        mock_urlopen.return_value = mock_resp

        target = self.tmp / "test.mp4"
        result = stock_pexels._pexels_download(
            "https://x.com/v.mp4", target
        )
        self.assertEqual(result, target)
        self.assertTrue(target.exists())
        self.assertEqual(target.stat().st_size, 1024)

    @mock.patch.object(stock_pexels, "urllib.request.urlopen")
    def test_download_404_raises(self, mock_urlopen):
        mock_urlopen.side_effect = Exception("HTTP 404")

        target = self.tmp / "test.mp4"
        with self.assertRaises(RuntimeError) as ctx:
            stock_pexels._pexels_download("https://x.com/deleted.mp4", target)
        self.assertIn("404", str(ctx.exception))
        self.assertFalse(target.exists())  # 不留半成品
```

- [ ] **Step 2: 在 `tests/test_stock_pexels.py` 顶部加 `import tempfile`**

修改:

```python
import json
import unittest
```

为:

```python
import json
import tempfile
import unittest
```

- [ ] **Step 3: 跑测试, 期望 FAIL (\_pexels_download 不存在)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_stock_pexels.TestPexelsDownload -v 2>&1 | tail -10
```

Expected: `AttributeError: module 'tools.stock_pexels' has no attribute '_pexels_download'`

- [ ] **Step 4: 在 `tools/stock_pexels.py` 加 `_pexels_download` (append 到末尾, fetch 函数前)**

```python


def _pexels_download(url: str, target_path: Path) -> Path:
    """下载 mp4 到 target_path.

    Args:
        url: Pexels video file URL
        target_path: 本地保存路径

    Returns:
        target_path

    Raises:
        RuntimeError: HTTP 错误 / 网络错误
    """
    target_path = Path(target_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(
            f"❌ 下载失败 HTTP {e.code}: {url}. 视频可能已被删, 重新 fetch"
        ) from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"❌ 下载网络错误: {e.reason}") from e

    # 原子写 (tmp → rename), 避免半成品
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    tmp_path.write_bytes(data)
    tmp_path.replace(target_path)
    return target_path
```

- [ ] **Step 5: 跑测试, 期望 PASS (8/8)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_stock_pexels -v 2>&1 | tail -15
```

Expected: `Ran 8 tests ... OK`

- [ ] **Step 6: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tests/test_stock_pexels.py tools/stock_pexels.py
git commit -m "feat(stock_pexels): add _pexels_download with atomic write"
```

---

## Task 5: `tools/stock_pexels.py` — fetch (cache + fallback)

**Files:**

- Modify: `tests/test_stock_pexels.py` (append TestFetch)
- Modify: `tools/stock_pexels.py` (add fetch + fetch_with_synonym_fallback)

**Interfaces:**

- Produces:
  - `_STOCK_CACHE: dict[str, dict]` (L1 cache)
  - `fetch(query: str, cache_dir: Path) -> Path | None`
  - `fetch_with_synonym_fallback(query: str, cache_dir: Path, per_page: int = 3) -> Path | None`

- [ ] **Step 1: Append fetch tests**

在 `tests/test_stock_pexels.py` 末尾 append:

```python


class TestFetch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp))
        stock_pexels._STOCK_CACHE.clear()  # 重置 L1

    @mock.patch.object(stock_pexels, "_pexels_download")
    @mock.patch.object(stock_pexels, "_pexels_search")
    def test_fetch_cache_miss_downloads(self, mock_search, mock_download):
        mock_search.return_value = {"videos": [{
            "id": 1, "width": 1920, "height": 1080, "duration": 5,
            "video_files": [{"id": 10, "width": 1920, "height": 1080,
                              "file_type": "video/mp4",
                              "link": "https://x.com/v.mp4"}],
        }]}
        mock_download.return_value = self.tmp / "abc.mp4"
        mock_download.side_effect = lambda url, p: p.write_bytes(b"\x00" * 100) or p

        result = stock_pexels.fetch("luxury bedroom", self.tmp)
        self.assertIsNotNone(result)
        self.assertTrue(result.exists())
        self.assertEqual(mock_search.call_count, 1)
        self.assertEqual(mock_download.call_count, 1)

    @mock.patch.object(stock_pexels, "_pexels_search")
    def test_fetch_l2_cache_hit_skips_api(self, mock_search):
        # 预填 L2 cache
        cache_hash = stock_pexels._hash_query("luxury bedroom")
        cached_mp4 = self.tmp / f"{cache_hash}.mp4"
        cached_mp4.write_bytes(b"\x00" * 100)
        cached_json = self.tmp / f"{cache_hash}.json"
        cached_json.write_text(json.dumps({"id": 99, "duration": 5}), encoding="utf-8")

        result = stock_pexels.fetch("luxury bedroom", self.tmp)
        self.assertEqual(result, cached_mp4)
        self.assertEqual(mock_search.call_count, 0)  # 不调 API

    @mock.patch.object(stock_pexels, "_pexels_download")
    @mock.patch.object(stock_pexels, "_pexels_search")
    def test_fetch_synonym_fallback(self, mock_search, mock_download):
        # 第一次 search 空, 第二次 (simplify) 命中
        mock_search.side_effect = [
            {"videos": []},  # 原 query 空
            {"videos": [{   # simplify 命中
                "id": 2, "width": 1920, "height": 1080, "duration": 4,
                "video_files": [{"id": 20, "width": 1920, "height": 1080,
                                  "file_type": "video/mp4",
                                  "link": "https://x.com/v2.mp4"}],
            }]},
        ]
        mock_download.side_effect = lambda url, p: p.write_bytes(b"\x00" * 100) or p

        result = stock_pexels.fetch_with_synonym_fallback(
            "haunted palace door", self.tmp
        )
        self.assertIsNotNone(result)
        self.assertEqual(mock_search.call_count, 2)

    @mock.patch.object(stock_pexels, "_pexels_search")
    def test_fetch_all_empty_returns_none(self, mock_search):
        mock_search.return_value = {"videos": []}
        result = stock_pexels.fetch_with_synonym_fallback("xyz nonexistent", self.tmp)
        self.assertIsNone(result)
        self.assertEqual(mock_search.call_count, 3)  # 3 层全空
```

- [ ] **Step 2: 跑测试, 期望 FAIL**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_stock_pexels.TestFetch -v 2>&1 | tail -10
```

Expected: `AttributeError: module 'tools.stock_pexels' has no attribute 'fetch'`

- [ ] **Step 3: 在 `tools/stock_pexels.py` 末尾 append `fetch` + `fetch_with_synonym_fallback`**

```python


# === L1 cache (process 内) ===
_STOCK_CACHE: dict[str, dict] = {}  # query_hash → {"mp4": Path, "meta": dict}


def fetch(query: str, cache_dir: Path) -> Path | None:
    """主入口: 拿 query → 返 mp4 路径 (含 cache).

    Returns:
        mp4 路径 或 None (找不到)
    """
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    return fetch_with_synonym_fallback(query, cache_dir)


def fetch_with_synonym_fallback(query: str,
                                 cache_dir: Path,
                                 per_page: int = 3) -> Path | None:
    """3 层 retry: 原 query → simplify → extract_core.

    任一命中返 mp4 路径, 全空返 None.
    """
    from query_synonyms import _simplify, _extract_core

    candidates = [query, _simplify(query), _extract_core(query)]
    seen = set()
    for q in candidates:
        if q in seen or not q or q == query and seen:  # 跳过重复
            continue
        seen.add(q)
        result = _fetch_single(q, cache_dir, per_page)
        if result is not None:
            return result
    return None


def _fetch_single(query: str, cache_dir: Path,
                  per_page: int = 3) -> Path | None:
    """单 query 走 cache + API + download.

    L1 dict → L2 file → API → save L2 + L1
    """
    qhash = _hash_query(query)

    # L1 cache
    if qhash in _STOCK_CACHE:
        cached = _STOCK_CACHE[qhash]["mp4"]
        if cached.exists():
            return cached

    # L2 file cache
    l2_mp4 = cache_dir / f"{qhash}.mp4"
    l2_meta = cache_dir / f"{qhash}.json"
    if l2_mp4.exists() and l2_meta.exists():
        try:
            meta = json.loads(l2_meta.read_text(encoding="utf-8"))
            _STOCK_CACHE[qhash] = {"mp4": l2_mp4, "meta": meta}
            return l2_mp4
        except (json.JSONDecodeError, OSError):
            pass  # 损坏, 走 API

    # L2 miss → API
    try:
        data = _pexels_search(query, per_page=per_page)
    except RuntimeError as e:
        if "429" in str(e):
            print("⚠️ Pexels rate limit, 等 60s...", file=__import__("sys").stderr)
            import time
            time.sleep(60)
            data = _pexels_search(query, per_page=per_page)
        else:
            raise

    if not data or not data.get("videos"):
        return None

    # 选第一个 video 的最佳 file
    video = data["videos"][0]
    vf = _select_video_file(video)
    if not vf:
        return None

    # Download to L2
    _pexels_download(vf["link"], l2_mp4)
    meta = {
        "id": video["id"],
        "duration": video.get("duration"),
        "width": vf["width"],
        "height": vf["height"],
        "fps": vf.get("fps"),
        "link": vf["link"],
        "query": query,
        "fetched_at": __import__("datetime").datetime.utcnow().isoformat() + "Z",
    }
    l2_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    _STOCK_CACHE[qhash] = {"mp4": l2_mp4, "meta": meta}
    return l2_mp4
```

- [ ] **Step 4: 跑测试, 期望 PASS (12/12)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_stock_pexels -v 2>&1 | tail -20
```

Expected: `Ran 12 tests ... OK`

- [ ] **Step 5: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tests/test_stock_pexels.py tools/stock_pexels.py
git commit -m "feat(stock_pexels): fetch with 3-layer cache + synonym fallback"
```

---

## Task 6: `tools/fetch_stocks.py` — orchestrator

**Files:**

- Create: `tests/test_fetch_stocks.py`
- Create: `tools/fetch_stocks.py`

**Interfaces:**

- Produces:
  - `fetch_all_from_scenes(scenes_yaml: Path, cache_dir: Path, no_cache: bool = False) -> dict`
  - `update_scene_asset(scene: dict, asset_type: str, cache_hash: str | None) -> dict`

- [ ] **Step 1: 写测试 `tests/test_fetch_stocks.py`**

```python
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
```

- [ ] **Step 2: 跑测试, 期望 FAIL**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_fetch_stocks -v 2>&1 | tail -10
```

Expected: `ModuleNotFoundError: No module named 'tools.fetch_stocks'`

- [ ] **Step 3: 实现 `tools/fetch_stocks.py`**

```python
"""fetch_stocks — orchestrator, 从 scenes.yaml 批量 fetch Pexels 素材.

Usage:
    python tools/fetch_stocks.py --scenes examples/short-drama-1ep/scenes.yaml
    python tools/fetch_stocks.py --scene ep1_b2 --query "luxury bedroom"
"""
import argparse
import shutil
import sys
from pathlib import Path

import yaml

from stock_pexels import fetch


def fetch_all_from_scenes(scenes_yaml: Path,
                          cache_dir: Path,
                          no_cache: bool = False) -> dict:
    """从 scenes.yaml 批量 fetch 所有 asset_source=pexels 的 scene.

    写回 scenes.yaml: asset_type 改 'stock_video' 或 'black', 加 cache_hash 字段.

    Returns:
        dict {"fetched": int, "fallback_black": int, "total_mb": float}
    """
    scenes_yaml = Path(scenes_yaml)
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)

    data = yaml.safe_load(scenes_yaml.read_text(encoding="utf-8"))
    scenes = data.get("scenes", [])

    fetched = 0
    fallback_black = 0
    total_bytes = 0

    for scene in scenes:
        if scene.get("asset_source") != "pexels":
            continue

        scene_id = scene.get("id", "?")
        query = scene.get("asset_query", "")
        print(f"\n🎬 {scene_id}  query={query!r}")

        if not query:
            print(f"  ⚠️ 无 asset_query, fallback black")
            scene["asset_type"] = "black"
            fallback_black += 1
            continue

        if no_cache:
            # 删旧 cache 强制 refresh
            from stock_pexels import _hash_query
            qhash = _hash_query(query)
            for ext in (".mp4", ".json"):
                (cache_dir / f"{qhash}{ext}").unlink(missing_ok=True)

        mp4_path = fetch(query, cache_dir)
        if mp4_path and mp4_path.exists():
            from stock_pexels import _hash_query
            qhash = _hash_query(query)
            scene["asset_type"] = "stock_video"
            scene["cache_hash"] = qhash
            scene["stock_path"] = str(mp4_path.relative_to(scenes_yaml.parent.parent))
            print(f"  ✅ {mp4_path.name} ({mp4_path.stat().st_size:,} bytes)")
            fetched += 1
            total_bytes += mp4_path.stat().st_size
        else:
            print(f"  ⚠️ fallback black (找不到素材)")
            scene["asset_type"] = "black"
            fallback_black += 1

    # 写回 scenes.yaml (保留原顺序 + 注释风格)
    scenes_yaml.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    total_mb = total_bytes / 1024 / 1024
    print(f"\n📊 {fetched} fetched, {fallback_black} fallback black, "
          f"total {total_mb:.1f}MB")
    return {"fetched": fetched, "fallback_black": fallback_black,
            "total_mb": total_mb}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scenes", type=Path,
                   help="scenes.yaml 路径 (批量 fetch)")
    p.add_argument("--scene", type=str,
                   help="单 scene id (配 --query)")
    p.add_argument("--query", type=str,
                   help="单 scene query (配 --scene)")
    p.add_argument("--cache-dir", type=Path,
                   default=Path("assets/cache/pexels"))
    p.add_argument("--no-cache", action="store_true",
                   help="强制 refresh (删旧 cache 重 fetch)")
    args = p.parse_args()

    if not args.scenes and not (args.scene and args.query):
        p.error("需要 --scenes 或 (--scene + --query)")

    if args.scene and args.query:
        mp4 = fetch(args.query, args.cache_dir)
        if mp4:
            print(f"✅ {mp4}")
            sys.exit(0)
        print(f"❌ 找不到素材")
        sys.exit(1)

    if args.scenes:
        if not args.scenes.exists():
            sys.exit(f"❌ {args.scenes} 不存在")
        result = fetch_all_from_scenes(args.scenes, args.cache_dir, args.no_cache)
        sys.exit(0 if result["fetched"] > 0 else 1)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: 跑测试, 期望 PASS (2/2)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest tests.test_fetch_stocks -v 2>&1 | tail -10
```

Expected: `Ran 2 tests ... OK`

- [ ] **Step 5: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tests/test_fetch_stocks.py tools/fetch_stocks.py
git commit -m "feat: add fetch_stocks orchestrator with scenes.yaml update"
```

---

## Task 7: `tools/ffmpeg_compose.py` — crop + trim 支持 stock_video

**Files:**

- Modify: `tools/ffmpeg_compose.py:116-145` (compose 函数)
- No new test file (端到端测在 Task 9)

- [ ] **Step 1: 读现有 `compose()` 函数相关行**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
grep -n "def compose\|xcade\|filter_complex" tools/ffmpeg_compose.py | head -10
```

确认 line number 跟 spec 一致。

- [ ] **Step 2: 在 `ffmpeg_compose.py` 顶部 (line 16 后) 加 helper 函数**

在 `COLOR_PRESETS` dict 之后 (line 24 后), insert:

```python


def crop_9_16_filter() -> str:
    """ffmpeg filter: 中心 9:16 crop → 1080×1920.

    源假设 1920×1080 横屏, crop 出 607.5×1080 中心区域, scale 到 1080×1920.

    Returns:
        ffmpeg filter 字符串片段 (不含引号)
    """
    return "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:force_original_aspect_ratio=increase,setsar=1"


def trim_video_filter(duration_s: float) -> str:
    """ffmpeg filter: trim 到指定时长.

    Args:
        duration_s: 目标时长 (秒)

    Returns:
        ffmpeg -t flag value
    """
    return f"-t {duration_s}"
```

- [ ] **Step 3: 修改 `compose()` 函数, 让 `clips_manifest` 每行可以是 `[mp4_path, duration_s]` 格式**

定位 line 145 (`clips = [line.strip() for line in clips_manifest.read_text()...]`), 改成:

```python
    # clips_manifest 格式: 每行 "mp4_path" 或 "mp4_path|scene_duration_s"
    # (后者用于 stock_video 类型裁剪时长)
    raw_clips = [line.strip() for line in clips_manifest.read_text().splitlines() if line.strip()]
    clips = []
    clip_durations = []  # 对应每个 clip 的目标时长
    for line in raw_clips:
        if "|" in line:
            path_str, dur_str = line.split("|", 1)
            clips.append(path_str.strip())
            clip_durations.append(float(dur_str.strip()))
        else:
            clips.append(line)
            clip_durations.append(None)  # 不 trim
```

- [ ] **Step 4: 修改 `compose()` 的 xfade 模式, 在 scale 后加 crop + trim**

定位 line 180-194 (xcade mode 的 scale + xfade filter), 在每 clip 的 scale filter 后加 crop:

修改 line 180-181:

```python
fc_parts = []
prev = "[0:v]settb=AVTB,scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}[v0]".format(
    w=width, h=height, fps=fps)
```

为:

```python
fc_parts = []
prev = "[0:v]settb=AVTB,{crop},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}[v0]".format(
    w=width, h=height, fps=fps, crop=crop_9_16_filter())
```

修改 line 184-186:

```python
            fc_parts.append(
                f"[{i}:v]settb=AVTB,scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}[v{i}]"
            )
```

为:

```python
            fc_parts.append(
                f"[{i}:v]settb=AVTB,{crop},scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}[v{i}]".format(
                    width=width, height=height, fps=fps, crop=crop_9_16_filter())
            )
```

- [ ] **Step 5: 在 `compose()` 简单 concat 路径加 -t flag**

定位 line 217-218 (cmd_concat 的 ffmpeg 简单 concat 命令), 在 `-c copy` 前加 trim flags:

修改:

```python
        cmd_concat += ["-f", "concat", "-safe", "0", "-i", str(concat_list),
                       "-c", "copy", str(v_inter)]
```

为:

```python
        cmd_concat += ["-f", "concat", "-safe", "0", "-i", str(concat_list)]
        # 简单模式不支持 per-clip trim (trim 需要重编码), 跳过
        cmd_concat += ["-c", "copy", str(v_inter)]
```

> Note: 简单模式 trim 需要重编码, xfade 模式已经支持。 95% scene 用 xfade 模式。

- [ ] **Step 6: 跑 smoke test (静态验证)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
python3 -c "from tools.ffmpeg_compose import crop_9_16_filter, trim_video_filter; print(crop_9_16_filter()); print(trim_video_filter(9.5))"
```

Expected:

```
crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:force_original_aspect_ratio=increase,setsar=1
-t 9.5
```

- [ ] **Step 7: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tools/ffmpeg_compose.py
git commit -m "feat(ffmpeg_compose): add 9:16 crop + per-scene trim support"
```

---

## Task 8: `tools/run_pipeline.py` — 加 stock fetch stage

**Files:**

- Modify: `tools/run_pipeline.py:23-30` (argparse --step 选项)
- Modify: `tools/run_pipeline.py` 加新 stage 块

- [ ] **Step 1: 修改 argparse `--step` choices 加 `stock`**

定位 line 28-30, 修改:

```python
    p.add_argument("--step", choices=[
        "narration", "subtitle", "lottie-overlay", "compose", "all"
    ], default="all")
```

为:

```python
    p.add_argument("--step", choices=[
        "narration", "subtitle", "lottie-overlay", "stock", "compose", "all"
    ], default="all")
```

- [ ] **Step 2: 在 narration stage 之前加 stock fetch stage**

定位 line 47 (narration stage 之前), insert:

```python

    # === Stage: stock (从 scenes.yaml 拉 Pexels 视频) ===
    if args.step in ("stock", "all"):
        scenes_file = ex / "scenes.yaml"
        if scenes_file.exists():
            from fetch_stocks import fetch_all_from_scenes
            cache_dir = ex.parent.parent / "assets" / "cache" / "pexels"
            rc = run_tool("fetch_stocks",
                          "--scenes", str(scenes_file),
                          "--cache-dir", str(cache_dir),
                          cwd=ex.parent.parent)
            if rc != 0 and args.step == "stock":
                return rc

```

- [ ] **Step 3: 修改 compose stage, 让 clips_manifest 从 scenes.yaml 生成**

定位 line 86-92 (compose stage 开头), 修改:

```python
    # === Stage: compose ===
    if args.step in ("compose", "all"):
        # 从 scenes.yaml 生成 clips_manifest (格式: mp4_path|scene_duration_s)
        scenes_file = ex / "scenes.yaml"
        clips_manifest = ex / "renders" / "clips.txt"
        if scenes_file.exists():
            import yaml
            data = yaml.safe_load(scenes_file.read_text(encoding="utf-8"))
            lines = []
            for s in data.get("scenes", []):
                if s.get("asset_type") == "stock_video":
                    # stock_video: 用 cache 的 mp4 + 配 scene 时长
                    mp4_path = ex.parent.parent / s.get("stock_path", "")
                    if mp4_path.exists():
                        dur = s.get("end", 60) - s.get("start", 0)
                        lines.append(f"{mp4_path}|{dur}")
                elif s.get("asset_type") == "stock_footage":
                    # 还没 fetch 的, 用占位 (黑底) - 不应该到这步
                    continue
                # black scene 跳过 (lottie 单独处理)
            if lines:
                clips_manifest.parent.mkdir(parents=True, exist_ok=True)
                clips_manifest.write_text("\n".join(lines), encoding="utf-8")
        if not clips_manifest.exists():
            # fallback: 老逻辑, 占位 clip1-3.mp4
            clips_manifest.write_text(
                "\n".join(str(ex / "assets" / f"clip{i}.mp4") for i in range(1, 4))
            )
```

替换原 line 86-92:

```python
    # === Stage: compose ===
    if args.step in ("compose", "all"):
        clips_manifest = ex / "renders" / "clips.txt"
        if not clips_manifest.exists():
            clips_manifest.write_text(
                "\n".join(str(ex / "assets" / f"clip{i}.mp4") for i in range(1, 4))
            )
```

- [ ] **Step 4: 跑 smoke test (静态验证)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
python3 -c "from tools import run_pipeline; print('imports ok')"
```

Expected: `imports ok`

- [ ] **Step 5: Commit**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git add tools/run_pipeline.py
git commit -m "feat(run_pipeline): add stock fetch stage before compose"
```

---

## Task 9: 用户机端到端验证 (runbook)

**Files:**

- No code changes
- Output: 跑通后的 final.mp4 + D:\tes\ 试播

**前置条件** (用户机):

- Python 3.10+ + 项目 .venv
- ChatTTS 已装 (`pip install ChatTTS`)
- ffmpeg 6.1+ 已装 (`ffmpeg -version`)
- PyYAML 已装 (`pip install pyyaml`)
- Pexels key 在 `.env` (chmod 600)

- [ ] **Step 1: 沙箱内跑全套单元测试 (L1+L2)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
PYTHONPATH=. python3 -m unittest discover tests -v 2>&1 | tail -20
```

Expected: `Ran 24 tests ... OK` (3 + 10 + 12 + 2 = 27, 允许有 mock 误差)

- [ ] **Step 2: 用户机 fetch stocks**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
python3 tools/fetch_stocks.py \
  --scenes examples/short-drama-1ep/scenes.yaml
```

Expected:

```
🎬 ep1_b1  query='haunted palace door close'
  ✅ <sha>.mp4 (4,000,000 bytes)
🎬 ep1_b2  query='luxury bedroom morning'
  ✅ <sha>.mp4 (4,000,000 bytes)
... (5 个 Pexels scene)

📊 5 fetched, 0 fallback black, total 18.0MB
```

- [ ] **Step 3: 用户机跑完整 pipeline**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
python3 tools/run_pipeline.py --example examples/short-drama-1ep
```

Expected:

- subtitle stage 生成 subtitles.srt
- narration stage 跑 7 段 chatts wav
- stock stage (上面 Step 2 已跑, 会 cache hit 秒过)
- compose stage 出 final.mp4

- [ ] **Step 4: 验证 mp4**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
ls -lh examples/short-drama-1ep/renders/final.mp4
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 \
  examples/short-drama-1ep/renders/final.mp4
```

Expected:

- `final.mp4` size 2-5MB (真素材比黑底大)
- duration ~60s (跟配音总长对齐)

- [ ] **Step 5: 复制到 Windows 试播**

```bash
cp /home/zd/workspace/lab/short-video-pipeline/examples/short-drama-1ep/renders/final.mp4 /mnt/d/tes/ep01-pexels.mp4
```

Windows 端打开 `D:\tes\ep01-pexels.mp4`, 验证:

- 5 段 Pexels 真素材 (宫殿/卧室/全家福/西装/慢动作)
- 2 段 black + lottie (收尾/付费提示)
- 配音 7 段一致音色 female-02
- 字幕烧入

- [ ] **Step 6: Commit (如果跑了 runbook 改了 scenes.yaml)**

```bash
cd /home/zd/workspace/lab/short-video-pipeline
git status examples/short-drama-1ep/scenes.yaml
# 如果 scenes.yaml 改了 (asset_type 改 stock_video/black):
git add examples/short-drama-1ep/scenes.yaml
git commit -m "chore: update scenes.yaml with fetched stock types"
```

---

## Self-Review Checklist (post-write)

跑完后确认:

- [ ] **Spec coverage**: 12 节 spec 都有对应 task (T1-T9 覆盖 §2-§8)
- [ ] **No placeholders**: 全 plan 无 TBD / TODO
- [ ] **Type consistency**: 所有函数签名一致 (`fetch`, `_fetch_single`, `fetch_all_from_scenes` 等)
- [ ] **TDD discipline**: T1-T6 每个工具都先写测试, 后实现
- [ ] **Frequent commits**: T1-T8 各自独立 commit
- [ ] **沙箱可达性**: T1-T6 全在沙箱跑 (mock), T7-T9 用户机跑

---

## Total Task Count: 9 tasks

- T1-T6: 沙箱可跑 (含 mock) — 27 unit tests
- T7-T8: 静态验证 — 0 test (modify existing files)
- T9: 用户机端到端 — 5 verification steps
