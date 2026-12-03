"""Filter, merge, and rank skill posts for one Shanghai week.

Each input post is kept or given one drop reason. Posts that share a
skill are merged before scoring. Nothing is invented when fewer than
``max_items`` qualify.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from urllib.parse import urlsplit

from xdigest.config import WINDOW_DAYS, Config
from xdigest.copy import blurb_for, skill_name_from_text, usable_name
from xdigest.links import (
    canonical_post_url,
    canonical_share_key,
    choose_share_url,
    extract_share_urls,
    is_share_url,
    share_kind_from_url,
)
from xdigest.models import Item, RankedSkill

HASHTAG_LIMIT = 6
URL_LIMIT = 3

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_HASHTAG_RE = re.compile(r"#")
_REPEAT_RE = re.compile(r"(.)\1{7,}", re.DOTALL)


@dataclass(frozen=True)
class Window:
    """Inclusive Shanghai interval used for one run.

    ``explicit`` is true only when both boundary dates came from inbox
    or config fields. A window inferred from ``date`` or the clock is
    still used for filtering, and is not shown as a dated subtitle.
    """

    start: datetime
    end: datetime
    start_date: date
    end_date: date
    explicit: bool


class WindowError(ValueError):
    """The declared start and end are not seven Shanghai calendar days."""


def resolve_window(
    config: Config,
    *,
    inbox_start: date | None,
    inbox_end: date | None,
    now: datetime,
    ignore_explicit: bool = False,
) -> Window:
    """Return the seven-day window for this run.

    An inbox pair wins over a config pair. A single side is ignored, so
    the page never prints a start or end that was not in a real pair.
    ``ignore_explicit`` is set when ``--date`` supplies only an end day.
    """
    tz = config.tz
    inbox_pair = inbox_start is not None and inbox_end is not None
    config_pair = config.window_start is not None and config.window_end is not None
    if not ignore_explicit and inbox_pair:
        start_date, end_date = inbox_start, inbox_end
        explicit = True
        _require_week(start_date, end_date)
    elif not ignore_explicit and config_pair:
        # A half-written inbox pair is not a window, so a complete config pair still counts.
        start_date, end_date = config.window_start, config.window_end
        explicit = True
        _require_week(start_date, end_date)
    else:
        end_date = config.date or now.astimezone(tz).date()
        start_date = end_date - timedelta(days=WINDOW_DAYS - 1)
        explicit = False
    start = datetime.combine(start_date, time.min, tzinfo=tz)
    end = datetime.combine(end_date, time.max, tzinfo=tz)
    return Window(
        start=start,
        end=end,
        start_date=start_date,
        end_date=end_date,
        explicit=explicit,
    )


def engagement(item: Item, config: Config) -> float:
    """likes + 2*reposts + 1.5*replies + 2*quotes, plus bookmarks when set."""
    weights = config.weights
    total = (
        item.like_count * weights.like
        + item.repost_count * weights.repost
        + item.reply_count * weights.reply
        + item.quote_count * weights.quote
    )
    if item.bookmark_count is not None:
        total += item.bookmark_count * weights.bookmark
    return total


def recency_bonus(when: datetime, window: Window, config: Config) -> float:
    """At most ``weights.recency`` points, from where the newest post sits.

    Used only to order skills whose engagement scores are equal. It is not
    added to the score on the page, so it cannot move a skill past one
    with higher engagement.
    """
    weight = config.weights.recency
    if weight <= 0:
        return 0.0
    span = (window.end - window.start).total_seconds()
    if span <= 0:
        return 0.0
    position = (when.astimezone(config.tz) - window.start).total_seconds() / span
    position = min(1.0, max(0.0, position))
    return position * weight


def prepare(
    items: list[Item] | tuple[Item, ...],
    config: Config,
    window: Window,
) -> tuple[list[RankedSkill], Counter[str]]:
    """Return ranked skills and drop counts.

    Drop keys: window, scope, spam, duplicate, unnamed, cap.
    """
    reasons: Counter[str] = Counter()
    surviving: list[Item] = []
    for item in items:
        local = item.created_at.astimezone(config.tz)
        if local < window.start or local > window.end:
            reasons["window"] += 1
            continue
        if not in_scope(item):
            reasons["scope"] += 1
            continue
        if is_spam(item, config.spam_terms):
            reasons["spam"] += 1
            continue
        surviving.append(item)

    deduped, duplicate_count = _dedupe_posts(surviving, config)
    reasons["duplicate"] = duplicate_count
    merged, unnamed = _merge(deduped, config)
    reasons["unnamed"] = unnamed
    merged.sort(key=lambda skill: _skill_sort_key(skill, window, config))
    selected = merged[: config.max_items]
    reasons["cap"] = len(merged) - len(selected)
    return selected, reasons


def in_scope(item: Item) -> bool:
    """True when the post shares a skill or an addable template."""
    if usable_name(item.skill_name):
        return True
    if item.skill_url and is_share_url(item.skill_url):
        return True
    if extract_share_urls(item.text):
        return True
    name, _kind = skill_name_from_text(item.text)
    return bool(name)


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


def _dedupe_posts(items: list[Item], config: Config) -> tuple[list[Item], int]:
    """Keep one copy of the same post so a repost is not scored twice."""
    ordered = sorted(items, key=lambda item: _post_key(item, config), reverse=True)
    kept: list[Item] = []
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    dropped = 0
    for item in ordered:
        url = canonical_post_url(item.url) if item.url.strip() else ""
        if item.id in seen_ids or (url and url in seen_urls):
            dropped += 1
            continue
        kept.append(item)
        seen_ids.add(item.id)
        if url:
            seen_urls.add(url)
    return kept, dropped


@dataclass
class _Mention:
    item: Item
    name: str
    name_explicit: bool
    share_url: str
    share_key: str
    kind: str


def _mention(item: Item) -> _Mention:
    urls: list[str] = []
    if item.skill_url.strip():
        urls.append(item.skill_url)
    urls.extend(extract_share_urls(item.text))
    share_url = choose_share_url(urls)
    explicit_name = usable_name(item.skill_name)
    extracted, extracted_kind = skill_name_from_text(item.text)
    name = explicit_name or extracted
    if item.skill_kind in {"skill", "template"}:
        kind = item.skill_kind
    elif share_url:
        kind = share_kind_from_url(share_url)
    else:
        kind = extracted_kind
    return _Mention(
        item=item,
        name=name,
        name_explicit=bool(explicit_name),
        share_url=share_url,
        share_key=canonical_share_key(share_url) if share_url else "",
        kind=kind,
    )


def _merge(items: list[Item], config: Config) -> tuple[list[RankedSkill], int]:
    mentions = [_mention(item) for item in items]
    parent = list(range(len(mentions)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    by_share: dict[str, list[int]] = defaultdict(list)
    by_name: dict[str, list[int]] = defaultdict(list)
    for index, mention in enumerate(mentions):
        if mention.share_key:
            by_share[mention.share_key].append(index)
        if mention.name:
            by_name[_name_key(mention.name)].append(index)
    for indexes in list(by_share.values()) + list(by_name.values()):
        head = indexes[0]
        for other in indexes[1:]:
            union(head, other)

    groups: dict[int, list[_Mention]] = defaultdict(list)
    for index, mention in enumerate(mentions):
        groups[find(index)].append(mention)

    ranked: list[RankedSkill] = []
    unnamed = 0
    for group in groups.values():
        skill = _build(group, config)
        if skill is None:
            unnamed += len(group)
        else:
            ranked.append(skill)
    return ranked, unnamed


def _build(group: list[_Mention], config: Config) -> RankedSkill | None:
    named = [mention for mention in group if mention.name]
    if not named:
        return None
    explicit = [mention for mention in named if mention.name_explicit] or named
    name = max(explicit, key=lambda mention: _post_key(mention.item, config)).name

    likes = sum(mention.item.like_count for mention in group)
    reposts = sum(mention.item.repost_count for mention in group)
    replies = sum(mention.item.reply_count for mention in group)
    quotes = sum(mention.item.quote_count for mention in group)
    bookmark_values = [
        mention.item.bookmark_count for mention in group if mention.item.bookmark_count is not None
    ]
    bookmarks = sum(bookmark_values) if bookmark_values else None

    newest = max(group, key=lambda mention: (mention.item.created_at, mention.item.id)).item
    # The displayed score is the engagement formula. Recency is only a tie-break.
    score = _weighted(likes, reposts, replies, quotes, bookmarks, config)

    ordered = sorted(group, key=lambda mention: _post_key(mention.item, config), reverse=True)
    representative = ordered[0].item
    blurb = ""
    for mention in ordered:
        blurb = blurb_for(mention.item.text, name)
        if blurb:
            break

    share_url = _group_share_url(group, config)
    kind = _group_kind(group, share_url, config)
    return RankedSkill(
        name=name,
        blurb=blurb,
        author=representative.author.strip(),
        username=representative.username.strip(),
        score=score,
        like_count=likes,
        repost_count=reposts,
        reply_count=replies,
        quote_count=quotes,
        bookmark_count=bookmarks,
        post_url=representative.url,
        share_url=share_url,
        share_label=_share_label(share_url, kind),
        example=any(mention.item.example for mention in group),
        created_at=newest.created_at,
    )


def _group_share_url(group: list[_Mention], config: Config) -> str:
    holders = [mention for mention in group if mention.share_url]
    if not holders:
        return ""
    return min(holders, key=lambda mention: _share_rank(mention, config)).share_url


def _share_rank(mention: _Mention, config: Config) -> tuple:
    parts = urlsplit(mention.share_url)
    scheme = parts.scheme.lower()
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    if host == "x.ai" and scheme == "https":
        official = 0
    elif host == "x.ai":
        official = 1
    else:
        official = 2
    scheme_rank = 0 if scheme == "https" else 1 if scheme == "http" else 2
    return (
        -engagement(mention.item, config),
        official,
        scheme_rank,
        -mention.item.created_at.timestamp(),
        mention.share_url,
    )


def _group_kind(group: list[_Mention], share_url: str, config: Config) -> str:
    if share_url:
        key = canonical_share_key(share_url)
        owners = [mention for mention in group if mention.share_key == key]
    else:
        owners = list(group)
    explicit = [mention for mention in owners if mention.item.skill_kind in {"skill", "template"}]
    if explicit:
        return max(explicit, key=lambda mention: _post_key(mention.item, config)).item.skill_kind
    if share_url and share_kind_from_url(share_url) == "template":
        return "template"
    if share_url:
        return "skill"
    kinds = {mention.kind for mention in owners if mention.kind}
    if kinds == {"template"}:
        return "template"
    return ""


def _share_label(url: str, kind: str) -> str:
    if not url:
        return ""
    if kind == "template" or "template" in url.lower():
        return "查看模板"
    return "添加技能"


def _weighted(
    likes: int,
    reposts: int,
    replies: int,
    quotes: int,
    bookmarks: float | None,
    config: Config,
) -> float:
    weights = config.weights
    total = (
        likes * weights.like
        + reposts * weights.repost
        + replies * weights.reply
        + quotes * weights.quote
    )
    if bookmarks is not None:
        total += bookmarks * weights.bookmark
    return total


def _post_key(item: Item, config: Config) -> tuple:
    return (engagement(item, config), item.created_at.timestamp(), item.id)


def _skill_sort_key(skill: RankedSkill, window: Window, config: Config) -> tuple:
    """Engagement first. Recency only reorders an exact engagement tie.

    The bonus is still capped by ``weights.recency`` and is not added to
    the score shown on the page, so it cannot outrank a higher-engagement skill.
    """
    bonus = recency_bonus(skill.created_at, window, config)
    return (-skill.score, -bonus, -skill.created_at.timestamp(), skill.name.casefold(), skill.name)


def _name_key(name: str) -> str:
    return re.sub(r"\s+", "", name.casefold())


def _require_week(start: date | None, end: date | None) -> None:
    if start is None or end is None or (end - start).days != WINDOW_DAYS - 1:
        raise WindowError("window_start 与 window_end 必须正好覆盖上海时区的7个日历日")
