"""_secrets — 统一读 .env, 所有工具从这里拿 key.

不强制 python-dotenv 依赖, stdlib 就够:
- 优先 os.environ (大哥在 shell 里 export 也行)
- fallback 直接 parse .env 文件 (KEY=VALUE 格式, 注释行 # 开头忽略)

Usage:
    from _secrets import get
    key = get("PEXELS_API_KEY", required=True)
"""
import os
from pathlib import Path

# 项目根 .env (tools/_secrets.py → 父目录 = 项目根)
_ENV_FILE = Path(__file__).parent.parent / ".env"


def get(key: str, required: bool = False) -> str | None:
    """读环境变量. 优先 os.environ, fallback 到 .env 文件.

    Args:
        key: 环境变量名 (e.g. "PEXELS_API_KEY")
        required: True 时找不到 raise RuntimeError

    Returns:
        str value (可能空字符串) 或 None
    """
    val = os.environ.get(key)
    if val:
        return val

    if _ENV_FILE.exists():
        for line in _ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            if k.strip() == key:
                return v.strip().strip('"').strip("'")

    if required:
        raise RuntimeError(
            f"❌ {key} 未设置. 在 .env 加 {key}=xxx 或 export {key}=xxx"
        )
    return None
