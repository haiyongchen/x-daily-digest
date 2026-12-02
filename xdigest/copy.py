"""Title and lead templates.

Rules only: no model calls, and no fact that is not already in the post.
A title or lead is a verbatim slice of the cleaned text, wrapped or
clipped. Cleaning drops URLs, leading hype labels, and emoji. It does
not paraphrase, translate, or add numbers, names, or causes.

Templates
---------
title:
    1. First sentence, after stripping a leading hype label.
    2. If that sentence has a colon and the left side is 4–22 characters,
       the title is the left side.
    3. Otherwise, if the clause before the first comma is 8–28 characters,
       the title is that clause.
    4. Otherwise the first sentence, clipped to 28 characters.
lead:
    「{excerpt}」
    excerpt is the remainder of the cleaned text after the title when
    that remainder is at least 8 characters; otherwise the cleaned text.
    It is clipped to 88 characters on a sentence boundary when possible.

Attribution, time, and engagement stay outside these templates.
"""

from __future__ import annotations

import re
import unicodedata

from xdigest.models import Item

TITLE_MAX = 28
LEAD_MAX = 88
LEAD_TEMPLATE = "「{excerpt}」"
MIN_COLON_SIDE = 4
MAX_COLON_SIDE = 22
MIN_COMMA_SIDE = 8
MIN_LEAD_REST = 8

# Leading labels the digest will not repeat. Words inside the sentence stay,
# because deleting them would change a claim that is actually in the post.
HYPE_PREFIX = re.compile(
    r"^(?:震惊|重磅|炸裂|刷屏|刚刚|独家|突发|紧急|据悉|据报道|绝绝子|yyds|破防|全网热议)"
    r"[！!\s：:，,。]*",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[。！？!?]")
_TRAILING_TITLE_PUNCT = "，,、；;：:。 \t"


def title_and_lead(item: Item) -> tuple[str, str]:
    cleaned = clean_text(item.text)
    if not cleaned:
        handle = item.username.lstrip("@")
        return f"@{handle}", LEAD_TEMPLATE.format(excerpt=item.text.strip())

    sentence = _first_sentence(cleaned)
    title = _title_from_sentence(sentence)
    if not title:
        title = _clip(sentence, TITLE_MAX)
    excerpt = _excerpt(cleaned, title)
    return title, LEAD_TEMPLATE.format(excerpt=excerpt)


def clean_text(text: str) -> str:
    without_urls = _URL_RE.sub("", text)
    kept = []
    for char in without_urls:
        if _is_emoji(char) or unicodedata.category(char) == "Cf":
            continue
        kept.append(char)
    collapsed = re.sub(r"[ \t]+\n", "\n", "".join(kept))
    collapsed = re.sub(r"[ \t]{2,}", " ", collapsed)
    collapsed = re.sub(r"\n{2,}", "\n", collapsed).strip()
    stripped = _strip_hype_prefix(collapsed)
    return stripped or collapsed


def excerpt_inside(lead: str) -> str:
    if lead.startswith("「") and lead.endswith("」") and len(lead) >= 2:
        return lead[1:-1]
    return lead


def _strip_hype_prefix(text: str) -> str:
    current = text.strip()
    for _ in range(3):
        updated = HYPE_PREFIX.sub("", current, count=1).strip()
        if not updated or updated == current:
            break
        current = updated
    return current


def _first_sentence(text: str) -> str:
    match = _SENTENCE_END.search(text)
    if match:
        return text[: match.end()].strip()
    line = text.split("\n", 1)[0].strip()
    return line or text.strip()


def _title_from_sentence(sentence: str) -> str:
    body = sentence.strip()
    if body.endswith("。"):
        body = body[:-1].strip()
    for sep in ("：", ":"):
        if sep not in body:
            continue
        left, right = body.split(sep, 1)
        left = _trim_title(left)
        right = right.strip()
        if MIN_COLON_SIDE <= len(left) <= MAX_COLON_SIDE and len(right) >= 4 and not left.isdigit():
            return left
    for sep in ("，", ","):
        if sep not in body:
            continue
        left, right = body.split(sep, 1)
        left = _trim_title(left)
        if MIN_COMMA_SIDE <= len(left) <= TITLE_MAX and right.strip():
            return left
    return _clip(_trim_title(body), TITLE_MAX)


def _excerpt(cleaned: str, title: str) -> str:
    rest = ""
    if cleaned.startswith(title):
        rest = cleaned[len(title) :].lstrip(" \t\n：:，,。！？!?")
    source = rest if len(rest) >= MIN_LEAD_REST else cleaned
    return _clip(source.strip(), LEAD_MAX)


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    window = text[:limit]
    for mark in ("。", "！", "？", "!", "?"):
        position = window.rfind(mark)
        if position >= max(8, limit // 2):
            return window[: position + 1]
    for mark in ("，", ",", "、", "；", ";"):
        position = window.rfind(mark)
        if position >= max(8, limit // 2):
            return window[:position].rstrip() + "…"
    return window.rstrip() + "…"


def _trim_title(text: str) -> str:
    return text.strip().strip(_TRAILING_TITLE_PUNCT).strip()


def _is_emoji(char: str) -> bool:
    code = ord(char)
    return (
        0x1F300 <= code <= 0x1FAFF
        or 0x2600 <= code <= 0x27BF
        or code in {0xFE0F, 0x200D}
    )
