"""BGM 智能匹配 — 按场景 mood 选 mp3 + sidechain ducking.

输入: 场景标签 (suspenseful / sweet / angry / sad / action / opening)
输出: assets/bgm/ 下的 mp3 路径 + ducking 配置

Why: 影视级短剧 BGM 是沉浸感命门, 手工挑每集 ≠ 工业化.
短视频对 BGM 库要求: 30-90s, 1 个主情绪, 无明显人声.

依赖: ffmpeg (ffprobe 探测时长) + 配置 assets/bgm/manifest.json
"""
import argparse
import json
import random
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_BGM_DIR = Path(__file__).parent.parent / "assets" / "bgm"
BGM_DIR = DEFAULT_BGM_DIR

# 6 个标准情绪 → 必须至少有 1 个 mp3
MOODS = ["opening", "suspenseful", "sweet", "angry", "sad", "action"]

# 默认旁白响时 BGM 降 12 dB (sidechaincompress 比例 8 ≈ -18dB 实际,
# 但用户感知的 -12dB 留余量更自然)
DEFAULT_DUCK_DB = -12.0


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


def load_manifest(bgm_dir: Path | None = None) -> dict:
    """manifest.json 双 schema 兼容:

    旧 schema (string list):
        {
          "opening":      ["track-epic-intro.mp3", "track-cinematic-1.mp3"],
          "suspenseful":  ["track-tense-001.mp3"],
          ...
        }

    新 schema (dict with ducking_db):
        {
          "opening":   {"tracks": ["a.mp3"], "ducking_db": -10},
          "suspenseful": {"tracks": ["t.mp3"], "ducking_db": -14},
          ...
        }
    """
    bgm_dir = bgm_dir or BGM_DIR
    p = bgm_dir / "manifest.json"
    if not p.exists():
        return {m: [] for m in MOODS}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"⚠️ manifest.json 解析失败: {e}", file=sys.stderr)
        return {m: [] for m in MOODS}


def _normalise_mood_entry(entry: Any) -> tuple[list[str], float]:
    """把单 mood entry 归一化成 (tracks, ducking_db) 元组, 兼容两种 schema."""
    if isinstance(entry, dict):
        tracks = list(entry.get("tracks", []))
        duck_db = float(entry.get("ducking_db", DEFAULT_DUCK_DB))
        return tracks, duck_db
    # 旧 schema: 字符串列表
    if isinstance(entry, list):
        return [str(x) for x in entry], DEFAULT_DUCK_DB
    return [], DEFAULT_DUCK_DB


def select(mood: str) -> dict[str, Any]:
    """按 mood 选 1 个 BGM 路径 + ducking_db.

    Returns:
        {
          "mood": "opening",
          "track": Path,
          "duration_s": float,
          "ducking_db": float,    # 来自 manifest 新 schema, 缺省 DEFAULT_DUCK_DB
          "duck": {volume, fade_in_s, fade_out_s, sidechain}
        }
    """
    manifest = load_manifest()
    raw = manifest.get(mood)
    if raw is None:
        raw = manifest.get("opening", [])

    candidates, ducking_db = _normalise_mood_entry(raw)
    if not candidates:
        print(f"❌ manifest.json 里没 {mood} 也没有 opening 标签", file=sys.stderr)
        return {
            "mood": mood,
            "track": None,
            "duration_s": -1.0,
            "ducking_db": DEFAULT_DUCK_DB,
            "duck": duck_config(voice_present=True),
        }

    chosen_name = random.choice(candidates)
    chosen = BGM_DIR / chosen_name
    if not chosen.exists():
        # 退化: 第一个存在的
        for fname in candidates:
            p = BGM_DIR / fname
            if p.exists():
                chosen = p
                break
        else:
            chosen = BGM_DIR / chosen_name  # 让上层处理

    return {
        "mood": mood,
        "track": chosen,
        "duration_s": round(probe_duration(chosen), 2),
        "ducking_db": ducking_db,
        "duck": duck_config(voice_present=True),
    }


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


def sidechain_duck(
    bgm: Path,
    narration: Path,
    out: Path,
    duck_db: float = DEFAULT_DUCK_DB,
) -> int:
    """Sidechain ducking: 旁白(narration) 响时 BGM(bgm) 自动降到 duck_db.

    ffmpeg filter chain:
        [1:a]asplit=2[sc][sc1];
        [0:a][sc]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=500[ducked];
        [ducked]volume={linear_gain}[ducked];   # apply duck_db
        [ducked][sc1]amix=inputs=2:duration=first:dropout_transition=0[out]

    Returns:
        ffmpeg subprocess returncode (0 = 成功)

    Raises friendly stderr message if input files are missing.
    """
    bgm = Path(bgm)
    narration = Path(narration)
    out = Path(out)

    if not bgm.exists():
        print(f"❌ BGM 不存在: {bgm}", file=sys.stderr)
        return 1
    if not narration.exists():
        print(f"❌ narration 不存在: {narration}", file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    linear_gain = 10 ** (duck_db / 20)  # -12 dB → ~0.251
    filter_complex = (
        "[1:a]asplit=2[sc][sc1];"
        "[0:a][sc]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=500[ducked];"
        f"[ducked]volume={linear_gain:.4f}[ducked2];"
        "[ducked2][sc1]amix=inputs=2:duration=first:dropout_transition=0[out]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(bgm),
        "-i", str(narration),
        "-filter_complex", filter_complex,
        "-map", "[out]",
        "-c:a", "pcm_s16le",
        str(out),
    ]
    print(f"🎵 sidechain duck: {bgm.name} ← {narration.name} (duck {duck_db}dB, gain {linear_gain:.4f}) → {out.name}")
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=120).returncode
    except FileNotFoundError:
        print("❌ ffmpeg 不在 PATH", file=sys.stderr)
        return 1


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
    p = argparse.ArgumentParser(
        epilog=("Examples:\n"
                "  python tools/bgm_selector.py --mood sweet --with-voice\n"
                "  python tools/bgm_selector.py --duck --bgm a.mp3 --narration n.wav "
                "--duck-db -12 --out out.wav"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--mood", choices=MOODS + ["any"],
                   help="mood (selection mode, default)")
    p.add_argument("--bgm-dir", type=Path, default=DEFAULT_BGM_DIR)
    p.add_argument("--min-dur", type=float, default=30)
    p.add_argument("--max-dur", type=float, default=120)
    p.add_argument("--with-voice", action="store_true",
                   help="有配音时启用 ducking")
    p.add_argument("--out", type=Path, default=None,
                   help="把选中的 mp3 路径 + duck_config 写到 JSON")
    # sidechain duck mode
    p.add_argument("--duck", action="store_true",
                   help="sidechain duck mode (BGM ← narration)")
    p.add_argument("--bgm", type=Path, help="BGM 输入 (--duck mode)")
    p.add_argument("--narration", type=Path, help="narration 输入 (--duck mode)")
    p.add_argument("--duck-db", type=float, default=DEFAULT_DUCK_DB,
                   help=f"ducking dB (default {DEFAULT_DUCK_DB})")
    args = p.parse_args()

    if args.duck:
        if not args.bgm or not args.narration or not args.out:
            print("❌ --duck 需要 --bgm / --narration / --out", file=sys.stderr)
            sys.exit(2)
        rc = sidechain_duck(args.bgm, args.narration, args.out, args.duck_db)
        sys.exit(rc)

    if not args.mood:
        print("❌ 需要 --mood 或 --duck", file=sys.stderr)
        sys.exit(2)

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
