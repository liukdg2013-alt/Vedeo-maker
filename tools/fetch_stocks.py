"""fetch_stocks — orchestrator, 从 scenes.yaml 批量 fetch Pexels 素材.

Usage:
    python tools/fetch_stocks.py --scenes examples/short-drama-1ep/scenes.yaml
    python tools/fetch_stocks.py --scene ep1_b2 --query "luxury bedroom"
"""
import argparse
import sys
from pathlib import Path

import yaml

# tools 包外也允许直接 `python3 tools/fetch_stocks.py`, 此时无 tools 包,
# 退化为 lazy import 走 sys.path 兜底; PYTHONPATH=. 时优先 tools.X
try:
    from tools.stock_pexels import fetch, _hash_query  # type: ignore
except ImportError:  # 直接执行 tools/fetch_stocks.py 时的兜底
    from stock_pexels import fetch, _hash_query  # type: ignore


def fetch_all_from_scenes(scenes_yaml: Path,
                          cache_dir: Path,
                          no_cache: bool = False) -> dict:
    """从 scenes.yaml 批量 fetch 所有 asset_source=pexels 的 scene.

    写回 scenes.yaml: asset_type 改 'stock_video' 或 'black', 加 cache_hash 字段.

    Returns:
        dict {"fetched": int, "fallback_black": int, "total_mb": float}
    """
    scenes_yaml = Path(scenes_yaml)
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)

    data = yaml.safe_load(scenes_yaml.read_text(encoding="utf-8"))
    scenes = data.get("scenes", [])

    fetched = 0
    fallback_black = 0
    total_bytes = 0

    for scene in scenes:
        if scene.get("asset_source") != "pexels":
            continue

        scene_id = scene.get("id", "?")
        query = scene.get("asset_query", "")
        print(f"\n🎬 {scene_id}  query={query!r}")

        if not query:
            print(f"  ⚠️ 无 asset_query, fallback black")
            scene["asset_type"] = "black"
            fallback_black += 1
            continue

        if no_cache:
            # 删旧 cache 强制 refresh
            qhash = _hash_query(query)
            for ext in (".mp4", ".json"):
                (cache_dir / f"{qhash}{ext}").unlink(missing_ok=True)

        mp4_path = fetch(query, cache_dir)
        if mp4_path and mp4_path.exists():
            qhash = _hash_query(query)
            scene["asset_type"] = "stock_video"
            scene["cache_hash"] = qhash
            # stock_path 相对项目根 (run_pipeline.py 用 ex.parent.parent / stock_path)
            try:
                scene["stock_path"] = str(mp4_path.relative_to(Path.cwd()))
            except ValueError:
                scene["stock_path"] = str(mp4_path)
            print(f"  ✅ {mp4_path.name} ({mp4_path.stat().st_size:,} bytes)")
            fetched += 1
            total_bytes += mp4_path.stat().st_size
        else:
            print(f"  ⚠️ fallback black (找不到素材)")
            scene["asset_type"] = "black"
            fallback_black += 1

    # 写回 scenes.yaml (保留原顺序 + 注释风格)
    scenes_yaml.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    total_mb = total_bytes / 1024 / 1024
    print(f"\n📊 {fetched} fetched, {fallback_black} fallback black, "
          f"total {total_mb:.1f}MB")
    return {"fetched": fetched, "fallback_black": fallback_black,
            "total_mb": total_mb}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--scenes", type=Path,
                   help="scenes.yaml 路径 (批量 fetch)")
    p.add_argument("--scene", type=str,
                   help="单 scene id (配 --query)")
    p.add_argument("--query", type=str,
                   help="单 scene query (配 --scene)")
    p.add_argument("--cache-dir", type=Path,
                   default=Path("assets/cache/pexels"))
    p.add_argument("--no-cache", action="store_true",
                   help="强制 refresh (删旧 cache 重 fetch)")
    args = p.parse_args()

    if not args.scenes and not (args.scene and args.query):
        p.error("需要 --scenes 或 (--scene + --query)")

    if args.scene and args.query:
        mp4 = fetch(args.query, args.cache_dir)
        if mp4:
            print(f"✅ {mp4}")
            sys.exit(0)
        print(f"❌ 找不到素材")
        sys.exit(1)

    if args.scenes:
        if not args.scenes.exists():
            sys.exit(f"❌ {args.scenes} 不存在")
        result = fetch_all_from_scenes(args.scenes, args.cache_dir, args.no_cache)
        sys.exit(0 if result["fetched"] > 0 else 1)


if __name__ == "__main__":
    main()
