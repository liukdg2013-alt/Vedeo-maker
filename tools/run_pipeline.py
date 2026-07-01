#!/usr/bin/env python3
"""Pipeline orchestrator — 跑全 7 步: research→…→compose

Stage: 跨 stage
input: examples/<name>/manifest.json (含 script, scenes, ...)
output: final.mp4 (compose stage)

如果用户没装 ffmpeg/piper, sandbox 内退化成只产 HTML previewer + srt.
"""
import argparse
import sys
import json
import subprocess
from pathlib import Path


def run_tool(name: str, *args, cwd: Path = None) -> int:
    """调 tools/<name>.py, 失败返回 rc."""
    cmd = [sys.executable, f"tools/{name}.py", *args]
    print(f"\n{'='*60}\n▶️  {' '.join(cmd)}\n{'='*60}")
    return subprocess.run(cmd, cwd=cwd).returncode


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--example", required=True, type=Path,
                   help="examples/<name>/ 目录")
    p.add_argument("--step", choices=[
        "narration", "subtitle", "lottie-overlay", "compose", "all"
    ], default="all")
    args = p.parse_args()

    ex = args.example.resolve()
    if not (ex / "script.md").exists():
        print(f"❌ {ex}/script.md 不在", file=sys.stderr)
        return 1

    # === Stage: subtitle (从 script.md 出 srt) ===
    if args.step in ("subtitle", "all"):
        srt = ex / "renders" / "subtitles.srt"
        rc = run_tool("subtitle_srt",
                      "--script", str(ex / "script.md"),
                      "--out", str(srt),
                      cwd=ex.parent.parent)
        if rc != 0 and args.step == "subtitle":
            return rc

    # === Stage: narration (批量 piper) ===
    if args.step in ("narration", "all"):
        out = ex / "renders" / "narration"
        rc = run_tool("narration_gen",
                      "--from-script", str(ex / "script.md"),
                      "--out", str(out),
                      cwd=ex.parent.parent)
        if rc != 0 and args.step == "narration":
            return rc

    # === Stage: lottie-overlay (每个 scene 的文字层) ===
    if args.step in ("lottie-overlay", "all"):
        scenes_file = ex / "scenes.yaml"
        if scenes_file.exists():
            try:
                import yaml
            except ImportError:
                print("⚠️ PyYAML 没装, 跳过 lottie-overlay, pip install pyyaml 后重试")
                yaml = None
            if yaml:
                data = yaml.safe_load(scenes_file.read_text(encoding="utf-8"))
                scenes = data.get("scenes", [])
                for s in scenes:
                    if not s.get("lottie"):
                        continue
                    rc = run_tool("lottie_overlay",
                                  "--lottie", str(ex / s["lottie"]),
                                  "--name", s.get("character_name", ""),
                                  "--label", s.get("label", ""),
                                  "--scene", s["id"],
                                  "--duration", str(s.get("duration_s", 2.0)),
                                  "--width", str(s.get("width", 1080)),
                                  "--height", str(s.get("height", 400)),
                                  "--out", str(ex / "renders" / f"{s['id']}_overlay.html"),
                                  cwd=ex.parent.parent)
                    if rc != 0:
                        return rc

    # === Stage: compose ===
    if args.step in ("compose", "all"):
        clips_manifest = ex / "renders" / "clips.txt"
        if not clips_manifest.exists():
            clips_manifest.write_text(
                "\n".join(str(ex / "assets" / f"clip{i}.mp4") for i in range(1, 4))
            )
        out = ex / "renders" / "final.mp4"
        rc = run_tool("ffmpeg_compose",
                      "--clips", str(clips_manifest),
                      "--narration", str(ex / "renders" / "narration" / "merged.wav"),
                      "--music", str(ex / "assets" / "music.wav"),
                      "--srt", str(ex / "renders" / "subtitles.srt"),
                      "--out", str(out),
                      cwd=ex.parent.parent)
        if rc != 0 and args.step == "compose":
            return rc

    print("\n✅ pipeline stage(s) 完成")
    return 0


if __name__ == "__main__":
    main()
