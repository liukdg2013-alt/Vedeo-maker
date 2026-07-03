"""spk_cache — ChatTTS speaker cache CRUD utility.

跟 narration_gen._SPK_CACHE_FILE 复用同一文件 (~/.cache/chattts_speakers.json),
提供原子写入 + schema 校验。

Cache schema:
    {
      "<key>": {"type": "emb"|"smp", "value": "<base64-str>"},
      ...
    }

type 含义:
    - emb: sample_random_speaker() 输出 (f16, 无 header) → 走 spk_emb
    - smp: sample_audio_speaker() 输出 (u16 + shape header) → 走 spk_smp
"""
import json
import os
import tempfile
from pathlib import Path

SPK_CACHE_FILE: Path = Path.home() / ".cache" / "chattts_speakers.json"

_VALID_TYPES = ("emb", "smp")


def read_cache() -> dict:
    """读全 cache; 不存在/损坏 → {}."""
    if not SPK_CACHE_FILE.exists():
        return {}
    try:
        return json.loads(SPK_CACHE_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def read_entry(key: str) -> dict | None:
    """读单条; 不存在或 schema 不对 → None."""
    data = read_cache()
    entry = data.get(key)
    if not isinstance(entry, dict):
        return None
    if entry.get("type") not in _VALID_TYPES:
        return None
    if not isinstance(entry.get("value"), str):
        return None
    return entry


def write_entry(key: str, type_: str, value: str) -> None:
    """原子写 1 条; type_ 必须是 emb/smp."""
    if type_ not in _VALID_TYPES:
        raise ValueError(f"type_ 必须是 {_VALID_TYPES}, 收到 {type_!r}")
    data = read_cache()
    data[key] = {"type": type_, "value": value}
    SPK_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    # atomic write: tmp + rename
    fd, tmp_path = tempfile.mkstemp(
        dir=SPK_CACHE_FILE.parent, prefix=".spk_cache_", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.chmod(tmp_path, 0o600)
        Path(tmp_path).replace(SPK_CACHE_FILE)
    except Exception:
        Path(tmp_path).unlink(missing_ok=True)
        raise


def list_keys() -> list[str]:
    """列所有 cache key."""
    return list(read_cache().keys())


def remove_entry(key: str) -> bool:
    """删 1 条; 存在返 True."""
    data = read_cache()
    if key not in data:
        return False
    del data[key]
    SPK_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    SPK_CACHE_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.chmod(SPK_CACHE_FILE, 0o600)
    return True


def clear_all(confirm: bool = False) -> bool:
    """清空; confirm=False 拒执行返 False."""
    if not confirm:
        return False
    SPK_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    SPK_CACHE_FILE.write_text("{}", encoding="utf-8")
    os.chmod(SPK_CACHE_FILE, 0o600)
    return True
