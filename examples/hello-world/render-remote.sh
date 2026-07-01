#!/usr/bin/env bash
# 用户机渲染脚本 (有 FFmpeg + Chromium 时用)
#
# 把 examples/hello-world/ 整个目录拷到本地, 然后:
#   cd hello-world && bash render-remote.sh
#
# 产物: frames/*.png → final.mp4 (5s 短视频, 30fps)

set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

OUT=frames
mkdir -p "$OUT"

echo "🎬 渲染开始"

# 1. 用 headless chromium 抓 5 秒 @ 30fps = 150 帧
# 用 libnspr4 缺的可以装: sudo apt install libnss3 libnspr4
google-chrome --headless --disable-gpu --no-sandbox \
  --window-size=1080,1920 \
  --screenshot="$OUT/p.png" \
  --virtual-time-budget=5000 \
  "file://$PWD/index.html" 2>&1 | head -3 || true

# 2. 如果上面 chromium 没出图, 用 ffmpeg + puppeteer
# (见 README)

# 3. 拼 MP4 (用 ffmpeg + concat demuxer)
if [ -f "$OUT/p.png" ]; then
  ffmpeg -y -framerate 30 -i "$OUT/p-%04d.png" \
         -c:v libx264 -pix_fmt yuv420p \
         -movflags +faststart \
         "$OUT/hello-world.mp4"
  echo "✅ final.mp4 at $OUT/hello-world.mp4"
fi
