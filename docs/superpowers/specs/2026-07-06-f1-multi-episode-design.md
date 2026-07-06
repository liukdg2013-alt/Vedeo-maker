# F1 Multi-Episode Series Generation — Design Spec

**Author**: Claude (superpowers:brainstorming session)
**Date**: 2026-07-06
**Status**: Approved (Sections 1+2+3)
**Target**: P3 short-video-pipeline
**Sibling spec**: 2026-07-03-publish-polish-design.md (xfade preset, BGM ducking, Karaoke)

---

## 1. Background & Goal

### 1.1 Context

抖音短剧标准 = 8-12 集, 每集 60s, 第 6 集付费墙. 当前 P3 pipeline 只能跑单集 (`run_pipeline.py --example <single-ep-dir>`).

大哥 7/1 拍过的 `霸总_完整8集_输出.md` (845 行, 手写剧本) **已存在但没有真出片链路**. F1 之前需要手动改 topic.txt 8 次 + 跑 8 次, 不实际.

### 1.2 Goal

实现 **一键生 8 集** mp4: 从一份手写 8 集剧本 + series.json, 自动出 `ep01/final.mp4 ... ep08/final.mp4`.

### 1.3 Out of Scope (F1 不做)

- F2 角色跨集一致性优化 (但 series.json 预留 character_library 字段, F2 直接用)
- F3 抖音发布包生成 (依赖 F1 先有 8 集)
- F4 付费节点自动标记 (大哥决定不默认, 按 series.json 填)
- F5 BGM 真实 mp3 下载
- LLM 写剧本 (大哥选 A 复用手写)
- Pexels query 跟旁白契合度优化 (大哥说暂停, 等 Seedance)

---

## 2. Architecture

### 2.1 Component Diagram

```
霸总_完整8集_输出.md (手写 8 集 markdown, 845 行)
              │
              ↓ episode_splitter.py (new, ~150 行)
              │
              ↓ split_series(source_md, series_root, series_json)
              │
              ↓ 8 × {title, scenes, plot_60s, dialogue, transitions}
              │
              ↓ 7 拍拆分 + 输出 3 文件
              │
   examples/霸总8集/
   ├── series.json
   ├── ep01/
   │   ├── script.md            # 7 拍 (跟 ep01 同格式)
   │   ├── scenes.yaml          # 7 scenes (asset_query 自动抽)
   │   ├── voices.json          # 该集出场角色
   │   └── renders/final.mp4
   ├── ep02/ ... ep08/ (同 ep01 结构)
```

```
series.json (剧集元数据)
              │
              ↓ series_writer.py (new, ~80 行, CLI 入口)
              │
              ↓ run_split + run_pipeline loop
              │
              ↓ tools/run_pipeline.py --series <dir>
              │
              ↓ main_with_args(ep_args) × N (复用单集逻辑)
              │
              ↓ 8 × {stock → narration → subtitle → lottie → compose → review}
              │
              ↓
   8 × epNN/renders/final.mp4
   + series_report.json (成功/失败/跳过汇总)
```

### 2.2 Component Table

| 组件                                | 路径                        | 职责                                                        | 估行数 |
| ----------------------------------- | --------------------------- | ----------------------------------------------------------- | ------ |
| `episode_splitter.py` (new)         | `tools/episode_splitter.py` | 拆手写剧本 → 8 × (script.md + scenes.yaml + voices.json)    | ~150   |
| `series_writer.py` (new)            | `tools/series_writer.py`    | CLI 入口, 调 episode_splitter + run_pipeline --series       | ~80    |
| `run_pipeline.py --series` (modify) | `tools/run_pipeline.py`     | 加 `--series` 模式, 循环 N 集, 断点续跑 + continue-on-error | +60    |

### 2.3 Data Flow

1. **Phase A** (split): `series_writer.py --split` 调 `episode_splitter.split_series()` 拆 8 集 → 8 × 3 文件
2. **Phase B** (produce): `run_pipeline.py --series <dir>` 循环 ep01..ep08, 每集调 `main_with_args(ep_args)` 跑 7 步
3. **Phase C** (report): 跑完汇总 success/failed/skipped, exit code = 0/1

---

## 3. Data Schemas

### 3.1 series.json Schema

```json
{
  "$schema_version": "1.0",
  "title": "闪婚老公是隐藏大佬",
  "genre": "霸总",
  "total_episodes": 8,
  "single_episode_sec": 60,
  "aspect_ratio": "9:16",
  "paywall_episodes": [],
  "character_library": [
    {
      "name": "林念安",
      "gender": "female",
      "age": 22,
      "look_desc": "22 岁, 快递员, 黑色马尾辫, 普通 T 恤牛仔裤",
      "voice_key": "female-02"
    },
    {
      "name": "顾司琛",
      "gender": "male",
      "age": 28,
      "look_desc": "28 岁, 高冷总裁, 深色西装, 五官立体",
      "voice_key": "male-01"
    }
  ],
  "source_script": "/home/zd/.openclaw/workspace/skills/short-drama-writer/examples/霸总_完整8集_输出.md"
}
```

**Field semantics**:

- `title`: 剧名 (中文)
- `genre`: 8 题材之一 (霸总/穿越/重生/甜宠/玄幻/都市/励志/科幻)
- `total_episodes`: 总集数 (建议 8-12)
- `single_episode_sec`: 单集时长 (默认 60, 抖音标准)
- `aspect_ratio`: 默认 "9:16" (抖音竖屏)
- `paywall_episodes`: int[] 付费节点集号, 空 = 不卡 (F4 实现后)
- `character_library`: 跨集角色锁定 (F2 直接用, F1 先硬编码音色)
- `source_script`: 绝对路径, episode_splitter 读这个

### 3.2 epNN/script.md Schema (跟 ep01 严格对齐)

```markdown
# 《闪婚老公是隐藏大佬》 第 N 集 — 60s demo 剧本

## 拍1 0-3s

旁白: <1 句>
镜头: <1 句 Pexels query 提示>

## 拍2 3-12s

旁白: ...
镜头: ...

## 拍3 12-22s

...

## 拍4 22-35s

...

## 拍5 35-50s

...

## 拍6 50-58s

...

## 拍7 58-60s

旁白: 第 N 集 未完待续.
镜头: 关注解锁下一集
```

**7 拍时长分配** (固定):

| 拍  | 时长   | 内容性质                |
| --- | ------ | ----------------------- |
| 拍1 | 0-3s   | 钩子开场                |
| 拍2 | 3-12s  | 第一个进展              |
| 拍3 | 12-22s | 第二进展 + 转折信号     |
| 拍4 | 22-35s | 第三进展 + 冲突         |
| 拍5 | 35-50s | 高潮前 + 反转铺垫       |
| 拍6 | 50-58s | 高潮反转 (paywall 节点) |
| 拍7 | 58-60s | "未完待续" + 下一集钩子 |

### 3.3 epNN/scenes.yaml Schema (跟 ep01 严格对齐)

```yaml
scenes:
  - id: ep1_b1
    beat: 1
    start: 0
    end: 3
    shot: 远景婚礼堂大门
    asset_type: stock_video
    asset_source: pexels
    asset_query: chinese bride wedding ceremony abandoned
    text_overlay: scene_label
```

**F1 不增加字段** (F2/F3/F4 时再加 character_ref / paywall_overlay 等)

### 3.4 epNN/voices.json Schema

```json
[
  {
    "name": "林念安",
    "gender": "female",
    "age": 22,
    "look_desc": "22 岁, 快递员, 黑色马尾辫, 普通 T 恤牛仔裤",
    "voice_key": "female-02"
  }
]
```

**F1 直接复制 character_library 的子集** (该集出场的角色), F2 时加 `voice_ref_wav` 字段给 spk_apply 用.

---

## 4. Component Details

### 4.1 `episode_splitter.py` (new)

**Public API**:

```python
def split_series(
    source_md: Path,
    series_root: Path,
    series_json: dict,
    force: bool = False,
) -> dict:
    """拆手写 8 集剧本 → 8 × (script.md + scenes.yaml + voices.json).

    Args:
        source_md: 手写剧本绝对路径
        series_root: 剧集根 dir (examples/霸总8集/)
        series_json: series.json 内容 dict
        force: 覆盖已存在的 epNN/script.md (默认 False 跳过)

    Returns:
        {"episodes_split": int, "errors": [{"episode": int, "reason": str}, ...]}
    """
```

**Internal steps**:

1. 读 source_md 全文
2. 正则 `^# 第 (\d+) 集:` 切分 → `episode_blocks: dict[int, str]`
3. 校验: `len(episode_blocks) == series_json["total_episodes"]`
4. 遍历每集:
   a. 解析 title (从 `# 第 N 集: <title>`)
   b. 提取 5 个 `##` 段 (场景信息/剧情推进 60 秒内/关键台词/拍摄建议/与下集衔接)
   c. 校验 5 段都存在, 缺段 → errors.append
   d. 拆 `剧情推进 (60 秒内)` 段成 7 拍 (按段落分隔符/句号均匀拆)
   e. 抽 asset_query (中文 → 英文简易翻译, 用关键词字典映射: 婚礼→wedding / 总裁→CEO / 闪婚→flash-marriage / etc.)
   f. 写 epNN/script.md
   g. 写 epNN/scenes.yaml
   h. 写 epNN/voices.json (从 character_library 复制该集出场角色, F1 简单规则: 含主角名 → 出场)
5. 返回 results dict

**正则模式**:

- 切分集: `^# 第 (\d+) 集: (.+)$` (multiline, re.MULTILINE)
- 切分 5 段: `^## (.+)$` (multiline)
- 拍切分: `。` + `\n` + 句号均匀拆 (简单句号切)

**Translation dictionary** (F1 简版, F2 优化):

```python
ZH_TO_EN_QUERY = {
    "婚礼": "wedding", "悔婚": "breakup ceremony",
    "总裁": "CEO", "闪婚": "flash-marriage",
    "豪宅": "luxury mansion", "办公室": "office",
    "争吵": "argument", "拥抱": "embrace",
    "反派": "villain", "婆婆": "mother-in-law",
    # ... ~50 个常用词
}
```

### 4.2 `series_writer.py` (new)

**CLI**:

```bash
python3 tools/series_writer.py \
    --source /path/to/霸总_完整8集_输出.md \
    --out examples/霸总8集/ \
    [--force]
```

**行为**:

1. 校验 --source 存在
2. 创建 --out/<series_title_safe>/ 目录
3. 拷 series.json template 到 --out/series.json (如果不存在, 用 --source 同目录的 metadata 推断)
4. 调 episode_splitter.split_series()
5. 打印汇总, exit code 0/1

### 4.3 `run_pipeline.py --series` (modify)

**新参数**:

```python
p.add_argument("--series", type=Path,
               help="剧集根 dir (含 series.json + ep01..epN 子目录)")
p.add_argument("--continue-on-error", action="store_true", default=True,
               help="1 集失败跳过继续其他集 (默认开)")
p.add_argument("--no-resume", action="store_true",
               help="关闭断点续跑 (默认重跑时跳过已成功的集)")
p.add_argument("--dry-run", action="store_true",
               help="只打印计划不真跑 (沙箱测试用)")
```

**新分支** (在 main() 加):

```python
def main_with_series(args) -> int:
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
    print(f"\n{'='*60}\n📊 series={series['title']} 汇总\n{'='*60}")
    print(f"  ✅ 成功: {len(results['success'])} ({', '.join(results['success']) or '无'})")
    print(f"  ❌ 失败: {len(results['failed'])} ({', '.join(results['failed']) or '无'})")
    print(f"  ⏭️  跳过: {len(results['skipped'])} ({', '.join(results['skipped']) or '无'})")
    (series_root / "series_report.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return 0 if not results["failed"] else 1
```

**修改 main() 加 dispatch**:

```python
def main():
    args = parser.parse_args()
    if args.series:
        return main_with_series(args)
    return main_with_args(args)
```

---

## 5. Error Handling

| 场景                                       | 行为                                                        |
| ------------------------------------------ | ----------------------------------------------------------- |
| series.json 不存在                         | 立即 return 1 + stderr 提示                                 |
| total_episodes 跟 source_md 实际集数不一致 | print warning, 跑 actual 集数                               |
| epNN/ 目录不存在 (split 没跑)              | 加进 failed, 提示"先跑 series_writer.py --split"            |
| 单集 pipeline rc != 0                      | 加进 failed, continue-on-error 默认开 (继续下一集)          |
| 单集抛 Exception                           | 加进 failed + exception name, 继续                          |
| ffmpeg_compose 失败                        | 单集内已有的 post_review.py 不通过, 单集 rc != 0, 进 failed |
| 断点续跑: epNN/final.mp4 已存在            | 跳过, 加 skipped, exit 0                                    |

**User override**:

- `--continue-on-error` 默认开 (1 集失败继续)
- 不加 flag 的话 exit 0/1 按 failed 是否空

---

## 6. Testing Strategy

### L1 Unit (沙箱可跑)

**`tests/test_episode_splitter.py`** (5 测试):

1. `test_split_8_episodes_from_real_source` — 读真霸总 8 集, 拆 8 段
2. `test_split_5_subsections_per_episode` — 每集 5 个 `##` 段都提取
3. `test_emit_3_files_per_episode` — ep01/script.md + scenes.yaml + voices.json 都存在
4. `test_force_false_skips_existing` — 已存在的 ep 不覆盖
5. `test_missing_source_returns_errors` — 源文件不存在返回 errors

**`tests/test_series_writer.py`** (4 测试):

1. `test_read_series_json_schema` — series.json 字段校验
2. `test_resume_skips_existing_final_mp4` — 断点续跑逻辑
3. `test_continue_on_error_collects_failures` — 失败汇总
4. `test_dry_run_no_side_effects` — --dry-run 不创建任何文件

### L2 Integration (沙箱 mock)

**`tests/test_run_pipeline_series.py`** (3 测试, mock main_with_args):

1. `test_series_runs_all_episodes_in_order` — ep01..ep08 全跑, 顺序对
2. `test_series_with_partial_failure` — ep03 mock 失败, 其他 ep 跑
3. `test_series_exit_code_on_failure` — exit code 1 当有失败

### L3 End-to-End (用户机)

**`examples/霸总8集/`**:

```bash
# Phase A: split
python3 tools/series_writer.py \
    --source ~/.openclaw/workspace/skills/short-drama-writer/examples/霸总_完整8集_输出.md \
    --out examples/霸总8集/

# Phase B: produce
python3 tools/run_pipeline.py --series examples/霸总8集/

# 期望: 8 × final.mp4 (1-2MB each, 60s each)
```

### L4 Regression (现有 ep01 不破)

```bash
python3 tools/run_pipeline.py --example examples/short-drama-1ep/ --step compose
# 期望: rc=0, examples/short-drama-1ep/renders/final.mp4 还在
```

### Test Count Target

- 起点 (F1 前): 108 unit tests (per 07-03 daily log)
- 目标 F1 后: 108 + 5 + 4 + 3 = **120 unit tests**

---

## 7. Implementation Breakdown (3 SDD tasks)

| Task | Scope                                                           | New Tests | Time |
| ---- | --------------------------------------------------------------- | --------- | ---- |
| T1   | `tools/episode_splitter.py` (new) + 5 L1 测试                   | +5        | 半天 |
| T2   | `tools/series_writer.py` (new) + 4 L2 测试                      | +4        | 半天 |
| T3   | `tools/run_pipeline.py --series` (modify) + 3 L2 测试 + L4 回归 | +3        | 半天 |

**合计**: 1.5 day 实测, 估 1 day (复用 ep01 架构成熟)

---

## 8. Risks & Mitigations

| Risk                                        | Impact              | Mitigation                                                      |
| ------------------------------------------- | ------------------- | --------------------------------------------------------------- |
| 中文 plot_60s 拆 7 拍不均匀                 | script.md 时间不对  | F1 用句号均匀拆, F2 加 sentence-tagging (用 ChatTTS 测时长反馈) |
| 简易 ZH→EN 翻译不准                         | Pexels 抓错 stock   | F1 50 词字典够 cover 80%, F2 加 Gemini API 翻译 (用户机跑)      |
| source_md 切分边界 (跨集粘连)               | ep02 多了 ep01 内容 | 切分正则 `^# 第 \d+ 集:` 用 multiline + 严格行首                |
| character_library 复制规则不准 (某集漏角色) | voices.json 缺配音  | F1 规则: 含角色名 → 出场. F2 加 LLM 判断出场                    |
| 8 集跑 30-40min, 中途网络断                 | 浪费                | 默认断点续跑, 已成功的跳过                                      |

---

## 9. Success Criteria

F1 完成判定 (大哥 review):

1. ✅ `examples/霸总8集/` 目录结构跟 §2.1 一致
2. ✅ series.json 字段跟 §3.1 一致
3. ✅ ep01..ep08 各自有 script.md + scenes.yaml + voices.json
4. ✅ 用户机真跑出 8 × final.mp4 (1080x1920, 60s, Pexels stock)
5. ✅ post_review 8/8 pass per ep
6. ✅ series_report.json 含成功/失败/跳过汇总
7. ✅ L4 回归 ep01 不破
8. ✅ 测试 108 → 120 (+12)

---

## 10. Future Hooks (给 F2-F5 预留)

- **F2**: character_library 字段已用, F2 加 `look_desc` 一致性检查 + LLM 细化分集 query
- **F3**: series_report.json 是 F3 输入, F3 加 cover/description/hashtags
- **F4**: paywall_episodes 字段已用, F4 加 paywall_overlay 渲染
- **F5**: 不需要 series 改动, BGM 库独立

---

## Appendix A: 系列元数据示例 (完整)

```json
{
  "$schema_version": "1.0",
  "title": "闪婚老公是隐藏大佬",
  "genre": "霸总",
  "total_episodes": 8,
  "single_episode_sec": 60,
  "aspect_ratio": "9:16",
  "paywall_episodes": [],
  "character_library": [
    {
      "name": "林念安",
      "gender": "female",
      "age": 22,
      "look_desc": "22 岁, 快递员, 黑色马尾辫, 普通 T 恤牛仔裤",
      "voice_key": "female-02"
    },
    {
      "name": "顾司琛",
      "gender": "male",
      "age": 28,
      "look_desc": "28 岁, 高冷总裁, 深色西装, 五官立体",
      "voice_key": "male-01"
    },
    {
      "name": "林可儿",
      "gender": "female",
      "age": 22,
      "look_desc": "22 岁, 假千金, 公主裙, 卷发, 心机表情",
      "voice_key": "female-01"
    },
    {
      "name": "顾母 (秦岚)",
      "gender": "female",
      "age": 50,
      "look_desc": "50 岁, 贵妇, 珍珠项链, 真丝旗袍",
      "voice_key": "female-01"
    },
    {
      "name": "周明",
      "gender": "male",
      "age": 35,
      "look_desc": "35 岁, 心内科主任, 白大褂, 戴眼镜",
      "voice_key": "male-01"
    },
    {
      "name": "顾司行",
      "gender": "male",
      "age": 25,
      "look_desc": "25 岁, 堂弟, 休闲西装, 油头",
      "voice_key": "male-01"
    }
  ],
  "source_script": "/home/zd/.openclaw/workspace/skills/short-drama-writer/examples/霸总_完整8集_输出.md"
}
```
