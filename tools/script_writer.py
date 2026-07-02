"""script_writer — LLM-driven 短剧剧本/分镜/角色表生成器.

Why rules + LLM (not pure LLM):
- 剧本结构 / 角色一致性 / 题材调研 走 short-drama-writer R4 优化 prompt
- 调用 Claude API, 解析 AI 视频 9 字段 → script.md + scenes.yaml + voices.json
- 声纹蒸馏 (voice_distill) 是下游 Spec B 单独做

Usage:
    from script_writer import _build_prompt, _call_gemini, _parse_ai_video_episode
    from script_writer import _emit_script_md, _emit_scenes_yaml, _emit_voices_json

Pipeline:
    题材 + 钩子 → Gemini API → Markdown → 3 files
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import warnings
from pathlib import Path

import yaml

# 读 .env (项目根 _secrets.py 走 .env parse, 优先 os.environ)
sys.path.insert(0, str(Path(__file__).parent))
from _secrets import get as _get_secret  # noqa: E402

# 注入 short-drama-writer skill 路径 (大哥 ~/.openclaw/workspace/skills)
_WRITER_SKILL_PATH = Path.home() / ".openclaw" / "workspace" / "skills" / "short-drama-writer"
if str(_WRITER_SKILL_PATH) not in sys.path:
    sys.path.insert(0, str(_WRITER_SKILL_PATH))

try:
    import writer  # noqa: E402  — 题材增强从 writer._load_genre_prompt 拿
except ImportError as e:
    print(f"❌ short-drama-writer skill 找不到: {e}", file=sys.stderr)
    print(f"   期望路径: {_WRITER_SKILL_PATH}", file=sys.stderr)
    raise


def _read_genre_enhancement(genre: str) -> str:
    """从 short-drama-writer skill 的 prompts/<genre>.md 读 R4-grade 题材 prompt.

    失败 / 文件不存在 → 返空串 (smoke 仍可跑, 只是题材增强较弱).
    """
    path = _WRITER_SKILL_PATH / "prompts" / f"{genre}.md"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


_PROMPT_TEMPLATE = """你是 AI 视频短剧编剧, 正在写第 1 集的 AI 视频分镜剧本 (共 {episodes} 集).

## 大纲 (供参考)

{topic}

## 题材: {genre}

{genre_enhance}

## 当前集规格

- **时长**: {total_sec} 秒
- **片段数**: {num_clips} 段 (每段 {clip_dur} 秒)

## 输出格式 (Markdown)

**必须输出 {num_clips} 段**, 每段:

```markdown
## 片段 N (0-{clip_dur}s)

**主体**: <人物外貌+服装>
**场景**: <地点+时间+天气+光线>
**动作**: <具体动作>
**风格**: <写实/电影/动漫/古风>
**镜头**: <运动+焦距+角度>
**文字叠加**: <字幕内容 (可选)>
**配音**: <台词+语气 (可选)>
**音效**: <环境音+配乐 (可选)>
**工具适配**: <可灵/即梦/Sora>
```

最后必须输出 ## 角色表 段, 格式:

```markdown
## 角色表

- **<姓名>** (<性别>, <年龄>): <身高, 发型, 发色, 服装>
```

写作要求:
- 严格 {num_clips} 段, 不少不多
- 角色外貌固定 (后续片段必须沿用)
- 动作具体 (不要"战斗", 写"挥剑砍向敌人胸口")
"""


def _build_prompt(topic: str, genre: str, episodes: int,
                  num_clips: int = 6, clip_dur: int = 10) -> str:
    """拼完整 prompt 串 (给 Gemini API).

    不用 writer.build_ai_video_episode_prompt (skill 模板 prompts/ai_video_episode.md
    里有 {{N}} 这个未提供的 placeholder 会 KeyError). 我们 inline 模板但仍
    读 writer._read_genre_enhancement 拿 R4-grade 题材增强.

    Args:
        topic: 1-2 句剧情钩子
        genre: 8 题材之一
        episodes: 总集数 (v1 固定 1)
        num_clips: 每集段数 (default 6)
        clip_dur: 每段秒数 (default 10)

    Returns:
        完整 prompt str
    """
    genre_enhance = _read_genre_enhancement(genre)
    return _PROMPT_TEMPLATE.format(
        topic=topic,
        genre=genre,
        episodes=episodes,
        num_clips=num_clips,
        clip_dur=clip_dur,
        total_sec=num_clips * clip_dur,
        genre_enhance=genre_enhance or "无 (题材增强文件缺失)",
    )


GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _call_gemini(prompt: str, model: str = "gemini-2.0-flash-exp", api_key: str | None = None) -> str:
    """调 Gemini generateContent, 返 raw text. 1 次 retry on 429/5xx.

    Args:
        prompt: 完整 prompt
        model: Gemini 模型 ID
        api_key: 显式传入 API key (None 时从 GOOGLE_API_KEY 读)

    Returns:
        LLM 返的 text content

    Raises:
        RuntimeError: API key 缺失 / 401 / 2 次都失败
    """
    if api_key is None:
        api_key = _get_secret("GOOGLE_API_KEY") or ""
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY missing (set in .env or export GOOGLE_API_KEY=...)")

    url = f"{GEMINI_ENDPOINT.format(model=model)}?key={api_key}"
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 4096, "temperature": 0.7},
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"content-type": "application/json"})

    last_err = None
    for attempt in range(2):  # 0 + 1 retry
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
                # Response shape: data["candidates"][0]["content"]["parts"][0]["text"]
                return data["candidates"][0]["content"]["parts"][0]["text"]
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 500, 502, 503, 504) and attempt == 0:
                time.sleep(5)
                continue
            # 400/401/403 → permanent
            body_text = e.read().decode("utf-8", errors="replace")[:200]
            raise RuntimeError(f"Gemini API HTTP {e.code}: {body_text}") from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Gemini API 不可达: {e.reason}") from e
    raise RuntimeError(f"Gemini API 2 次都失败: {last_err}")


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
            "lottie": None,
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


DEFAULT_MODEL = "gemini-2.0-flash-exp"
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
        llm_text = _call_gemini(prompt, model=args.model)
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
