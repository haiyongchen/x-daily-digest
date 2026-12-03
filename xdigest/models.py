"""Inbox records and the merged skill rows the page renders."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class Media:
    type: str
    url: str = ""
    alt: str = ""


@dataclass(frozen=True)
class Item:
    id: str
    url: str
    author: str
    username: str
    text: str
    created_at: datetime
    like_count: int
    repost_count: int
    reply_count: int
    quote_count: int
    bookmark_count: float | None = None
    skill_name: str = ""
    skill_url: str = ""
    skill_kind: str = ""
    example: bool = False
    media: tuple[Media, ...] = ()


@dataclass(frozen=True)
class ParseResult:
    items: tuple[Item, ...]
    errors: tuple[str, ...]
    window_start: date | None = None
    window_end: date | None = None


@dataclass(frozen=True)
class RankedSkill:
    """One skill or template after every related post has been merged."""

    name: str
    blurb: str
    author: str
    username: str
    score: float
    like_count: int
    repost_count: int
    reply_count: int
    quote_count: int
    bookmark_count: float | None
    post_url: str
    share_url: str
    share_label: str
    example: bool
    created_at: datetime
