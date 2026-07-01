# Pexels Stock Footage Integration — Design Spec

**Date**: 2026-07-01
**Status**: Draft (post-brainstorm, pending user review)
**Project**: short-video-pipeline (`~/workspace/lab/short-video-pipeline/`)
**Author**: Claude (brainstorming session with 大哥)

---

## 1. Background

短剧项目当前 `examples/short-drama-1ep/ep01.mp4` 是 60s 黑底 + 7 段配音, 没法发抖音 — 需要真素材填充 scene。

Pexels 提供免费 API (https://api.pexels.com/videos/search), 30 万+ 视频, Pexels License 允许商业使用。

scenes.yaml 已预埋 Pexels 字段 (`asset_type: stock_footage` + `asset_source: pexels` + `asset_query: "luxury bedroom morning"` 等), 缺的是 fetch 工具 + cache + crop + 与 ffmpeg_compose.py 集成。

`examples/short-drama-1ep/script.md` 7 拍, 5 拍用 Pexels (b1-b5 宫殿/卧室/全家福/西装/慢动作), 2 拍用 black + lottie (b6-b7 收尾/付费提示)。

大哥已提供 Pexels API key (从 Pexels 官网注册, 写到 `.env` chmod 600)。

## 2. Goals

- **G1**: 给定 scene 的 `asset_query`, 从 Pexels 拉真视频素材
- **G2**: 同 query 跨集复用, 零重复下载
- **G3**: 找不到 → 自动同义词 fallback → 黑底兜底
- **G4**: 横屏 Pexels 视频 → 竖屏 1080×1920 抖音格式 (center crop)
- **G5**: 跟现有 run_pipeline.py + ffmpeg_compose.py 无缝集成

## 3. Non-Goals

- NG1: 不做 AI 视频生成 (Seedance/可灵 — 单独 spec)
- NG2: 不做角色一致性 (Soul ID / IPAdapter — 单独 spec)
- NG3: 不做 Pexels 视频智能评分 (美丑相关 — 人工挑)
- NG4: 不做跨项目素材库同步 (每项目独立 cache)
- NG5: 不做 Web UI / TUI

## 4. Architecture

### 4.1 目录布局 (Pexels 接入增量)

```
short-video-pipeline/
├── .env                                # 已建 (chmod 600), 含 PEXELS_API_KEY
├── .env.example                        # 已建 (git-tracked 模板)
├── .gitignore                          # 已建, .env / assets/cache/ 忽略
├── voices/                             # voice cloning (上轮 spec)
├── assets/
│   ├── cache/
│   │   └── pexels/                     # 新增, L2 cache 目录
│   │       ├── <sha256>.mp4            # query hash → 永久缓存 mp4
│   │       └── <sha256>.json           # metadata (id, duration, link, query)
│   ├── lottie/
│   └── bgm/
├── examples/short-drama-1ep/
│   ├── scenes.yaml                     # 已预埋 Pexels 字段
│   └── assets/clip*.mp4                # 占位 (将被 Pexels 替换)
├── tools/
│   ├── _secrets.py                     # 新增, 统一读 .env
│   ├── stock_pexels.py                 # 新增, 主工具 (search + download + cache)
│   ├── query_synonyms.py               # 新增, 同义词 fallback 规则
│   ├── fetch_stocks.py                 # 新增, orchestrator (从 scenes.yaml 批量 fetch)
│   └── ffmpeg_compose.py               # 改, 接受 mp4 路径 + crop + trim
└── schemas/
    └── query_synonyms.json.template    # 新增, 默认同义词表 (覆盖 50 常用短剧词)
```

### 4.2 Cache 架构 (三层)

```
L1 内存:    _STOCK_CACHE dict            (process 内, 单次 run)
L2 文件:    assets/cache/pexels/         (跨 process, 永久, sha256 文件名)
L3 scenes.yaml: scene.asset_query        (跨项目, 配置驱动)
```

**查询流程** (用 `ep1_b2` 配 `asset_query: "luxury bedroom morning"`):

```
1. query_hash = sha256("luxury bedroom morning")[:16]
2. 查 L1 dict[query_hash]
   ├─ 命中 → 用 cached mp4 路径
   └─ miss ↓
3. 查 L2 文件 assets/cache/pexels/<query_hash>.mp4
   ├─ 命中 → load to L1 + 用
   └─ miss ↓
4. fetch_with_synonym_fallback("luxury bedroom morning")
   ├─ 原 query → search → 命中/空
   ├─ 简化 (删形容词) → search → 命中/空
   ├─ 拆词 (取前 2 个核心词) → search → 命中/空
   └─ 全空 → asset_type 改 'black' (warn) → fallback
5. download mp4 → save to L2
6. record metadata → L1
7. 用
```

### 4.3 同义词 Fallback 策略 (3 层规则)

```python
def fetch_with_synonym_fallback(query: str, per_page: int = 3) -> dict | None:
    """3 层 retry, 任一命中返结果, 全空返 None."""
    candidates = [
        query,                              # 原 query
        _simplify(query),                   # 删形容词 (haunted/ancient/luxury/slow/...)
        _extract_core(query),               # 拆词取前 2 个核心词
    ]
    seen = set()
    for q in candidates:
        if q in seen or not q:
            continue
        seen.add(q)
        result = _pexels_search(q, per_page=per_page)
        if result and result.get("videos"):
            return result
    return None
```

**Why 规则而非 WordNet/LLM**:

- 零外部依赖, 沙箱可跑
- 短剧 query 套路化 ("luxury X" / "ancient Y" / "slow motion Z"), 规则覆盖 80%
- 大哥可手动维护 `query_synonyms.json` 加特殊 case

**简化规则** (`_simplify`):

- 删常见形容词: haunted, ancient, luxury, slow motion, dramatic, cinematic, vintage, modern, beautiful, dark, bright
- 删常见时间词: morning, evening, night, day
- 保留核心名词+动词

**拆词规则** (`_extract_core`):

- 按空格拆, 取前 2 个非空词
- 例: "slow motion turn around" → "slow turn"

### 4.4 Pexels API 真实形态

endpoint: `GET https://api.pexels.com/videos/search?query=<q>&per_page=<n>`
header: `Authorization: <PEXELS_API_KEY>`

response JSON shape:

```json
{
  "page": 1,
  "per_page": 2,
  "videos": [
    {
      "id": 29466040,
      "width": 1920,
      "height": 1080,
      "duration": 4,
      "video_files": [
        {"id": 12684298, "width": 640, "height": 360, "fps": 59.94,
         "link": "https://videos.pexels.com/video-files/.../..._640_360_60fps.mp4",
         "size": 620489},
        {"id": 12684301, "width": 1920, "height": 1080, "fps": 59.94,
         "link": "https://.../..._1920_1080_60fps.mp4", "size": 4233175}
      ],
      ...
    }
  ]
}
```

**选 video_file 策略**:

- 优先选 ratio 接近 9:16 的 (portrait / square)
- 没有则选 1920×1080 (横屏, 后续 crop 到竖屏)
- file size < 10MB 优先 (下载快)
- 排除 file_type != "video/mp4"

### 4.5 Crop 策略 (1080×1920 中心裁剪)

```python
# Pexels 视频通常 1920×1080 (横屏, ratio 16:9)
# 我们要 1080×1920 (竖屏, ratio 9:16)
# ffmpeg filter: 中心 9:16 crop → 1080×1920

filter_complex = (
    f"[0:v]crop=ih*9/16:ih:(iw-ih*9/16)/2:0,"  # 中心 9:16 crop
    f"scale={width}:{height}:force_original_aspect_ratio=increase,"
    f"setsar=1[v]"
)
# 源 1920×1080 (16:9 横屏) → 9:16 中心裁剪:
#   crop width  = ih * 9/16 = 1080 * 9/16 = 607.5
#   crop height = ih        = 1080 (全高度)
#   x offset    = (iw - crop_w)/2 = (1920 - 607.5)/2 = 656.25
# 之后 scale 607.5×1080 → 1080×1920 (同 ratio 9:16, 无变形)
```

### 4.6 Trim 策略 (Pexels video 时长 ≠ scene 时长)

```python
# scene duration_s = end - start (e.g. 12s for b2)
# Pexels video duration = 4-30s
#
# 规则:
# - video >= scene → trim 前 scene 时长 (用 ffmpeg `-t` flag)
# - video < scene → trim + loop 到 scene 时长 (用 ffmpeg `-stream_loop -1 -i` 06-30 教训已验证)
# - 默认 trim (简单, 99% scene 短于 video)
```

## 5. CLI 接口

### 5.1 命令矩阵

| 命令                                                           | 作用                         |
| -------------------------------------------------------------- | ---------------------------- |
| `python tools/fetch_stocks.py --scenes scenes.yaml`            | 批量 fetch 所有 Pexels scene |
| `python tools/fetch_stocks.py --scene ep1_b2 --query "..."`    | 单 scene fetch               |
| `python tools/fetch_stocks.py --scenes scenes.yaml --no-cache` | 强制刷新 (绕过 L2 cache)     |

### 5.2 详细命令

**1. 批量 fetch** (主用法)

```bash
python tools/fetch_stocks.py \
  --scenes examples/short-drama-1ep/scenes.yaml
```

输出:

```
📦 Fetching 5 Pexels scenes from examples/short-drama-1ep/scenes.yaml

ep1_b1  "haunted palace door close"    → 简化 "palace close"      ✅ <sha>.mp4 (4MB)
ep1_b2  "luxury bedroom morning"       → 原 query                  ✅ <sha>.mp4 (4MB)
ep1_b3  "family bowing respect"        → 拆词 "family respect"     ✅ <sha>.mp4 (3MB)
ep1_b4  "suit businessman"             → 原 query                  ✅ <sha>.mp4 (5MB)
ep1_b5  "slow motion turn around"      → 简化 "turn around"        ✅ <sha>.mp4 (2MB)

📊 5/5 fetched, 0 fallback to black, total 18MB

✅ 下一步: python tools/run_pipeline.py --example examples/short-drama-1ep
```

**2. 单 scene fetch** (测试用)

```bash
python tools/fetch_stocks.py --scene ep1_b2 --query "luxury bedroom"
# → 单独 fetch ep1_b2 (绕过 scenes.yaml)
```

**3. 强制刷新**

```bash
python tools/fetch_stocks.py --scenes scenes.yaml --no-cache
# → 删 L2 cache, 重新下载
```

### 5.3 与现有 pipeline 集成

```bash
# 旧 workflow (黑底):
python tools/run_pipeline.py --example examples/short-drama-1ep

# 新 workflow (Pexels + 黑底):
python tools/fetch_stocks.py --scenes examples/short-drama-1ep/scenes.yaml
python tools/run_pipeline.py --example examples/short-drama-1ep
# run_pipeline.py 自动读 fetch 后的 scenes.yaml (asset_type 改 stock_video)
```

## 6. Data Flow

### 6.1 端到端 fetch flow

```
大哥: python tools/fetch_stocks.py --scenes examples/short-drama-1ep/scenes.yaml
       ↓
[1] fetch_stocks.py 读 scenes.yaml, 过滤 asset_source=pexels
       ↓
[2] 对每个 scene:
       ├─ 算 query_hash = sha256(asset_query)[:16]
       ├─ 查 L1 dict
       ├─ miss → 查 L2 file (assets/cache/pexels/<hash>.mp4)
       ├─ miss → fetch_with_synonym_fallback()
       │         ├─ 原 query → _pexels_search(q) → 命中/空
       │         ├─ 简化 → _pexels_search(_simplify(q)) → 命中/空
       │         ├─ 拆词 → _pexels_search(_extract_core(q)) → 命中/空
       │         └─ 全空 → warn + asset_type 改 'black'
       ├─ 命中 → _pexels_download(video_url) → save to L2 + record metadata
       └─ 用
       ↓
[3] 更新 scenes.yaml (asset_type 改 'stock_video' 或 'black', 加 cache_hash 字段)
       ↓
[4] 打印汇总报告
       ↓
[5] 退出
```

### 6.2 端到端 compose flow (ffmpeg_compose.py 改动)

```
[1] ffmpeg_compose.py 读 scenes.yaml
       ↓
[2] 对每个 scene:
       ├─ asset_type = 'stock_video' → 从 cache 拿 mp4 + crop + trim
       ├─ asset_type = 'black' → 现有黑底逻辑 (lottie overlay)
       └─ asset_type = 'image' → 现有静态图逻辑
       ↓
[3] clip_manifest (每行一个 mp4 路径) 自动生成
       ↓
[4] 现有 xfade + 调色 + 字幕 + BGM 链路不变
       ↓
[5] 输出 final.mp4 (1080×1920 竖屏, 7 scene)
```

### 6.3 新增函数签名

```python
# --- _secrets.py (新增) ---
def get(key: str, required: bool = False) -> str | None:
    """读 env var, fallback 到 .env 文件 parse."""

# --- stock_pexels.py (新增) ---
def _pexels_search(query: str, per_page: int = 3) -> dict | None:
    """调 Pexels API search, 返 JSON 或 None."""

def _pexels_download(video_url: str, target_path: Path) -> Path:
    """下载 mp4 到 target_path (含进度提示)."""

def _select_video_file(video: dict) -> dict | None:
    """从 video_files 选最合适的 mp4 (9:16 / 1920×1080 / < 10MB)."""

def fetch(query: str, cache_dir: Path) -> Path | None:
    """search + cache + fallback, 返 mp4 路径或 None."""

# --- query_synonyms.py (新增) ---
STOP_WORDS = {"haunted", "ancient", "luxury", "slow motion", ...}

def _simplify(query: str) -> str:
    """删 STOP_WORDS 里的形容词."""

def _extract_core(query: str) -> str:
    """拆词取前 2 个核心词."""

def fetch_with_synonym_fallback(query: str,
                                 cache_dir: Path,
                                 per_page: int = 3) -> Path | None:
    """3 层 retry."""

# --- fetch_stocks.py (新增, orchestrator) ---
def fetch_all_from_scenes(scenes_yaml: Path, cache_dir: Path,
                          no_cache: bool = False) -> dict:
    """从 scenes.yaml 批量 fetch, 写回 scenes.yaml."""

def main():
    """CLI 入口."""
```

## 7. Error Handling

| 场景                                | 行为                                                     | Exit |
| ----------------------------------- | -------------------------------------------------------- | ---- |
| `.env` 不存在 / 无 `PEXELS_API_KEY` | ❌ "PEXELS_API_KEY 未设置, 参考 .env.example"            | 1    |
| API 401 (key 错)                    | ❌ "API key 无效, 去 https://www.pexels.com/api/ 重新拿" | 1    |
| API 429 (rate limit)                | ⚠️ warn + 等 60s + retry 1 次                            | 0    |
| Search 返空 + fallback 全空         | ⚠️ warn + asset_type 改 'black' + 继续                   | 0    |
| 视频下载 404 (被删)                 | ❌ "video {id} 404, 删 cache 重 fetch"                   | 1    |
| 网络 timeout (curl/requests)        | ⚠️ warn + retry 1 次 (5s 后)                             | 0    |
| Video duration < scene duration     | ⚠️ warn (会 loop, 简单 trim 也行)                        | 0    |
| crop 后 ratio 不对                  | 自动 fallback scale + pad                                | 0    |
| scenes.yaml 损坏                    | ❌ "scenes.yaml 损坏: {err}"                             | 1    |
| cache dir 写不了                    | ❌ "无法写 {cache_dir}, 检查权限"                        | 1    |

**错误消息格式**: `❌ {动作} 失败: {原因}\n💡 {建议}`

## 8. Testing Strategy

### L1 单元测试 (沙箱可跑, mock Pexels)

```python
# tests/test_stock_pexels.py
def test_query_hash_deterministic():
    """同 query → 同 hash."""

def test_simplify_query_removes_adjectives():
    '"haunted palace door close" → "palace door close"'
    '"luxury bedroom morning" → "bedroom"'

def test_extract_core_query():
    '"slow motion turn around" → "slow turn"'

def test_synonym_fallback_chain():
    """3 层 retry, mock search 返 [空, 空, 命中]."""

def test_cache_hit_skips_download():
    """L2 hit → download 调 0 次."""

def test_cache_miss_calls_api_once():
    """L2 miss → download 调 1 次."""

def test_select_video_file_prefers_portrait():
    """有 9:16 选 9:16, 没有选 1920×1080."""

def test_select_video_file_filters_non_mp4():
    """排除 file_type != 'video/mp4'."""
```

### L2 集成测试 (沙箱 mock + 真网络环境)

```python
def test_full_fetch_with_cache(tmp_path):
    """5 scene 跑完, 第二次全 cache hit."""

def test_scene_yaml_updated_with_stock_video():
    """fetch 后 scenes.yaml asset_type 改 'stock_video'."""

def test_fallback_to_black_when_no_results():
    """search 全空 → asset_type 改 'black'."""
```

### L3 端到端 (用户机, 真 Pexels + 真 ffmpeg)

```bash
# 真 Pexels 调用
python tools/fetch_stocks.py --scenes examples/short-drama-1ep/scenes.yaml
# 期望: 5 scene 拿到 (含 fallback), 18MB 下载到 assets/cache/pexels/

# 跑完整 pipeline
python tools/run_pipeline.py --example examples/short-drama-1ep
# 期望: final.mp4 是 1080×1920 竖屏 + 7 scene (5 Pexels + 2 black)
# 真素材替代黑底, 时长跟配音对齐

# 验证 mp4
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 final.mp4
# 期望: 60s 左右 (跟配音总长对齐)
```

### L4 回归 (现有功能不能坏)

```bash
# 现有 --voice female-02 仍然能跑
python tools/narration_gen.py --voice female-02 --text "hi" --out /tmp/x.wav

# 现有 batch 仍然能跑
python tools/narration_gen.py --from-script script.md --out renders/

# 现有 black scene (b6/b7) 仍然 work (lottie overlay 不破)
```

### 沙箱承诺

- L1 + L2 全绿才交付
- L3 给完整 runbook, Bash tool 直接调 (跟 06-30 ChatTTS + ffmpeg 同模式)
- L4 不回归

## 9. Risks & Mitigations

| 风险                                        | 缓解                                                               |
| ------------------------------------------- | ------------------------------------------------------------------ |
| Pexels 视频被删 (404 失效)                  | cache 文件保留, 检测 404 → 重新 fetch, 老文件归档 `.404`           |
| API rate limit (200/hr)                     | 大集数场景: 5 scene × 70 集 = 350 calls (够, 但 ~2h)               |
| 视频 ratio 不标准 (Pexels 偶尔有奇怪 ratio) | crop filter 自动 center crop, 不 match 走 scale+pad                |
| 版权 / license                              | Pexels License 允许商业使用, 不要求署名 (但建议)                   |
| Key 泄露 (已在对话历史)                     | 强烈建议大哥 rotate (revoke + regenerate), 已建 `.env` chmod 600   |
| 同义词 fallback 选错视频 (语义偏)           | 大哥可在 `query_synonyms.json` 手动覆盖, 也可手动 fetch 后 approve |
| video_files link 临时失效 (CDN 抖动)        | retry 1 次 + warn                                                  |

## 10. Out of Scope (Future Work)

- F1: AI 视频生成 (Seedance 2.5 / 可灵 — 单独 spec, blocker #1)
- F2: 角色一致性 (Soul ID / IPAdapter — 单独 spec, blocker #2)
- F3: Pexels 视频智能评分 (美丑相关 — 人工挑)
- F4: 跨项目素材库同步 (`assets-registry` 中央仓库)
- F5: 视频智能 trim (取最有信息量片段, 而非前 N 秒)

## 11. Open Questions

无。 所有设计决策已在 brainstorming 阶段拍板:

- ✅ API key: `.env` chmod 600 (已建)
- ✅ Cache 策略: L2 永久复用 (query hash)
- ✅ Fallback: 3 层规则 (原 → 简化 → 拆词), 自动 retry, 全空退黑底
- ✅ Crop: 中心 9:16 → 1080×1920 竖屏
- ✅ Trim: 简单 trim 前 scene 时长 (video ≥ scene)
- ✅ CLI: `fetch_stocks.py` orchestrator + `stock_pexels.py` 核心
- ✅ 集成: 与 run_pipeline.py + ffmpeg_compose.py 串联

## 12. References

- Pexels API: https://api.pexels.com/videos/search (endpoint 已验证)
- Pexels License: https://www.pexels.com/license/ (允许商业用, 不要求署名)
- Existing scenes.yaml: `examples/short-drama-1ep/scenes.yaml` (5 Pexels + 2 black)
- Existing ffmpeg_compose.py: `tools/ffmpeg_compose.py` (334 行, 接受 clips_manifest)
- Existing run_pipeline.py: `tools/run_pipeline.py` (编排 7 stage)
- 2026-07-01 voice cloning spec: `docs/superpowers/specs/2026-07-01-voice-cloning-design.md` (同 brainstorming 流程)
- 2026-07-01 daily log: `~/.claude/projects/-tmp/memory/daily/2026-07-01.md` (音色修复 + P3 状态)
