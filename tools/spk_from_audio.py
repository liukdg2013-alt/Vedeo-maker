"""spk_from_audio — 从参考音频蒸馏 speaker 嵌入, 写入 cache。

Cache 写入通过 tools.spk_cache (T1) 原子写。

子命令:
    python3 tools/spk_from_audio.py ref.wav --key 霍霆渊
    python3 tools/spk_from_audio.py --list
    python3 tools/spk_from_audio.py --remove 霍霆渊
    python3 tools/spk_from_audio.py --clear --yes
"""
import argparse
import sys
import wave
from pathlib import Path

import numpy as np

from tools import spk_cache

# 模块级 try-import: 让 mock.patch("tools.spk_from_audio.ChatTTS") 可命中
# (unittest mock 要求属性在模块上存在, 即使是 None)
try:
    import ChatTTS  # type: ignore
except ImportError:
    ChatTTS = None  # type: ignore

DEFAULT_KEY = "female-02"
DEFAULT_DURATION_SEC = 30.0


def _read_wav_mono_float32(wav_path: Path, max_sec: float | None = None):
    """读 16-bit wav → mono float32 [-1, 1]; 32-bit 触发 SystemExit."""
    wav_path = Path(wav_path)
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nchan = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        nframes = wf.getnframes()
        if max_sec is not None:
            nframes = min(nframes, int(sr * max_sec))
        raw = wf.readframes(nframes)
    if sampwidth != 2:
        sys.exit(f"❌ 只支持 16-bit wav, 你的 {sampwidth*8}-bit")
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0
    if nchan > 1:
        audio = audio.reshape(-1, nchan).mean(axis=1)
    return audio, sr


def distill(wav_path: Path, key: str, max_sec: float = DEFAULT_DURATION_SEC) -> bool:
    """蒸馏参考音频 → spk_smp → 写 cache; 返成功 bool."""
    wav_path = Path(wav_path)
    if not wav_path.exists():
        print(f"❌ {wav_path} 不存在", file=sys.stderr)
        return False
    if ChatTTS is None:
        print("❌ ChatTTS 未装. 装: pip install ChatTTS", file=sys.stderr)
        return False

    audio, sr = _read_wav_mono_float32(wav_path, max_sec=max_sec)
    print(f"  读 wav: sr={sr}Hz, 时长={len(audio)/sr:.2f}s, samples={len(audio)}")
    if sr != 24000:
        print(f"⚠️  采样率 {sr}Hz ≠ 24000Hz, 重采样可能损失音色")

    try:
        chat = ChatTTS.Chat()
    except ImportError as e:
        print(f"❌ ChatTTS 不可用: {e}", file=sys.stderr)
        return False
    chat.load(source="huggingface", compile=False)

    print(f"  蒸馏中...")
    spk_smp = chat.sample_audio_speaker(audio)
    print(f"  spk_smp 长度: {len(spk_smp)} chars")

    spk_cache.write_entry(key, "smp", spk_smp)
    print(f"\n✅ 写入 cache: {spk_cache.SPK_CACHE_FILE}[{key!r}] type=smp")
    print(f"   之后 narration_gen.py --voice {key} 用这个音色")
    return True


def _cmd_list():
    keys = spk_cache.list_keys()
    if not keys:
        print("(空 cache)")
    else:
        print(f"📦 cache ({len(keys)} 个):")
        for k in keys:
            entry = spk_cache.read_entry(k)
            print(f"  - {k} (type={entry['type']}, value_len={len(entry['value'])})")
    sys.exit(0)


def _cmd_remove(key: str):
    if spk_cache.remove_entry(key):
        print(f"✅ 删 {key!r}")
    else:
        print(f"❌ {key!r} 不存在", file=sys.stderr)
        sys.exit(1)


def _cmd_clear(confirm: bool):
    if not confirm:
        print("❌ 需要 --yes 确认", file=sys.stderr)
        sys.exit(1)
    if spk_cache.clear_all(confirm=True):
        print("✅ cache 清空")
    else:
        print("❌ 清空失败", file=sys.stderr)
        sys.exit(1)


def main():
    p = argparse.ArgumentParser(
        description="蒸馏参考音频到 spk cache, 或管理 cache",
        epilog="""examples:
  %(prog)s ref.wav --key 霍霆渊
  %(prog)s --list
  %(prog)s --remove 霍霆渊
  %(prog)s --clear --yes""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("wav", type=Path, nargs="?", default=None,
                   help="参考音频 wav (16-bit PCM) — 提供则蒸馏")
    p.add_argument("--key", default=DEFAULT_KEY,
                   help=f"cache key (默认 {DEFAULT_KEY})")
    p.add_argument("--duration", type=float, default=DEFAULT_DURATION_SEC,
                   help=f"截前多少秒 (默认 {DEFAULT_DURATION_SEC}s)")
    # Cache management (跟 wav 互斥)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--list", action="store_true", help="列 cache")
    g.add_argument("--remove", metavar="KEY", help="删 1 条")
    g.add_argument("--clear", action="store_true", help="清空 cache")
    p.add_argument("--yes", action="store_true", help="--clear 确认")
    args = p.parse_args()

    if args.list:
        _cmd_list()
    elif args.remove:
        _cmd_remove(args.remove)
    elif args.clear:
        _cmd_clear(args.yes)
    elif args.wav:
        ok = distill(args.wav, args.key, args.duration)
        sys.exit(0 if ok else 1)
    else:
        p.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
