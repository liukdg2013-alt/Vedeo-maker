# short-drama-1ep — 60s Stage 2 demo

## 故事

《闪婚老公是隐藏大佬》第 1 集, 抖音短剧, 7 拍 / 60s。

## 文件清单

```
short-drama-1ep/
├── script.md                          # 7 拍剧本 (中文)
├── scenes.yaml                        # 镜头表 (asset_query + text_overlay)
├── assets/lottie/README.md            # 文字层 lottie 模板说明
├── renders/                           # 工具跑出来的输出
│   ├── subtitles.srt                  # 字幕烧入
│   ├── narration/b01.wav ... b07.wav  # Piper 配音
│   ├── ep1_b1_overlay.html ...        # 文字层 HTML
│   ├── clips.txt                      # FFmpeg concat manifest
│   └── final.mp4                      # 最终成片
├── html-previewer/
│   └── index.html                     # 沙箱端到端模拟 (本机能跑)
└── run.sh                             # 用户机一键跑全 pipeline
```

## 沙箱端到端 (本机可跑)

```bash
cd ~/workspace/lab/short-video-pipeline/examples/short-drama-1ep/html-previewer
python3 -m http.server 8080
# 浏览器开 http://localhost:8080 看 60s 7 拍动画
```

## 用户机一键出 MP4 (有 FFmpeg)

```bash
cd ~/workspace/lab/short-video-pipeline/examples/short-drama-1ep
bash run.sh
# 产物: renders/final.mp4
```

## 7 拍节奏

| 拍  | 时间   | 旁白                         | 视觉     | 文字层                |
| --- | ------ | ---------------------------- | -------- | --------------------- |
| 1   | 0-3s   | 婚礼那天她被当成弃子         | 宫殿门关 | 婚礼之夜              |
| 2   | 3-12s  | 第二天发现身边睡的是商界帝王 | 卧室特写 | 商界帝王              |
| 3   | 12-22s | 整个家族对她点头哈腰         | 全家福   | 全场哑口无言 + 红条   |
| 4   | 22-35s | 他隐藏身份 3 年只为等她出现  | 西装特写 | 隐藏 3 年             |
| 5   | 35-50s | 他一句话让全场哑口无言       | 慢动作   | 一句话                |
| 6   | 50-58s | 第 1 集未完待续              | 黑场     | 林晚晚 + 第 1 集      |
| 7   | 58-60s | 关注我解锁第 2 集            | 黑场     | 🔥 解锁第 2 集 (脉冲) |

## 工具调用链

```
script.md
  ├── subtitle_srt.py         → renders/subtitles.srt
  ├── narration_gen.py        → renders/narration/*.wav
  ├── lottie_overlay.py       → renders/ep1_b*_overlay.html (per scene)
  └── ffmpeg_compose.py       → renders/final.mp4
       ↑ inputs: assets/*.mp4 + narration/*.wav + music.wav + subs.srt
```

## 关键决策

- **沙箱不可产 MP4** (FFmpeg/Chromium 都缺) → HTML previewer 当 demo
- **HTML previewer 模拟同视觉**: CSS gradient + GSAP 时序对齐 Lottie
- **用户机 1 条命令跑全**: `bash run.sh`
- **AGPLv3 零传染**: 工具代码 100% 我们自己写, 不 import OpenMontage
