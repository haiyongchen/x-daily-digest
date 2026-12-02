"""Filter, dedupe, and rank inbox items for one Shanghai calendar day.

Each input item is kept or given exactly one drop reason. Nothing is
invented to fill a short day: if fewer than ``min_items`` survive, the
digest contains only what survived.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace
from datetime import date, datetime
from urllib.parse import urlsplit

from xdigest.columns import COLUMNS, canonicalize_topic
from xdigest.config import Config
from xdigest.models import Item

HASHTAG_LIMIT = 6
URL_LIMIT = 3
NEAR_DUP_JACCARD = 0.86
NEAR_DUP_MIN_CHARS = 16

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"#")
_REPEAT_RE = re.compile(r"(.)\1{7,}", re.DOTALL)


def score(item: Item, config: Config) -> float:
    weights = config.weights
    engagement = (
        item.like_count * weights.like
        + item.repost_count * weights.repost
        + item.reply_count * weights.reply
        + item.quote_count * weights.quote
    )
    local = item.created_at.astimezone(config.tz)
    minutes = local.hour * 60 + local.minute
    recency = (minutes / (24 * 60)) * weights.recency
    return engagement + recency


def sort_key(item: Item, config: Config) -> tuple:
    return (-score(item, config), -item.created_at.timestamp(), item.id)


def prepare(
    items: list[Item] | tuple[Item, ...],
    config: Config,
    day: date,
) -> tuple[list[Item], Counter[str]]:
    """Return selected items in column order, plus drop counts.

    Drop keys: window, topic, spam, duplicate, cap.
    """
    reasons: Counter[str] = Counter()
    surviving: list[Item] = []
    for item in items:
        local_day = item.created_at.astimezone(config.tz).date()
        if local_day != day:
            reasons["window"] += 1
            continue
        topic = canonicalize_topic(item.topic)
        if topic is None:
            reasons["topic"] += 1
            continue
        if topic != item.topic:
            item = replace(item, topic=topic)
        if is_spam(item, config.spam_terms):
            reasons["spam"] += 1
            continue
        surviving.append(item)

    deduped, duplicate_count = dedupe(surviving, config)
    reasons["duplicate"] = duplicate_count
    selected, cap_count = select(deduped, config)
    reasons["cap"] = cap_count
    return selected, reasons


def is_spam(item: Item, terms: tuple[str, ...]) -> bool:
    folded = item.text.casefold()
    for term in terms:
        if term.casefold() in folded:
            return True
    if len(_HASHTAG_RE.findall(item.text)) >= HASHTAG_LIMIT:
        return True
    if len(_URL_RE.findall(item.text)) >= URL_LIMIT:
        return True
    if _REPEAT_RE.search(item.text):
        return True
    return False


def dedupe(items: list[Item], config: Config) -> tuple[list[Item], int]:
    """Keep the highest-scoring copy of the same post."""
    ordered = sorted(items, key=lambda item: sort_key(item, config))
    kept: list[Item] = []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    seen_text: set[str] = set()
    seen_grams: list[set[str]] = []
    dropped = 0
    for item in ordered:
        url = canonical_url(item.url)
        norm = normalize_text(item.text)
        grams = bigrams(norm) if len(norm) >= NEAR_DUP_MIN_CHARS else set()
        if item.id in seen_ids or (url and url in seen_urls) or (norm and norm in seen_text):
            dropped += 1
            continue
        if grams and any(jaccard(grams, prev) >= NEAR_DUP_JACCARD for prev in seen_grams):
            dropped += 1
            continue
        kept.append(item)
        seen_ids.add(item.id)
        if url:
            seen_urls.add(url)
        if norm:
            seen_text.add(norm)
        if grams:
            seen_grams.append(grams)
    return kept, dropped


def select(items: list[Item], config: Config) -> tuple[list[Item], int]:
    """Pick about min–max items, balanced across the fixed columns.

    Walk order:
    1. One item from each non-empty column, in column order.
    2. Fill each column up to its target, still in column order.
    3. If the total is still under ``min_items``, take the next-best
       leftovers regardless of column, without passing ``max_items``.
    """
    ranked: dict[str, list[Item]] = {name: [] for name in COLUMNS}
    for item in items:
        ranked[item.topic].append(item)
    for name in COLUMNS:
        ranked[name].sort(key=lambda item: sort_key(item, config))

    chosen: dict[str, list[Item]] = {name: [] for name in COLUMNS}
    index = {name: 0 for name in COLUMNS}

    def total() -> int:
        return sum(len(rows) for rows in chosen.values())

    def pull(name: str) -> Item | None:
        if total() >= config.max_items:
            return None
        cursor = index[name]
        rows = ranked[name]
        if cursor >= len(rows):
            return None
        item = rows[cursor]
        index[name] = cursor + 1
        chosen[name].append(item)
        return item

    for name in COLUMNS:
        pull(name)
    for name in COLUMNS:
        target = config.column_targets.get(name, 0)
        while len(chosen[name]) < target and pull(name) is not None:
            continue

    if total() < config.min_items:
        rest: list[Item] = []
        for name in COLUMNS:
            rest.extend(ranked[name][index[name] :])
        rest.sort(key=lambda item: sort_key(item, config))
        for item in rest:
            if total() >= config.min_items or total() >= config.max_items:
                break
            chosen[item.topic].append(item)

    ordered = [item for name in COLUMNS for item in chosen[name]]
    return ordered, len(items) - len(ordered)


def canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return url.strip().casefold()
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host == "twitter.com":
        host = "x.com"
    path = parts.path.rstrip("/")
    return f"{parts.scheme.lower()}://{host}{path}"


def normalize_text(text: str) -> str:
    without_urls = _URL_RE.sub("", text)
    chars = []
    for char in without_urls.casefold():
        if char.isalnum() or "\u4e00" <= char <= "\u9fff":
            chars.append(char)
    return "".join(chars)


def bigrams(text: str) -> set[str]:
    if len(text) < 2:
        return set()
    return {text[i : i + 2] for i in range(len(text) - 1)}


def jaccard(left: set[str], right: set[str]) -> float:
    if not left or not right:
        return 0.0
    union = left | right
    if not union:
        return 0.0
    return len(left & right) / len(union)


def digest_day(config: Config, now: datetime) -> date:
    if config.date is not None:
        return config.date
    return now.astimezone(config.tz).date()
