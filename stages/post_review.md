# Stage: post_review — 7 步之后自动自检

## 干什么

在 `compose` 之后, `post_review.py` 自动跑 4 类检查, 输出 `review.json`:

1. **duration**: `ffprobe -show_entries` 校验真时长 vs proposal promise, ≤ 2s 容差
2. **resolution**: 必须 ≥ 720p (拒绝 480p 模糊视频)
3. **audio peak**: `ffmpeg -af volumedetect` 峰值 ≤ -1 dBFS (防爆音); 无音频跳过
4. **slideshow 检测**: `ffmpeg scdet filter` 看相邻帧差异, >10% "无变化" = 危险 (ppt 风险)

## 输入

- `final.mp4` (compose stage 产物)
- `proposal.md` (含 declared duration, optional)

## 输出: `review.json`

```json
{
  "file": "renders/final.mp4",
  "size_mb": 12.3,
  "checks": {
    "file_exists": true,
    "duration_s": 58.7,
    "duration_matches_promise": true,
    "width": 1080, "height": 1920,
    "resolution_at_least_720p": true,
    "audio_peak_db": -3.2,
    "audio_normalized": true,
    "slideshow_risk": false
  },
  "verdict": "pass" | "needs-fixes" | "fail"
}
```

## 借鉴来源

OpenMontage 的 self-review 阶段思路 (ffprobe + frame extraction + audio analysis + delivery promise verification), 我们**重写**了 4 个检查的 Python 实现,**不抄** 原代码。

我们的实现更轻:

| OpenMontage (12 检查)    | 我们 (4 检查)              | 理由                     |
| ------------------------ | -------------------------- | ------------------------ |
| duration ✓               | duration ✓                 | 必需                     |
| resolution ✓             | resolution ≥720p ✓         | 抖音底线                 |
| audio level ✓            | audio peak ≤-1dB ✓         | 防爆音足够               |
| subtitle burnt-in ✓      | -                          | 字幕已被 ffmpeg 烧入     |
| delivery promise ✓       | duration matches promise ✓ | 同义合并                 |
| **slideshow / variants** | slideshow ✓ (scdet)        | 主要风险点               |
| frame extraction 6+      | 跳过                       | 6 帧浪费 100MB+ 副产物   |
| code snippet render      | 跳过                       | 我们不做 abstract visual |
| color test               | 跳过                       | 用户机 vmaf 太重         |

## 通过条件

`verdict == "pass"` 才算真完成。`needs-fixes` 自动写警告, 但继续向下走; `fail` 阻止下游 use。

## 调起来

```bash
python tools/post_review.py \
    --video renders/final.mp4 \
    --duration-promised 60 \
    --duration-max 90 \
    --out renders/review.json
```

## 集成到 run.sh

在最后的 ffmpeg_compose 之后加一行:

```bash
python tools/post_review.py --video "$HERE/renders/final.mp4" \
    --duration-promised 60 --out "$HERE/renders/review.json"
```
