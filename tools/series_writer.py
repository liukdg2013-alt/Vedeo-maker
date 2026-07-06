"""series_writer — CLI 入口: 调 episode_splitter 拆手写 8 集剧本.

Spec: docs/superpowers/specs/2026-07-06-f1-multi-episode-design.md §4.2

Invocation:
    cd /home/zd/workspace/lab/short-video-pipeline
    PYTHONPATH=. python3 tools/series_writer.py --source <md> --out <dir> [--force]

The ``tools`` package must be importable; run from the project root with
``PYTHONPATH=.`` (matches the voice-distill runbook pattern).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from tools import _series_utils  # noqa: E402
from tools import episode_splitter  # noqa: E402


# 默认 series.json template (覆盖用 --series-json 指定)
DEFAULT_SERIES_TEMPLATE = {
    "$schema_version": "1.0",
    "title": "(未命名短剧)",
    "genre": "霸总",
    "total_episodes": 8,
    "single_episode_sec": 60,
    "aspect_ratio": "9:16",
    "paywall_episodes": [],
    "character_library": [],
    "source_script": "",
}


def _load_series_json(out_dir: Path, source_md: Path) -> dict:
    """Load existing series.json if present, else create from defaults."""
    sj_path = out_dir / "series.json"
    if sj_path.exists():
        return json.loads(sj_path.read_text(encoding="utf-8"))
    data = dict(DEFAULT_SERIES_TEMPLATE)
    data["source_script"] = str(source_md)
    # 从 source_md 路径推断 title (父目录名)
    data["title"] = source_md.parent.name or "(未命名短剧)"
    sj_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return data


def main(argv: list | None = None) -> int:
    """CLI 入口. Returns exit code (0/1)."""
    p = argparse.ArgumentParser(
        description="拆手写 8 集剧本 → N × {script.md, scenes.yaml, voices.json}",
    )
    p.add_argument("--source", required=True, type=Path,
                   help="手写 N 集剧本绝对路径")
    p.add_argument("--out", required=True, type=Path,
                   help="剧集根 dir (含 series.json + epNN/)")
    p.add_argument("--force", action="store_true",
                   help="覆盖已存在的 epNN/script.md")
    args = p.parse_args(argv)

    source = args.source.resolve()
    out_dir = args.out.resolve()

    if not source.exists():
        print(f"❌ --source 不存在: {source}", file=sys.stderr)
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)

    series_json = _load_series_json(out_dir, source)

    # 仅当 series_json 没手动设过 source_script 时, 才覆盖为 CLI 解析值
    if not series_json.get("source_script"):
        series_json["source_script"] = str(source)

    result = episode_splitter.split_series(
        source_md=source,
        series_root=out_dir,
        series_json=series_json,
        force=args.force,
    )

    if result["errors"]:
        print(f"⚠️ {len(result['errors'])} 错误:", file=sys.stderr)
        for e in result["errors"]:
            print(f"  - ep{e['episode']:02d}: {e['reason']}", file=sys.stderr)

    print(f"\n✅ 拆 {result['episodes_split']} 集到 {out_dir}/")
    print(f"  - series.json (剧集元数据)")
    print(f"  - ep01..{_series_utils.episode_label(result['episodes_split'])}/ 每集 3 文件")

    return 0 if not result["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
