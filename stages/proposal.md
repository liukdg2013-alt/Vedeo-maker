# Stage: proposal — 概念卡 + 工具路径 + 成本估算

## 干什么

读 `research-brief.md`, 输出 1 份"动笔前最后 1 张表"给大哥审。

**WHY**: OpenMontage 的设计哲学 — 在动笔前先把 cost / tool path / 节奏讲清楚, 避免半成品才发现跑不动。这个 stage 强制 human approval, 防止 agent 一个人蒙头跑。

## 输入

- `research-brief.md` (research stage 产物)

## 输出格式: `proposal.md`

```markdown
# [剧名] Concept Card

## 1. 一句话定位

[1 句话, 不超过 30 字]

## 2. 风格基准 (3 个参考视频名 + 我们怎么借鉴)

- [基准 1] ... 我们抄: [xxx] 不抄: [yyy]
- [基准 2] ...
- [基准 3] ...

## 3. 节奏表 (60s 内 N 拍)

| Beat  | 时间 | 镜头 | 旁白   | 文字   |
| ----- | ---- | ---- | ------ | ------ |
| 1 钩  | 0-3  | 特写 | [一句] | [剧名] |
| 2 ... |

## 4. 工具路径 + 风险

- 素材: [Pexels stock + FLUX 生角色设定图]
- 配音: Piper TTS zh_CN 离线
- 文字: Lottie 模板 (不依赖 lottie-web 中文坑)
- 渲染: HyperFrames HTML+GSAP → local FFmpeg → final.mp4

## 5. 成本估算

- Piper TTS: $0 (本地)
- Pexels: $0 (免费 stock, 需 API key 申请)
- Lottie 模板: $0
- FLUX (如需): $0.15/角色 (fal.ai)
- **总: $0 - $0.50**

## 6. 风险点

- [列出 3 个, 怎么 fallback]
```

## 通过条件

- 大哥明确 approve (写"approved by 大哥 @ 2026-xx-xx")

## 后续

- approve 后才能进 script stage
