"""spk_apply — 给 voices.json 角色加 voice_key 映射, 或自动从 voice_ref_wav 蒸馏。

用法:
    # 手动配 (从 spk_preview / 外部确认)
    python3 tools/spk_apply.py voices.json \\
      --map '{"林晚晚":"female-02","霍霆渊":"user-cloned"}'

    # 自动从 voice_ref_wav 蒸馏
    python3 tools/spk_apply.py voices.json --auto-from-wav
    # 每个有 voice_ref_wav 的角色 → 调 spk_from_audio.distill()
    #   voice_key 自动设为 role.name
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

DEFAULT_KEYMAP_FROM_GENDER = {"female": "female-02", "male": "male-01"}


def apply_keymap(voices_path: Path, keymap: dict[str, str]) -> int:
    """给 voices_path 里匹配 name 的角色加 voice_key; 返修改的角色数."""
    voices_path = Path(voices_path)
    data = json.loads(voices_path.read_text(encoding="utf-8"))
    n = 0
    for role in data:
        if role.get("name") in keymap:
            role["voice_key"] = keymap[role["name"]]
            n += 1
    voices_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return n


def auto_from_wav(voices_path: Path, dry_run: bool = False) -> int:
    """遍历 voice_ref_wav != null 的角色, subprocess 调 spk_from_audio.distill."""
    voices_path = Path(voices_path)
    data = json.loads(voices_path.read_text(encoding="utf-8"))
    n = 0
    for role in data:
        ref = role.get("voice_ref_wav")
        if not ref:
            continue
        name = role["name"]
        if dry_run:
            print(f"  [dry-run] 将蒸馏 {name!r} ← {ref}")
            n += 1
            continue
        print(f"  蒸馏 {name!r} ← {ref}")
        rc = subprocess.run(
            [sys.executable, "tools/spk_from_audio.py", ref, "--key", name]
        ).returncode
        if rc == 0:
            role["voice_key"] = name
            n += 1
        else:
            print(f"  ⚠️  {name!r} 蒸馏失败 (rc={rc})", file=sys.stderr)
    voices_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return n


def main():
    p = argparse.ArgumentParser(
        description="给 voices.json 角色配 voice_key",
        epilog="""examples:
  %(prog)s voices.json --map '{"林晚晚":"female-02"}'
  %(prog)s voices.json --auto-from-wav
  %(prog)s voices.json --auto-from-wav --dry-run""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("voices", type=Path, help="voices.json 路径")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--map", type=json.loads, help='JSON 字符串, e.g. \'{"林晚晚":"female-02"}\'')
    g.add_argument("--auto-from-wav", action="store_true",
                   help="遍历 voice_ref_wav 自动蒸馏 (subprocess 调 spk_from_audio)")
    p.add_argument("--dry-run", action="store_true", help="--auto-from-wav 时只 print, 不调 subprocess")
    args = p.parse_args()

    if args.map is not None:
        n = apply_keymap(args.voices, args.map)
        print(f"✅ 改写 {n} 个角色 → {args.voices}")
    elif args.auto_from_wav:
        n = auto_from_wav(args.voices, dry_run=args.dry_run)
        print(f"✅ 自动蒸馏 {n} 个角色 → {args.voices}")
    sys.exit(0)


if __name__ == "__main__":
    main()