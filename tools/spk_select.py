"""spk_select — 从 spk_preview.py 生成的 preview_meta.json 选 1 个音色, 写入 cache。

用法:
    python3 tools/spk_select.py preview_meta.json 2 --key 霍霆渊

输出:
    ~/.cache/chattts_speakers.json[<key>] = {"type": "emb", "value": preview_meta[2]}
"""
import argparse
import json
import sys
from pathlib import Path

from tools import spk_cache


def select_from_meta(meta_path: Path, idx: int, key: str) -> bool:
    """从 preview_meta.json 选 idx → 写 cache. 返成功 bool."""
    meta_path = Path(meta_path)
    if not meta_path.exists():
        print(f"❌ {meta_path} 不存在", file=sys.stderr)
        return False
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"❌ {meta_path} 不是合法 JSON: {e}", file=sys.stderr)
        return False
    spk_value = meta.get(str(idx))
    if not isinstance(spk_value, str):
        print(f"❌ preview_meta.json 里没 idx={idx} (有效 idx: {sorted(meta.keys())})",
              file=sys.stderr)
        return False
    spk_cache.write_entry(key, "emb", spk_value)
    print(f"✅ 写入 cache: {spk_cache.SPK_CACHE_FILE}[{key!r}] type=emb "
          f"(来自 {meta_path.name}[{idx}])")
    return True


def main():
    p = argparse.ArgumentParser(
        description="从 preview_meta.json 选 1 个音色写入 spk cache",
        epilog="""examples:
  %(prog)s previews/preview_meta.json 2 --key 霍霆渊
  %(prog)s previews/preview_meta.json 3 --key 林晚晚""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("meta", type=Path, help="preview_meta.json 路径")
    p.add_argument("idx", type=int, help="选第几个 (1-based, 对应 preview_N.wav)")
    p.add_argument("--key", required=True, help="cache key 名")
    args = p.parse_args()

    ok = select_from_meta(args.meta, args.idx, args.key)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
