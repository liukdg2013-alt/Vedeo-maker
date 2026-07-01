# Stage: assets/bgm — BGM 选择 + ducking

## 干什么

按场景 mood 标签选 1 个 BGM mp3, 自动 ducking 给配音让路.

## BGM 库来源 (用户机操作)

1. 从 Pixabay Music 下载 6 类情绪各 3-5 个 mp3 (CC0, 免费商用)
2. 从抖音音乐库 (商用授权) 拿高质量
3. 自己选 10 个 mp3, 放 `assets/bgm/` 下
4. 写 `assets/bgm/manifest.json` (参考 manifest.json.template)

## 调起来

```bash
# 配 1 个 60s 短剧 (opening + 1 个 transition)
python tools/bgm_selector.py --mood opening --with-voice \
  --out renders/bgm_opening.json

# 配 1 个 90s 蒙太奇 (无配音, 用 sad 调)
python tools/bgm_selector.py --mood sad \
  --out renders/bgm_sad.json
```

## ducking 配置

| 状态   | volume | fade_in_s | fade_out_s | sidechain |
| ------ | ------ | --------- | ---------- | --------- |
| 有配音 | 0.25   | 2         | 3          | ✅        |
| 无配音 | 0.75   | 2         | 3          | ❌        |

sidechain 让配音响时自动压低 BGM, 影视级效果 — ffmpeg `sidechaincompress` filter 实现.

## 集成到 ffmpeg_compose

ffmpeg_compose.py 的 audio 阶段读 bgm.json 路径 + 应用 volume + sidechain.
