"""字幕生成 — 从 script 生成 SRT 文件

Stage: edit
input: script.md (含 旁白 + 时长 + 拍号)
output: .srt 文件
"""
import argparse
import re
from pathlib import Path

# 简单格式: 每行 "## 拍N 0-3s\n旁白: 你说什么"
BEAT_RE = re.compile(r"##\s*拍\s*(\d+)[^\n]*?(\d+)[-–](\d+)\s*s?", re.MULTILINE)
NARRATION_RE = re.compile(r"旁白[:：]\s*(.+)", re.MULTILINE)


def parse_script(script_md: Path) -> list[dict]:
    """解析 script.md → [{beat, start, end, text}, ...]"""
    text = script_md.read_text(encoding="utf-8")
    out = []
    for m in BEAT_RE.finditer(text):
        beat = int(m.group(1))
        start = int(m.group(2))
        end = int(m.group(3))
        # 找紧接着的"旁白:"
        after = text[m.end():m.end() + 300]
        nm = NARRATION_RE.search(after)
        if nm:
            out.append({
                "beat": beat,
                "start": start,
                "end": end,
                "text": nm.group(1).strip()[:60],  # 截断, 字幕不要一行太长
            })
    return out


def to_srt_time(seconds: float) -> str:
    """秒 → SRT 时间格式 HH:MM:SS,mmm"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(beats: list[dict]) -> str:
    lines = []
    for i, b in enumerate(beats, 1):
        lines.append(str(i))
        lines.append(f"{to_srt_time(b['start'])} --> {to_srt_time(b['end'])}")
        lines.append(b["text"])
        lines.append("")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--script", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    beats = parse_script(args.script)
    srt = build_srt(beats)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(srt, encoding="utf-8")
    print(f"✅ {len(beats)} 拍字幕 → {args.out} ({len(srt)} chars)")
    for b in beats[:5]:
        print(f"  拍{b['beat']} {b['start']}-{b['end']}s: {b['text'][:20]}…")


if __name__ == "__main__":
    main()
