"""lottie-web 文字层 — 输出 <div id="lottie"> + lottie-web 加载脚本
跟上一阶段 text-to-lottie 的 JSON 配套使用

为了避免 lottie-web 中文坑 (comma-separated fontFamily 不支持),
我们生成的 Lottie JSON 不含 text 字段, 文字由 HTML overlay 提供.
"""
import json
import argparse
from pathlib import Path


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def overlay_html(lottie_path: Path, character_name: str,
                 scene_label: str, scene_no: str,
                 duration_s: float = 2.0,
                 lottie_web_cdn: str = "https://cdn.jsdelivr.net/npm/lottie-web@5.12.2/build/player/lottie.min.js",
                 width: int = 1080, height: int = 400) -> str:
    """生成 <div class="text-overlay"> HTML, 跟 lottie JSON 配对."""
    return f"""<div class="lottie-stage" style="width:{width}px;height:{height}px;position:relative;">
  <div id="lottie_{scene_no}" style="position:absolute;inset:0;"></div>
  <div class="text-overlay" style="position:absolute;z-index:10;
                                  left:50%;top:38%;transform:translate(-50%,-50%);
                                  font-family:'Noto Sans SC','Microsoft YaHei',sans-serif;
                                  font-size:76px;color:#ffd700;font-weight:800;
                                  letter-spacing:6px;text-shadow:0 4px 20px rgba(255,215,0,0.5);
                                  opacity:0;animation:charIn {duration_s}s ease-out forwards;
                                  animation-delay:1.2s;">{character_name}</div>
  <div class="text-overlay" style="position:absolute;z-index:10;
                                  left:50%;top:70%;transform:translate(-50%,-50%);
                                  font-family:'Microsoft YaHei',sans-serif;
                                  font-size:36px;color:#ccc;letter-spacing:4px;
                                  opacity:0;animation:charIn {duration_s}s ease-out forwards;
                                  animation-delay:3.2s;">{scene_label}</div>
  <style>
    @keyframes charIn {{
      0% {{ opacity:0; transform:translate(-50%, calc(-50% + 30px)); }}
      25% {{ opacity:1; transform:translate(-50%, -50%); }}
      85% {{ opacity:1; }}
      100% {{ opacity:0; }}
    }}
  </style>
</div>
<script src="{lottie_web_cdn}"></script>
<script>
lottie.loadAnimation({{
  container: document.getElementById("lottie_{scene_no}"),
  renderer: "svg",
  loop: true,
  autoplay: true,
  path: "{lottie_path.name}"
}});
</script>"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--lottie", required=True, type=Path)
    p.add_argument("--name", required=True, help="角色名")
    p.add_argument("--label", default="", help="场景标签")
    p.add_argument("--scene", required=True, help="拍号 e.g. ep1_b2")
    p.add_argument("--duration", type=float, default=2.0)
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=400)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()

    # 检查 Lottie JSON 合法
    try:
        data = load_json(args.lottie)
        if data.get("v", "")[:3] not in ("5.7", "5.6", "5.5"):
            print(f"⚠️ Lottie 版本 {data.get('v')} 不一定支持", file=__import__('sys').stderr)
    except json.JSONDecodeError as e:
        print(f"❌ Lottie JSON 不合法: {e}", file=__import__('sys').stderr)
        return

    html = overlay_html(args.lottie, args.name, args.label, args.scene,
                        args.duration, width=args.width, height=args.height)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"✅ {args.out} ({len(html)} chars)")


if __name__ == "__main__":
    main()
