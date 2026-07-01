"""spk_from_audio — 从参考音频蒸馏 speaker 嵌入, 写入 cache。

为什么需要这个:
- ChatTTS sample_random_speaker() 返随机音色, 不可复现
- ChatTTS sample_audio_speaker(wav) 从给定音频提取稳定音色特征
- 把提取出的 spk 写入 ~/.cache/chattts_speakers.json (同 cache key)
- 之后 narration_gen.py 用同 key 就锁这个音色, 跨 process 稳定

用法:
    python3 tools/spk_from_audio.py /path/to/reference.wav --key female-02
    python3 tools/spk_from_audio.py preview_2.wav --key user-cloned
    # 默认截前 30s (更长更稳定), --duration 改长度

输出:
    覆盖 ~/.cache/chattts_speakers.json[<key>] = base64 spk
    打印 spk 长度 + cache 文件路径
"""
import argparse
import json
import sys
import wave
from pathlib import Path

DEFAULT_KEY = "female-02"
DEFAULT_DURATION_SEC = 30.0


def _read_wav_mono_float32(wav_path: Path, max_sec: float | None = None):
    """读 wav 转 mono float32 [-1, 1]."""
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
    import numpy as np
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0
    if nchan > 1:
        audio = audio.reshape(-1, nchan).mean(axis=1)
    return audio, sr


def main():
    p = argparse.ArgumentParser()
    p.add_argument("wav", type=Path, help="参考音频 wav (16-bit PCM)")
    p.add_argument("--key", default=DEFAULT_KEY,
                   help=f"cache key (默认 {DEFAULT_KEY})")
    p.add_argument("--duration", type=float, default=DEFAULT_DURATION_SEC,
                   help=f"截前多少秒 (默认 {DEFAULT_DURATION_SEC}s)")
    args = p.parse_args()

    if not args.wav.exists():
        sys.exit(f"❌ {args.wav} 不存在")

    try:
        import ChatTTS
    except ImportError:
        sys.exit("❌ ChatTTS 未装")

    audio, sr = _read_wav_mono_float32(args.wav, max_sec=args.duration)
    print(f"  读 wav: sr={sr}Hz, 时长={len(audio)/sr:.2f}s, samples={len(audio)}")

    if sr != 24000:
        print(f"⚠️  采样率 {sr}Hz ≠ 24000Hz, ChatTTS 期望 24000Hz, 重采样可能损失")

    chat = ChatTTS.Chat()
    chat.load(source="huggingface", compile=False)

    print(f"  蒸馏中...")
    spk_smp = chat.sample_audio_speaker(audio)
    print(f"  spk_smp 长度: {len(spk_smp)} chars (encode_prompt 格式, 给 chat.infer 的 spk_smp 参数用)")

    # 🔧 关键: ChatTTS 有 2 套不兼容的 spk 编码
    #   - sample_random_speaker()   → _encode()       (纯 float16, 无 header) → 走 spk_emb + _decode
    #   - sample_audio_speaker()    → encode_prompt() (u16 + shape header)     → 走 spk_smp + decode_prompt
    # narration_gen.py 按 type 派发: type=emb → spk_emb;  type=smp → spk_smp
    cache_file = Path.home() / ".cache" / "chattts_speakers.json"
    cache = {}
    if cache_file.exists():
        try:
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            cache = {}
    cache[args.key] = {"type": "smp", "value": spk_smp}
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n✅ 写入 cache: {cache_file}[{args.key!r}] type=smp")
    print(f"   之后 narration_gen.py --voice {args.key} 用这个音色")


if __name__ == "__main__":
    main()