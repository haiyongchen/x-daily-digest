"""Inbox records. Fields match the v1 inbox contract."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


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
    topic: str
    media: tuple[Media, ...] = ()


@dataclass(frozen=True)
class ParseResult:
    items: tuple[Item, ...]
    errors: tuple[str, ...]
