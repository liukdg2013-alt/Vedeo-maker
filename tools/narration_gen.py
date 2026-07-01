"""narration_gen — 双引擎 TTS wrapper.

2 个引擎:
- piper: 离线 subprocess, 快, 但机械感重
- chatts: 开源 ChatTTS, 比 piper 自然, 比 ElevenLabs 弱

Usage:
  python narration_gen.py --engine piper  --text "你好" --out b1.wav
  python narration_gen.py --engine chatts --text "你好" --out b1.wav
  python narration_gen.py --engine auto   --from-script script.md --out renders/
"""
import argparse
import json
import struct
import subprocess
import sys
import wave
from pathlib import Path

# === Piper ===
PIPER_DEFAULT_VOICE = "zh_CN-huayan-medium"

# === ChatTTS ===
# v0.2.5 用 sample_random_speaker() 返 str (base64), 不是 v0.1.x 的 int seed + tensor
# seed_name → 稳定 str 缓存 (process 内 dict + 跨进程 JSON cache file)
CHATTS_SEEDS = {
    "female-01": 111,
    "female-02": 3333,
    "male-01":   4444,
    "child-01":  7777,
}
CHATTS_DEFAULT_SEED = "female-02"  # 推荐, 测试最自然的中文女声

# Speaker embedding 缓存: 同一 seed_name 多次调用返回相同 str (音色稳定)
# cache entry 格式:
#   旧版 (string): "<base64 str>" → spk_emb 路径 (random sample)
#   新版 (dict):   {"type": "emb", "value": "..."} 或 {"type": "smp", "value": "..."}
#                  emb → spk_emb (random sample, _encode 格式)
#                  smp → spk_smp (audio-cloned, encode_prompt 格式)
_SPK_CACHE: dict[str, str | dict] = {}
_SPK_CACHE_FILE = Path.home() / ".cache" / "chattts_speakers.json"


def _write_wav_24k_mono(out_path: Path, audio: "np.ndarray") -> None:
    """用 Python stdlib wave + numpy 写 24kHz mono 16-bit PCM WAV.

    为什么不用 soundfile: soundfile 在 Linux 上要 libsndfile1, 用户机常缺。
    为什么不用 torchaudio: torchaudio 2.11 走 torchcodec → ffmpeg 链, 链太长容易断。
    用 stdlib wave 最稳。
    """
    import numpy as np  # 函数内 import, 让 chatts_make 的外层 import 不耦合
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # ChatTTS 输出是 float32 [-1, 1], 转 int16 PCM
    audio_int16 = np.clip(audio * 32767, -32768, 32767).astype(np.int16)

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(1)        # mono
        wf.setsampwidth(2)        # 16-bit
        wf.setframerate(24000)    # ChatTTS default
        wf.writeframes(audio_int16.tobytes())


def piper_make(text: str, out_wav: Path, voice: str = PIPER_DEFAULT_VOICE) -> bool:
    out_wav = Path(out_wav)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["piper", "--model", voice, "--output_file", str(out_wav)]
    try:
        r = subprocess.run(cmd, input=text.encode("utf-8"),
                           capture_output=True, timeout=180)
        return r.returncode == 0 and out_wav.exists()
    except FileNotFoundError:
        print("piper 命令找不到, pip install piper-tts 后重试", file=sys.stderr)
        return False
    except subprocess.TimeoutExpired:
        print("piper 超时", file=sys.stderr)
        return False


def _get_or_create_spk(seed_name: str, chat) -> dict:
    """从 cache 取 spk (随机采样 / 音频蒸馏), 自动 random 兜底。

    返回 dict:
      {"type": "emb", "value": str} → 给 InferCodeParams.spk_emb
      {"type": "smp", "value": str} → 给 InferCodeParams.spk_smp

    兜底: cache miss 或空 → 调 sample_random_speaker() 拿新 emb 写入
    """
    # L1: process cache
    if seed_name in _SPK_CACHE:
        return _SPK_CACHE[seed_name]

    # L2: file cache (跨进程复用)
    if _SPK_CACHE_FILE.exists():
        try:
            data = json.loads(_SPK_CACHE_FILE.read_text(encoding="utf-8"))
            if seed_name in data:
                entry = data[seed_name]
                if isinstance(entry, dict) and entry.get("type") in ("emb", "smp"):
                    _SPK_CACHE[seed_name] = entry
                    return entry
                if isinstance(entry, str):
                    # 旧版 raw string → 升级成 emb 格式
                    _SPK_CACHE[seed_name] = {"type": "emb", "value": entry}
                    return _SPK_CACHE[seed_name]
        except (json.JSONDecodeError, OSError):
            pass

    # 兜底: 调 ChatTTS sample_random_speaker() 拿新 emb
    print(f"  ⚠️  cache miss for {seed_name!r}, 用 sample_random_speaker() 兜底")
    spk = chat.sample_random_speaker()
    entry = {"type": "emb", "value": spk}
    _SPK_CACHE[seed_name] = entry

    # 持久化到 file cache
    data = {}
    if _SPK_CACHE_FILE.exists():
        try:
            data = json.loads(_SPK_CACHE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            data = {}
    data[seed_name] = entry
    try:
        _SPK_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        _SPK_CACHE_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError as e:
        print(f"⚠️  写 spk cache 失败 (非致命): {e}", file=sys.stderr)

    return entry


def chatts_make(text: str, out_wav: Path, seed_name: str = CHATTS_DEFAULT_SEED) -> bool:
    """ChatTTS 单句合成."""
    out_wav = Path(out_wav)  # 兼容 str 入口
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if seed_name not in CHATTS_SEEDS:
        print(f"❌ seed {seed_name} 不在 {list(CHATTS_SEEDS.keys())}",
              file=sys.stderr)
        return False
    # seed_name → 稳定 str (通过 _get_or_create_spk 缓存)
    # 见 _SPK_CACHE & _SPK_CACHE_FILE (~/.cache/chattts_speakers.json)

    try:
        import ChatTTS  # noqa
    except ImportError:
        print("ChatTTS 未装. 装: pip install ChatTTS", file=sys.stderr)
        return False
    # v0.2.5: 不用 soundfile (避免 soundfile + libsndfile 链), 改用 Python 标准库 wave + numpy
    try:
        import numpy as np
    except ImportError:
        print("numpy 未装. 装: pip install numpy", file=sys.stderr)
        return False

    try:
        # 单例 ChatTTS 复用 (v0.2.x + compile=False 跳过 torch.compile)
        global _chat
        try:
            chat = _chat
        except NameError:
            chat = ChatTTS.Chat()
            # v0.2.5: chat.load() (不是 load_models!) 真正方法名
            # source="huggingface" 先查 HF cache (用户已用 hf-mirror.com 下完整模型)
            #   cache hit → 秒级 load, 不走网络
            #   cache miss → snapshot_download(), 走 HF_ENDPOINT (hf-mirror.com mirror)
            # 不能用 source="local" — 那会调 ChatTTS 内嵌 RVC downloader 走 IPv6 (unreachable)
            # compile=False 跳过 torch.compile (CPU 无效)
            chat.load(source="huggingface", compile=False)
            _chat = chat

        # v0.2.5: 拿稳定 spk (cache 命中 → 同 seed_name 同音色)
        spk_entry = _get_or_create_spk(seed_name, chat)

        # v0.2.x: RefineTextParams 控制口语化 prompt (笑声/停顿/语气)
        params_refine_text = ChatTTS.Chat.RefineTextParams(
            prompt='[oral_2][laugh_0][break_6]',
        )

        # v0.2.x: InferCodeParams 控制合成 (音色+温度+采样)
        # type 派发: emb → spk_emb (random), smp → spk_smp (audio-cloned)
        # temperature: 0.3 太活 (每段细节抖), 0.2 稳定且保留口语感
        kwargs_infer_code = {
            "temperature": 0.2,
            "top_P": 0.7,
            "top_K": 20,
        }
        if spk_entry["type"] == "emb":
            kwargs_infer_code["spk_emb"] = spk_entry["value"]
        elif spk_entry["type"] == "smp":
            kwargs_infer_code["spk_smp"] = spk_entry["value"]
        else:
            print(f"❌ 未知 spk type: {spk_entry['type']}", file=sys.stderr)
            return False
        params_infer_code = ChatTTS.Chat.InferCodeParams(**kwargs_infer_code)

        # 纯文本 (口语化由 params_refine_text.prompt 控制, 不再塞进 texts)
        texts = [text]
        wavs = chat.infer(
            texts,
            params_refine_text=params_refine_text,
            params_infer_code=params_infer_code,
        )
        if not wavs or wavs[0] is None:
            return False

        audio = np.asarray(wavs[0], dtype=np.float32)
        # ChatTTS 默认 24kHz mono
        _write_wav_24k_mono(out_wav, audio)
        return out_wav.exists()
    except Exception as e:
        print(f"ChatTTS 失败: {e}", file=sys.stderr)
        return False


def make_wav(text: str, out_wav: Path,
             engine: str = "piper",
             voice_or_seed: str | None = None) -> bool:
    """调度器."""
    if engine == "piper":
        return piper_make(text, out_wav,
                          voice_or_seed or PIPER_DEFAULT_VOICE)
    if engine == "chatts":
        return chatts_make(text, out_wav,
                           voice_or_seed or CHATTS_DEFAULT_SEED)
    if engine == "auto":
        # ChatTTS 优先 (更自然), 退到 Piper
        if chatts_make(text, out_wav, voice_or_seed or CHATTS_DEFAULT_SEED):
            return True
        return piper_make(text, out_wav, voice_or_seed or PIPER_DEFAULT_VOICE)
    print(f"❌ 未知 engine: {engine}", file=sys.stderr)
    return False


def batch(beats_md: Path, out_dir: Path, engine: str = "piper",
          voice_or_seed: str | None = None,
          beat_re: str = r"旁白[:：]\s*(.+)") -> int:
    """从 script.md 批量合成 wav."""
    import re
    text = beats_md.read_text(encoding="utf-8")
    lines = re.findall(beat_re, text)
    out_dir.mkdir(parents=True, exist_ok=True)
    n_ok = 0
    for i, line in enumerate(lines, 1):
        out = out_dir / f"b{i:02d}.wav"
        ok = make_wav(line.strip(), out, engine, voice_or_seed)
        if ok:
            n_ok += 1
        print(f"  拍{i:02d} {'✅' if ok else '❌'} [{engine}] "
              f"{line.strip()[:35]}…")
    return n_ok


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--engine", default="chatts",
                   choices=["piper", "chatts", "auto"],
                   help="TTS 引擎 (默认 chatts, 推荐)")
    p.add_argument("--voice", "--seed", dest="voice_or_seed", default=None,
                   help="piper voice 名 or chatts seed 名")
    p.add_argument("--text")
    p.add_argument("--from-script", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()

    # Auto-mode: 防 wrap 拆命令 — 如果 --from-script / --out 没给,自动检测 cwd
    cwd = Path.cwd()
    if args.from_script is None and not args.text:
        # 优先: ./script.md (在 examples/*/ 子目录下常见)
        for cand in [cwd / "script.md", cwd.parent / "script.md"]:
            if cand.exists():
                args.from_script = cand
                break
    if args.out is None:
        # 优先: ./renders/ (在 examples/*/ 子目录下常见)
        for cand in [cwd / "renders", cwd.parent / "renders"]:
            if cand.exists():
                args.out = cand
                break
        if args.out is None:
            args.out = cwd / "renders"  # 默认建新 renders/ 子目录

    # single-file mode 也要 out, batch mode 也要 out
    if args.out is None:
        args.out = Path("/tmp/out.wav")

    if args.from_script:
        n = batch(args.from_script, args.out, args.engine, args.voice_or_seed)
        print(f"\n{'✅' if n else '❌'} {n} 个 wav → {args.out}")
        sys.exit(0 if n else 1)
    elif args.text:
        ok = make_wav(args.text, args.out, args.engine, args.voice_or_seed)
        print("✅" if ok else "❌")
        sys.exit(0 if ok else 1)
    else:
        p.error("必须给 --text 或 --from-script,或在 cwd 下有 script.md")


if __name__ == "__main__":
    main()
