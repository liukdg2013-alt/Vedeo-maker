# short-drama-writer R5 接入点设计

## 现状

- **short-drama-writer v0.4**: 8 题材剧本写作, R4 full_test 91.92
- **short-video-pipeline**: 7 步骨架, Stage 2 完成 4 tool + 1 短剧 demo
- **需要做的 R5 增量**: 把 `script.md` 自动产生出来不用人手写 → 让 short-drama-writer 直接吐 `script.md` 给 pipeline

## 短剧剧本格式兼容表

`short-drama-writer R4 输出` ⇆ `script.md (pipeline input)`:

| short-drama-writer 字段    | script.md 拍号格式                  | 一致性        |
| -------------------------- | ----------------------------------- | ------------- |
| `title`                    | `# 《[title]》 第 X 集`             | ✅ 1:1        |
| `episode_summary`          | (元数据, 不进拍表)                  | ✅            |
| `scenes[]`                 | `## 拍N 0-3s\n旁白: ...\n镜头: ...` | ⚠️ **需转换** |
| `scene.narration`          | `旁白: [text]`                      | ✅ 1:1        |
| `scene.visual_description` | `镜头: [text]`                      | ✅ 1:1        |
| `scene.duration`           | `拍N [start]-[end]s`                | ⚠️ **需计算** |
| `scene.characters[]`       | (无, 走 lottie overlay)             | ➕            |

## 转换器 (R5 新增)

新增 `examples/short-drama-1ep/from_short_drama_writer.py`:

```python
# 伪代码示意
def convert(sw_json: dict, episode: int = 1) -> str:
    """short-drama-writer 输出 JSON → script.md."""
    lines = [f"# 《{sw_json['title']}》 第 {episode} 集"]
    cur = 0
    for i, scene in enumerate(sw_json['scenes'], 1):
        dur = scene['duration']           # 秒
        end = cur + dur
        lines.append(f"## 拍{i} {cur}-{end}s")
        lines.append(f"旁白: {scene['narration']}")
        lines.append(f"镜头: {scene['visual_description']}")
        cur = end
    return "\n\n".join(lines)
```

## scenes.yaml 自动生成

**Why**: `scene_plan` stage 现在手工写 scenes.yaml, R5 应该自动从 script.md + 一些模板字段出 scenes.yaml:

```python
def scenes_from_script(script_md: Path, episode: str) -> dict:
    """script.md → scenes.yaml dict."""
    beats = parse_script(script_md)
    return {"scenes": [{
        "id": f"{episode}_b{beat['beat']}",
        "beat": beat["beat"],
        "start": beat["start"], "end": beat["end"],
        "shot": beat["shot"],  # 解析"镜头: ..."
        "asset_query": auto_query_from_visual(beat["shot"]),
        "text_overlay": auto_overlay_type(beat),
        "character_name": auto_character_name(beat),
        "label": auto_label(beat),
    } for beat in beats]}
```

**`auto_query_from_visual`** 用现成的:

1. 优先 short-drama-writer R4 输出的 `asset_queries` 字段 (如已包含)
2. 退化为关键词 query (`<shot 名> <genre keyword>`)
3. fallback: `"abstract background" pexels CC0`

## short-drama-writer R5 任务清单

1. 在 `outputs` schema 加:
   - `total_duration_s: int` (R4 没, R5 要)
   - `scene.asset_queries: List[str]` (R4 没, R5 要, 给 pipeline asset 抓取用)
2. 写 `examples/short-drama-1ep/from_short_drama_writer.py` (转换器)
3. 写 `examples/short-drama-1ep/auto_scenes.py` (scene_plan 自动填)
4. 在 `run.sh` 加 `--from-sw-json <path>` 参数 (自动从 R5 输出走)
5. full_test 加 1 个 end-to-end: R5 剧本 → pipeline → final.mp4 (在用户机跑)

## 不在 R5 范围

- ❌ 不改 short-drama-writer 的题材生成逻辑
- ❌ 不做 AI 生图 (留给 FLUX 集成, 下一 stage)
- ❌ 不做 voice clone (Piper TTS 默认女声已够)

## Why this design

**单一职责**:

- short-drama-writer 负责"文字剧本"
- pipeline 负责"把文字 → 视频"
- 转换器是 100 行 Python glue, 不污染两边

**测试路径**:

- 大哥写 1 段题材 → R5 出剧本 → 转换器 → scenes.yaml 自动填 → `bash run.sh` → final.mp4
- 全链路端到端, 中间任何一段失败都有 review.json 报告
