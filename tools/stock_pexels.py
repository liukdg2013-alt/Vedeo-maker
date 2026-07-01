"""stock_pexels — Pexels API 客户端 + cache + fallback.

3 层 cache:
  L1 内存: _STOCK_CACHE dict
  L2 文件: assets/cache/pexels/<sha256>.mp4 + .json
  L3 配置: scenes.yaml.asset_query

3 层 fallback (query_synonyms):
  原 query → _simplify → _extract_core

Usage:
    from stock_pexels import fetch
    mp4_path = fetch("luxury bedroom", cache_dir=Path("assets/cache/pexels"))
"""
import hashlib
import json
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path

# Lazy import 避免硬依赖 (测试可 mock)
def _get_api_key() -> str:
    """读 PEXELS_API_KEY. required."""
    from _secrets import get
    return get("PEXELS_API_KEY", required=True)


PEXELS_API_BASE = "https://api.pexels.com"
USER_AGENT = "short-video-pipeline/1.0"


def _pexels_search(query: str, per_page: int = 3) -> dict | None:
    """调 Pexels API search endpoint. 返 JSON dict 或 None.

    Raises:
        RuntimeError: API key 无效 (401) 或其他 HTTP 错误
    """
    key = _get_api_key()
    url = f"{PEXELS_API_BASE}/videos/search?{urllib.parse.urlencode({
        'query': query, 'per_page': per_page
    })}"
    req = urllib.request.Request(url, headers={
        "Authorization": key,
        "User-Agent": USER_AGENT,
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError(
                f"❌ Pexels API key 无效 (401). 去 https://www.pexels.com/api/ 重新拿 key"
            ) from e
        if e.code == 429:
            raise RuntimeError(
                f"⚠️ Pexels rate limit (429). 1 小时 200 次, 等 60s 后 retry"
            ) from e
        raise RuntimeError(f"❌ Pexels API HTTP {e.code}: {e.reason}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"❌ Pexels 网络错误: {e.reason}") from e
    except Exception as e:
        # 兜底: 处理 urlopen 抛出的非标准错误 (含测试用 generic Exception)
        msg = str(e)
        if "401" in msg:
            raise RuntimeError(
                f"❌ Pexels API key 无效 (401). 去 https://www.pexels.com/api/ 重新拿 key"
            ) from e
        raise RuntimeError(f"❌ Pexels API 调用失败: {msg}") from e


def _select_video_file(video: dict) -> dict | None:
    """从 video_files 选最合适的 mp4.

    优先级:
    1. ratio 接近 9:16 (portrait / square)
    2. 1920×1080 (横屏, 后续 crop 到竖屏)
    3. file size < 10MB (下载快)
    排除: file_type != video/mp4
    """
    candidates = [
        vf for vf in video.get("video_files", [])
        if vf.get("file_type") == "video/mp4"
    ]
    if not candidates:
        return None

    def score(vf: dict) -> tuple:
        """返 (priority_neg, size_neg). 越小越优先."""
        w, h = vf.get("width", 0), vf.get("height", 0)
        # ratio 越接近 9:16 (=0.5625) 越好
        if h > 0 and w > 0:
            ratio = w / h
            ratio_diff = abs(ratio - 0.5625)
        else:
            ratio_diff = 999
        # size 越小越好 (但 cap 在 10MB)
        size = vf.get("size", 0)
        # small file → negative (低分 = 优先); large file → positive (高分 = 落后)
        size_score = -size if size < 10_000_000 else size
        return (int(ratio_diff * 1000), size_score)

    return min(candidates, key=score)


def _hash_query(query: str) -> str:
    """query → sha256[:16] (16 字符够去重)."""
    return hashlib.sha256(query.encode("utf-8")).hexdigest()[:16]


# === cache + download + fetch 在后续 task 加 ===
