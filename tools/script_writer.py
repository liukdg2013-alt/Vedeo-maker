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
