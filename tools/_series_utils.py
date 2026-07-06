"""series 工具模块 — F1 集中格式化函数.

保持 ep 命名约定 (ep{n:02d}) 单点定义, 避免 3 处文件漂移.
"""
from pathlib import Path

# ep dir 命名格式: ep01, ep02, ... (F1 spec §1.1: 8-12 集, 2 位 zero-pad 足够)
_EPISODE_DIR_FMT = "ep{n:02d}"


def episode_dir_name(n: int) -> str:
    """Return ep dir name for episode number n (e.g. ep01)."""
    return _EPISODE_DIR_FMT.format(n=n)


def episode_dir_path(series_root: Path, n: int) -> Path:
    """Return ep dir Path for episode number n under series_root."""
    return series_root / episode_dir_name(n)


def episode_label(n: int) -> str:
    """Return display label for episode n (e.g. ep01)."""
    return episode_dir_name(n)
