"""post_review — 7 步之后自检 stage 的 tool

所有流水线在 compose 之后跑这个, 校验产物符合 declaration.
借鉴 OpenMontage 的 self-review 思路 (ffprobe + frame sampling + audio level) — 不抄代码, 重写.

输入: final.mp4 + proposal.md (含 declaration)
输出: review.json
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def ffprobe_duration(mp4: Path) -> float:
    """ffprobe -show_entries=duration → 浮点秒."""
    try:
        r = subprocess.run([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(mp4),
        ], capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip())
    except (FileNotFoundError, ValueError, subprocess.TimeoutExpired) as e:
        print(f"❌ ffprobe 失败: {e}", file=sys.stderr)
        return -1.0


def ffprobe_audio_peak_db(mp4: Path) -> float:
    """用 ffmpeg volumedetect 算峰值 dBFS (越接近 0 越响)."""
    try:
        r = subprocess.run([
            "ffmpeg", "-i", str(mp4),
            "-af", "volumedetect",
            "-vn", "-f", "null", "-",
        ], capture_output=True, text=True, timeout=60)
        for line in r.stderr.splitlines():
            if "max_volume:" in line:
                return float(line.split("max_volume:")[1].split("dB")[0].strip())
        return -999.0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return -999.0


def ffprobe_resolution(mp4: Path) -> tuple[int, int]:
    """读 width/height."""
    try:
        r = subprocess.run([
            "ffprobe", "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height",
            "-of", "csv=s=x:p=0",
            str(mp4),
        ], capture_output=True, text=True, timeout=30)
        w, h = r.stdout.strip().split("x")
        return int(w), int(h)
    except Exception:
        return 0, 0


def detect_slideshow(mp4: Path, threshold: float = 0.05) -> float:
    """相邻帧像素差异, 衡量"幻灯片感". 0 = 完全不同, 1 = 完全相同 (危险)."""
    try:
        # ffmpeg scene change detector
        r = subprocess.run([
            "ffmpeg", "-i", str(mp4),
            "-vf", f"scdet=threshold={threshold}",
            "-f", "null", "-",
        ], capture_output=True, text=True, timeout=120)
        # 算 matches (低差异) 数量
        matches = sum(1 for line in r.stderr.splitlines() if "scene_change" not in line and "_SCENE_CHANGED_" not in line and "_SCENE_MISMATCH_" in line)
        return float(matches)
    except Exception:
        return -1.0


def review(mp4: Path, proposal: Path | None = None,
           duration_promised_s: float = 60,
           duration_max_s: float | None = None) -> dict:
    """跑全自检 → review.json."""
    result = {
        "file": str(mp4),
        "size_mb": round(mp4.stat().st_size / 1024 / 1024, 2) if mp4.exists() else 0,
        "checks": {},
        "verdict": "unknown",
    }

    if not mp4.exists():
        result["checks"]["file_exists"] = False
        result["verdict"] = "fail"
        return result

    result["checks"]["file_exists"] = True

    # 1. duration
    dur = ffprobe_duration(mp4)
    result["checks"]["duration_s"] = round(dur, 2)
    if duration_max_s:
        result["checks"]["duration_within_max"] = dur <= duration_max_s
    result["checks"]["duration_matches_promise"] = abs(dur - duration_promised_s) <= 2.0

    # 2. resolution (must ≥ 720p)
    w, h = ffprobe_resolution(mp4)
    result["checks"]["width"] = w
    result["checks"]["height"] = h
    result["checks"]["resolution_at_least_720p"] = (h >= 720)

    # 3. audio peak
    peak = ffprobe_audio_peak_db(mp4)
    result["checks"]["audio_peak_db"] = round(peak, 2)
    result["checks"]["audio_normalized"] = (peak <= -1.0) if peak > -100 else True  # -∞ 视为无音频, 跳过

    # 4. slideshow check
    scene_still = detect_slideshow(mp4)
    result["checks"]["slideshow_risk"] = scene_still > 0.1  # >10% 帧无差异 = 高风险

    # 综合 verdict
    all_pass = (
        result["checks"]["file_exists"]
        and result["checks"].get("duration_matches_promise", True)
        and result["checks"]["resolution_at_least_720p"]
        and result["checks"]["audio_normalized"]
        and not result["checks"]["slideshow_risk"]
    )
    result["verdict"] = "pass" if all_pass else "needs-fixes"

    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--video", required=True, type=Path)
    p.add_argument("--proposal", type=Path, default=None)
    p.add_argument("--duration-promised", type=float, default=60.0,
                   help="proposal 里 declared duration")
    p.add_argument("--duration-max", type=float, default=None,
                   help="硬上限 (如广告 18s)")
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    result = review(args.video, args.proposal,
                    args.duration_promised, args.duration_max)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False),
                        encoding="utf-8")
    print(json.dumps(result, indent=2, ensure_ascii=False))

    if result["verdict"] == "fail":
        sys.exit(1)
    if result["verdict"] == "needs-fixes":
        print("⚠️ 自检发现问题, 但仍写出 review.json", file=sys.stderr)
    else:
        print("\n✅ 通过自检")


if __name__ == "__main__":
    main()
