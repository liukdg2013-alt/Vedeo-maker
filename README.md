# short-video-pipeline

自建 AI 短视频生成流水线。**结构借鉴** OpenMontage (12 pipeline YAML + 7 步骨架),**代码完全独立**——不 import / 不 fork 任何 OpenMontage 受版权保护的代码。

License: MIT (我们自己的, 跟 OpenMontage AGPLv3 无关)

## 🏗️ 7 步骨架 (Stage 顺序)

```
research → proposal → script → scene_plan → assets → edit → compose
```

| Stage      | 干什么                                 | 输入                      | 输出                        |
| ---------- | -------------------------------------- | ------------------------- | --------------------------- |
| research   | 题材 / 标的市场 / 风格调研             | 题材词                    | `research-brief.md`         |
| proposal   | 概念卡 + 工具路径 + 成本估算 + 节奏    | research-brief            | `proposal.md`               |
| script     | 文字剧本 (含场号 / 时长 / 旁白 / 字幕) | proposal                  | `script.md` + 配音频时间戳  |
| scene_plan | 镜头表 (景别 / 时长 / 素材类型 / 文字) | script                    | `scenes.yaml`               |
| assets     | 生成 / 抓取真素材 (图 / 视频 / TTS)    | scene_plan                | `assets/` (本地或 URL)      |
| edit       | 时间轴对齐 (cut / pace / transition)   | assets + scene_plan       | `edit.json`                 |
| compose    | 渲染 (HyperFrames HTML+GSAP / FFmpeg)  | edit.json + 文字层 Lottie | `final.mp4` 或 `final.html` |

## 🎬 渲染引擎: HyperFrames (HTML+GSAP)

- **不**依赖 Remotion (无 Chrome runtime 受 libnspr4 制约)
- **不**依赖 lottie-web (但是可以叠加)
- **纯 HTML+CSS+GSAP** —— 这是 OpenMontage 的 HyperFrames 子集,我们独立实现

## 🚧 Stage 状态

- [x] Stage 1: 项目骨架 + 7 步 YAML + HyperFrames Hello World
- [ ] Stage 2: 3 核心工具 (TTS Piper / 字幕烧入 / FFmpeg 合成) + 60s 短剧 demo
- [ ] Stage 3: 多 pipeline 化 (短剧 / 广告 / 蒙太奇) + self-review

## 🛠️ 已知环境约束

| 工具         | 本机 | 用户机 | 说明                        |
| ------------ | ---- | ------ | --------------------------- |
| Node 22+     | ✅   | ✅     |                             |
| Python 3.10+ | ✅   | ✅     |                             |
| Playwright   | ✅   | ✅     | 装好, 但 chrome 缺 libnspr4 |
| FFmpeg       | ❌   | ✅     | `apt install ffmpeg`        |
| Chromium     | ❌   | ✅     | 需 sudo 装系统库            |
| Piper TTS    | ❌   | ✅     | `pip install piper-tts`     |
| lottie-web   | ✅   | ✅     | npm 自带                    |
| GSAP         | -    | -      | 运行时 CDN 加载             |

**渲染策略**: 本机 (sandbox) 只产**离线 HTML 包** + 一份 `render-remote.sh`让用户机出最终 MP4。
