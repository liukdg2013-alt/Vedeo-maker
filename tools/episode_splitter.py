"""episode_splitter — 拆手写 8 集 markdown → N × {script.md, scenes.yaml, voices.json}

Spec: docs/superpowers/specs/2026-07-06-f1-multi-episode-design.md §4.1
"""
import json
import re
import sys
import warnings
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
from tools import _series_utils  # noqa: E402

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


def _split_into_episode_blocks(md_text: str) -> dict:
    """正则切分手写 8 集 markdown → {1: block1_text, 2: block2_text, ...}."""
    matches = list(_EPISODE_RE.finditer(md_text))
    blocks: dict = {}
    for i, m in enumerate(matches):
        ep_num = int(m.group(1))
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md_text)
        blocks[ep_num] = md_text[start:end]
    return blocks


def _extract_subsections(ep_block: str) -> dict:
    """提取 5 个 ## 子段内容 → {section_name: content}."""
    matches = list(_SUBSECTION_RE.finditer(ep_block))
    sections: dict = {}
    for i, m in enumerate(matches):
        name = m.group(1).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(ep_block)
        sections[name] = ep_block[start:end].strip()
    return sections


def _split_into_7_beats(plot_60s: str) -> list:
    """plot_60s 段 → 7 拍 (句号均匀拆)."""
    sentences = [s.strip() for s in re.split(r"[。\n]", plot_60s) if s.strip()]
    if not sentences:
        return [""] * 7

    # 均匀分到 7 拍
    n = len(sentences)
    if n <= 7:
        return sentences + [""] * (7 - n)

    beats: list = []
    per_beat = n / 7
    for i in range(7):
        start_idx = int(i * per_beat)
        end_idx = int((i + 1) * per_beat) if i < 6 else n
        chunk = "。".join(sentences[start_idx:end_idx])
        beats.append(chunk)
    return beats


def _zh_to_en_query(zh_text: str) -> str:
    """中文 → 英文 Pexels query (字典映射 + 降级)."""
    en_words: list = []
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
    beats: list,
    series_root: Path,
    series_json: dict,
) -> None:
    """写 epNN/script.md + scenes.yaml + voices.json."""
    ep_dir = _series_utils.episode_dir_path(series_root, ep_num)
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
    errors: list = []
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

        ep_dir = _series_utils.episode_dir_path(series_root, ep_num)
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