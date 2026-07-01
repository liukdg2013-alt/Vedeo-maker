# BGM 库 README

**这是短剧配乐的素材清单**。6 个标准情绪, 短视频 30-90s 节奏。

## 🎵 6 个情绪标签

| 标签         | 用在哪                | 推荐风格                     |
| ------------ | --------------------- | ---------------------------- |
| `opening`    | 第 1 集 / Trailer / 主题曲 | cinematic + 鼓点缓起         |
| `suspenseful` | 反转 / 隐藏身份揭晓     | 低频提琴 + 持续低音          |
| `sweet`      | 男女主初遇 / kiss / 撒糖 | 钢琴 + 弦乐, 慢            |
| `angry`      | 打脸 / 撕逼 / 翻脸     | 鼓点重 + 电吉他              |
| `sad`        | 离场 / 牺牲 / 错过     | 大提琴 solo + 钢琴           |
| `action`     | 追逐 / 战斗 / 紧急     | 高速鼓点 + 弦乐急促          |

## 📥 来源 (按优先级)

### 🥇 1. **Pixabay Music** (CC0, 免费商用, 无须署名)

- 地址: <https://pixabay.com/music/>
- 搜索关键词示例:
  - opening:   "cinematic intro", "epic trailer"
  - suspenseful: "suspense violin", "dark tension"
  - sweet:    "romantic piano", "love story"
  - angry:    "rock action", "aggressive drums"
  - sad:      "sad cello", "emotional piano"
  - action:   "chase drums", "epic percussion"
- 下载限制: 192kbps+ mp3
- 授权: CC0, 商用免费 (含 AI 训练, 含短视频平台发布)

### 🥈 2. **抖音音乐库** (官方商用授权, 免费)

- 入口: 抖音创作服务平台 <https://creator.douyin.com/>
- "版权音乐" → 搜索情绪词
- 优点: 抖音发布过审零风险
- 限制: 只能在抖音 / 西瓜 / TikTok 发布, 不能给 youtube 或其他平台

### 🥉 3. **火山引擎音频 API** (字节, 按量计费)

- 适合: 批量 + 风格定制
- 价格: $0.5-2 / 60s

## 🚫 严格避免

| 错误           | 后果                                  |
| -------------- | ------------------------------------- |
| 含人声         | 跟配音冲突                            |
| 鼓点过响       | 即使 0.25 volume 仍刺耳               |
| 开头 1s 突然炸 | 撞 hook 紧张感                        |
| 流行歌曲       | 抖音和谐 + 二次创作版权问题           |
| 60s 单曲 < 30s | 蒙太奇拼接断裂                        |

## 🚀 上手 (用户机操作)

```bash
# 1. 从 Pixabay 下 6-12 个 mp3 放这目录
# 推荐命名: <mood>-<descriptor>-<tag>.mp3
cd assets/bgm/
wget https://cdn.pixabay.com/download/audio/.../cinematic-intro-01.mp3
# ...

# 2. 编辑 manifest.json, 对应 mood 填入实际文件名
# 3. 验证
python tools/bgm_selector.py --mood opening --out test.json
python tools/bgm_selector.py --mood sweet --with-voice --out test.json

# 4. 看 ffmpeg_compose 怎么调
cat ../stages/asset_bgm.md
```

## 📐 时长对齐

短剧 60s, BGM 60s 时长正好 (无需 fade)
短剧 90s (蒙太奇), BGM 用 90-120s 然后 整段 ambient
广告 15s, BGM 15-30s (后 10s 用作 fade out 缓冲)

## 6 个情绪的 Ducking 配置

```json
{
  "with_voice":   { "volume": 0.25, "sidechain": true  },  ← 配音存在, BGM 压 -12dB + sidechain duck
  "without_voice": { "volume": 0.75, "sidechain": false }   ← 蒙太奇用, BGM 满音量
}
```
