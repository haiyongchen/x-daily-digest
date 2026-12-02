"""Fixed digest columns. Order is part of the contract."""

COLUMNS: tuple[str, ...] = ("科技与AI", "国内外要闻", "当天高互动讨论")

SECTION_IDS: dict[str, str] = {
    "科技与AI": "tech",
    "国内外要闻": "news",
    "当天高互动讨论": "talk",
}

# Keys are casefolded. Exact column names are matched before this map.
TOPIC_ALIASES: dict[str, str] = {
    "科技与ai": "科技与AI",
    "科技": "科技与AI",
    "ai": "科技与AI",
    "tech": "科技与AI",
    "国内外要闻": "国内外要闻",
    "要闻": "国内外要闻",
    "news": "国内外要闻",
    "当天高互动讨论": "当天高互动讨论",
    "高互动讨论": "当天高互动讨论",
    "高互动": "当天高互动讨论",
    "讨论": "当天高互动讨论",
    "talk": "当天高互动讨论",
}


def canonicalize_topic(topic: str) -> str | None:
    """Map a topic label onto a column. Unknown labels return None."""
    text = topic.strip()
    if text in COLUMNS:
        return text
    return TOPIC_ALIASES.get(text.casefold())
