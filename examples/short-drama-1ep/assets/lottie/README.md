# 文字 Lottie 模板

Stage 2 demo 用 2 个文字层 Lottie (跟上一阶段 diffusionstudio/lottie 同源 JSON 规范):

1. `linwanwan.json` — 角色名 "林晚晚" (复用 text-to-lottie-demo)
2. `paywall.json` — 付费提示金色脉冲

## 来源

用户机跑 `npx degit diffusionstudio/lottie` → 拿样本生成, 或手写 (参考上一阶段 V8 JSON 模板)

## 沙箱内 demo 用的 fallback

沙箱没真 Lottie JSON 时, HTML previewer 用纯 GSAP 模拟相同视觉.
