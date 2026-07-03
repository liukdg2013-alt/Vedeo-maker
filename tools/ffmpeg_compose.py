"""FFmpeg 合成 — concat + xfade + 调色 (LUT) + 字幕烧入

Stage: compose
把 clips (mp4) + narration (wav) + music + srt 字幕轨合成 final.mp4

3 个增量:
1. xfade transition: clip 间淡入淡出 (默认 0.3s fadeblack)
2. LUT color grade: 给视频加 cubemap LUT (cinematic / warm / cold / B&W)
3. word-level subtitle: ASS + 卡拉 OK 字幕 (白色→金色 word-by-word)
"""
import argparse
import subprocess
import sys
import re
from pathlib import Path

# 4 个内置 LUT preset (ffmpeg 标准 equalizer filter 代替, 避免 5MB LUT 文件)
COLOR_PRESETS = {
    "none":      "",     # 不处理
    "cinematic": "eq=contrast=1.05:brightness=0.02:saturation=0.9,curves=preset=cross_process",
    "warm":      "eq=contrast=1.02:saturation=1.15:gamma_r=1.1:gamma_b=0.95",
    "cold":      "eq=contrast=1.02:saturation=0.85:gamma_r=0.95:gamma_b=1.1",
    "noir":      "eq=brightness=-0.05:saturation=0,curves=preset=darker",
}

# xfade preset YAML 路径 (Spec C §6). 解析走 _load_yaml_minimal, 不引 PyYAML.
XPRESETS_PATH: Path = (
    Path(__file__).resolve().parent.parent / "assets" / "xfade_presets.yaml"
)


def _load_yaml_minimal(path: Path) -> dict:
    """Minimal YAML loader (stdlib-only). Handles 1-level nested mapping.

    Supports:
      - ``key: value`` pairs (string / float / bool / empty string)
      - 1-level nesting: ``outer:\\n  inner: value``
      - ``#`` comments (full-line + trailing)
      - Booleans: true/false (Python bool)
      - Empty string (``""`` quoted) preserved
      - Floats (``0.3``, ``0.0``) preserved as float
      - Inline scalar strings stay as str

    Does NOT support: lists, deep nesting (>1), flow-style, anchors.
    Adequate for assets/xfade_presets.yaml (4 presets + aliases).
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    # Pass 1: tokenize into (indent, key, raw_value_or_None).
    tokens: list[tuple[int, str, str | None]] = []
    for raw in lines:
        stripped_comment = raw.split("#", 1)[0].rstrip()
        if not stripped_comment.strip():
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        k, _, v = stripped_comment.strip().partition(":")
        tokens.append((indent, k.strip(), v.strip() if v.strip() else None))
    # Pass 2: assemble. Walk tokens, maintaining parent path stack.
    # At indent 0 → root key (dict or scalar). At indent > 0 → child of stack top.
    root: dict = {}
    stack: list[tuple[int, dict]] = []  # (indent, dict) for each open container
    for i, (indent, k, v) in enumerate(tokens):
        # Pop stack until we find an ancestor with smaller indent.
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if v is None and (i + 1 < len(tokens) and tokens[i + 1][0] > indent):
            # Container: open a new dict under current parent.
            new: dict = {}
            if stack:
                stack[-1][1][k] = new
            else:
                root[k] = new
            stack.append((indent, new))
        else:
            # Scalar (possibly empty string).
            val = _coerce_scalar(v) if v is not None else ""
            if stack:
                stack[-1][1][k] = val
            else:
                root[k] = val
    return root


def _coerce_scalar(v: str):
    """Coerce YAML scalar string → Python bool/float/str. Strips ``"..."``."""
    if v.startswith('"') and v.endswith('"') and len(v) >= 2:
        return v[1:-1]
    if v == "":
        return ""
    if v.lower() == "true":
        return True
    if v.lower() == "false":
        return False
    try:
        return float(v)
    except ValueError:
        return v


def load_xfade_preset(name: str) -> dict:
    """读 assets/xfade_presets.yaml 取 preset[name] 的 dict.

    Args:
        name: preset 名 (default/cinematic/smooth/none). Invalid 名 fallback
            到 ``"default"`` preset.

    Returns:
        ``{transition, duration, per_scene_random}`` dict.
    """
    try:
        data = _load_yaml_minimal(XPRESETS_PATH)
    except FileNotFoundError:
        return {"transition": "fadeblack", "duration": 0.3, "per_scene_random": False}
    presets = data.get("presets", {})
    if name in presets:
        return dict(presets[name])
    return dict(presets.get("default", {"transition": "fadeblack",
                                          "duration": 0.3,
                                          "per_scene_random": False}))


def crop_9_16_filter() -> str:
    """ffmpeg filter: 中心 9:16 crop → 1080×1920.

    源假设 1920×1080 横屏, crop 出 607.5×1080 中心区域, scale 到 1080×1920.

    Returns:
        ffmpeg filter 字符串片段 (不含引号)
    """
    return "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:force_original_aspect_ratio=increase,setsar=1"


def probe_duration(mp4: Path) -> float:
    """ffprobe 探测时长 (秒)."""
    try:
        r = subprocess.run([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(mp4),
        ], capture_output=True, text=True, timeout=15)
        return float(r.stdout.strip())
    except Exception:
        return 0.0


def srt_to_karaoke_ass(srt: Path, ass_out: Path,
                       fontsize: int = 60,
                       font_color: str = "&H00FFFFFF",  # white
                       highlight_color: str = "&H0000D7FF",  # gold (BGR)
                       font: str = "Noto Sans CJK SC",
                       word_level_karaoke: bool = False,
                       ) -> Path:
    r"""SRT -> ASS + 卡拉 OK k 标签 -> word-level word-by-word 字幕.

    ffmpeg style: white normally, gold when "on"
    实现: 整句白字 + \k 标签让每字"渐变"金色, 视觉接近抖音.

    Args:
        srt: 源 .srt
        ass_out: 输出 .ass
        fontsize: 字号 (1080×1920 推荐 60-90)
        font_color: 默认白
        highlight_color: 高亮色 (BGR 序)
        font: FontName (Style line), 默认 Noto Sans CJK SC 锁跨平台渲染
        word_level_karaoke: True 时按 ``re.findall(r"\S+|\s+", sub)`` token 切分,
            每个非空白 token 一个 ``\k`` 标签. 注: 对 English 是 per-word (有空格分词),
            对 CJK 由于无空格分隔, 实际是 per-character (每个汉字一个 \k).
            False 时逐字 ``\k`` (整句渐变, 抖音近似, 对中英都是 per-character).
    """
    text = srt.read_text(encoding="utf-8")
    # 提取 entries: idx \n start --> end \n text \n
    entries = []
    cur_idx = None
    for block in text.split("\n\n"):
        lines = block.strip().splitlines()
        if not lines:
            continue
        if not re.match(r"^\d+$", lines[0]):
            continue
        idx = int(lines[0])
        m = re.match(r"(\d+):(\d+):(\d+)[,.](\d+) --> "
                     r"(\d+):(\d+):(\d+)[,.](\d+)", lines[1])
        if not m:
            continue
        sh, sm, ss, sms, eh, em, es, ems = [int(x) for x in m.groups()]
        start_s = sh * 3600 + sm * 60 + ss + sms / 1000
        end_s = eh * 3600 + em * 60 + es + ems / 1000
        sub_text = " ".join(lines[2:]).strip()
        entries.append((idx, start_s, end_s, sub_text))

    def hms(t: float) -> str:
        h = int(t // 3600)
        m = int((t % 3600) // 60)
        s = int(t % 60)
        cs = int((t % 1) * 100)
        return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"

    ass = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{fontsize},{font_color},{highlight_color},&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,3,1,2,80,80,180,1
Style: Big,{font},{int(fontsize*1.3)},&H00FFFFFF,{highlight_color},&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,4,2,2,80,80,180,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    for idx, start_s, end_s, sub in entries:
        if word_level_karaoke:
            # word-level: split on whitespace, keep whitespace in output, each token gets \k
            tokens = re.findall(r"\S+|\s+", sub)
            n = max(len(tokens), 1)
            per_token_cs = int((end_s - start_s) * 100 / n)
            parts = []
            for tok in tokens:
                if tok.strip():
                    parts.append(f"{{\\k{per_token_cs}}}{tok}")
                else:
                    parts.append(tok)
            karaoke_text = "".join(parts).strip()
        else:
            # 整句渐变: 逐字 \k (抖音近似)
            karaoke_text = "".join(
                f"{{\\k{int((end_s - start_s) * 100 / max(len(sub), 1))}}}"
                f"{ch} " if ch.strip() else ch
                for ch in sub
            ).strip()
        ass += (f"Dialogue: 0,{hms(start_s)},{hms(end_s)},Default,,0,0,0,,"
                f"{karaoke_text}\n")

    ass_out.write_text(ass, encoding="utf-8")
    return ass_out


def compose(
    clips_manifest: Path,
    narration_wav: Path | None,
    music_wav: Path | None,
    srt: Path | None,
    out_mp4: Path,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    burn_subs: bool = True,
    xfade_s: float = 0.3,          # 段间渐变时长 (0 = 硬切)
    color_preset: str = "none",     # none/cinematic/warm/cold/noir
    bgm_volume: float = 0.25,       # BGM 相对配音音量
    use_karaoke: bool = True,       # SRT → ASS word-level 字幕
) -> Path | None:
    """把多 mp4 片段+配音+音乐+字幕 合成 final.mp4.

    Args:
        clips_manifest: 每行一个 mp4 路径
        narration_wav: 旁白 wav (单轨)
        music_wav: 背景音乐 wav
        srt: 字幕 .srt 文件
        out_mp4: 输出 final.mp4
        xfade_s: xfade 转场时长 (0 = 无, 默认 0.3s)
        color_preset: 调色 preset
        bgm_volume: BGM 相对音量 (0-1, 默认 0.25 = -12dB)
        use_karaoke: True 时把 SRT 转 ASS word-level 字幕
    """
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    # clips_manifest 格式: 每行 "mp4_path" 或 "mp4_path|scene_duration_s"
    # (后者用于 stock_video 类型裁剪时长)
    raw_clips = [line.strip() for line in clips_manifest.read_text().splitlines() if line.strip()]
    clips = []
    clip_durations = []  # 对应每个 clip 的目标时长
    for line in raw_clips:
        if "|" in line:
            path_str, dur_str = line.split("|", 1)
            clips.append(path_str.strip())
            clip_durations.append(float(dur_str.strip()))
        else:
            clips.append(line)
            clip_durations.append(None)  # 不 trim

    if not clips:
        print("❌ clips_manifest 空", file=sys.stderr)
        return None

    # 1. SRT → ASS (字幕)
    ass_path = None
    if srt and srt.exists():
        ass_path = out_mp4.parent / "_subs.ass"
        srt_to_karaoke_ass(srt, ass_path)

    # 2. 拼视频流 (concat + optional xfade)
    v_inter = out_mp4.parent / "_v.mp4"
    cmd_concat = ["ffmpeg", "-y"]

    # xfade 模式: probe 每个 clip 时长一次, 失败时退化为硬切
    probed: list[float] = []
    if xfade_s > 0 and len(clips) > 1:
        probed = [probe_duration(Path(c)) for c in clips]
        if any(d <= 0 for d in probed):
            print(f"⚠️ 部分 clip 时长探测失败, 退化为硬切", file=sys.stderr)
            xfade_s = 0

    if xfade_s > 0 and len(clips) > 1:
        # filter_complex with xfade
        cmd_concat += sum([["-i", str(c)] for c in clips], [])
        # 用 clip_durations (per-scene 时长) 优先, 否则 probe 文件实际时长
        eff_durations = [
            (clip_durations[i] if clip_durations[i] is not None else probed[i])
            for i in range(len(clips))
        ]
        # 算 offset 序列
        offsets = []
        cur = 0.0
        for i in range(len(clips) - 1):
            offsets.append(cur + eff_durations[i] - xfade_s)
            cur += eff_durations[i]

        fc_parts = []
        # clip 0: trim (optional) → crop → scale → pad → fps
        trim_part0 = ""
        if clip_durations[0] is not None:
            trim_part0 = f"trim=duration={clip_durations[0]:.3f},setpts=PTS-STARTPTS,"
        fc_parts.append(
            "[0:v]settb=AVTB,{trim}crop={crop},scale={w}:{h}:force_original_aspect_ratio=decrease,"
            "pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}[v0]".format(
                trim=trim_part0, crop=crop_9_16_filter(),
                w=width, h=height, fps=fps)
        )
        for i in range(1, len(clips)):
            trim_part = ""
            if clip_durations[i] is not None:
                trim_part = f"trim=duration={clip_durations[i]:.3f},setpts=PTS-STARTPTS,"
            fc_parts.append(
                "[{i}:v]settb=AVTB,{trim}crop={crop},scale={w}:{h}:force_original_aspect_ratio=decrease,"
                "pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}[v{i}]".format(
                    i=i, trim=trim_part, crop=crop_9_16_filter(),
                    w=width, h=height, fps=fps)
            )

        cur_label = "v0"
        for i in range(1, len(clips)):
            new_label = f"xf{i}" if i < len(clips) - 1 else "vxf"
            transition = "fadeblack" if i % 2 == 1 else "fadewhite"
            fc_parts.append(
                f"[{cur_label}][v{i}]xfade=transition={transition}:"
                f"duration={xfade_s}:offset={offsets[i-1]:.3f}[{new_label}]"
            )
            cur_label = new_label

        # 调色 LUT
        color_filter = COLOR_PRESETS.get(color_preset, "")
        if color_filter:
            fc_parts.append(f"[{cur_label}]{color_filter}[vf]")
            cur_label = "vf"

        # 字幕
        if ass_path:
            sp = str(ass_path).replace("\\", "/").replace(":", "\\:")
            fc_parts.append(f"[{cur_label}]ass={sp}[vs]")
            v_map = "[vs]"
        else:
            v_map = f"[{cur_label}]"

        cmd_concat += ["-filter_complex", ";".join(fc_parts), "-map", v_map]
    else:
        # 简单 concat (老逻辑)
        concat_list = out_mp4.parent / "_concat.txt"
        concat_list.write_text("\n".join(f"file '{c}'" for c in clips))
        cmd_concat += ["-f", "concat", "-safe", "0", "-i", str(concat_list),
                       "-c", "copy", str(v_inter)]
        rc = subprocess.run(cmd_concat, capture_output=True).returncode
        if rc != 0:
            print(f"❌ concat 失败", file=sys.stderr)
            return None

    # 3. 加配音 + 音乐 + 字幕
    cmd = ["ffmpeg", "-y"]

    # 输入
    if xfade_s > 0 and len(clips) > 1 and (ass_path or color_preset != "none"):
        # 上面 filter_complex 已经输出, 直接复制音轨
        cmd += ["-i", str(v_inter)] if v_inter.exists() else []
    else:
        cmd += ["-i", str(v_inter)]

    n_inputs = 1
    if narration_wav and narration_wav.exists():
        cmd += ["-i", str(narration_wav)]
        n_inputs += 1
    if music_wav and music_wav.exists():
        cmd += ["-i", str(music_wav)]
        n_inputs += 1

    fc_parts = []
    if not (xfade_s > 0 and len(clips) > 1):
        # 简单模式: 加 scale + 调色 + 字幕
        fc_parts.append(
            f"[0:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1"
        )
        prev = "0:v"
        color_filter = COLOR_PRESETS.get(color_preset, "")
        if color_filter:
            fc_parts[-1] += f",{color_filter}"

        if ass_path and burn_subs:
            sp = str(ass_path).replace("\\", "/").replace(":", "\\:")
            fc_parts[-1] += f",ass={sp}"
        fc_parts[-1] += "[vout]"
    else:
        prev = None  # 上一步已经输出

    # 音频混合
    maps = ["-map", "[vout]"] if not (xfade_s > 0 and len(clips) > 1) else ["-map", "0:v"]

    if n_inputs == 3:  # v + narration + music
        fc_parts.append("[1:a]volume=1.0[a0]")
        fc_parts.append(f"[2:a]volume={bgm_volume},afade=in:st=0:d=2,afade=out:st=-3:d=3[a1]")
        if narration_wav and narration_wav.exists():
            # sidechain ducking: 配音响时 BGM 压低
            fc_parts.append("[a1][a0]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=200[a1d]")
            fc_parts.append("[a0][a1d]amix=inputs=2:duration=longest[a]")
        else:
            fc_parts.append("[a0][a1]amix=inputs=2:duration=longest[a]")
        maps += ["-map", "[a]", "-c:a", "aac", "-b:a", "128k"]
    elif n_inputs == 2:
        fc_parts.append("[1:a]volume=1.0[a]")
        maps += ["-map", "[a]", "-c:a", "aac", "-b:a", "128k"]

    if fc_parts:
        cmd += ["-filter_complex", ";".join(fc_parts)] + maps

    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps)]
    cmd += ["-shortest", "-movflags", "+faststart", str(out_mp4)]

    print(f"▶️ compose: xfade={xfade_s}s color={color_preset} "
          f"karaoke={bool(ass_path)}")
    rc = subprocess.run(cmd, capture_output=True)
    if rc.returncode != 0:
        print(f"❌ 合成失败", file=sys.stderr)
        # 抓 stderr 头部给 hint
        err_lines = rc.stderr.decode(errors="ignore").splitlines()[-15:]
        print("\n".join(err_lines), file=sys.stderr)
        return None

    # 清理
    v_inter.unlink(missing_ok=True)
    ass_path.unlink(missing_ok=True) if ass_path else None
    (out_mp4.parent / "_concat.txt").unlink(missing_ok=True)

    size_mb = out_mp4.stat().st_size / 1024 / 1024
    print(f"✅ final.mp4: {out_mp4} ({size_mb:.1f}MB, "
          f"{color_preset} preset, xfade {xfade_s}s)")
    return out_mp4


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--clips", required=True, type=Path,
                   help="每行一个 mp4 路径的 manifest")
    p.add_argument("--narration", type=Path, default=None)
    p.add_argument("--music", type=Path, default=None)
    p.add_argument("--srt", type=Path, default=None)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--no-burn", action="store_true",
                   help="字幕只 mux 不烧入")
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1920)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--xfade", type=float, default=0.3,
                   help="段间渐变时长 (0=硬切)")
    p.add_argument("--color", default="none",
                   choices=list(COLOR_PRESETS.keys()),
                   help="调色 preset")
    p.add_argument("--bgm-volume", type=float, default=0.25)
    p.add_argument("--no-karaoke", action="store_true",
                   help="不用 word-level 字幕")
    args = p.parse_args()

    compose(args.clips, args.narration, args.music, args.srt, args.out,
            args.width, args.height, args.fps, not args.no_burn,
            args.xfade, args.color, args.bgm_volume, not args.no_karaoke)


if __name__ == "__main__":
    main()
