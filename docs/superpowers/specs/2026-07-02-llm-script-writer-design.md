# LLM Script Writer — Design Spec

**Date**: 2026-07-02
**Status**: Draft (post-brainstorm, user approved)
**Project**: short-video-pipeline (`~/workspace/lab/short-video-pipeline/`)
**Author**: Claude (brainstorming session with 大哥)

---

## 1. Background

短剧项目目前 `examples/short-drama-1ep/script.md` + `scenes.yaml` 都是大哥手写。1 集 60s 短剧大约要手填 60+ 字段 + 找 2-3 个素材资源, 是出片最大瓶颈 (P0-1 已在 gap 分析中确认)。

`~/.openclaw/workspace/skills/short-drama-writer/` (v0.4, R4 Darwin 91.92🥇) 已成熟, 8 题材 + 3 模式 + AI 视频 9 字段 prompt。但输出是 Markdown 6×10s 段格式, 我们的 pipeline 吃 `scenes.yaml` + `script.md` 现有格式 — 缺 1 个 transformer 桥接。

LLM 部分: claude-haiku-4-5 (便宜 + 短 prompt 强), `.env` 加 `ANTHROPIC_API_KEY`。

声纹蒸馏 (P1-4) 是本设计下游, 单独 Spec B 处理。

## 2. Goals

- **G1**: 大哥输入 `--topic "霸总闪婚" --genre 霸总 --episodes 1` → 自动产出 1 集可跑 pipeline 的 `script.md` + `scenes.yaml` + `voices.json`
- **G2**: 复用 `short-drama-writer` 的 R4 优化 prompt (不重写)
- **G3**: 角色表 + 外观描述 → `voices.json`, 给下游 voice_distill 消费
- **G4**: 测试 mock LLM, 0 外网依赖能跑 CI
- **G5**: 接入 `run_pipeline.py` 的 `script-writer` stage

## 3. Non-Goals

- 多集自动编排 (Spec B 或之后)
- 角色 Lottie 资源生成 (仍要大哥手准备)
- LLM 微调 / 私有模型部署
- 自动生成 voice_ref_wav
- voice_distill 本体 (Spec B 单独做)

## 4. Architecture

### 4.1 组件

```
[CLI] script_writer.py --topic X --genre Y --episodes N --out DIR
  ↓
[Bridge] tools/script_writer.py
  ├─ import writer.py (sys.path inject ~/.openclaw/workspace/skills/short-drama-writer)
  ├─ build_ai_video_episode_prompt(topic, genre, num_episodes, num_clips=6, clip_dur=10) → prompt
  ├─ call_claude_api(prompt, model=claude-haiku-4-5) → markdown
  ├─ parse_ai_video_episode(markdown) → {scenes[], characters[]}
  └─ emit 3 files:
      - <out>/script.md       (现有 拍N X-Ys 格式, 来自 scenes[].narration)
      - <out>/scenes.yaml     (现有 7 字段 schema, 来自 scenes[].*)
      - <out>/voices.json     (角色表, 来自 characters[])
  ↓
[Exit] 0 成功 / 1 失败
```

### 4.2 关键模块边界

| 模块                                                 | 职责                                | 不做            |
| ---------------------------------------------------- | ----------------------------------- | --------------- |
| `_build_prompt(topic, genre, episodes, num_clips=6)` | 调 writer.py 拼 prompt              | 不调 LLM        |
| `_call_claude(prompt, model)`                        | 1 次 Claude API 调用, 返 raw text   | 不解析          |
| `_parse_ai_video_episode(md_text)`                   | Markdown → {scenes[], characters[]} | 不写文件        |
| `_emit_script_md(scenes, out_path)`                  | scenes[] → script.md                | 不解析 LLM 输出 |
| `_emit_scenes_yaml(scenes, out_path)`                | scenes[] → scenes.yaml              | 不解析 LLM 输出 |
| `_emit_voices_json(characters, out_path)`            | characters[] → voices.json          | 不解析 LLM 输出 |
| `main()`                                             | argparse + 串起上面                 | 不内嵌业务逻辑  |

### 4.3 数据流 (1 个 episode)

```
topic="霸总闪婚" genre="霸总" episodes=1
  ↓
prompt = 题材调研 + 1 集 6 段 × 10s AI 视频剧本 prompt (从 writer.py)
  ↓
llm_response = claude-haiku-4-5(prompt) → ~3000 tokens markdown
  ↓
parsed = {
  "scenes": [
    {"index":1, "start":0, "end":10, "subject":"...女主外貌+服装",
     "scene":"...地点+时间+光线", "action":"...",
     "style":"...风格", "shot":"...镜头", "text_overlay":"...",
     "narration":"...旁白", "sfx":"...音效", "tool_hint":"..."},
    ... 6 scenes
  ],
  "characters": [
    {"name":"林晚晚", "gender":"female", "age":25, "look_desc":"...",
     "voice_ref_wav": null},
    {"name":"霍霆渊", "gender":"male", "age":32, "look_desc":"...",
     "voice_ref_wav": null},
  ]
}
  ↓
3 files emitted
```

## 5. scenes.yaml schema (桥接后)

每个 scene 字段映射 (从 AI 视频 9 字段 → scenes.yaml):

| AI 视频字段    | scenes.yaml 字段                                                                           | 说明                   |
| -------------- | ------------------------------------------------------------------------------------------ | ---------------------- |
| `index`        | `id` (前缀 `ep{ep}_b{index}`)                                                              | ID 生成                |
| `start, end`   | `start, end`                                                                               | 直接                   |
| `subject`      | `lottie` (不直接, 给角色 ID 提示)                                                          | 实际 lottie 资源大哥补 |
| `scene`        | `shot` (景别 + 场景描述拼接)                                                               | 短                     |
| `action`       | `lottie` / `shot` 补充                                                                     | 描述                   |
| `style`        | (忽略, 风格全局统一)                                                                       | 全剧同一风格           |
| `shot`         | `shot` (镜头运动+焦距)                                                                     | 拼入                   |
| `text_overlay` | `text_overlay` (枚举: `character_name` / `scene_label` / `episode_tag` / `paywall_prompt`) | 映射或默认             |
| `narration`    | 进 script.md, 不进 scenes.yaml                                                             | 旁白独立               |
| `sfx`          | (忽略, BGM 单独 stage)                                                                     | 音效全局               |
| `tool_hint`    | `asset_source` (默认 `pexels`)                                                             | 工具适配               |

`asset_type` 全部默认 `stock_video`, `asset_query` 从 `scene + subject` 拼 (`_pexels_search` 用的 query 风格)。

## 6. voices.json schema

```json
[
  {
    "name": "林晚晚",
    "gender": "female",
    "age": 25,
    "look_desc": "165cm, 长黑发披肩, 白色婚纱, 淡妆",
    "voice_ref_wav": "assets/voices/linwanwan.wav"
  },
  {
    "name": "霍霆渊",
    "gender": "male",
    "age": 32,
    "look_desc": "185cm, 黑色短发, 深色西装, 沉稳",
    "voice_ref_wav": "assets/voices/huotingyuan.wav"
  }
]
```

**v1 强制约束** (Spec A 范围):

- `voice_ref_wav = null` → 允许, 大哥后续在 voice_distill stage 补
- `voice_ref_wav` 存在但文件不存在 → 报错退出 (不静默 fail)

**v1 不做** (Spec B):

- 不生成 / 不下载 voice_ref_wav
- 不调 ChatTTS
- 不蒸馏 spk_emb

## 7. Error Handling Matrix

| 场景                        | 行为                                                        |
| --------------------------- | ----------------------------------------------------------- |
| `ANTHROPIC_API_KEY` 缺失    | 报错 exit 1 + "export ANTHROPIC_API_KEY=..."                |
| Claude API 401              | 报错 exit 1 + "check API key"                               |
| Claude API 429 (rate limit) | retry 1 次 (wait 5s), 仍失败 exit 1                         |
| Claude API 5xx              | retry 1 次 (wait 5s), 仍失败 exit 1                         |
| LLM 返回非 Markdown         | 报错 exit 1 + "expected AI video episode format"            |
| LLM 返回 scene 数量 != 6    | warn (允许 1-8 段), 继续                                    |
| LLM 返回无 characters 字段  | 用空 `[]`, voices.json 写空 list, warn                      |
| `out` 目录不存在            | 自动 mkdir -p                                               |
| `out/script.md` 已存在      | 默认覆盖 (不交互), 可加 `--no-clobber` (v2)                 |
| `writer.py` import 失败     | 报错 exit 1 + "pip install short-drama-writer 或 git clone" |

## 8. Testing Strategy

**全 mock, 0 外网依赖.**

| Test                                    | 验证                                                                                        |
| --------------------------------------- | ------------------------------------------------------------------------------------------- |
| `test_build_prompt_calls_writer`        | `_build_prompt` 调 `writer.build_ai_video_episode_prompt` 1 次, 返 prompt str               |
| `test_call_claude_uses_api_key`         | `_call_claude` 读 `ANTHROPIC_API_KEY` (mocked), 走 `urllib` (或 anthropic SDK), 返 raw text |
| `test_parse_6_scenes_6_characters`      | 给定示例 Markdown, 解析返 6 scenes + N characters                                           |
| `test_parse_handles_missing_characters` | 无 characters 段 → 返 `[]` + warn                                                           |
| `test_emit_script_md_format`            | 给定 scenes, 生成 script.md 含 拍N X-Ys 格式                                                |
| `test_emit_scenes_yaml_schema`          | 给定 scenes, 生成 scenes.yaml 含 7 字段                                                     |
| `test_emit_voices_json_schema`          | 给定 characters, 生成 voices.json 数组                                                      |
| `test_main_emits_3_files`               | mock 所有依赖, `main()` 跑通, 3 文件写出                                                    |
| `test_main_missing_api_key_exits_1`     | 无 `ANTHROPIC_API_KEY` → exit 1                                                             |
| `test_main_llm_retry_on_429`            | 第 1 次 429, 第 2 次 200 → 成功                                                             |

10 tests, stdlib unittest (no pytest), 全部 mock.

## 9. CLI

```bash
python tools/script_writer.py \
  --topic "霸总闪婚隐藏马甲" \
  --genre 霸总 \
  --episodes 1 \
  --out examples/short-drama-test/

# 返:
# - examples/short-drama-test/script.md
# - examples/short-drama-test/scenes.yaml
# - examples/short-drama-test/voices.json
```

**Args**:

- `--topic` (required, str) — 1-2 句剧情钩子
- `--genre` (required, str) — 8 题材之一: 霸总/穿越/重生/甜宠/玄幻/都市/励志/科幻
- `--episodes` (int, default=1) — 生成集数
- `--out` (Path, required) — 输出目录
- `--num-clips` (int, default=6) — 每集段数
- `--clip-dur` (int, default=10) — 每段秒数
- `--model` (str, default=claude-haiku-4-5-20251001) — 覆盖 LLM
- `--no-clobber` (flag, v2) — 不覆盖已存在文件

## 10. Pipeline 接入 (修改 run_pipeline.py)

新增 stage:

```python
# === Stage: script-writer (生成 script.md + scenes.yaml + voices.json) ===
if args.step in ("script-writer", "all"):
    if not (ex / "script.md").exists():
        # 默认 topic/genre 从 examples/<name>/topic.txt + genre.txt 读
        topic = (ex / "topic.txt").read_text().strip()
        genre = (ex / "genre.txt").read_text().strip()
        rc = run_tool("script_writer",
                      "--topic", topic,
                      "--genre", genre,
                      "--episodes", "1",
                      "--out", str(ex),
                      cwd=ex.parent.parent)
        if rc != 0 and args.step == "script-writer":
            return rc
```

加 `"script-writer"` 到 `--step` choices.

## 11. Dependencies

- **新增 Python 依赖**: 0 (stdlib only, urllib + json + re + sys)
- **新增系统依赖**: 0
- **新增外部 service**: Anthropic Claude API (用户自备 key)
- **新增 skill**: `short-drama-writer` (已装, `~/.openclaw/workspace/skills/`)

## 12. Out of Scope / Future

- Spec B: voice_distill + narration_gen 改造 (声纹批量蒸馏)
- LLM 输出 schema 强校验 (v2: 用 jsonschema)
- 多集 series 编排
- 题材扩展 (校园/悬疑)
- 私域 LLM 部署 (Ollama / vllm)

---

## Appendix A: example AI 视频 9 字段 (来自 short-drama-writer)

```
[片段 N, 0-10s]
主体: <人物外貌+服装>
场景: <地点+时间+天气+光线>
动作: <具体动作>
风格: <写实/电影/动漫/古风>
镜头: <运动+焦距+角度>
文字叠加: <字幕>
配音: <台词+语气>
音效: <环境音+配乐>
工具适配: <可灵/即梦/Sora>
```

每集 6 段 × 10s = 60s, 9:16 竖屏.

## Appendix B: example Claude API call (urllib, stdlib)

```python
import urllib.request, json

def _call_claude(prompt: str, model: str, api_key: str) -> str:
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps({
            "model": model,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}],
        }).encode("utf-8"),
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())
    return data["content"][0]["text"]
```
