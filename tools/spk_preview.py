"""spk_preview — 让用户试听 N 个 ChatTTS 随机音色, 挑选最喜欢的。

为什么需要这个:
- ChatTTS v0.2.5 sample_random_speaker() 返 base64 音色, 每次都是随机
- 没"预设好听音色库", 只能 sample 后让人耳挑
- 用统一短句 + 同一 RefineTextParams, 保证可比

用法:
    python3 tools/spk_preview.py            # 默认 4 个音色, 短句"你好, 听一听音色 X 测试"
    python3 tools/spk_preview.py --n 6      # 6 个候选
    python3 tools/spk_preview.py --out_dir /tmp/preview

输出:
    preview_1.wav, preview_2.wav, ..., preview_N.wav
    preview_meta.json — {voice_index: spk_base64} — 用户挑了之后回填到 _SPK_CACHE_FILE
"""
import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np

# 模块级 try-import: 让 mock.patch("tools.spk_preview.ChatTTS") 可命中
# (unittest mock 要求属性在模块上存在, 即使是 None)
try:
    import ChatTTS  # type: ignore
except ImportError:
    ChatTTS = None  # type: ignore

PREVIEW_TEXT_TEMPLATE = "你好, 这是音色 {n} 的试听, 听一听这个声音你喜欢吗。"
PREVIEW_OUT_DIR_DEFAULT = Path("/tmp/spk_preview")


def _write_wav_24k_mono(out_path: Path, audio) -> None:
    """复用 narration_gen._write_wav_24k_mono 的逻辑."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    audio_int16 = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(audio_int16.tobytes())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=4, help="候选音色数 (默认 4)")
    p.add_argument("--out_dir", type=Path, default=PREVIEW_OUT_DIR_DEFAULT)
    p.add_argument("--text", default=None, help="自定义试听句 (默认带编号短句)")
    args = p.parse_args()

    if ChatTTS is None:
        sys.exit("❌ ChatTTS 未装. 装: pip install ChatTTS")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    chat = ChatTTS.Chat()
    chat.load(source="huggingface", compile=False)

    meta = {}
    for i in range(1, args.n + 1):
        spk = chat.sample_random_speaker()
        text = args.text or PREVIEW_TEXT_TEMPLATE.format(n=i)
        params_refine_text = ChatTTS.Chat.RefineTextParams(prompt='[oral_2][laugh_0][break_6]')
        params_infer_code = ChatTTS.Chat.InferCodeParams(
            spk_emb=spk,
            temperature=0.2,  # 与 narration_gen 同步
            top_P=0.7,
            top_K=20,
        )
        wavs = chat.infer([text], params_refine_text=params_refine_text,
                          params_infer_code=params_infer_code)
        if not wavs or wavs[0] is None:
            print(f"❌ 候选 {i} 合成失败", file=sys.stderr)
            continue
        audio = np.asarray(wavs[0], dtype=np.float32)
        out_wav = args.out_dir / f"preview_{i}.wav"
        _write_wav_24k_mono(out_wav, audio)
        meta[i] = spk
        print(f"  候选{i} ✅ {out_wav} ({out_wav.stat().st_size:,} bytes)")

    meta_path = args.out_dir / "preview_meta.json"
    meta_path.write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n📋 元数据: {meta_path}")
    print(f"   用户挑了后, 用 preview_meta.json 的 spk 覆盖 ~/.cache/chattts_speakers.json 的 female-02")


if __name__ == "__main__":
    main()