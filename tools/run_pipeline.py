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

sys.path.insert(0, str(Path(__file__).parent))
from tools import _series_utils  # noqa: E402


def run_tool(name: str, *args, cwd: Path = None) -> int:
    """调 tools/<name>.py, 失败返回 rc."""
    cmd = [sys.executable, f"tools/{name}.py", *args]
    print(f"\n{'='*60}\n▶️  {' '.join(cmd)}\n{'='*60}")
    return subprocess.run(cmd, cwd=cwd).returncode


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--example", type=Path,
                   help="examples/<name>/ 单集 dir")
    p.add_argument("--series", type=Path,
                   help="剧集根 dir (含 series.json + ep01..epN 子目录, 多集模式)")
    p.add_argument("--step", choices=[
        "narration", "subtitle", "lottie-overlay", "stock",
        "compose", "review", "script-writer", "voice_distill", "all"
    ], default="all")
    p.add_argument("--voice-action", choices=["list", "preview", "select", "apply", "all"],
                   default="all", help="voice_distill sub-step")
    p.add_argument("--voice-key", help="cache key for select step")
    p.add_argument("--voice-idx", type=int, help="preview idx for select step")
    p.add_argument("--voice-n", type=int, default=4, help="preview 候选数")
    p.add_argument("--continue-on-error", action=argparse.BooleanOptionalAction,
                   default=True,
                   help="1 集失败跳过继续其他集 (默认开, --no-continue-on-error 立刻 abort)")
    p.add_argument("--no-resume", action="store_true",
                   help="关闭断点续跑 (默认重跑时跳过已成功的集)")
    p.add_argument("--dry-run", action="store_true",
                   help="只打印计划不真跑 (沙箱测试用)")
    args = p.parse_args()
    if args.series:
        return main_with_series(args)
    return main_with_args(args)


def main_with_series(args) -> int:
    """跑 series 模式: 循环 ep01..epN, 复用 main_with_args 单集逻辑.

    Args:
        args: 含 args.series (剧集根 dir), args.no_resume, args.dry_run

    Returns:
        0 全成功, 1 有失败
    """
    series_root = args.series.resolve()
    series_path = series_root / "series.json"
    if not series_path.exists():
        print(f"❌ {series_path} 不在", file=sys.stderr)
        # 写最小 series_report.json (保持与正常路径一致的 io contract)
        (series_root / "series_report.json").write_text(
            json.dumps({"success": [], "failed": ["series.json missing"],
                        "skipped": []}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return 1

    series = json.loads(series_path.read_text(encoding="utf-8"))
    total = series["total_episodes"]
    print(f"🎬 series={series['title']} ({total} 集, genre={series['genre']})")

    if args.dry_run:
        for n in range(1, total + 1):
            print(f"  [DRY-RUN] 会跑 {_series_utils.episode_label(n)}")
        return 0

    results = {"success": [], "failed": [], "skipped": []}
    for n in range(1, total + 1):
        ep_dir = _series_utils.episode_dir_path(series_root, n)
        ep_label = _series_utils.episode_label(n)
        if not ep_dir.exists():
            print(f"⏭️ {ep_label}/ 找不到 dir, 跳过")
            results["failed"].append(f"{ep_label} (dir 不存在)")
            continue

        final_mp4 = ep_dir / "renders" / "final.mp4"
        if final_mp4.exists() and not args.no_resume:
            print(f"⏭️  {ep_label}/renders/final.mp4 已存在, 跳过")
            results["skipped"].append(ep_label)
            continue

        ep_args = argparse.Namespace(
            example=ep_dir, step="all",  # type: Namespace with .example .step .voice_action .voice_key .voice_idx .voice_n
            voice_action="all", voice_key=None, voice_idx=None, voice_n=4,
        )
        try:
            rc = main_with_args(ep_args)
            if rc == 0:
                results["success"].append(ep_label)
            else:
                results["failed"].append(f"{ep_label} (rc={rc})")
                if not args.continue_on_error:
                    break
        except Exception as e:
            results["failed"].append(f"{ep_label} ({type(e).__name__}: {e})")
            if not args.continue_on_error:
                raise

    # 汇总
    print(f"\n{'=' * 60}\n📊 series={series['title']} 汇总\n{'=' * 60}")
    print(f"  ✅ 成功: {len(results['success'])} ({', '.join(results['success']) or '无'})")
    print(f"  ❌ 失败: {len(results['failed'])} ({', '.join(results['failed']) or '无'})")
    print(f"  ⏭️  跳过: {len(results['skipped'])} ({', '.join(results['skipped']) or '无'})")
    (series_root / "series_report.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return 0 if not results["failed"] else 1


def main_with_args(args) -> int:
    """跑 pipeline stages (测试可注入 args)."""
    ex = args.example.resolve()
    if not (ex / "topic.txt").exists() and not (ex / "script.md").exists():
        print(f"❌ {ex}/topic.txt 和 script.md 都不在 (需要至少其一)",
              file=sys.stderr)
        return 1

    # === Stage: script-writer (生成 script.md + scenes.yaml + voices.json) ===
    if args.step in ("script-writer", "all"):
        script_md = ex / "script.md"
        if script_md.exists():
            print("⏭️ script.md 已存在, 跳过 script-writer stage")
        else:
            topic_file = ex / "topic.txt"
            genre_file = ex / "genre.txt"
            if not (topic_file.exists() and genre_file.exists()):
                print(f"❌ {ex}/topic.txt + genre.txt 必须存在 (script-writer stage)",
                      file=sys.stderr)
                return 1
            topic = topic_file.read_text(encoding="utf-8").strip()
            genre = genre_file.read_text(encoding="utf-8").strip()
            rc = run_tool("script_writer",
                          "--topic", topic,
                          "--genre", genre,
                          "--episodes", "1",
                          "--out", str(ex),
                          cwd=ex.parent.parent)
            if rc != 0 and args.step == "script-writer":
                return rc

    # === Stage: voice_distill (preview → select → apply voices.json) ===
    if args.step in ("voice_distill", "all"):
        voices_json = ex / "voices.json"
        if not voices_json.exists():
            print(f"⏭️ voices.json 不存在, 跳过 voice_distill stage")
        else:
            action = args.voice_action
            if action in ("list", "all"):
                rc = run_tool("spk_from_audio", "--list", cwd=ex.parent.parent)
            if action in ("preview", "all"):
                preview_dir = ex / "voice_previews"
                rc = run_tool("spk_preview", "--n", str(args.voice_n),
                              "--out_dir", str(preview_dir), cwd=ex.parent.parent)
                print(f"📋 试听: {preview_dir}/preview_*.wav + preview_meta.json")
            if action in ("select", "all"):
                if not args.voice_key:
                    print(f"⏭️ --voice-action select 但缺 --voice-key, 跳过 select sub-step")
                else:
                    preview_meta = ex / "voice_previews" / "preview_meta.json"
                    rc = run_tool("spk_select", str(preview_meta),
                                  str(args.voice_idx or 1), "--key", args.voice_key,
                                  cwd=ex.parent.parent)
            if action in ("apply", "all"):
                # 如果有 voice_key, 写临时 keymap 给 spk_apply
                if args.voice_key:
                    rc = run_tool("spk_apply", str(voices_json),
                                  "--map", json.dumps({args.voice_key: args.voice_key},
                                                      ensure_ascii=False),
                                  cwd=ex.parent.parent)

    # === Stage: subtitle (从 script.md 出 srt) ===
    if args.step in ("subtitle", "all"):
        srt = ex / "renders" / "subtitles.srt"
        rc = run_tool("subtitle_srt",
                      "--script", str(ex / "script.md"),
                      "--out", str(srt),
                      cwd=ex.parent.parent)
        if rc != 0 and args.step == "subtitle":
            return rc

    # === Stage: stock (从 scenes.yaml 拉 Pexels 视频) ===
    if args.step in ("stock", "all"):
        scenes_file = ex / "scenes.yaml"
        if scenes_file.exists():
            cache_dir = ex.parent.parent / "assets" / "cache" / "pexels"
            rc = run_tool("fetch_stocks",
                          "--scenes", str(scenes_file),
                          "--cache-dir", str(cache_dir),
                          cwd=ex.parent.parent)
            if rc != 0 and args.step == "stock":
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
        # 从 scenes.yaml 生成 clips_manifest (格式: mp4_path|scene_duration_s)
        scenes_file = ex / "scenes.yaml"
        clips_manifest = ex / "renders" / "clips.txt"
        if scenes_file.exists():
            try:
                import yaml
            except ImportError:
                yaml = None
            if yaml:
                data = yaml.safe_load(scenes_file.read_text(encoding="utf-8"))
                lines = []
                for s in data.get("scenes", []):
                    if s.get("asset_type") == "stock_video":
                        # stock_video: 用 cache 的 mp4 + 配 scene 时长
                        mp4_path = ex.parent.parent / s.get("stock_path", "")
                        if mp4_path.exists():
                            dur = s.get("end", 60) - s.get("start", 0)
                            lines.append(f"{mp4_path}|{dur}")
                    elif s.get("asset_type") == "stock_footage":
                        # 还没 fetch 的, 用占位 (黑底) - 不应该到这步
                        continue
                    # black scene 跳过 (lottie 单独处理)
                if lines:
                    clips_manifest.parent.mkdir(parents=True, exist_ok=True)
                    clips_manifest.write_text("\n".join(lines), encoding="utf-8")
        if not clips_manifest.exists():
            # fallback: 老逻辑, 占位 clip1-3.mp4
            clips_manifest.parent.mkdir(parents=True, exist_ok=True)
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

    # === Stage: review (compose 之后跑 post_review 自检) ===
    if args.step in ("review", "all"):
        final_mp4 = ex / "renders" / "final.mp4"
        if not final_mp4.exists():
            print("⚠️ final.mp4 不存在, 跳过 review stage "
                  "(先跑 --step compose)")
        else:
            # 从 scenes.yaml 算 total duration (sum end-start)
            scenes_file = ex / "scenes.yaml"
            duration_promised = 60.0  # default fallback
            if scenes_file.exists():
                try:
                    import yaml
                except ImportError:
                    print("⚠️ PyYAML 没装, 用 fallback 60s, pip install pyyaml 后重试")
                    yaml = None
                if yaml:
                    try:
                        data = yaml.safe_load(scenes_file.read_text(encoding="utf-8"))
                        total = 0.0
                        for s in data.get("scenes", []):
                            total += float(s.get("end", 0)) - float(s.get("start", 0))
                        duration_promised = total
                    except Exception as e:
                        print(f"⚠️ 读 scenes.yaml 算 duration 失败: {e}, "
                              f"fallback 60s")
            out_json = ex / "renders" / "review.json"
            rc = run_tool("post_review",
                          "--video", str(final_mp4),
                          "--duration-promised", str(duration_promised),
                          "--out", str(out_json),
                          cwd=ex.parent.parent)
            # standalone-only propagation: --step review 单独跑失败要立刻冒泡 (跟 compose 模式一致)
            if rc != 0 and args.step == "review":
                return rc

    print("\n✅ pipeline stage(s) 完成")
    return 0


if __name__ == "__main__":
    main()
