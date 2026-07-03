# 声纹蒸馏 (Voice Distill) 用户手册

> **项目**: short-video-pipeline
> **Spec**: `docs/superpowers/specs/2026-07-03-voice-distill-design.md`

## 1. 何时用

短剧项目里你想让 "霍霆渊" 的配音稳定下来, 不要每次随机。
跑 voice_distill 把一段参考音频 → 蒸馏成稳定 spk → 写入 cache → narration_gen 自动锁音色。

## 2. 两种声纹来源

### 2.1 从参考音频 (推荐)

```bash
# 1. 录 30s 参考音频 (16-bit mono wav, 24000Hz 推荐)
# 2. 蒸馏
python3 tools/spk_from_audio.py /path/to/霍霆渊_参考.wav --key 霍霆渊
# 3. 应用到 voices.json
python3 tools/spk_apply.py examples/short-drama-llm-smoke/voices.json \
  --map '{"霍霆渊":"霍霆渊"}'
# 4. 跑 narration 时自动用这个音色
python3 tools/run_pipeline.py --example examples/short-drama-llm-smoke --step narration
```

### 2.2 试听随机选

```bash
# 1. 生成 4 个候选
python3 tools/spk_preview.py --n 4 --out_dir examples/short-drama-llm-smoke/voice_previews
# 2. 用 ffplay / audacity 听 preview_1.wav ~ preview_4.wav
# 3. 选最喜欢的 (e.g. 第 2 个), 写入 cache
python3 tools/spk_select.py examples/short-drama-llm-smoke/voice_previews/preview_meta.json \
  2 --key 霍霆渊
# 4. 应用到 voices.json
python3 tools/spk_apply.py examples/short-drama-llm-smoke/voices.json \
  --map '{"霍霆渊":"霍霆渊"}'
```

## 3. cache 管理

```bash
python3 tools/spk_from_audio.py --list          # 列所有 cache
python3 tools/spk_from_audio.py --remove 霍霆渊 # 删 1 条
python3 tools/spk_from_audio.py --clear --yes   # 清空
```

## 4. 端到端 (run_pipeline)

```bash
python3 tools/run_pipeline.py --example examples/short-drama-llm-smoke \
  --step voice_distill \
  --voice-action all \
  --voice-key 霍霆渊 \
  --voice-n 4
```

跑完会:

1. list 当前 cache
2. 生成 4 个 preview 到 `examples/.../voice_previews/`
3. 提示你手动挑 (跑 select 时加 `--voice-idx N`)
4. apply 到 voices.json (默认 cache key = role name)

## 5. 故障排查

| 症状                                   | 解决                                                                                |
| -------------------------------------- | ----------------------------------------------------------------------------------- |
| "ChatTTS 未装"                         | 用户机 `pip install ChatTTS` (~1.5GB)                                               |
| "只支持 16-bit wav"                    | ffmpeg 转: `ffmpeg -i ref.aac -ar 24000 -ac 1 -sample_fmt s16 ref.wav`              |
| preview 全部听起来一样                 | ChatTTS 模型没装全, 删 `~/.cache/huggingface` 重试                                  |
| voices.json 改完 narration 还是 random | voices.json 没 voice_key 字段, 跑 `python3 tools/spk_apply.py ... --map '...'` 一次 |

## 6. 文件位置

- Cache: `~/.cache/chattts_speakers.json`
- Preview: `<example>/voice_previews/preview_*.wav + preview_meta.json`
- Voices: `<example>/voices.json` (script_writer 输出)
