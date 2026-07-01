#!/usr/bin/env python3
"""Hello World 渲染脚本

Stage 1 烟雾测试: 用 Playwright 截 5 张关键帧, 验证 GSAP 时间轴 OK.

如果 chromium 受限, fallback 到只产 HTML 让用户开浏览器看.
"""
import sys
import asyncio
from pathlib import Path

OUT = Path(__file__).parent / "frames"
OUT.mkdir(exist_ok=True)

# 时间戳 (ms) — 跟 index.html 动画时刻表对齐
TIMESTAMPS_MS = [0, 600, 1300, 2400, 3500, 4500]


async def main():
    try:
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            # 试 chromium-headless-shell, 缺 libnspr4 会失败
            try:
                browser = await p.chromium.launch(args=["--no-sandbox"])
                page = await browser.new_page(viewport={"width": 1080, "height": 1920})
                await page.goto(f"file://{Path(__file__).parent / 'index.html'}")
                # 等 5 秒, 期间抓帧
                for ms in TIMESTAMPS_MS:
                    await page.wait_for_timeout(ms - (TIMESTAMPS_MS[TIMESTAMPS_MS.index(ms) - 1] if ms > 0 else 0))
                    await page.screenshot(path=str(OUT / f"frame_{ms:04d}ms.png"))
                await browser.close()
                print(f"✅ 渲染成功, {len(TIMESTAMPS_MS)} 帧 at {OUT}")
                return 0
            except Exception as e:
                print(f"⚠️ Playwright chromium 启动失败: {e}")
                print(f"   兜底: 只产 HTML. 大哥用浏览器打开: {Path(__file__).parent / 'index.html'}")
                return 1
    except ImportError:
        print("⚠️ Playwright Python 没装, 跳过渲染")
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
