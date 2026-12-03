"""Inbox sources.

One source ships here: a local JSON file written by another system.
This module does not call the X API.

Document shape::

    {
      "window_start": "2026-11-26",
      "window_end": "2026-12-02",
      "items": [
        {
          "id": "1",
          "url": "https://x.com/name/status/1",
          "author": "显示名",
          "username": "name",
          "text": "技能：示例名称。帖子里的连续说明。",
          "created_at": "2026-12-02T08:00:00+08:00",
          "like_count": 1,
          "repost_count": 0,
          "reply_count": 0,
          "quote_count": 0,
          "bookmark_count": 0,
          "skill_name": "示例名称",
          "skill_url": "https://x.ai/bot/example",
          "skill_kind": "skill"
        }
      ]
    }

``bookmark_count``, ``skill_name``, ``skill_url``, ``skill_kind``,
``author``, ``username``, and ``media`` may be omitted. ``window_start``
and ``window_end`` are optional and are only a dated subtitle when both
are present. Unknown item fields are ignored. A bare JSON array is not
accepted.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path
from typing import Protocol
from zoneinfo import ZoneInfo

from xdigest.config import TIMEZONE_NAME
from xdigest.models import Item, Media, ParseResult


class InboxSource(Protocol):
    """Something that can supply inbox items.

    Implementations must read data that was already collected.
    They must not call the X API.
    """

    def fetch(self) -> ParseResult:
        """Return parsed items and per-item error messages."""


class InboxFileSource:
    """Read an inbox document from a local UTF-8 JSON file."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def fetch(self) -> ParseResult:
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SourceError(f"无法读取 inbox：{self.path}") from exc
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SourceError(f"inbox 不是合法 JSON：{self.path}（{exc.msg}）") from exc
        return parse_inbox(payload)


class SourceError(ValueError):
    """The inbox file is missing, unreadable, or not the expected document."""


def parse_inbox(payload: object, *, timezone: str = TIMEZONE_NAME) -> ParseResult:
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise SourceError('inbox 顶层必须是对象，且包含数组字段 "items"')
    tz = ZoneInfo(timezone)
    items: list[Item] = []
    errors: list[str] = []
    for index, raw in enumerate(payload["items"], start=1):
        try:
            items.append(_parse_item(raw, tz, index))
        except ItemError as exc:
            errors.append(str(exc))
    return ParseResult(
        items=tuple(items),
        errors=tuple(errors),
        window_start=_window_date(payload, "window_start"),
        window_end=_window_date(payload, "window_end"),
    )


class ItemError(ValueError):
    pass


def _parse_item(raw: object, tz: ZoneInfo, index: int) -> Item:
    if not isinstance(raw, dict):
        raise ItemError(f"第 {index} 条不是对象")
    item_id = _required_string(raw.get("id"), index, "id")
    try:
        return Item(
            id=item_id,
            url=_required_string(raw.get("url"), index, "url", item_id=item_id),
            author=_optional_string(raw.get("author"), index, "author", item_id),
            username=_username(raw.get("username"), index, item_id),
            text=_text(raw.get("text"), index, item_id),
            created_at=_time(raw.get("created_at"), tz, index, item_id),
            like_count=_count(raw.get("like_count"), index, "like_count", item_id),
            repost_count=_count(raw.get("repost_count"), index, "repost_count", item_id),
            reply_count=_count(raw.get("reply_count"), index, "reply_count", item_id),
            quote_count=_count(raw.get("quote_count"), index, "quote_count", item_id),
            bookmark_count=_optional_number(raw, "bookmark_count", index, item_id),
            skill_name=_optional_string(raw.get("skill_name"), index, "skill_name", item_id),
            skill_url=_optional_string(raw.get("skill_url"), index, "skill_url", item_id),
            skill_kind=_kind(raw.get("skill_kind"), index, item_id),
            example=_example(raw.get("example", False), index, item_id),
            media=_media(raw.get("media", None), index, item_id),
        )
    except ItemError:
        raise
    except (TypeError, ValueError) as exc:
        raise ItemError(f"第 {index} 条（id={item_id}）无法解析：{exc}") from exc


def _window_date(payload: dict, field: str) -> date | None:
    if field not in payload or payload[field] in (None, ""):
        return None
    value = payload[field]
    if not isinstance(value, str):
        raise SourceError(f"{field} 必须是 YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise SourceError(f"{field} 必须是 YYYY-MM-DD") from exc


def _where(index: int, item_id: str | None) -> str:
    if item_id:
        return f"第 {index} 条（id={item_id}）"
    return f"第 {index} 条"


def _required_string(value: object, index: int, field: str, *, item_id: str | None = None) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ItemError(f"{_where(index, item_id)}缺少有效的 {field}")
    return value.strip()


def _optional_string(value: object, index: int, field: str, item_id: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ItemError(f"{_where(index, item_id)}的 {field} 必须是字符串")
    return value.strip()


def _username(value: object, index: int, item_id: str) -> str:
    text = _optional_string(value, index, "username", item_id)
    if text.startswith("@"):
        return text[1:]
    return text


def _text(value: object, index: int, item_id: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ItemError(f"{_where(index, item_id)}缺少有效的 text")
    return value.strip()


def _count(value: object, index: int, field: str, item_id: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ItemError(f"{_where(index, item_id)}的 {field} 必须是大于等于 0 的整数")
    return value


def _optional_number(raw: dict, field: str, index: int, item_id: str) -> float | None:
    if field not in raw or raw[field] is None:
        return None
    value = raw[field]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ItemError(f"{_where(index, item_id)}的 {field} 必须是大于等于 0 的数")
    return float(value)


def _kind(value: object, index: int, item_id: str) -> str:
    if value is None or value == "":
        return ""
    if not isinstance(value, str):
        raise ItemError(f"{_where(index, item_id)}的 skill_kind 必须是字符串")
    kind = value.strip().lower()
    if kind in {"skill", "template"}:
        return kind
    return ""


def _example(value: object, index: int, item_id: str) -> bool:
    if value is None:
        return False
    if not isinstance(value, bool):
        raise ItemError(f"{_where(index, item_id)}的 example 必须是布尔值")
    return value


def _time(value: object, tz: ZoneInfo, index: int, item_id: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ItemError(f"{_where(index, item_id)}缺少有效的 created_at")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise ItemError(f"{_where(index, item_id)}的 created_at 不是 ISO 时间") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed.astimezone(tz)


def _media(value: object, index: int, item_id: str) -> tuple[Media, ...]:
    if value is None:
        return ()
    entries = [value] if isinstance(value, dict) else value
    if not isinstance(entries, list):
        raise ItemError(f"{_where(index, item_id)}的 media 必须是对象或数组")
    media: list[Media] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ItemError(f"{_where(index, item_id)}的 media 含有非对象条目")
        kind = entry.get("type", "")
        url = entry.get("url", "")
        alt = entry.get("alt", "")
        if not isinstance(kind, str) or not isinstance(url, str) or not isinstance(alt, str):
            raise ItemError(f"{_where(index, item_id)}的 media 字段类型不正确")
        if not kind.strip() and not url.strip() and not alt.strip():
            continue
        if not kind.strip():
            raise ItemError(f"{_where(index, item_id)}的 media.type 不能为空")
        media.append(Media(type=kind.strip(), url=url.strip(), alt=alt.strip()))
    return tuple(media)
