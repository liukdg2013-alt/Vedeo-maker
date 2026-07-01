"""BGM 智能匹配 — 按场景 mood 选 mp3.

输入: 场景标签 (suspenseful / sweet / angry / sad / action / opening)
输出: assets/bgm/ 下的 mp3 路径 + ducking 配置

Why: 影视级短剧 BGM 是沉浸感命门, 手工挑每集 ≠ 工业化.
短视频对 BGM 库要求: 30-90s, 1 个主情绪, 无明显人声.

依赖: ffmpeg (ffprobe 探测时长) + 配置 assets/bgm/manifest.json
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

DEFAULT_BGM_DIR = Path(__file__).parent.parent / "assets" / "bgm"

# 6 个标准情绪 → 必须至少有 1 个 mp3
MOODS = ["opening", "suspenseful", "sweet", "angry", "sad", "action"]


def probe_duration(mp3: Path) -> float:
    try:
        r = subprocess.run([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(mp3),
        ], capture_output=True, text=True, timeout=15)
        return float(r.stdout.strip())
    except Exception:
        return -1.0


def load_manifest(bgm_dir: Path) -> dict:
    """manifest.json 格式:
    {
      "opening":      ["track-epic-intro.mp3", "track-cinematic-1.mp3"],
      "suspenseful":  ["track-tense-001.mp3"],
      "sweet":        ["track-romance-01.mp3"],
      "angry":        ["track-action-rock.mp3"],
      "sad":          ["track-piano-slow.mp3"],
      "action":       ["track-chase-001.mp3"]
    }
    """
    p = bgm_dir / "manifest.json"
    if not p.exists():
        return {m: [] for m in MOODS}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"⚠️ manifest.json 解析失败: {e}", file=sys.stderr)
        return {m: [] for m in MOODS}


def pick(bgm_dir: Path, mood: str, min_dur_s: float = 30,
         max_dur_s: float = 120) -> Path | None:
    """按 mood 选 1 个 mp3, 时长在 30-120s 区间."""
    manifest = load_manifest(bgm_dir)
    candidates = manifest.get(mood, [])
    if not candidates:
        # 退化为 opening 标签
        candidates = manifest.get("opening", [])
    if not candidates:
        print(f"❌ manifest.json 里没 {mood} 也没有 opening 标签", file=sys.stderr)
        return None

    # 评分: 时长最接近目标 60s 的胜出
    target = 60.0
    best, best_score = None, 1e9
    for fname in candidates:
        p = bgm_dir / fname
        if not p.exists():
            continue
        dur = probe_duration(p)
        if dur < 0:
            continue
        if dur < min_dur_s or dur > max_dur_s:
            continue
        score = abs(dur - target)
        if score < best_score:
            best, best_score = p, score
    if best is None:
        # 退化为第一个存在的
        for fname in candidates:
            p = bgm_dir / fname
            if p.exists():
                return p
    return best


def duck_config(voice_present: bool = True) -> dict:
    """配音存在时, BGM 自动降 12 dB + ducking."""
    if voice_present:
        return {
            "volume": 0.25,         # BGM 0.25 (≈ -12dB)
            "fade_in_s": 2.0,       # 头 2s 渐入
            "fade_out_s": 3.0,      # 尾 3s 渐出
            "sidechain": True,      # ducking (配音响时压 BGM)
        }
    return {
        "volume": 0.75,
        "fade_in_s": 2.0,
        "fade_out_s": 3.0,
        "sidechain": False,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mood", required=True, choices=MOODS + ["any"])
    p.add_argument("--bgm-dir", type=Path, default=DEFAULT_BGM_DIR)
    p.add_argument("--min-dur", type=float, default=30)
    p.add_argument("--max-dur", type=float, default=120)
    p.add_argument("--with-voice", action="store_true",
                   help="有配音时启用 ducking")
    p.add_argument("--out", type=Path, default=None,
                   help="把选中的 mp3 路径 + duck_config 写到 JSON")
    args = p.parse_args()

    chosen = pick(args.bgm_dir, args.mood, args.min_dur, args.max_dur)
    if not chosen:
        print(f"❌ 没找到 {args.mood} 类 BGM. 在 {args.bgm_dir} 加 mp3 + manifest.json",
              file=sys.stderr)
        sys.exit(1)

    config = duck_config(voice_present=args.with_voice)
    result = {
        "mood": args.mood,
        "track": str(chosen),
        "duration_s": round(probe_duration(chosen), 2),
        "duck": config,
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.out:
        args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False),
                            encoding="utf-8")
        print(f"✅ → {args.out}")


if __name__ == "__main__":
    main()
