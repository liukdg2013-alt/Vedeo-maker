# Voice Cloning / 音色蒸馏 — Design Spec

**Date**: 2026-07-01
**Status**: Draft (post-brainstorm, pending user review)
**Project**: short-video-pipeline (`~/workspace/lab/short-video-pipeline/`)
**Author**: Claude (brainstorming session with 大哥)

---

## 1. Background

短剧项目需要稳定的配音音色。 当前 `tools/narration_gen.py` 用 ChatTTS 0.2.5 的 `sample_random_speaker()` 生成随机音色 — 跨 process 复用靠 L2 cache (`~/.cache/chattts_speakers.json`) + 内置 4 个 seed (`female-01/02`, `male-01`, `child-01`)。 但这只能选"库里随机"音色, 不能用大哥指定的声音 (自己录的 / 演员的 / 客户要求的)。

ChatTTS 0.2.5 原生支持 `sample_audio_speaker(wav: np.ndarray) -> str`, 可从一段参考 wav 蒸馏音色。 现有代码已预埋 `smp` 类型派发 (narration_gen.py:38-40, 191-197), 缺的是 CLI 入口 + wav→smp 转换函数 + manifest 库。

## 2. Goals

- **G1**: 给一段 wav, 蒸馏出音色, 加入 voice 库 (命名)
- **G2**: 跨 process / 跨集复用同一音色 (sha256 内容稳定)
- **G3**: 现有 `--voice female-02` 用法不变 (向后兼容)
- **G4**: 多角色支持 (narrator / hero / villain 等独立命名)
- **G5**: 命令行短 (≤55 字符, 防 wrap 拆)

## 3. Non-Goals

- NG1: 不做实时录音 / 麦克风捕获 (WAV 文件由用户准备)
- NG2: 不做音色微调 (pitch / speed / emotion 滑块)
- NG3: 不做 voice library 跨项目同步 (每项目独立 `voices/manifest.json`)
- NG4: 不做 Web UI (CLI-only)
- NG5: 不做蒸馏质量自动评测 (靠人工听感)

## 4. Architecture

### 4.1 目录布局

```
short-video-pipeline/
├── voices/                                # 新增, project-scoped
│   ├── manifest.json                      # voice 库清单
│   ├── narrator.wav                       # 大哥录的 narrator 参考音 (≥5s)
│   ├── hero.wav                           # 男主角 (按需添加)
│   └── villain.wav                        # 反派 (按需添加)
├── tools/
│   └── narration_gen.py                   # 加 CLI + 蒸馏逻辑
└── tests/
    └── test_voice_distill.py              # L1 + L2 测试 (新增)
```

**`voices/` 放项目根的原因**: voices 是 per-project 资源 (不同剧集可能不同角色), 不放 `tools/` (无状态工具代码), 不放 `assets/` (渲染素材, voices 是输入)。

### 4.2 Manifest 格式 (`voices/manifest.json`)

```json
{
  "schema_version": 1,
  "default": "narrator",
  "voices": {
    "narrator": {
      "wav": "narrator.wav",
      "sha256": "abc123def4567890",
      "distilled_at": "2026-07-01T14:23:11Z"
    },
    "hero": {
      "wav": "hero.wav",
      "sha256": "def4567890abc123",
      "distilled_at": "2026-07-01T14:25:32Z"
    }
  }
}
```

- `sha256`: 16 字符 (足够去重, 比 64 字符短)
- `distilled_at`: ISO 8601 UTC, 方便看 voice 时效

### 4.3 三层缓存架构

```
L1 内存:    _SPK_CACHE dict             (process 内, 单次 run)
L2 文件:    ~/.cache/chattts_speakers.json (跨 process, 全局)
L3 manifest: voices/manifest.json       (跨项目, voice 库, 带名字)
```

**查询顺序** (用 `--voice narrator`):

```
1. 算 narrator.wav 的 sha256 (实时, 微秒级)
2. 查 L3 manifest.voices.narrator → 命中 → 拿 sha256
3. 校验: 重算 wav sha256 vs manifest sha256
   ├─ 匹配 → 用 manifest sha256 作 cache key
   └─ 不匹配 → warn + 重新蒸馏 + 更新 manifest
4. 查 L1 (_SPK_CACHE["ref:<sha256>"])
   └─ miss → 查 L2 (~/.cache/chattts_speakers.json["ref:<sha256>"])
   └─ miss → 调 chat.sample_audio_speaker() 蒸馏 → 写 L1/L2/L3
```

**Cache key 策略**:

- 现有 L2 cache 用裸字符串 (`female-02`)。 加 ref 路径后用 `ref:<sha256>` 前缀, 避免跟 seed 同名冲突 (虽然概率极低, 防御性)。
- L1 dict 用同样的 `ref:<sha256>` key。
- **向后兼容**: 老 cache entries (裸 seed 名) 仍然有效, 不会被 `ref:` 前缀影响。 两套 key 命名空间独立。

### 4.4 双身份 voice_or_seed 判定

`--voice` 接受两种身份:

- `female-02` / `male-01` / `child-01`: 在 `CHATTS_SEEDS` 里 → 走 `emb` 路径 (random sample)
- `narrator` / `hero` / `villain`: 在 `manifest.voices` 里 → 走 `smp` 路径 (audio-cloned)
- 都不在 → 报错

判定逻辑:

```python
def resolve_voice(voice_or_seed: str | None,
                  voices_dir: Path) -> str:
    """返 'ref:<sha256>' 或原 seed_name"""
    if voice_or_seed is None:
        m = load_manifest(voices_dir)
        if not m["voices"]:
            raise VoiceError("manifest 空, 先 --add-voice")
        voice_or_seed = m["default"]
    if voice_or_seed in CHATTS_SEEDS:
        return voice_or_seed
    m = load_manifest(voices_dir)
    if voice_or_seed in m["voices"]:
        sha = m["voices"][voice_or_seed]["sha256"]
        return f"ref:{sha}"
    raise VoiceError(f"voice {voice_or_seed!r} 不在 CHATTS_SEEDS 或 manifest")
```

## 5. CLI 接口

### 5.1 命令矩阵

| 命令                   | 作用                     |
| ---------------------- | ------------------------ |
| `--add-voice NAME WAV` | 蒸馏 wav 加入 manifest   |
| `--list-voices`        | 列出 manifest 所有 voice |
| `--voice NAME`         | 选 manifest voice 合成   |
| (不传 `--voice`)       | 用 manifest `default`    |

### 5.2 详细命令

**1. 添加 voice (一次性 setup)**

```bash
python tools/narration_gen.py --add-voice narrator voices/narrator.wav
```

内部动作:

1. 验证 WAV 存在 + 合法 (`wave.open` 可读)
2. 算 sha256
3. 查 L2 cache → 命中则跳过蒸馏
4. `chat.sample_audio_speaker(wav_np)` → smp_str
5. 写 L2 + L3 manifest
6. 打印 `✅ narrator 已添加 (sha256: abc123..., 2610B)`

**2. 列出 voice**

```bash
python tools/narration_gen.py --list-voices
```

输出:

```
📋 voices/manifest.json (2 voices, default: narrator)
  narrator  → voices/narrator.wav  [sha256: abc123, distilled: 2026-07-01T14:23]
  hero      → voices/hero.wav      [sha256: def456, distilled: 2026-07-01T14:25]
```

**3. 用 voice 合成**

```bash
# 单条
python tools/narration_gen.py --voice narrator --text "你好" --out b1.wav

# batch (从 script.md, 沿用现有 auto-mode)
python tools/narration_gen.py --voice narrator --from-script script.md --out renders/
```

不传 `--voice` → 查 `manifest.default` → 用 narrator。

### 5.3 向后兼容

| 旧用法                                               | 新行为                       |
| ---------------------------------------------------- | ---------------------------- |
| `--voice female-02`                                  | 走 emb 路径, 不变            |
| `--voice zh_CN-huayan-medium` (piper)                | 走 piper 路径, 不变          |
| `--engine auto --from-script script.md` (不传 voice) | auto 模式, 用 female-02 默认 |
| `--from-script script.md --out renders/` (auto-mode) | auto 模式不变                |

## 6. Data Flow

### 6.1 蒸馏流程 (`--add-voice`)

```
用户: --add-voice narrator voices/narrator.wav
       ↓
[1] _load_wav_as_np(wav)  → numpy float32 array
       ↓ (wave.open + readframes + normalize)
[2] sha256 = _compute_wav_sha256(wav)
       ↓
[3] ref_key = f"ref:{sha256}"
       ↓
[4] 查 L1/L2 cache[ref_key]
       ├─ 命中 → 跳过 [5]
       └─ miss ↓
[5] chat.sample_audio_speaker(wav_np) → smp_str
       ↓ (~3-5s 首次)
[6] 写 L1 dict + L2 JSON
       ↓
[7] 写 L3 manifest (atomic: tmp → rename)
       ↓
[8] print("✅ narrator 已添加 (sha256: abc123, 2610B)")
```

### 6.2 合成流程 (`--voice narrator --text "..." --out b1.wav`)

```
用户: --voice narrator --text "你好" --out b1.wav
       ↓
[1] resolved = resolve_voice("narrator")
       ↓
[2] if resolved.startswith("ref:"): 走 smp 路径
       ↓
[3] sha256 = resolved[4:]
       ↓
[4] manifest_entry = load_manifest()["voices"]["narrator"]
       ↓
[5] wav_path = voices_dir / manifest_entry["wav"]
       ↓
[6] actual_sha = _compute_wav_sha256(wav_path)
       ├─ 匹配 → 用 cached smp
       └─ 不匹配 → warn + 重新蒸馏
       ↓
[7] smp_entry = _get_or_create_ref_spk(wav_path, chat)
       ↓
[8] 现有 chatts_make() 调用 (line 191-197 已有 smp 派发逻辑)
       ↓
[9] InferCodeParams.spk_smp = smp_entry["value"]
       ↓
[10] chat.infer(texts=[text], params_infer_code=...) → wavs[0]
       ↓
[11] _write_wav_24k_mono(out_wav, audio) → ✅
```

### 6.3 新增函数签名

```python
# --- hash & load ---
def _compute_wav_sha256(wav_path: Path) -> str:
    """sha256[:16], 16 字符够去重"""

def _load_wav_as_np(wav_path: Path) -> np.ndarray:
    """wave.open 读 → float32 (chat.sample_audio_speaker 要 np.ndarray)"""

# --- manifest ---
def load_manifest(voices_dir: Path) -> dict:
    """读 voices/manifest.json, 不存在返空 schema"""

def save_manifest(voices_dir: Path, m: dict) -> None:
    """原子写 (tmp → rename)"""

# --- cache ---
def _ref_spk_cache_key(sha256: str) -> str:
    """返 'ref:<sha256>'"""

def _get_or_create_ref_spk(wav_path: Path, chat) -> dict:
    """sha256 → L1/L2 → chat.sample_audio_speaker() 兜底"""

# --- resolve ---
def resolve_voice(voice_or_seed: str | None,
                  voices_dir: Path) -> str:
    """None/seed_name/voice_name → 标准化 (ref:<sha> 或 seed)"""

# --- entry ---
def add_voice(name: str, wav_path: Path, voices_dir: Path) -> bool:
    """--add-voice 入口: 蒸馏 + 写 L3"""

def list_voices(voices_dir: Path) -> None:
    """--list-voices 入口: 打印表格"""
```

## 7. Error Handling

| 场景                                      | 行为                                            | Exit |
| ----------------------------------------- | ----------------------------------------------- | ---- |
| `--add-voice narrator` 不带 WAV           | argparse error                                  | 2    |
| `--add-voice narrator /no/such.wav`       | ❌ "WAV 不存在"                                 | 1    |
| WAV 不是合法 wave 格式                    | ❌ "wave.open 失败"                             | 1    |
| WAV < 3s                                  | ⚠️ warn + 仍继续                                | 0    |
| WAV > 5min                                | ⚠️ warn (ChatTTS 内部自动截断/采样, 不影响)     | 0    |
| manifest 已存在, 同名 voice               | ❌ "已存在, --force-voice 覆盖"                 | 1    |
| `--voice foo`, manifest 没 foo            | ❌ "voice 'foo' 不在, 用 --add-voice foo <wav>" | 1    |
| 不传 `--voice`, manifest 不存在           | ❌ "manifest 不存在, 先 --add-voice"            | 1    |
| ChatTTS 未装                              | ❌ "ChatTTS 未装, pip install ChatTTS"          | 1    |
| `sample_audio_speaker()` 返 None / 抛异常 | ❌ "蒸馏失败: {err}, 检查 WAV 是否含清晰人声"   | 1    |
| sha256 mismatch (WAV 被改过)              | ⚠️ warn + 自动重蒸馏 + 更新 manifest            | 0    |
| L2 cache JSON 损坏                        | ⚠️ warn + 忽略 L2, 直接蒸馏 + 重写              | 0    |
| L3 manifest JSON 损坏                     | ❌ "manifest.json 损坏" + 备份 + 拒绝写入       | 1    |

错误消息格式: `❌ {动作} 失败: {原因}\n💡 {建议}`

## 8. Testing Strategy

### L1 单元测试 (沙箱可跑)

- `test_compute_sha256`: 同文件同 hash, 不同内容不同 hash
- `test_load_wav_as_np`: 合法 wav → np.ndarray float32, 损坏 wav → raise
- `test_resolve_voice`: None → default, "female-02" → 原样, "narrator" → "ref:<sha>", "ghost" → raise
- `test_manifest_atomic_write`: 写一半崩了 → 旧文件不污染
- `test_load_manifest_missing`: 不存在 → 返空 schema, 不抛

### L2 集成测试 (沙箱可跑, mock ChatTTS)

- `test_add_voice_writes_l2_and_l3`: mock `sample_audio_speaker` → 固定 smp, 跑完断言 L2/L3 内容
- `test_voice_caches_across_runs`: 第 1 次调 chat 1 次, 第 2 次调 0 次 (L2 hit)
- `test_force_voice_overwrites`: 同名再 add → L2/L3 都更新
- `test_sha_mismatch_re_distills`: manifest sha256 跟实际不符 → 重新蒸馏

### L3 端到端 (用户机, 真 ChatTTS)

```bash
python tools/narration_gen.py --add-voice narrator voices/test.wav
# 期望: ~5s 后 ✅, manifest 有 narrator

python tools/narration_gen.py --voice narrator --text "你好世界" --out /tmp/test.wav
# 期望: ~3s 后 /tmp/test.wav 240-500KB, 听感 = 录的那段声音

python tools/narration_gen.py --list-voices
# 期望: 列出 narrator + sha256
```

### L4 回归 (用户机)

```bash
# 现有 --voice female-02 仍然能跑
python tools/narration_gen.py --voice female-02 --text "hi" --out /tmp/x.wav

# 现有 batch 仍然能跑
python tools/narration_gen.py --from-script script.md --out renders/
```

### 沙箱承诺

- L1 + L2 全绿才交付
- L3 给完整 runbook, Bash tool 直接调 (跟 06-30 ChatTTS 跑通同模式)
- L4 不回归 (用现有 cache 跑通)

## 9. Risks & Mitigations

| 风险                                              | 缓解                                                                   |
| ------------------------------------------------- | ---------------------------------------------------------------------- |
| `sample_audio_speaker()` 实际签名跟我们想的不一样 | 实施时先写 5 行 probing 代码验证 API, 不假设                           |
| 蒸馏质量差 (听感不像)                             | 文档说明 WAV 录制要点 (单一人声/无 BGM/≥5s/24kHz mono)                 |
| L2 cache 撞 key                                   | 双层防御: `ref:<sha>` 前缀 + manifest name 独立命名空间                |
| `voices/*.wav` 被 git 误提交 (大文件)             | 加 `.gitignore`: `voices/*.wav` 不入库, `voices/manifest.json` 入库    |
| ChatTTS 蒸馏慢 (3-10s) 让 batch 卡死              | 蒸馏只在 `--add-voice` 发生, 合成走 L1/L2 cache (毫秒级), 不影响 batch |
| WAV 改了但 manifest 没改 (sha mismatch)           | 自动检测 + 重蒸馏 + 透明修复 (见 §7)                                   |

## 10. Out of Scope (Future Work)

- F1: 蒸馏质量自动评测 (MOS 评分 / 说话人相似度)
- F2: 音色微调 (pitch / speed / emotion 滑块)
- F3: 实时麦克风录音 (`--record-voice`)
- F4: Web UI (Gradio / Streamlit)
- F5: voice library 跨项目同步 (`voices-registry` 中央仓库)

## 11. Open Questions

无。 所有设计决策已在 brainstorming 阶段拍板:

- ✅ Use case: 两者都要 (固定 narrator + 多角色 override)
- ✅ Cache key: sha256 内容指纹
- ✅ CLI 形状: B (manifest 库, 无 escape hatch)
- ✅ Architecture: 三层缓存 (L1 内存 / L2 文件 / L3 manifest)
- ✅ 向后兼容: 现有 `--voice female-02` / `--engine auto` 不变

## 12. References

- ChatTTS 0.2.5 source: `ChatTTS/core.py` (`sample_random_speaker`, `sample_audio_speaker`)
- Existing code: `tools/narration_gen.py:38-40` (smp 类型 schema), `:191-197` (smp 派发)
- 2026-07-01 log: 音色修复 (L2 cache 锁定 female-02)
- 2026-06-30 log: narration_gen 双引擎 + ChatTTS API 验证
