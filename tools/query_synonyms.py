"""query_synonyms — 同义词 3 层 fallback 规则.

Why 规则而非 WordNet/LLM:
- 零外部依赖, 沙箱可跑
- 短剧 query 套路化 ("luxury X" / "ancient Y"), 规则覆盖 80%
- 大哥可手动维护 schemas/query_synonyms.json 加特殊 case

3 层 fallback (在 stock_pexels.fetch_with_synonym_fallback 串联):
  1. 原 query
  2. _simplify(query)   删 STOP_WORDS 里的形容词
  3. _extract_core(query)  拆词取前 2 个核心词

Usage:
    from query_synonyms import _simplify, _extract_core, STOP_WORDS
"""

# 常用短剧形容词 (删掉以提高 Pexels 命中率)
STOP_WORDS = {
    # 风格类
    "haunted", "ancient", "luxury", "luxurious", "modern", "vintage",
    "old", "new", "beautiful", "ugly", "dark", "bright",
    "cinematic", "dramatic", "epic", "elegant", "ornate",
    # 时间类
    "morning", "evening", "night", "day", "dawn", "dusk",
    "sunset", "sunrise",
    # 动作修饰
    "slow motion", "slow-motion", "fast", "quick", "rapid",
    # 描述类 (Pexels 搜索常无果)
    "amazing", "stunning", "perfect", "professional",
}


def _simplify(query: str) -> str:
    """删 STOP_WORDS 里的形容词, 保留核心名词+动词.

    Args:
        query: 原始 Pexels query

    Returns:
        简化后 query. 如果删完为空, 返原 query.
    """
    # 先按空格分词 (包含 "slow motion" 这种多词 stop word)
    words = query.split()
    result = []
    i = 0
    while i < len(words):
        # 试 2-word stop word
        if i + 1 < len(words):
            two = f"{words[i]} {words[i+1]}"
            if two in STOP_WORDS:
                i += 2
                continue
        # 1-word stop word
        if words[i].lower() in STOP_WORDS:
            i += 1
            continue
        result.append(words[i])
        i += 1
    simplified = " ".join(result).strip()
    return simplified if simplified else query


def _extract_core(query: str) -> str:
    """取前 2 个核心词. Stop pair (e.g. "slow motion") 只丢第 2 词保第 1.

    e.g. "slow motion turn around" -> "slow turn"

    Args:
        query: 任意 query

    Returns:
        前 2 个核心词 (空格连接). 全是 stop word 时返 query.
    """
    words = query.split()
    core = []
    i = 0
    while i < len(words) and len(core) < 2:
        # 2-word stop pair: 只跳第 2 词, 保留第 1 词 (前导修饰)
        if i + 1 < len(words):
            two = f"{words[i]} {words[i+1]}"
            if two in STOP_WORDS:
                core.append(words[i])
                i += 2
                continue
        # 1-word stop
        if words[i].lower() in STOP_WORDS:
            i += 1
            continue
        core.append(words[i])
        i += 1
    return " ".join(core) if core else query
