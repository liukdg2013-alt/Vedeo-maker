#!/usr/bin/env bash
# 用户机一键跑 7 步 pipeline 出 final.mp4
# 依赖: ffmpeg, piper (pip install piper-tts), Python 3.10+, 联网 (拉 piper 模型)
set -e

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$ROOT"

mkdir -p "$HERE/renders/narration"
mkdir -p "$HERE/renders"
mkdir -p "$HERE/assets/footage"
mkdir -p "$HERE/assets/lottie"

echo "═══ Stage 2 Pipeline: 闪婚老公是隐藏大佬 第 1 集 (60s) ═══"

# ─── prep assets (用户机操作) ─────────────────────────────────
echo "📥 准备 5 段 stock footage (Pexels API 抓)…"
# 用 pexels API 抓 (需要 PEXELS_API_KEY)
# 这里给一段兜底 ffmpeg 命令, 没真实 clip 时也能跑 demo
if [ -z "${PEXELS_API_KEY:-}" ]; then
  echo "⚠️  无 PEXELS_API_KEY, 用 ffmpeg 合成 5 段黑场 + 文字..."
  for i in 1 2 3 4 5; do
    ffmpeg -y -f lavfi -i "color=c=0x1a1a2a:s=1080x1920:d=10" \
           -vf "drawtext=text='Scene $i':fontcolor=white:fontsize=80:x=(w-text_w)/2:y=(h-text_h)/2" \
           "$HERE/assets/footage/clip$i.mp4" 2>/dev/null || true
  done
fi

# ─── lottie 模板 (用户机: hand-write / npx degit 出样本) ────────
# 用户机跑: npx degit diffusionstudio/lottie ~/lottie-skill
# 然后调 diffusionstudio/lottie 的 skill 出 2 个 Lottie JSON
# 这里给兜底 (用我们已有的 linwanwan.json 复制)
cp ~/.openclaw/workspace/scratch/text-to-lottie-demo/linwanwan.json \
   "$HERE/assets/lottie/linwanwan.json" 2>/dev/null || true

# ─── Step 1: 字幕 ──────────────────────────────────────────────
echo "🎬 Step 1/4: subtitle_srt.py (script.md → subtitles.srt)"
python tools/subtitle_srt.py \
    --script "$HERE/script.md" \
    --out "$HERE/renders/subtitles.srt"

# ─── Step 2: Piper 配音 ───────────────────────────────────────
echo "🎙️ Step 2/4: narration_gen.py (Piper TTS zh_CN-huayan-medium)"
python tools/narration_gen.py \
    --from-script "$HERE/script.md" \
    --out "$HERE/renders/narration"

# merge wav → 单轨给 ffmpeg
python -c "
import wave
beats = sorted([str(p) for p in __import__('pathlib').Path('$HERE/renders/narration').glob('b*.wav')])
out = wave.open('$HERE/renders/narration/merged.wav', 'wb')
params = None
data = []
for b in beats:
    w = wave.open(b, 'rb')
    if params is None: params = w.getparams()
    else: assert w.getparams() == params
    data.append(w.readframes(w.getnframes()))
    w.close()
out.setparams(params)
out.writeframes(b''.join(data))
out.close()
print(f'✅ 拼 {len(beats)} 拍 → $HERE/renders/narration/merged.wav')
"

# ─── Step 3: 文字层 lottie overlay HTML ─────────────────────
echo "🎭 Step 3/4: lottie_overlay.py (per scene HTML)"
# 简化: 只对 ep1_b1 / ep1_b6 / ep1_b7 出 HTML (其他用纯 GSAP)
python tools/lottie_overlay.py \
    --lottie "$HERE/assets/lottie/linwanwan.json" \
    --name "林晚晚" \
    --label "第 1 集 · 闪婚之夜" \
    --scene "ep1_b1" \
    --out "$HERE/renders/ep1_b1_overlay.html" || echo "⚠️ overlay 输出失败, 继续"

# ─── Step 4: FFmpeg 合成 final.mp4 ───────────────────────────
echo "🎞️ Step 4/4: ffmpeg_compose.py (clips + 配音 + 音乐 + 字幕 → final.mp4)"

# 生成 clips manifest
> "$HERE/renders/clips.txt"
for f in "$HERE"/assets/footage/clip*.mp4; do
  [ -f "$f" ] && echo "file '$f'" >> "$HERE/renders/clips.txt"
done

# 检查 narration
NAR=""
[ -f "$HERE/renders/narration/merged.wav" ] && NAR="$HERE/renders/narration/merged.wav"

# 跑合成
python tools/ffmpeg_compose.py \
    --clips "$HERE/renders/clips.txt" \
    --narration "${NAR:-}" \
    --music "$HERE/assets/music.wav" \
    --srt "$HERE/renders/subtitles.srt" \
    --out "$HERE/renders/final.mp4"

echo "═══ ✅ 最终产物: $HERE/renders/final.mp4 ═══"
ls -la "$HERE/renders/"
